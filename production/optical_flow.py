"""Short bidirectional Lucas–Kanade bridges. Keep predictions distinct from detections."""
import sys

import numpy as np

from . import frames
from .media_models import LOCAL

def backend():
    vendor=LOCAL/'opencv'
    # Only the trusted checkout or the interpreter may supply executable modules.
    private=vendor.is_dir() and vendor.resolve()==vendor
    if private:
        sys.path.insert(0,str(vendor))
    try:
        import cv2
        cv2.setNumThreads(1)
        cv2.ocl.setUseOpenCL(False)
        return cv2
    except (ImportError,OSError):
        return None
    finally:
        if private:
            sys.path.remove(str(vendor))


def advance(cv,src,dst,box):
    """Reject occlusions, weak textures, large jumps and inconsistent return paths."""
    h,w=src.shape
    scale=np.array([w,h])
    lo=np.maximum(0,np.rint(np.array(box[:2])*scale).astype(int))
    hi=np.minimum(scale,np.rint((np.array(box[:2])+box[2:])*scale).astype(int))
    if min(hi-lo)<12:
        return None
    mask=np.zeros_like(src)
    mask[lo[1]:hi[1],lo[0]:hi[0]]=255
    pts=cv.goodFeaturesToTrack(src,60,.015,4,mask=mask)
    if pts is None or len(pts)<5:
        return None
    opts=dict(winSize=(17,17),maxLevel=3)
    nxt,ok,err=cv.calcOpticalFlowPyrLK(src,dst,pts,None,**opts)
    back,valid,_=cv.calcOpticalFlowPyrLK(dst,src,nxt,None,**opts)
    keep=(ok.ravel()>0)&(valid.ravel()>0)&(err.ravel()<26)&(np.linalg.norm((back-pts)[:,0],axis=1)<1.6)
    a,b=pts[keep,0],nxt[keep,0]
    if len(a)<max(5,.38*len(pts)):
        return None
    matrix,inliers=cv.estimateAffinePartial2D(a,b,method=cv.RANSAC,ransacReprojThreshold=2.4)
    if matrix is None or not np.isfinite(matrix).all() or inliers.sum()<max(5,len(a)*.62):
        return None
    matched=a[inliers.ravel()>0]
    size=hi-lo
    if min(np.ptp(matched,axis=0)/size)<.24:
        return None
    center=(hi+lo)/2
    factor=np.linalg.norm(matrix[0,:2])
    new=matrix@np.r_[center,1.]
    if not .76<=factor<=1.32 or max(abs(new-center)/size)>.72:
        return None
    left=new-size*factor/2
    right=new+size*factor/2
    if min(left/scale)<-.04 or max(right/scale)>1.04:
        return None
    left=np.maximum(left,0)
    right=np.minimum(right,scale)
    return np.round(np.r_[left/scale,(right-left)/scale],4).tolist()


def extend(cv,images,tracks,changes,overlap):
    """Require agreement from both ends for gaps. Bound extrapolation to 0.75 s."""
    gray=[cv.cvtColor(im,cv.COLOR_RGB2GRAY) for im in images]
    cuts={round(t*frames.FPS) for t in changes}
    occupied={}
    for t in tracks:
        for tm,box in t['path']:
            occupied.setdefault((t['kind'],round(tm*frames.FPS)),[]).append(box)
    def walk(i,box,count,step,kind):
        result={}
        for _ in range(count):
            j=i+step
            if not 0<=j<len(gray) or max(i,j) in cuts:
                break
            box=advance(cv,gray[i],gray[j],box)
            if box is None or any(overlap(box,b)>.42 for b in occupied.get((kind,j),[])):
                break
            result[j]=box
            i=j
        return result
    for t in tracks:
        path=[(round(tm*frames.FPS),b) for tm,b in t['path']]
        extra={}
        kind=t['kind']
        for (i,a),(j,b) in zip(path,path[1:]):
            if not 1<j-i<=frames.FPS:
                continue
            front=walk(i,a,j-i-1,1,kind)
            back=walk(j,b,j-i-1,-1,kind)
            for k in sorted(front.keys() & back.keys()):
                if overlap(front[k],back[k])>=.55:
                    extra[k]=np.mean([front[k],back[k]],axis=0).round(4).tolist()
        for (i,b),step in ((path[0],-1),(path[-1],1)):
            extra.update(walk(i,b,3,step,kind))
        t['estimated']=[k/frames.FPS for k in sorted(extra)]
        for k,b in extra.items():
            occupied.setdefault((kind,k),[]).append(b)
            t['path'].append([k/frames.FPS,b])
        t['path'].sort()
        t.update(start=t['path'][0][0],end=t['path'][-1][0])


def panels(cv,image):
    """Extra high-contrast proposals for small, tilted phones near a visual anchor."""
    h,w=image.shape[:2]
    gray=cv.cvtColor(image,cv.COLOR_RGB2GRAY)
    blue=image.astype('int16')[:,:,2]-image[:,:,0]
    masks=[cv.inRange(gray,0,28),cv.inRange(gray,210,255),
           cv.inRange(blue,20,95)&cv.inRange(gray,75,255),
           cv.inRange(blue,10,95)&cv.inRange(gray,110,255)]
    kernel=np.ones((3,3),np.uint8)
    for mask in masks:
        closed=cv.morphologyEx(mask,cv.MORPH_CLOSE,kernel)
        for c in cv.findContours(closed,cv.RETR_LIST,cv.CHAIN_APPROX_SIMPLE)[0]:
            (x,y),(u,v),angle=cv.minAreaRect(c)
            if min(u,v)<.086*w or max(u,v)<.086*h or max(u,v)>.82*h:
                continue
            width,height=min(u,v),max(u,v)
            if not (.34<=width/height<=.72 and .18*h<y<.85*h and .12*w<x<.88*w):
                continue
            fill=cv.contourArea(c)/(u*v)
            a,b,r,s=cv.boundingRect(c)
            if fill>=.52 and s>r*1.12 and a>0 and b>0 and a+r<w and b+s<h:
                yield round(fill,3),[round(a/w,4),round(b/h,4),round(r/w,4),round(s/h,4)]

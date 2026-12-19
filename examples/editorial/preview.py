"""Create a private, temporary example workspace and compile a plan only."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from PIL import Image, ImageDraw


def plates(folder):
    folder.mkdir(parents=True,exist_ok=True)
    for index,name in enumerate(('town','tide','ferry')):
        paper,ink,sun=('#f0d8ae','#193e42','#c95c36')
        image=Image.new('RGB',(1200,960),paper)
        d=ImageDraw.Draw(image)
        d.ellipse((330,90,870,630),fill=sun)
        if index<2:
            d.ellipse((376,136,824,584),fill=paper,outline=ink,width=10)
            d.line([(600,210),(600,360),(475+250*index,410)],fill=ink,width=23)
            d.ellipse((576,336,624,384),fill=ink)
        else:
            d.polygon([(170,560),(1030,560),(884,722),(316,722)],ink)
            d.rectangle((324,415,835,557),fill=paper,outline=ink,width=16)
            for x in range(366,802,94):
                d.rectangle((x,456,x+48,500),fill=ink)
        if index==0:
            for x in range(0,1200,150):
                y=686-(x%450)//4
                d.polygon([(x,960),(x,y),(x+72,y-60),(x+147,y),(x+147,960)],ink)
                d.rectangle((x+52,y+34,x+92,y+84),paper)
        else:
            for y in range(732,960,58):
                for x in range(-60,1200,120):
                    d.arc((x,y,x+120,y+62),0,180,fill=ink,width=12)
        image.save(folder/(name+'.png'))


if __name__=='__main__':
    here=Path(__file__).resolve().parent
    agent=here.parents[1]/'smm.mjs'
    root=Path(tempfile.mkdtemp(prefix='editorial-preview-'))
    def cli(*args):
        return json.loads(subprocess.check_output(['node',str(agent),*args],cwd=root))
    home=Path(cli('init','example',str(here/'profile.json'))['directory'])
    shutil.copyfile(here/'archive.json',home/'archive.json')
    plates(home/'media'/'clock')
    result=cli('run','--mode','editorial','--topic','harbour clock','--plan-only')
    print('Example workspace',root)
    print('Brief',result['brief'])
    print('Evidence',result['evidence'])

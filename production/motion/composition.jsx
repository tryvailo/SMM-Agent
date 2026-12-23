import React from 'react';
import {AbsoluteFill,Composition,Img,getInputProps,registerRoot,staticFile,useCurrentFrame} from 'remotion';

const ink='#172039',blue='#2648d9',lime='#cdff7d',paper='#fffef8',orange='#ffb698';
const font='Arial, sans-serif';
const clamp=x=>Math.max(0,Math.min(1,x));
const ease=x=>1-(1-clamp(x))**3;
const box=(left,top,width,height)=>({position:'absolute',left,top,width,height});
let context;
function fit(text,width,size,weight=700){
  context??=document.createElement('canvas').getContext('2d');
  context.font=weight+' '+size+'px '+font;
  const px=Math.floor(Math.min(size,width*size/Math.max(1,context.measureText(text).width)));
  if(px<26)throw Error('Shorten the text in the visual recipe');
  return px;
}
function Line({children,measure=children,width=806,size=64,color=ink,weight=700,style={}}){
  return <div style={{fontSize:fit(measure,width,size,weight),whiteSpace:'nowrap',fontWeight:weight,
    lineHeight:1.1,color,...style}}>{children}</div>;
}
const center={display:'flex',alignItems:'center',justifyContent:'center'};
function Wave({levels,frame,count=23}){
  return <div style={{display:'flex',gap:6,alignItems:'center',height:60}}>{Array.from({length:count},(_,j)=>
    <div key={j} style={{width:6,borderRadius:8,background:lime,height:7+51*(levels[frame+j-12]||0)}}/>)}</div>;
}
function Cursor({x,y}){
  return <svg viewBox="0 0 72 96" style={{...box(x,y,72,96),filter:'drop-shadow(1px 4px 4px #0004)'}}>
    <path d="M6 5 L66 56 L40 56 L55 84 L39 92 L24 62 L6 79 Z" fill="white" stroke={ink} strokeLinejoin="round" strokeWidth="5"/>
  </svg>;
}
function Message({s,t}){
  const ok=s.corrected;
  return <>
    <div style={{...box(44,30,785,65),display:'flex',alignItems:'center',gap:24}}>
      <svg width="56" height="46" viewBox="0 0 56 46" fill="none" stroke={blue} strokeWidth="4">
        <rect x="2" y="4" width="52" height="38" rx="8"/><path d="M4 8L28 26L52 8"/>
      </svg>
      <Line size={33} width={692} color={blue}>{s.label}</Line>
    </div>
    <div style={{...box(44,118,788,266),display:'flex',flexDirection:'column',justifyContent:'center',
      borderTop:'2px solid #17203924',borderBottom:'2px solid #17203924',gap:4}}>
      {s.lines.map((line,i)=><Line key={i} measure={line} width={765} size={s.lines.length>2?63:78}>
        <span style={{background:'linear-gradient('+(ok?lime:orange)+', '+(ok?lime:orange)+') no-repeat left 90%',
          backgroundSize:(i===s.lines.length-1?ease((t-3)/11)*100:0)+'% 65%'}}>{line}</span>
      </Line>)}
    </div>
    <div style={{...box(44,414,258,88),borderRadius:44,...center,background:ok?ink:blue}}>
      <Line width={210} size={46} color="white">{s.button}</Line>
    </div>
    {ok?<Line size={40} width={465} color="#115842" style={{position:'absolute',right:50,bottom:52}}>{s.note||'✓'}</Line>:
      <Cursor x={488-ease(t/22)*258} y={371+ease(t/22)*83}/>}
  </>;
}
function Evidence({s,frame,k}){
  const zoom=1+(s.zoom-1)*ease(k*1.65);
  if(s.capture)return <div style={{...box(0,0,876,540),...center,overflow:'hidden'}}>
    <Img src={staticFile('proof'+frame+'.jpg')} style={{width:876,height:540,objectFit:'contain',transform:'scale('+zoom+')'}}/>
  </div>;
  return <>
    <Line color={blue} size={36} width={785} style={{position:'absolute',left:44,top:42}}>{s.label}</Line>
    <div style={{...box(42,105,792,215),...center,borderTop:'2px solid #17203924'}}>
      <Img src={staticFile('proof'+s.index+'.png')} style={{width:742,height:185,objectFit:'contain',transform:'scale('+zoom+')'}}/>
    </div>
    {s.lines.length>0&&<div style={{...box(28,316,820,192),background:lime,borderRadius:30,...center,flexDirection:'column',gap:9}}>
      {s.lines.map((x,i)=><Line key={i} size={55} width={766}>{x}</Line>)}
    </div>}
  </>;
}
function Invitation({s,destination,t}){
  const test=s.address&&s.lines.length===2;
  return <div style={{...box(32,12,812,516),...center,flexDirection:'column',gap:23}}>
    {!test&&!s.control&&s.lines.map((x,i)=><Line key={i} size={50}>{x}</Line>)}
    <Line size={83} width={808} color={blue}>{destination}</Line>
    {s.control?<Img src={staticFile('control'+s.index+'.png')} style={{maxWidth:796,maxHeight:306}}/>:
      <div style={{...center,width:788,height:110,background:ink,borderRadius:56,transform:'scale('+(.95+.05*ease(t/10))+')'}}>
        <Line size={54} width={735} color={lime}>{s.button}</Line>
      </div>}
    {test&&s.lines.map((x,i)=><div key={i} style={{display:'flex',alignItems:'center',gap:20,width:780}}>
      <span style={{...center,width:64,height:64,borderRadius:'50%',background:lime,color:ink,fontWeight:700,fontSize:34}}>{i+1}</span>
      <Line size={50} width={685}>{x}</Line>
    </div>)}
  </div>;
}
function Subtitle({s,frame}){
  const cue=s.cues.find(([a,z])=>a<=frame&&frame<z);
  if(!cue)return null;
  const [a,z,text]=cue,words=text.split(' ');
  const active=Math.floor((frame-a)*words.length/(z-a));
  return <div style={{...box(55,s.captionY-61,922,122),...center}}>
    <Line measure={text} size={73} width={833} color="white" style={{padding:'19px 26px',borderRadius:27,background:'#080c19'}}>
      {words.map((x,i)=><React.Fragment key={i}>{i?' ':''}<span style={{color:s.caption==='emphasis'&&i===active?lime:'white'}}>{x}</span></React.Fragment>)}
    </Line>
  </div>;
}
// Two alternate art directions share the exact message, evidence, captions and audio.
function Concept({s,shots,frame,t,k,entry,name,logo,descriptor,disclosure,destination,levels,concept}){
  const light=concept==='paper';
  const fg=light?ink:paper,accent=light?blue:'#fff285';
  const action=s.layout==='cta',proof=s.layout==='evidence',replay=s.role==='replay';
  const size=light?168:(s.role==='hook'?318:272);
  const id=String(s.index+1).padStart(2,'0');
  const position=light?{left:77,top:207}:{left:930-size,top:211};
  const ratio=light?1.025:.92+.08*entry;
  return <AbsoluteFill style={{fontFamily:font,color:fg,background:light?'#f5f3ea':'#201444'}}>
    {!light&&s.background&&<Img src={staticFile('bg'+frame+'.jpg')} style={{...box(0,0,1080,1920),objectFit:'cover',opacity:.34}}/>}
    {!light&&<AbsoluteFill style={{background:'linear-gradient(160deg,#3021b690 0%,#231744bb 48%,#0f0b28 86%)'}}/>}
    {light&&<div style={{...box(0,0,1080,1920),background:'radial-gradient(#21337b20 1.7px,transparent 2px)',backgroundSize:'27px 27px'}}/>}
    <div style={{...box(light&&s.portrait?273:78,light?217:235,light?660:460,176)}}>
      <div style={{display:'flex',alignItems:'center',gap:16}}>
        {logo&&<Img src={staticFile('logo.png')} style={{width:70,height:70,borderRadius:16}}/>}
        <Line width={light?450:340} size={54} color={fg}>{name}</Line>
      </div>
      <Line size={34} width={light?612:465} color={accent} style={{marginTop:18}}>{s.destination&&!action?destination:descriptor}</Line>
    </div>
    {s.portrait&&<div style={{position:'absolute',...position,width:size,height:size,borderRadius:light?'50%':56,
      border:'6px solid '+accent,overflow:'hidden',transform:light?'none':'rotate(3deg)'}}>
      <Img src={staticFile('person'+frame+'.jpg')} style={{width:'100%',height:'100%',objectFit:'cover'}}/>
    </div>}
    <div style={{...box(78,light?407:425,light?875:450,54),display:'flex',gap:20,alignItems:'center'}}>
      <Line size={34} width={140} color={accent}>{id+' / '+String(shots.length).padStart(2,'0')}</Line>
      <div style={{flex:1,height:7,background:light?'#ccd1e4':'#ffffff26'}}>
        <div style={{height:7,width:100*(s.index+k)/shots.length+'%',background:accent}}/>
      </div>
    </div>
    <Line size={light?99:87} width={light?885:870} color={fg}
      style={{position:'absolute',top:light?495:563,left:79,letterSpacing:'-0.03em',
        transform:'translateX('+((1-entry)*(light?-24:64))+'px)',fontStyle:light?'normal':'italic'}}>{s.headline}</Line>
    <div style={{...box(78,light?655:671,876,540),borderRadius:light?12:46,background:paper,overflow:'hidden',
      outline:light?'3px solid #243561':'5px solid '+accent,boxShadow:light?'14px 15px 0 #243561':'0 22px 66px #0006',
      transform:'scale('+ratio+')'}}>
      {action?<Invitation s={s} destination={destination} t={t}/>:proof?<Evidence s={s} frame={frame} k={k}/>:<Message s={s} t={t}/>}
    </div>
    <Subtitle s={s} frame={frame}/>
    <div style={{...box(78,1401,876,70),...center}}>
      <Line size={34} width={866} color={fg} weight={500}>{s.qualifier||disclosure}</Line>
    </div>
    <div style={{...box(78,1490,876,73),...center,gap:25}}>
      {replay&&<Line size={32} width={430} color={accent}>{s.label}</Line>}
      {light?<div style={{display:'flex',alignItems:'center',gap:8}}>{Array.from({length:23},(_,j)=>
        <div key={j} style={{width:7,background:blue,height:6+48*(levels[frame+j-11]||0)}}/>)}</div>:<Wave levels={levels} frame={frame}/>}
    </div>
  </AbsoluteFill>;
}
function Film(props){
  const {shots,frames,name,descriptor,destination,logo,disclosure,levels}=props;
  const frame=useCurrentFrame();
  const s=shots.find(x=>frame>=x.first&&frame<x.last);
  const t=frame-s.first,k=t/(s.last-s.first),entry=ease(t/s.entry_frames);
  if(props.concept)return <Concept {...props} {...{s,frame,t,k,entry}}/>;
  const lead=s.presenter==='lead',faceSize=lead?280:190;
  const action=s.layout==='cta',proof=s.layout==='evidence',replay=s.role==='replay';
  const emphasis=s.headline.split(' ');
  const front=emphasis.slice(0,-1).join(' ');
  return <AbsoluteFill style={{fontFamily:font,color:'white',background:'#0c1326',overflow:'hidden'}}>
    {s.background&&<Img src={staticFile('bg'+frame+'.jpg')} style={{...box(0,0,1080,1920),objectFit:'cover',opacity:.42}}/>}
    <AbsoluteFill style={{background:'radial-gradient(ellipse at 8% 10%, #3453aa55,transparent 65%),linear-gradient(180deg,#050d23aa 0%,#121b3a66 45%,#081022e8 85%)'}}/>
    <div style={{...box(79,173,872,8),display:'flex',gap:10}}>
      {shots.map(x=><div key={x.index} style={{height:8,flex:x.last-x.first,borderRadius:4,background:'#fff4',overflow:'hidden'}}>
        <div style={{height:8,width:100*clamp((frame-x.first+1)/(x.last-x.first))+'%',background:lime}}/>
      </div>)}
    </div>
    {logo&&<Img src={staticFile('logo.png')} style={{...box(80,233,84,84),borderRadius:20}}/>}
    <Line size={60} width={458} color="white" style={{position:'absolute',top:242,left:logo?183:80}}>{name}</Line>
    <Line size={37} width={550} color={s.destination&&!action?lime:'#e4eaff'} style={{position:'absolute',top:338,left:82}}>
      {s.destination&&!action?destination:descriptor}
    </Line>
    {s.portrait&&<div style={{...box(lead?662:747,lead?209:224,faceSize,faceSize),borderRadius:'50%',
      border:'6px solid '+(replay?'white':lime),overflow:'hidden',boxShadow:'0 12px 35px #0004'}}>
      <Img src={staticFile('person'+frame+'.jpg')} style={{width:'100%',height:'100%',objectFit:'cover'}}/>
    </div>}
    {replay&&<div style={{...box(96,399,660,62),display:'flex',alignItems:'center',gap:23}}>
      <Wave levels={levels} frame={frame}/><Line size={29} width={367} color={lime}>{s.label}</Line></div>}
    <Line measure={s.headline} size={95} width={875} color="white" style={{position:'absolute',top:507,left:79,letterSpacing:'-0.024em',
        transform:'translateY('+((1-entry)*14)+'px)'}}>
      {front?front+' ':''}<span style={{color:s.role==='hook'?orange:lime}}>{emphasis.at(-1)}</span>
    </Line>
    <div style={{...box(78,657,876,540),background:paper,borderRadius:42,overflow:'hidden',color:ink,
      boxShadow:'0 32px 70px #0005',transform:'translateY('+((1-entry)*24)+'px) scale('+
        (s.camera==='push'?1+(s.zoom-1)*k:s.camera==='reveal'?.95+.05*entry:1)+')'}}>
      {action?<Invitation s={s} destination={destination} t={t}/>:proof?<Evidence s={s} frame={frame} k={k}/>:<Message s={s} t={t}/>}
    </div>
    <Subtitle s={s} frame={frame}/>
    <div style={{...box(78,1406,876,66),...center}}>
      <Line size={34} width={864} weight={500} color="#f2f5ff">{s.qualifier||disclosure}</Line>
    </div>
    {!replay&&<div style={{...box(79,1490,875,69),...center}}><Wave levels={levels} frame={frame} count={31}/></div>}
  </AbsoluteFill>;
}
const Root=()=>{const data=getInputProps();return <Composition id="Campaign" component={Film}
  width={1080} height={1920} fps={data.fps} durationInFrames={data.frames} defaultProps={data}/>};
registerRoot(Root);

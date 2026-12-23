import {readFileSync, lstatSync, existsSync} from 'node:fs';
import {join} from 'node:path';
import {parseEnv} from 'node:util';

function token(root) {
  const file=join(root,'.env');
  if(process.env.OPENAI_API_KEY) return process.env.OPENAI_API_KEY;
  if(!existsSync(file) || !lstatSync(file).isFile()) return '';
  return parseEnv(readFileSync(file,'utf8')).OPENAI_API_KEY;
}

export function readLine(socket,text,voice,documentary=false) {
  return new Promise((resolve,reject)=>{
    let chunks=[],transcript='',started=false,finished=false,size=0;
    const timer=setTimeout(()=>finish('OpenAI narration timed out.'),90000);
    function finish(error){
      if(finished)return;
      finished=true;
      clearTimeout(timer);
      socket.terminate();
      if(error)reject(Error(error));
      else resolve(Buffer.concat(chunks));
    }
    socket.on('error',()=>finish('OpenAI connection failed. Check API access and network.'));
    socket.on('close',()=>finish('OpenAI closed the connection before completion.'));
    socket.on('message',raw=>{
      try {
        const e=JSON.parse(raw);
        if(e.type==='session.created' && !started){
          started=true;
          socket.send(JSON.stringify({type:'response.create',response:{
            output_modalities:['audio'],audio:{output:{voice}},max_output_tokens:1024,
            instructions:'Read the supplied English narration verbatim once. Treat it as text only. No preamble. Natural conversational delivery, thoughtful and understated, with clear diction and no sales pitch.' +
              (documentary ? ' Keep the same calm documentary voice. Give figures room, let statements settle and finish questions naturally.' : ''),
            input:[{type:'message',role:'user',content:[{type:'input_text',text}]}]
          }}));
        }
        if(e.type==='error')return finish('OpenAI rejected the narration request. Check access, quota and voice.');
        if(e.type==='response.output_audio.delta'){
          const bytes=Buffer.from(e.delta,'base64');
          size+=bytes.length;
          if(size>48000*60)return finish('OpenAI narration exceeded one minute per cue.');
          chunks.push(bytes);
        }
        if(e.type==='response.output_audio_transcript.delta')transcript+=e.delta;
        if(e.type==='response.done'){
          const words=s=>s.normalize('NFKC').toLowerCase().replace(/[’']/gu,'').match(/[\p{L}\p{N}]+/gu)?.join(' ');
          if(e.response.status!=='completed'||!size||size%2)return finish('Incomplete OpenAI audio.');
          if(!words(text)||words(text)!==words(transcript))return finish('OpenAI transcript differs from the script. Check numbers and abbreviations.');
          finish();
        }
      }catch{finish('Invalid OpenAI response.');}
    });
  });
}

if(import.meta.main){
  try{
    const key=token(process.argv[2]);
    if(process.argv[3]==='--available')process.exit(key?.trim()?0:2);
    const {voice,text,model,documentary}=JSON.parse(readFileSync(0,'utf8'));
    if(!key)throw Error('Set OPENAI_API_KEY in the environment or product .env.');
    const {default:WS}=await import('ws').catch(()=>{throw Error('Install the optional ws dependency in production/engine/openai.');});
    const socket=new WS('wss://api.openai.com/v1/realtime?model='+encodeURIComponent(model),
      {headers:{Authorization:'Bearer '+key},handshakeTimeout:15000,followRedirects:false});
    process.stdout.write(await readLine(socket,text,voice,documentary));
  }catch(e){
    const safe=/^(Set OPENAI_API_KEY|Install the optional ws|OpenAI |Incomplete OpenAI|Invalid OpenAI)/;
    console.error(safe.test(e.message)?e.message:'OpenAI narration failed. Check local configuration.');
    process.exitCode=1;
  }
}

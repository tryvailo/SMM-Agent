const test=require('node:test');
const assert=require('node:assert/strict');
const {EventEmitter}=require('node:events');

test('Realtime reads only verified complete lines',async()=>{
  const {readLine}=await import('../production/engine/openai/speak.mjs');
  for(const transcript of ['Hello.', 'Wrong.']){
    const socket=new EventEmitter();
    socket.terminate=()=>{};
    socket.send=data=>assert.equal(JSON.parse(data).response.audio.output.voice,'cedar');
    const result=readLine(socket,'Hello.','cedar');
    const send=e=>socket.emit('message',JSON.stringify(e));
    send({type:'session.created'});
    send({type:'response.output_audio.delta',delta:'AQI='});
    send({type:'response.output_audio_transcript.delta',delta:transcript});
    send({type:'response.done',response:{status:'completed'}});
    if(transcript==='Hello.')assert.deepEqual(await result,Buffer.from([1,2]));
    else await assert.rejects(result,/transcript differs/);
  }
});

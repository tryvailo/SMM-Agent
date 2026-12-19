import {join,resolve} from 'node:path';
import {readFileSync} from 'node:fs';
const folder=resolve(process.argv[2]);
const {env}=await import(join(folder,'node_modules/@huggingface/transformers/dist/transformers.node.mjs'));
env.allowRemoteModels=false;
env.allowLocalModels=true;
env.useFSCache=false;
const {KokoroTTS}=await import(join(folder,'node_modules/kokoro-js/dist/kokoro.js'));
const model=await KokoroTTS.from_pretrained(join(folder,'model'),{dtype:'q8',device:'cpu'});
for (const {text,output,voice,speed} of JSON.parse(readFileSync(0,'utf8'))) {
  const result=await model.generate(text,{voice,speed});
  await result.save(output);
}

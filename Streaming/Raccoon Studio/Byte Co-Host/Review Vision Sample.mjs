import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
const stage = resolve(process.cwd(),'../../..','Studio Assets','Stage','Rooms and Backgrounds','Teal Studio - Landscape.png');
const start=performance.now();
const reply=await fetch('http://127.0.0.1:4581/v1/chat/completions',{method:'POST',headers:{'Content-Type':'application/json'},signal:AbortSignal.timeout(90000),body:JSON.stringify({model:'byte-vision',max_tokens:40,temperature:0,messages:[{role:'user',content:[{type:'text',text:'Is this a stage or a gameplay screen? Name two visible objects in one very short sentence.'},{type:'image_url',image_url:{url:'data:image/png;base64,'+readFileSync(stage).toString('base64')}}]}]})});
const data=await reply.json();
console.log(JSON.stringify({elapsedSeconds:Number(((performance.now()-start)/1000).toFixed(2)),status:reply.status,answer:data.choices?.[0]?.message?.content??data.error?.message}));

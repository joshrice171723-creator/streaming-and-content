import {readFile} from 'node:fs/promises';
import {join} from 'node:path';
import {createHash,randomUUID} from 'node:crypto';

const digest = value => createHash('sha256').update(value).digest('base64');
export async function useObs(work,{subscriptions=0,onEvent=()=>{}}={}) {
  const root = join(process.env.APPDATA,'obs-studio');
  const config = JSON.parse((await readFile(join(root,'plugin_config','obs-websocket','config.json'),'utf8')).replace(/^\uFEFF/,''));
  const socket = new WebSocket('ws://127.0.0.1:'+config.server_port);
  const replies = new Map();
  const closed=new Promise(resolve=>socket.addEventListener('close',resolve,{once:true}));
  let identify;
  let rejectIdentify;
  const ready = new Promise((resolve,reject)=>{identify=resolve;rejectIdentify=reject;});
  const connectionTimeout=setTimeout(()=>rejectIdentify(Error('OBS did not respond')),8500);
  socket.addEventListener('error',()=>rejectIdentify(Error('OBS connection failed')));
  socket.addEventListener('message', ({data})=>{
    const message=JSON.parse(data), body=message.d;
    if(message.op===0){
      const auth=body.authentication;
      const authentication=auth ? digest(digest(config.server_password+auth.salt)+auth.challenge) : undefined;
      socket.send(JSON.stringify({op:1,d:{rpcVersion:1,eventSubscriptions:subscriptions,authentication}}));
    } else if(message.op===2) identify();
    else if(message.op===5) onEvent(body.eventType,body.eventData); else if(message.op===7) {
      const pending=replies.get(body.requestId);
      if(!pending)return;
      replies.delete(body.requestId);
      clearTimeout(pending.timer);
      if(body.requestStatus.result) pending.resolve(body.responseData??{});
      else pending.reject(Error(body.requestType+' '+body.requestStatus.code+' '+(body.requestStatus.comment??'')));
    }
  });
  const req=(requestType,requestData={})=>new Promise((resolve,reject)=>{
    const requestId=randomUUID();
    const timer=setTimeout(()=>{replies.delete(requestId);reject(Error(requestType+' timed out'));},8500);
    replies.set(requestId,{resolve,reject,timer});
    socket.send(JSON.stringify({op:6,d:{requestType,requestId,requestData}}));
  });
  try {await ready;clearTimeout(connectionTimeout);return await work(req,closed);}
  finally {clearTimeout(connectionTimeout);socket.close();}
}

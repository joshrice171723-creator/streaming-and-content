import {createServer} from 'node:http';
import {readFile} from 'node:fs/promises';
import {spawn} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {commandFor,eventOf,lines,makeGate} from './reactions.mjs';
import {useObs} from './obs-client.mjs';

const file=name=>new URL(name,import.meta.url);
const settings=()=>readFile(file('brand.json'),'utf8').then(JSON.parse);
const config=await settings();
const base='http://127.0.0.1:'+config.ports.stage;
const gate=makeGate();
const clients=new Set();
const received={};
const recent=new Map();
let botConnected=false, subscription={}, micEnabled=false, lastLine=null, stoppedBy=null;
let speaking=null, speechCounter=0, silenceTimer;
const label={follow:'New follower',sub:'New subscriber',tip:'New tip',raid:'Incoming raid'};
const counter={voiceStarted:0,voiceStopped:0,testEvents:0,events:0,speakerPlayed:0,speakerStopped:0};
const publish=(type,payload)=>{for(const client of clients)client.write('event: '+type+'\ndata: '+JSON.stringify(payload)+'\n\n');};
const stop=reason=>{
  if(!speaking)return;
  speaking=null;
  clearTimeout(silenceTimer);
  gate.finish();
  stoppedBy=reason;
  counter.voiceStopped++;
  publish('silence',{reason});
};
const samplePower=input=>Math.max(0,...input.inputLevelsMul.flatMap(channel=>channel.slice(0,2)));
async function observeObs(){
  for(;;){
    try {
      await useObs(async(req,closed)=>{
        const scene=await req('GetCurrentProgramScene');
        gate.scene(scene.sceneName??scene.currentProgramSceneName??'');
        micEnabled=!(await req('GetInputMute',{inputName:config.obs.microphone}).catch(()=>({inputMuted:true}))).inputMuted;
        await closed;
      },{subscriptions:65536+8+4,onEvent:(type,data)=>{
        if(type==='CurrentProgramSceneChanged'){
          gate.scene(data.sceneName);
          if(data.sceneName!==config.obs.main)stop('scene');
        }
        if(type==='InputMuteStateChanged'){
          if(data.inputName===config.obs.microphone)micEnabled=!data.inputMuted;
          if(data.inputName==='Trashy Panda | Byte Voice'){
            gate.mute(data.inputMuted);
            if(data.inputMuted)stop('mute hotkey');
          }
        }
        if(type==='InputVolumeMeters'&&micEnabled){
          const mic=data.inputs.find(v=>v.inputName===config.obs.microphone);
          if(mic){gate.meter(samplePower(mic));if(gate.state.talking)stop('host voice');}
        }
      }});
    }catch{}
    micEnabled=false;
    gate.scene('');
    stop('OBS disconnected');
    await new Promise(resolve=>setTimeout(resolve,2500));
  }
}
function synthesize(text,options){
  return new Promise((resolve,reject)=>{
    const child=spawn('powershell.exe',['-NoProfile','-NonInteractive','-File',fileURLToPath(file('voice.ps1')),'-VoiceName',options.voice,'-Rate',String(options.rate)],{windowsHide:true});
    const output=[];
    const timeout=setTimeout(()=>child.kill(),9000);
    child.stdin.on('error',reject);
    child.on('error',reject);
    child.stdout.on('data',part=>output.push(part));
    child.on('close',code=>{
      clearTimeout(timeout);
      const wav=Buffer.concat(output).toString().trim();
      if(code||!wav.startsWith('UklGR'))reject(Error('Windows TTS failed'));
      else resolve(wav);
    });
    child.stdin.end(text+'\n');
  });
}
async function choose(kind,options){
  const choices=lines[kind];
  if(options.ai.provider==='ollama'&&options.ai.model){
    try{
      const res=await fetch('http://127.0.0.1:11434/api/generate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
        model:options.ai.model,stream:false,options:{temperature:.45,num_predict:8},
        prompt:'Pick one zero-based index for a playful game commentary line. Reply with the number alone. '+JSON.stringify(choices)
      }),signal:AbortSignal.timeout(2200)});
      if(res.ok){
        const value=String((await res.json()).response).trim();
        if(/^\d$/.test(value)&&choices[Number(value)])return choices[Number(value)];
      }
    }catch{}
  }
  return choices[speechCounter++%choices.length];
}
async function handle(event,rehearsal=false){
  const now=Date.now();
  const key=JSON.stringify(event);
  if(!rehearsal&&now-(recent.get(key)??0)<3000)return;
  recent.set(key,now);
  for(const [signature,time] of recent)if(now-time>10000)recent.delete(signature);
  received[event.platform]=(received[event.platform]??0)+1;
  counter[rehearsal?'testEvents':'events']++;
  publish('activity',{...event,rehearsal,label:label[event.kind]});
  if(event.kind==='chat'&&event.text.trim().startsWith('!'))return;
  const options=(await settings()).robot;
  if(!rehearsal&&!micEnabled)return;
  if(!gate.tryStart({main:config.obs.main,rehearsal,cooldownMs:Math.max(20,Number(options.cooldownSeconds)||20)*1000}))return;
  const id=crypto.randomUUID();
  speaking=id;
  try{
    const line=await choose(event.kind,options);
    const wav=await synthesize(line,options);
    if(speaking!==id)return;
    if(gate.state.talking||(!rehearsal&&(!micEnabled||!gate.state.micFresh)))return stop('host voice');
    lastLine=line;
    counter.voiceStarted++;
    publish('speech',{id,wav,rehearsal});
    silenceTimer=setTimeout(()=>{if(speaking===id)stop('complete');},Math.min(12000,Math.ceil(Buffer.from(wav,'base64').length/32000*1000)+700));
  }catch(e){console.error(e.message);if(speaking===id)stop('voice unavailable');}
}
function connectBot(){
  const socket=new WebSocket('ws://127.0.0.1:'+config.ports.streamerBot+'/');
  socket.onopen=()=>socket.send(JSON.stringify({request:'GetEvents',id:'events'}));
  socket.onmessage=({data})=>{
    const p=JSON.parse(data);
    if(p.id==='events'){
      const entries=Object.entries(p.events??{}).filter(([source])=>['Twitch','YouTube','Kick','Streamlabs'].includes(source));
      subscription=Object.fromEntries(entries.map(([source,types])=>[source,types.filter(type=>eventOf({event:{source,type},data:{}}))]));
      socket.send(JSON.stringify({request:'Subscribe',id:'subscribe',events:subscription}));
    }else if(p.id==='subscribe')botConnected=p.status==='ok';
    else if(p.event){
      const value=eventOf(p);
      if(value)handle(value).catch(e=>console.error(e.message));
    }
  };
  socket.onerror=()=>{};
  socket.onclose=()=>{botConnected=false;setTimeout(connectBot,2500);};
}
const state=()=>({botConnected,subscription,received,gate:gate.state,micEnabled,lastLine,stoppedBy,counter});
function reply(res,status,payload){res.writeHead(status,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store'});res.end(JSON.stringify(payload));}
const server=createServer(async(req,res)=>{
  try{
    const url=new URL(req.url,base);
    if(req.headers.host!=='127.0.0.1:'+config.ports.stage)return reply(res,403,{error:'Use 127.0.0.1'});
    if(req.method==='GET'&&url.pathname==='/events'){
      res.writeHead(200,{'Content-Type':'text/event-stream','Cache-Control':'no-store','Connection':'keep-alive'});
      res.write(': ready\n\n');
      clients.add(res);
      req.on('close',()=>clients.delete(res));
      return;
    }
    if(req.method==='GET'&&url.pathname==='/status')return reply(res,200,state());
    if(req.method==='GET'&&['/overlay','/voice','/control'].includes(url.pathname)){
      res.writeHead(200,{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store'});
      res.end(await readFile(file(url.pathname.slice(1)+'.html')));
      return;
    }
    if(req.method==='GET'&&url.pathname==='/client.mjs'){
      res.writeHead(200,{'Content-Type':'text/javascript; charset=utf-8'});
      res.end(await readFile(file('client.mjs')));
      return;
    }
    if(req.method!=='POST'||req.headers.origin!==base||!req.headers['content-type']?.startsWith('application/json'))return reply(res,404,{error:'Unknown route'});
    let body='';
    for await(const chunk of req){body+=chunk;if(body.length>4096)return reply(res,413,{error:'Request too large'});}
    const data=JSON.parse(body);
    if(url.pathname==='/control'){
      if(typeof data.mute==='boolean'){gate.mute(data.mute);if(data.mute)stop('manual mute');}
      if(typeof data.hold==='boolean'){gate.hold(data.hold);if(data.hold)stop('cutscene hold');}
    }else if(url.pathname==='/test'&&['chat','follow'].includes(data.kind)){
      const test={platform:data.platform==='YouTube'?'YouTube':'Twitch',kind:data.kind,name:'Local rehearsal',text:data.kind==='chat'?'Checking the chat overlay':''};
      await handle(test,true);
    }else if(url.pathname==='/speaker'){
      if(data.type==='play')counter.speakerPlayed++;
      if(data.type==='pause')counter.speakerStopped++;
    }else if(url.pathname==='/command')return reply(res,200,{message:commandFor(data.text,config)});
    else return reply(res,400,{error:'Invalid control'});
    reply(res,200,state());
  }catch(error){if(!res.headersSent)reply(res,500,{error:error.message});else res.end();}
});
server.listen(config.ports.stage,'127.0.0.1',()=>console.log('Trashy Panda stage ready'));
setInterval(()=>{for(const client of clients)client.write(': keepalive\n\n');},15000);
connectBot();
observeObs();

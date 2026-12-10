import assert from 'node:assert/strict';
import {writeFile} from 'node:fs/promises';
import {useObs} from './obs-client.mjs';
import {eventOf,makeGate} from './reactions.mjs';
const root='http://127.0.0.1:17877';
const post=(route,body)=>fetch(root+route,{method:'POST',headers:{Origin:root,'Content-Type':'application/json'},body:JSON.stringify(body)}).then(async r=>{
  assert(r.ok,await r.clone().text());
  return r.json();
});
const status=()=>fetch(root+'/status').then(r=>r.json());
const delay=ms=>new Promise(r=>setTimeout(r,ms));
const voice='Trashy Panda | Byte Voice';
const wait=async test=>{for(let i=0;i<20;i++){const s=await status();if(test(s))return s;await delay(100);}throw Error('Expected OBS playback or state change did not arrive');};
let simTime=10000;
const gate=makeGate({now:()=>simTime});
const testGate={main:'test'};
gate.scene('test');
assert(!gate.tryStart(testGate));
gate.meter(.2);
assert(!gate.tryStart(testGate));
simTime+=900;
gate.meter(.0);
assert(gate.tryStart(testGate));
gate.finish();
simTime+=19000;
gate.meter(.0);
assert(!gate.tryStart(testGate));
simTime+=1001;
gate.hold(true);
assert(!gate.tryStart(testGate));
gate.hold(false);
assert(gate.tryStart(testGate));
assert.equal(eventOf({event:{source:'YouTube',type:'Message'},data:{message:'Hi'}}).text,'Hi');
assert.equal(eventOf({event:{source:'Twitch',type:'Follow'},data:{userName:'viewer'}}).kind,'follow');

await useObs(async req=>{
  const [r,s,v]=await Promise.all([req('GetRecordStatus'),req('GetStreamStatus'),req('CallVendorRequest',{vendorName:'aitum-vertical-canvas',requestType:'status'})]);
  assert(!r.outputActive&&!s.outputActive&&!Object.entries(v.responseData??{}).some(([k,val])=>/stream|record/i.test(k)&&val===true),'OBS output is active');
  const screenshot=async(name,canvasUuid,path)=>{
    const result=await req('GetSourceScreenshot',{sourceName:name,canvasUuid,imageFormat:'png',imageWidth:canvasUuid?432:1280});
    await writeFile(new URL(path,import.meta.url),Buffer.from(result.imageData.split(',')[1],'base64'));
  };
  const service=await req('GetCurrentProgramScene');
  assert.equal(service.sceneName??service.currentProgramSceneName,'Trashy Panda - Main');
  const before=await status();
  assert(before.botConnected);
  const keys=(await req('GetHotkeyList')).hotkeys.filter(k=>k.includes(voice));
  const mute=keys.find(k=>k.startsWith('libobs.mute.'));
  const unmute=keys.find(k=>k.startsWith('libobs.unmute.'));
  await req('SetInputMute',{inputName:voice,inputMuted:false});
  await post('/control',{mute:false,hold:false});
  await post('/test',{kind:'follow'});
  let running;
  try{
    running=await wait(s=>s.counter.speakerPlayed>before.counter.speakerPlayed);
    if(mute)await req('TriggerHotkeyByName',{hotkeyName:mute});
    else await req('SetInputMute',{inputName:voice,inputMuted:true});
    const silenced=await wait(s=>s.stoppedBy==='mute hotkey'&&s.counter.speakerStopped>before.counter.speakerStopped);
    console.log('Byte playback and immediate silence verified', {hotkey:mute??null,lastLine:running.lastLine,stoppedBy:silenced.stoppedBy});
  }finally{
    if(unmute)await req('TriggerHotkeyByName',{hotkeyName:unmute});
    else await req('SetInputMute',{inputName:voice,inputMuted:false});
  }
  const vertical=(await req('GetCanvasList')).canvases.find(c=>c.canvasName==='Aitum Vertical');
  await post('/test',{kind:'chat',platform:'Twitch'});
  await post('/test',{kind:'follow',platform:'YouTube'});
  await delay(250);
  await screenshot('Trashy Panda - Main',undefined,'Main - Local test.png');
  await screenshot('02 - Phone Studio',vertical.canvasUuid,'Vertical - Local test.png');
  const after=await status();
  assert(after.counter.testEvents>=before.counter.testEvents+3);
  for(const command of ['!links','!tip'])assert((await post('/command',{text:command})).message.includes('https://'));
  console.log('Alert and chat composites saved. Cooldown, host voice and cutscene gate passed simulation.');
});

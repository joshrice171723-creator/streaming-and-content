import {readFile,writeFile} from 'node:fs/promises';
import {useObs} from './obs-client.mjs';

const config=JSON.parse(await readFile(new URL('./brand.json',import.meta.url),'utf8'));
const origin='http://127.0.0.1:'+config.ports.stage;
const legacy='02 - Studio Desk';
const phone='02 - Phone Studio';
const main=config.obs.main;
const game='Trashy Panda | Game';
const voice='Trashy Panda | Byte Voice';
const mic=config.obs.microphone;
const desktop='Trashy Panda | Desktop Audio';
const existingAudio=['Byte Gemini Voice','Josh Mic','Pirate Voice'];
const audioUrl={url:origin+'/voice',width:16,height:16,reroute_audio:true,shutdown:false};
const fields=['alignment','boundsAlignment','boundsHeight','boundsType','boundsWidth','cropBottom','cropLeft','cropRight','cropTop','positionX','positionY','rotation','scaleX','scaleY'];
const transformOf=values=>Object.fromEntries(fields.filter(key=>key in values&&(!['boundsWidth','boundsHeight'].includes(key)||values[key]>=1)).map(key=>[key,values[key]]));
const common={alignment:5,scaleX:1,scaleY:1,boundsType:'OBS_BOUNDS_NONE'};
function frame(x,y){return {...common,positionX:x,positionY:y};}
function fit(x,y,width,height){return {...frame(x,y),boundsType:'OBS_BOUNDS_SCALE_INNER',boundsAlignment:0,boundsWidth:width,boundsHeight:height};}
function tracks(track,live=true){return Object.fromEntries([1,2,3,4,5,6].map(i=>[i,i===track||(live&&i===1)]));}

await useObs(async req=>{
  const [profile,collection,record,stream,verticalStatus]=await Promise.all([
    req('GetProfileList'),req('GetSceneCollectionList'),req('GetRecordStatus'),req('GetStreamStatus'),
    req('CallVendorRequest',{vendorName:'aitum-vertical-canvas',requestType:'status',requestData:{}})
  ]);
  if(profile.currentProfileName!=='Trashy Panda'||collection.currentSceneCollectionName!=='Raccoon Studio - V06 Byte Preview (Private)')throw Error('Trashy Panda OBS profile and studio collection required');
  if(record.outputActive||stream.outputActive||Object.entries(verticalStatus.responseData??{}).some(([k,v])=>/stream|record/i.test(k)&&v===true))throw Error('Finish the current OBS output before changing the scene');
  const canvases=(await req('GetCanvasList')).canvases;
  const wide=canvases.find(c=>c.canvasName==='Main').canvasUuid;
  const tall=canvases.find(c=>c.canvasName==='Aitum Vertical').canvasUuid;
  const scope=(sceneName,canvasUuid)=>({sceneName,canvasUuid});
  const list=async scope=>(await req('GetSceneItemList',scope)).sceneItems;
  const template=await list(scope(legacy,wide));
  const target=scope(main,wide);
  const vertical=scope(phone,tall);
  const oldPhone=await list(vertical);
  const scenes=(await req('GetSceneList',{canvasUuid:wide})).scenes;
  if(!scenes.some(s=>s.sceneName===main))await req('CreateScene',target);
  const inputs=new Set((await req('GetInputList')).inputs.map(i=>i.inputName));
  async function ensure(scope,sourceName,kind,settings,enabled=true){
    const found=(await list(scope)).find(item=>item.sourceName===sourceName);
    if(found)return found.sceneItemId;
    if(!inputs.has(sourceName)&&kind){
      const made=await req('CreateInput',{...scope,inputName:sourceName,inputKind:kind,inputSettings:settings,sceneItemEnabled:enabled});
      inputs.add(sourceName);
      return made.sceneItemId;
    }
    const source=(await req('GetInputList')).inputs.find(input=>input.inputName===sourceName);
    const data={...scope,...(source?.inputUuid?{sourceUuid:source.inputUuid}:{sourceName}),sceneItemEnabled:enabled};
    return (await req('CreateSceneItem',data)).sceneItemId;
  }
  async function place(scope,id,props,locked=true){
    const ref={...scope,sceneItemId:id};
    await req('SetSceneItemTransform',{...ref,sceneItemTransform:transformOf(props)});
    await req('SetSceneItemLocked',{...ref,sceneItemLocked:locked});
  }
  async function inherit(scope,item,newName=item.sourceName,kind,settings){
    const id=await ensure(scope,newName,kind,settings,item.sceneItemEnabled);
    await place(scope,id,item.sceneItemTransform,item.sceneItemLocked);
    return id;
  }

  const gameKind='game_capture',gameSettings={capture_mode:'any_fullscreen',capture_audio:true,capture_cursor:false,limit_framerate:true};
  for(const item of template){
    if(['Byte Chrome Rehearsal',...existingAudio].includes(item.sourceName))continue;
    if(item.sourceName==='Game Capture')await inherit(target,item,game,gameKind,gameSettings);
    else await inherit(target,item);
  }
  // Keep a separate capture slot for VTube Studio. The current desk character remains visible
  // until the actual VTube Studio window is available and its cutout can be verified.
  const vts=await ensure(target,'Trashy Panda | VTube Studio','game_capture',
    {capture_mode:'window',window:'VTube Studio:UnityWndClass:VTube Studio.exe',allow_transparency:true,capture_audio:false,capture_cursor:false},false);
  await place(target,vts,fit(90,287,650,730));
  const wideOverlay=await ensure(target,'Trashy Panda | Twitch Chat and Alerts','browser_source',
    {url:origin+'/overlay?platform=Twitch',width:535,height:210,shutdown:true});
  await place(target,wideOverlay,frame(1355,785));
  const wideAlerts=await ensure(target,'Trashy Panda | Tip Alerts','browser_source',
    {url:origin+'/overlay?platform=Streamlabs&chat=off',width:535,height:110,shutdown:true});
  await place(target,wideAlerts,frame(1355,675));
  const voiceId=await ensure(target,voice,'browser_source',audioUrl);
  await place(target,voiceId,frame(-32,-32));
  await ensure(target,mic,'wasapi_input_capture',{device_id:'default'},false);
  await ensure(target,desktop,'wasapi_output_capture',{device_id:'default'},false);
  for(const [name,track] of [[mic,2],[game,3],[desktop,4],[voice,5]]){
    await req('SetInputAudioTracks',{inputName:name,inputAudioTracks:tracks(track,name!==desktop)});
  }
  await req('SetInputMute',{inputName:mic,inputMuted:true});
  await req('SetInputMute',{inputName:desktop,inputMuted:true});
  await req('SetInputVolume',{inputName:voice,inputVolumeDb:-6});

  const previousGame=oldPhone.find(item=>item.sourceName==='Game Capture');
  if(previousGame){
    const newGame=await inherit(vertical,previousGame,game);
    await req('SetSceneItemIndex',{...vertical,sceneItemId:newGame,sceneItemIndex:previousGame.sceneItemIndex});
    if(previousGame.sceneItemEnabled)await req('SetSceneItemEnabled',{...vertical,sceneItemId:previousGame.sceneItemId,sceneItemEnabled:false});
  }
  for(const item of oldPhone.filter(item=>existingAudio.includes(item.sourceName)&&item.sceneItemEnabled)){
    await req('SetSceneItemEnabled',{...vertical,sceneItemId:item.sceneItemId,sceneItemEnabled:false});
  }
  const phoneOverlay=await ensure(vertical,'Trashy Panda | YouTube Chat and Alerts','browser_source',
    {url:origin+'/overlay?platform=YouTube',width:590,height:220,shutdown:true});
  await place(vertical,phoneOverlay,frame(34,155));
  const phoneTips=await ensure(vertical,'Trashy Panda | Phone Tip Alerts','browser_source',
    {url:origin+'/overlay?platform=Streamlabs&chat=off',width:590,height:110,shutdown:true});
  await place(vertical,phoneTips,frame(34,390));
  await place(vertical,await ensure(vertical,voice),frame(-32,-32));
  await ensure(vertical,mic,undefined,undefined,false);
  await ensure(vertical,desktop,undefined,undefined,false);

  await req('SetCurrentProgramScene',{sceneName:main});
  for(const [scope,name] of [[target,'Main'],[vertical,'Vertical']]){
    const layer=await list(scope);
    console.log(name, layer.map(i=>[i.sourceName,i.sceneItemEnabled]));
    const {imageData}=await req('GetSourceScreenshot',{...scope,sourceName:scope.sceneName,imageFormat:'png',imageWidth:name==='Main'?1280:432});
    await writeFile(new URL('./'+name+' - OBS.png',import.meta.url),Buffer.from(imageData.split(',')[1],'base64'));
  }
});

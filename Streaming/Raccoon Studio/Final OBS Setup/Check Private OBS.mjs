import {createHash} from 'node:crypto';
import {readFileSync,mkdirSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
const portable=process.argv[2]==='portable';
const mode=process.argv[3]??'status';
const base=portable?join(process.cwd(),'Private OBS','config','obs-studio'):join(process.env.APPDATA,'obs-studio');
const cfg=JSON.parse(readFileSync(join(base,'plugin_config','obs-websocket','config.json'),'utf8'));
const ws=new WebSocket('ws://127.0.0.1:'+cfg.server_port);
const timer=setTimeout(()=>{console.error('OBS handshake or request timed out');process.exit(2)},60000);
function sha(s){return createHash('sha256').update(s).digest('base64');}
let seq=0;
const pending=new Map();
function request(requestType,requestData={}){
  return new Promise((ok,fail)=>{
    const requestId=String(++seq);
    pending.set(requestId,{ok,fail});
    ws.send(JSON.stringify({op:6,d:{requestType,requestData,requestId}}));
  });
}
ws.addEventListener('error',()=>{console.error('Could not connect to the selected OBS instance.');process.exit(2)});
ws.addEventListener('message',async e=>{
 const {op,d}=JSON.parse(e.data);
 if(op===0){
   const a=d.authentication;
   const authentication=a?sha(sha(cfg.server_password+a.salt)+a.challenge):undefined;
   ws.send(JSON.stringify({op:1,d:{rpcVersion:1,authentication,eventSubscriptions:0}}));
 }else if(op===7){
   const p=pending.get(d.requestId); pending.delete(d.requestId);
   if(d.requestStatus.result)p.ok(d.responseData);else p.fail(Error(d.requestType+': '+d.requestStatus.code+' '+d.requestStatus.comment));
 }else if(op===2){
   try{
     const stream=await request('GetStreamStatus');
     const record=await request('GetRecordStatus');
     if(mode==='status')console.log(JSON.stringify({streaming:stream.outputActive,recording:record.outputActive}));
     if(portable&&mode!=='status'){
       if(stream.outputActive)throw Error('Unexpected active stream in private instance');
       const { currentSceneCollectionName }=await request('GetSceneCollectionList');
       const { currentProfileName }=await request('GetProfileList');
       if(!currentSceneCollectionName.endsWith('(Private)')||!currentProfileName.startsWith('Private '))throw Error('Not the expected private collection/profile');
       const v=await request('GetVideoSettings');
       const { scenes,currentProgramSceneName }=await request('GetSceneList');
       const { sceneItems }=await request('GetSceneItemList',{sceneName:currentProgramSceneName});
       const getTracks=(inputName)=>request('GetInputAudioTracks',{inputName});
       const items=sceneItems.map(({sourceName,sceneItemEnabled,sceneItemTransform})=>({name:sourceName,visible:sceneItemEnabled,
         x:sceneItemTransform.positionX,y:sceneItemTransform.positionY,w:sceneItemTransform.boundsWidth,h:sceneItemTransform.boundsHeight}));
       console.log(JSON.stringify({currentSceneCollectionName,currentProfileName,currentProgramSceneName,v,scenes:scenes.map(s=>s.sceneName),items,
         tracks:{game:await getTracks('Game Capture'),mic:await getTracks('Host Mic'),robot:await getTracks('Robot Co-Host')},
         mic:await request('GetInputMute',{inputName:'Host Mic'})},null,2));
       if(mode==='stop-test' && record.outputActive)console.log(await request('StopRecord'));
       if(mode==='record-test'){
        if(record.outputActive)throw Error('A recording is already active; leave it alone');
        const {inputMuted}=await request('GetInputMute',{inputName:'Host Mic'});
        if(!inputMuted)throw Error('Mute Host Mic before a synthetic test');
        await request('SetRecordDirectory',{recordDirectory:join(process.cwd(),'Private Recordings').replaceAll(String.fromCharCode(92),'/')}); console.log(await request('GetRecordDirectory')); const before=await request('GetStats');
        await request('StartRecord');
        for(let i=0;i<83;i++){ if((await request('GetRecordStatus')).outputActive)break; if(i===82)throw Error('Private recording did not start'); await new Promise(r=>setTimeout(r,300)); }
        if(process.argv.includes('byte')){
          const origin='http://127.0.0.1:4573';
          const control = await (await fetch(origin+'/control')).text();
          const token = /const token = ['"]([^'"]+)['"]/.exec(control)?.[1];
          if(!token)throw Error('Byte control not available');
          const response = await fetch(origin+'/command',{method:'POST',
            headers:{Origin:origin,'x-byte-token':token,'Content-Type':'application/json'},body:JSON.stringify({action:'demo'})});
          if(!response.ok)throw Error('Byte demo returned HTTP '+response.status);
        }
        await new Promise(resolve=>setTimeout(resolve,12000));
        const info=await request('GetRecordStatus'); if(!info.outputActive)throw Error('OBS did not begin recording'); const result=await request('StopRecord');
        const after=await request('GetStats');
        console.log(JSON.stringify({recording:result.outputPath,
          renderSkipped:after.renderSkippedFrames-before.renderSkippedFrames,
          outputSkipped:after.outputSkippedFrames-before.outputSkippedFrames,
          totalRendered:after.renderTotalFrames-before.renderTotalFrames},null,2));
       }
       if(mode==='refresh'){
        const stage=(await request('GetInputSettings',{inputName:'Stage - Teal Studio'})).inputSettings;
        await request('SetInputSettings',{inputName:'Stage - Teal Studio',inputSettings:{file:''}});
        await request('SetInputSettings',{inputName:'Stage - Teal Studio',inputSettings:stage});
        const {inputSettings}=await request('GetInputSettings',{inputName:'Robot Co-Host'});
        await request('SetInputSettings',{inputName:'Robot Co-Host',inputSettings:{url:'about:blank'}});
        await request('SetInputSettings',{inputName:'Robot Co-Host',inputSettings});
       }
       if(mode==='vertical' || mode==='wide'){
         if(record.outputActive)throw Error('Stop recording before changing orientation');
         const target=mode==='vertical'?'Vertical':'Wide';
         if(currentProfileName!==('Private '+target+' 30'))await request('SetCurrentProfile',{profileName:'Private '+target+' 30'});
         if(currentSceneCollectionName!==('Raccoon Studio - '+target+' (Private)'))await request('SetCurrentSceneCollection',{sceneCollectionName:'Raccoon Studio - '+target+' (Private)'});
       }
       if(mode==='install-native'){
         if(record.outputActive)throw Error('Stop recording before changing private sources');
         const {writeFileSync,existsSync,mkdirSync}=await import('node:fs');
         const {resolve}=await import('node:path');
         const silence=join(process.cwd(),'Review','Private Test Silence.wav');
         if(!existsSync(silence)){
           mkdirSync(join(process.cwd(),'Review'),{recursive:true});
           const wav=Buffer.alloc(44+4800);
           wav.write('RIFF'); wav.writeUInt32LE(wav.length-8,4); wav.write('WAVEfmt ',8);
           wav.writeUInt32LE(16,16); wav.writeUInt16LE(1,20); wav.writeUInt16LE(1,22);
           wav.writeUInt32LE(24000,24); wav.writeUInt32LE(48000,28); wav.writeUInt16LE(2,32);
           wav.writeUInt16LE(16,34); wav.write('data',36); wav.writeUInt32LE(4800,40);
           writeFileSync(silence,wav);
         }
         const path=resolve(process.cwd(),'../../..','Studio Assets','Co-Host','Screen Faces','Byte - Idle.png');
         if(!existsSync(path))throw Error('Byte idle artwork missing');
         const inputs=[
           {name:'Byte Face (Native)',kind:'image_source',settings:{file:path,unload:true}, visual:true},
           {name:'Byte Voice (Native)',kind:'ffmpeg_source',settings:{is_local_file:true,local_file:silence,looping:false,restart_on_activate:false,close_when_inactive:true,clear_on_media_end:true}, visual:false}
         ];
         for(const sceneName of ['02 - Studio Desk','03 - Gameplay Focus']){
           const {sceneItems}=await request('GetSceneItemList',{sceneName});
           const browser=sceneItems.find(s=>s.sourceName==='Robot Co-Host');
           if(!browser)throw Error('Expected isolated robot browser source');
           for(const input of inputs){
             if(sceneItems.some(s=>s.sourceName===input.name))continue;
             const ls=await request('GetInputList');
             let made;
             if(ls.inputs.some(i=>i.inputName===input.name)){
               made=await request('CreateSceneItem',{sceneName,sourceName:input.name,sceneItemEnabled:true});
             }else{
               made=await request('CreateInput',{sceneName,inputName:input.name,inputKind:input.kind,inputSettings:input.settings,sceneItemEnabled:true});
             }
             if(input.visual) {
                const t=browser.sceneItemTransform;
                await request('SetSceneItemTransform',{sceneName,sceneItemId:made.sceneItemId,sceneItemTransform:{
                  positionX:t.positionX,positionY:t.positionY,alignment:5,boundsType:'OBS_BOUNDS_SCALE_INNER',boundsAlignment:0,
                  boundsWidth:t.boundsWidth,boundsHeight:t.boundsHeight}});
                await request('SetSceneItemLocked',{sceneName,sceneItemId:made.sceneItemId,sceneItemLocked:true});
             } else {
               await request('SetInputAudioTracks',{inputName:input.name,inputAudioTracks:{'1':true,'2':false,'3':false,'4':true,'5':false,'6':false}});
               await request('SetInputVolume',{inputName:input.name,inputVolumeDb:-3.7});
             }
           }
           await request('SetSceneItemEnabled',{sceneName,sceneItemId:browser.sceneItemId,sceneItemEnabled:false});
         }
         console.log('Native Byte face/voice configured in both live scenes. Browser remains disabled.');
       }

       if(mode==='add-gemini'){
         if(record.outputActive)throw Error('Stop the private test recording before changing sources');
         const face='Byte Gemini Face';
         const voice='Byte Gemini Voice';
         for(const sceneName of ['02 - Studio Desk','03 - Gameplay Focus']){
           const {sceneItems}=await request('GetSceneItemList',{sceneName});
           const position=sceneItems.find(s=>s.sourceName==='Byte Face (Native)')?.sceneItemTransform;
           if(!position)throw Error('Install native Byte first to verify the overlay placement');
           for(const name of [face,voice]){
             if(sceneItems.some(s=>s.sourceName===name))continue;
             const shape=name===face;
             const {inputs}=await request('GetInputList');
             const created=inputs.some(s=>s.inputName===name)
               ?await request('CreateSceneItem',{sceneName,sourceName:name,sceneItemEnabled:false})
               :await request('CreateInput',{sceneName,inputName:name,inputKind:'browser_source',sceneItemEnabled:false,
                  inputSettings:{url:'http://127.0.0.1:4574/'+(shape?'overlay':'playback'),width:shape?640:400,height:shape?640:200,
                    fps:12,fps_custom:true,shutdown:false,reroute_audio:!shape }});
             const t=shape?position:{positionX:-1000,positionY:-1000,boundsWidth:400,boundsHeight:200};
             await request('SetSceneItemTransform',{sceneName,sceneItemId:created.sceneItemId,sceneItemTransform:{
                positionX:t.positionX,positionY:t.positionY,alignment:5,boundsType:'OBS_BOUNDS_SCALE_INNER',
                boundsAlignment:0,boundsWidth:t.boundsWidth,boundsHeight:t.boundsHeight}});
             if(!shape){
                await request('SetInputAudioTracks',{inputName:name,inputAudioTracks:{'1':true,'2':false,'3':false,'4':true,'5':false,'6':false}});
                await request('SetInputVolume',{inputName:name,inputVolumeDb:-3.7});
             }
           }
         }
         console.log('Gemini overlay and audio sources added, both disabled by default.');
       }

       if(mode==='design-review'){
         if(currentProfileName!=='Private Wide 30' || v.baseWidth!==1920 || v.baseHeight!==1080 || record.outputActive) throw Error('Open and stop the private wide preview first');
         const {existsSync,mkdirSync,writeFileSync}=await import('node:fs');
         const {resolve}=await import('node:path');
         const reviewScene='06 - Reference Match (Design Review)';
         if(!scenes.some(s=>s.sceneName===reviewScene))await request('CreateScene',{sceneName:reviewScene});
         const create=async(inputName,file,rect)=>{
           if(!existsSync(file))throw Error('Missing review asset');
           const {sceneItems}=await request('GetSceneItemList',{sceneName:reviewScene});
           const matched=sceneItems.find(s=>s.sourceName===inputName);
           const {sceneItemId}=matched??await request('CreateInput',{sceneName:reviewScene,inputName,inputKind:'image_source',
             inputSettings:{file,unload:true},sceneItemEnabled:true});
           if(matched)await request('SetInputSettings',{inputName,inputSettings:{file}});
           const [x,y,w,h]=rect;
           await request('SetSceneItemTransform',{sceneName:reviewScene,sceneItemId,sceneItemTransform:{
             positionX:x,positionY:y,alignment:5,boundsType:'OBS_BOUNDS_SCALE_INNER',boundsAlignment:0,boundsWidth:w,boundsHeight:h}});
           await request('SetSceneItemLocked',{sceneName:reviewScene,sceneItemId,sceneItemLocked:true});
         };
         await create('Reference Match - Stage',resolve(process.cwd(),'../../..','Studio Assets','Stage','Rooms and Backgrounds','Reference Match - Wide','Raccoon Studio - Reference Match - Wide.png'),[0,0,1920,1080]);
         if(process.argv[4]){
           const box=process.argv[5]?.split(',').map(Number)??[];
           if(box.length!==4||box.some(x=>!Number.isFinite(x)))throw Error('Provide 4 dimensions for Byte');
           await create('Reference Match - Byte',resolve(process.argv[4]),box);
         }
         await request('SetCurrentProgramScene',{sceneName:reviewScene});
         await new Promise(r=>setTimeout(r,900));
         const data=await request('GetSourceScreenshot',{sourceName:reviewScene,imageFormat:'png',imageWidth:1672,imageHeight:941});
         const dir=join(process.cwd(),'Review'); mkdirSync(dir,{recursive:true});
         const target=join(dir,process.argv[4]?'OBS Reference Match - Stage and Byte.png':'OBS Reference Match - Stage.png');
         writeFileSync(target,Buffer.from(data.imageData.split(',').at(-1),'base64'));
         console.log('Verified private render: '+target);
       }

       if(mode==='screenshot'){
        const folder=join(process.cwd(),'Review');
        mkdirSync(folder,{recursive:true});
        const file=join(folder,v.baseWidth>v.baseHeight?'Wide OBS Preview.png':'Vertical OBS Preview.png');
        const data=await request('GetSourceScreenshot',{sourceName:currentProgramSceneName,imageFormat:'png',imageWidth:v.baseWidth>v.baseHeight?1280:720});
        writeFileSync(file,Buffer.from(data.imageData.split(',').at(-1),'base64'));
        console.log('Review file: '+file);
       }
     }
     clearTimeout(timer);ws.close();
   }catch(err){clearTimeout(timer);console.error(err.message);ws.close();process.exitCode=1;}
 }
});












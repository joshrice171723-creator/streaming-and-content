import {useObs} from './obs-client.mjs';
const attempt=async p=>{try{return await p;}catch(error){return {error:error.message};}};
await useObs(async req=>{
  const [version,profiles,collections,video,scenes,kinds,stream,record,service,vertical]=await Promise.all([
    req('GetVersion'),req('GetProfileList'),req('GetSceneCollectionList'),req('GetVideoSettings'),req('GetSceneList'),req('GetInputKindList',{unversioned:true}),req('GetStreamStatus'),req('GetRecordStatus'),req('GetStreamServiceSettings'),attempt(req('CallVendorRequest',{vendorName:'aitum-vertical-canvas',requestType:'get_scenes'}))
  ]);
  console.log(JSON.stringify({version:version.obsVersion,profiles,collections,video,scenes,stream:stream.outputActive,record:record.outputActive,service:{kind:service.streamServiceType,provider:service.streamServiceSettings?.service,configured:!!service.streamServiceSettings?.key},vertical,kinds:kinds.inputKinds.filter(n=>/browser|win_capture|window_capture|game_capture|wasapi|freetype|gdiplus|color_source/i.test(n))},null,2));
  for(const sceneName of ['02 - Studio Desk','02 - Phone Studio','00 - Starting Soon']){
    const items=await attempt(req('GetSceneItemList',{sceneName}));
    if(items.sceneItems)console.log(sceneName,items.sceneItems.map(v=>[v.sourceName,v.sceneItemEnabled,v.inputKind]));else console.log(sceneName,items);
  }
});

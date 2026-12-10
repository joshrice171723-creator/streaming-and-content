import assert from 'node:assert/strict';
import {useObs} from './obs-client.mjs';
await useObs(async req=>{
  const [outputs,recording,collection,profiles,vc]=await Promise.all([
    req('GetStreamStatus'),req('GetRecordStatus'),req('GetSceneCollectionList'),req('GetProfileList'),req('GetVirtualCamStatus')
  ]);
  assert(!outputs.outputActive&&!recording.outputActive&&!vc.outputActive);
  assert.equal(collection.currentSceneCollectionName,'Raccoon Studio - V06 Byte Preview (Private)');
  if (!profiles.profiles.includes('Trashy Panda')) await req('CreateProfile',{profileName:'Trashy Panda'});
  if ((await req('GetProfileList')).currentProfileName!=='Trashy Panda') await req('SetCurrentProfile',{profileName:'Trashy Panda'});
  let current=await req('GetVideoSettings');
  if(current.baseWidth!==1920||current.baseHeight!==1080||current.outputWidth!==1920||current.outputHeight!==1080) {
    await req('SetVideoSettings',{baseWidth:1920,baseHeight:1080,outputWidth:1920,outputHeight:1080,fpsNumerator:30,fpsDenominator:1});
    current=await req('GetVideoSettings');
  }
  console.log('Separate broadcast profile:',(await req('GetProfileList')).currentProfileName,current.outputWidth,current.outputHeight);
});

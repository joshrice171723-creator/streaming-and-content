import assert from 'node:assert/strict';
import { captureActiveFrame,checkGameScene,captureGameFrame,muteStudioMic,playNativeAudio,stopNativeAudio,switchPrivateScene } from './obs.mjs';

const allowed = ['Raccoon Studio - Wide (Private)'];
const voice = 'Byte Voice (Native)';
const chrome = 'Byte Chrome Rehearsal';
const chromeWindow = 'Video:Chrome_WidgetWin_1:chrome.exe';
let scene = '02 - Studio Desk';
let streaming = false;
let configuredWindow = false;
let gameWindow = 'Game:Class:Game.exe';
let chromeVisible = true;
let micMuted = false;
const requests = [];
class LocalMock extends EventTarget {
    constructor(url) {
        super();
        assert.match(url,/^ws:\/\/127\.0\.0\.1:4465$/);
        queueMicrotask(() => this.report(0,{}));
    }
    report(op,d) { this.dispatchEvent(new MessageEvent('message',{data:JSON.stringify({op,d})})); }
    send(line) {
        const {op,d} = JSON.parse(line);
        if (op === 1) return queueMicrotask(() => this.report(2,{}));
        const {requestType,requestData,requestId} = d;
        requests.push({requestType,requestData});
        const responses = {
            GetSceneCollectionList:{currentSceneCollectionName:allowed[0]},
            GetStreamStatus:{outputActive:streaming},
            GetCurrentProgramScene:{sceneName:scene},
            GetSceneItemList:{sceneItems:[{sourceName:'Game Capture',sceneItemEnabled:true},
                {sourceName:chrome,sceneItemEnabled:chromeVisible}]},
            GetInputSettings:requestData?.inputName === voice ? {inputKind:'ffmpeg_source'} :
                requestData?.inputName === 'Josh Mic' ? {inputKind:'wasapi_input_capture',inputUuid:'host-mic'} :
                requestData?.inputName === chrome ? {inputKind:'window_capture',inputSettings:{priority:0,capture_audio:false,window:chromeWindow}} :
                {inputKind:'game_capture',inputSettings:{capture_mode:'window',window:configuredWindow?gameWindow:''}},
            GetInputMute:{inputMuted:micMuted},
            SetInputMute:{},
            GetInputPropertiesListPropertyItems:{propertyItems:[{itemEnabled:true,itemValue:
                requestData?.inputName === chrome ? chromeWindow : gameWindow}]},
            GetSourceActive:{videoActive:true,videoShowing:true},
            GetSourceScreenshot:{imageData:'data:image/jpeg;base64,ZmFrZQ=='},
            SetInputSettings:{},
            SetCurrentProgramScene:{},
            TriggerMediaInputAction:{},
        };
        assert.ok(responses[requestType],requestType);
        if (requestType === 'SetInputMute') micMuted = requestData.inputMuted;
        queueMicrotask(() => this.report(7,{requestId,requestStatus:{result:true},responseData:responses[requestType]}));
    }
    close() {}
}
globalThis.WebSocket = LocalMock;
await checkGameScene(allowed);
await assert.rejects(captureGameFrame(allowed,'Game Capture'),/specific game window/);
assert.ok(!requests.some(entry => entry.requestType === 'GetSourceScreenshot'));
assert.deepEqual(await captureActiveFrame(allowed),{capture:'chrome',frame:'ZmFrZQ=='});
assert.deepEqual(await captureActiveFrame(allowed, undefined, 'game'),{capture:null,frame:null});
chromeVisible = false;
assert.deepEqual(await captureActiveFrame(allowed),{capture:null,frame:null});
chromeVisible = true;
configuredWindow = true;
assert.equal(await captureGameFrame(allowed,'Game Capture'),'ZmFrZQ==');
assert.deepEqual(await captureActiveFrame(allowed),{capture:'game',frame:'ZmFrZQ=='});
gameWindow = 'Fortnite  :UnrealWindow:FortniteClient-Win64-Shipping.exe';
assert.deepEqual(await captureActiveFrame(allowed),{capture:'game',frame:'ZmFrZQ==',game:'Fortnite'});
gameWindow = 'World of Warcraft:GxWindowClass:WowClassic.exe';
assert.deepEqual(await captureActiveFrame(allowed),{capture:'game',frame:'ZmFrZQ==',game:'World of Warcraft'});
assert.equal(await switchPrivateScene(allowed,'gameplay',()=>true),true);
assert.deepEqual(requests.at(-1),{requestType:'SetCurrentProgramScene',requestData:{sceneName:'03 - Gameplay Focus'}});
await assert.rejects(switchPrivateScene(allowed,'starting-soon',()=>true),/not available/);
assert.equal(await switchPrivateScene(allowed,'gameplay',()=>false),false);
assert.equal(requests.filter(entry => entry.requestType === 'SetCurrentProgramScene').length,1);
scene = '04 - Be Right Back';
await assert.rejects(checkGameScene(allowed),/paused/);
await assert.rejects(playNativeAudio(allowed,'C:/Temp/wave.wav',()=>true),/paused/);
await stopNativeAudio(allowed);
assert.equal(requests.at(-1).requestData.mediaAction,'OBS_WEBSOCKET_MEDIA_INPUT_ACTION_STOP');
scene = '03 - Gameplay Focus';
streaming = true;
await assert.rejects(captureGameFrame(allowed,'Game Capture'),/public streaming/);
await assert.rejects(captureActiveFrame(allowed),/public streaming/);
assert.deepEqual(await captureActiveFrame(allowed, undefined, 'auto', true), {capture:'game',frame:'ZmFrZQ==',game:'World of Warcraft'});
assert.deepEqual(await captureActiveFrame(allowed, undefined, 'chrome', true), {capture:null,frame:null});
await assert.rejects(switchPrivateScene(allowed,'studio',()=>true),/public streaming/);
const restoreMic = await muteStudioMic(allowed, undefined, () => true);
assert.equal(micMuted,true);
assert.equal(await muteStudioMic(allowed, undefined, () => true),undefined);
await restoreMic();
assert.equal(micMuted,false);
assert.equal(await muteStudioMic(allowed, undefined, () => false),undefined);
assert.equal(micMuted,false);
streaming = false;
assert.equal(await playNativeAudio(allowed,'C:/Temp/wave.wav',()=>true),true);
assert.deepEqual(requests.at(-2).requestData.inputSettings,{
    is_local_file:true,local_file:'C:/Temp/wave.wav',looping:false,restart_on_activate:false,clear_on_media_end:true,
});
assert.equal(requests.at(-1).requestData.mediaAction,'OBS_WEBSOCKET_MEDIA_INPUT_ACTION_RESTART');
assert.equal(await playNativeAudio(allowed,'C:/Temp/wave.wav',()=>false),false);
console.log('PASS: OBS scene/window/public guards and native restart/stop protocol. OBS WebSocket mocked.');

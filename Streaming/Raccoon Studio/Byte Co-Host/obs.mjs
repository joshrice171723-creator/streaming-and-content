import { createHash } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { homedir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const hash = (message) => createHash('sha256').update(message).digest('base64');

const gameScenes = new Set(['02 - Studio Desk', '03 - Gameplay Focus']);
const sceneTargets = new Map([['studio', '02 - Studio Desk'], ['gameplay', '03 - Gameplay Focus']]);
const chromeRehearsalSource = 'Byte Chrome Rehearsal';
const portableConfig = fileURLToPath(new URL('../Final OBS Setup/Private OBS/config/obs-studio/plugin_config/obs-websocket/config.json', import.meta.url));
const installedConfig = join(process.env.APPDATA ?? join(homedir(), 'AppData', 'Roaming'),
    'obs-studio', 'plugin_config', 'obs-websocket', 'config.json');
export async function captureGameFrame(collectionNames, sourceName, connection) {
    return (await captureOrCheck(collectionNames, sourceName, undefined, false, connection)).frame;
}
export async function captureChromeRehearsalFrame(collectionNames, connection) {
    return (await captureOrCheck(collectionNames, chromeRehearsalSource, undefined, false, connection)).frame;
}
export async function captureActiveFrame(collectionNames, connection, selection = 'auto', allowLive = false) {
    return captureOrCheck(collectionNames, undefined, async (request, sceneName, isLive) => {
        const { sceneItems } = await request('GetSceneItemList', { sceneName });
        for (const [capture, source] of [['game', 'WoW Forever | Game'], ['game', 'Trashy Panda | Game'], ['game', 'Game Capture'], ['chrome', chromeRehearsalSource]]) {
            if ((selection !== 'auto' && selection !== capture) || (isLive && capture !== 'game')) continue;
            if (!sceneItems.some(item => item.sourceName === source && item.sceneItemEnabled)) continue;
            try { return { capture, ...await readCaptureFrame(request, source, true) }; }
            catch { /* Try the other named source when this one has no usable capture. */ }
        }
        return { capture: null, frame: null };
    }, false, connection, false, allowLive);
}
export async function checkGameScene(collectionNames, connection, allowLive = false) {
    return captureOrCheck(collectionNames, undefined, undefined, false, connection, false, allowLive);
}
export function checkChatPlayback(collectionNames, broadcasting) {
    return captureOrCheck(collectionNames, undefined, async request => {
        const inputName = 'Byte Gemini Voice';
        const input = await request('GetInputSettings', { inputName });
        const url = new URL(input.inputSettings.url);
        if (input.inputKind !== 'browser_source' || url.origin !== 'http://127.0.0.1:4574' ||
            url.pathname !== '/playback' || url.searchParams.get('arm') !== 'obs') return false;
        const active = await request('GetSourceActive', { sourceName: inputName });
        const mute = await request('GetInputMute', { inputName });
        return active.videoActive && !mute.inputMuted;
    }, false, 'installed', broadcasting);
}

export function muteStudioMic(collectionNames, connection, isCurrent) {
    const mic = { inputName: 'Josh Mic' };
    return captureOrCheck(collectionNames, undefined, async request => {
        const { inputKind, inputUuid } = await request('GetInputSettings', mic);
        if (inputKind !== 'wasapi_input_capture') throw Error('Josh Mic is not an OBS microphone.');
        if ((await request('GetInputMute', mic)).inputMuted || !isCurrent()) return;
        const restore = () => captureOrCheck(collectionNames, undefined, async reconnect => {
            const input = await reconnect('GetInputSettings', mic);
            if (input.inputKind === inputKind && (!inputUuid || input.inputUuid === inputUuid)) {
                await reconnect('SetInputMute', { ...mic, inputMuted: false });
            }
        }, true, connection);
        await request('SetInputMute', { ...mic, inputMuted: true });
        return restore;
    }, false, connection, false, true);
}

export async function switchPrivateScene(collectionNames, target, isCurrent, connection) {
    const sceneName = sceneTargets.get(target);
    if (!sceneName) throw Error('This scene is not available to Byte.');
    return captureOrCheck(collectionNames, undefined, async (request, current) => {
        if (!isCurrent()) return false;
        if (current !== sceneName) await request('SetCurrentProgramScene', { sceneName });
        return true;
    }, false, connection);
}
const nativeVoiceSource = 'Byte Voice (Native)';
export function playNativeAudio(collectionNames, wav, isCurrent) {
    return captureOrCheck(collectionNames, undefined, async request => {
        if (!isCurrent()) return false;
        const {inputKind} = await request('GetInputSettings', {inputName:nativeVoiceSource});
        if (inputKind !== 'ffmpeg_source') throw Error('The Byte native voice input must be an OBS Media Source.');
        const active = await request('GetSourceActive', {sourceName:nativeVoiceSource});
        if (!active.videoActive) throw Error('Enable Byte Voice (Native) in the current OBS scene.');
        if (!isCurrent()) return false;
        await request('SetInputSettings', {inputName:nativeVoiceSource, overlay:true, inputSettings:{
            is_local_file:true, local_file:wav, looping:false, restart_on_activate:false, clear_on_media_end:true,
        }});
        if (!isCurrent()) {
            await nativeMediaAction(request,'STOP');
            return false;
        }
        await nativeMediaAction(request,'RESTART');
        return true;
    });
}
export function stopNativeAudio(collectionNames) {
    return captureOrCheck(collectionNames,undefined,request => nativeMediaAction(request,'STOP'),true);
}
function nativeMediaAction(request, action) {
    return request('TriggerMediaInputAction', {inputName:nativeVoiceSource,mediaAction:'OBS_WEBSOCKET_MEDIA_INPUT_ACTION_' + action});
}
async function captureOrCheck(collectionNames, sourceName, nativeCommand, allowStop = false, connection, broadcasting = false, allowLive = false) {
    const path = connection === 'installed' ? installedConfig : portableConfig;
    const config = JSON.parse(await readFile(path, 'utf8'));
    if (config.server_enabled === false) throw Error('OBS WebSocket is disabled.');
    if (connection && (!config.auth_required || !config.server_password || config.server_port !== (connection === 'installed' ? 4455 : 4465)))
        throw Error('OBS WebSocket authentication is required.');
    const socket = new WebSocket('ws://127.0.0.1:' + Number(config.server_port ?? 4465));
    let id = 0;
    const pending = new Map();
    let identify;
    const connected = new Promise(resolve => { identify = resolve; });
    function fail() {
        identify(false);
        for (const done of pending.values()) done(null);
        pending.clear();
    }
    socket.addEventListener('close', fail);
    socket.addEventListener('error', fail);
    socket.addEventListener('message', event => {
        const { op, d } = JSON.parse(event.data);
        if (op === 0) {
            const auth = d.authentication;
            if (connection && !auth) { fail(); return; }
            socket.send(JSON.stringify({op: 1, d: { rpcVersion: 1, eventSubscriptions: 0,
                ...(auth ? { authentication: hash(hash(config.server_password + auth.salt) + auth.challenge) } : {}) }}));
        } else if (op === 2) {
            identify(true);
        } else if (op === 7) {
            pending.get(d.requestId)?.(d.requestStatus.result ? d.responseData ?? {} : {error: d.requestStatus.code});
            pending.delete(d.requestId);
        }
    });
    async function request(requestType, requestData) {
        const requestId = String(++id);
        const value = await new Promise(resolve => {
            pending.set(requestId, resolve);
            socket.send(JSON.stringify({op: 6, d: {requestType, requestId, requestData}}));
        });
        if (!value || value.error) throw Error('OBS could not complete ' + requestType + (value?.error ? ' (code ' + value.error + ')' : '') + '.');
        return value;
    }
    const timeout = setTimeout(() => { socket.close(); fail(); }, 5000);
    try {
        if (!await connected) throw Error('OBS WebSocket is not available.');
        const collection = await request('GetSceneCollectionList');
        if (!collectionNames.includes(collection.currentSceneCollectionName)) throw Error('Select the private OBS collection first.');
        if (allowStop) return await nativeCommand(request);
        const stream = await request('GetStreamStatus');
        if (broadcasting && !stream.outputActive) return false;
        if (!broadcasting && !allowLive && stream.outputActive) throw Error('Gameplay analysis is disabled during public streaming.');
        const scene = await request('GetCurrentProgramScene');
        if (!gameScenes.has(scene.sceneName ?? scene.currentProgramSceneName)) {
            const error = Error('Commentary paused until Studio Desk or Gameplay Focus is on program.');
            error.code = 'BYTE_SCENE_PAUSED';
            throw error;
        }
        if (nativeCommand) return await nativeCommand(request, scene.sceneName ?? scene.currentProgramSceneName, stream.outputActive);
        if (!sourceName) return;
        return await readCaptureFrame(request, sourceName);
    } finally {
        clearTimeout(timeout);
        socket.close();
        fail();
    }
}

async function readCaptureFrame(request, sourceName, verifyWindow = false) {
    const { inputKind, inputSettings } = await request('GetInputSettings', { inputName: sourceName });
    if (sourceName === chromeRehearsalSource) {
        if (inputKind !== 'window_capture' || inputSettings.priority !== 0 ||
            inputSettings.capture_audio !== false || !inputSettings.window?.endsWith(':chrome.exe'))
            throw Error('Select one exact Chrome window and turn off audio capture.');
    } else {
        if (inputKind !== 'game_capture') throw Error('Only a Windows Game Capture input is allowed.');
        if (inputSettings.capture_mode !== 'window' || !inputSettings.window) throw Error('Set Game Capture to the specific game window first.');
    }
    if (sourceName === chromeRehearsalSource || verifyWindow) {
        const { propertyItems } = await request('GetInputPropertiesListPropertyItems', { inputName: sourceName, propertyName: 'window' });
        if (!propertyItems.some(item => item.itemEnabled && item.itemValue === inputSettings.window))
            throw Error('The selected capture window is no longer available.');
    }
    const active = await request('GetSourceActive', { sourceName });
    if (!active.videoActive || !active.videoShowing) throw Error('The game source is not visible.');
    const { imageData } = await request('GetSourceScreenshot', {
        sourceName, imageFormat: 'jpeg', imageWidth: 448, imageCompressionQuality: 65,
    });
    const jpeg = /^data:image\/jpeg;base64,([A-Za-z0-9+/=]+)$/.exec(imageData)?.[1];
    if (!jpeg || jpeg.length > 500_000) throw Error('OBS did not return a usable game frame.');
    const executable = inputSettings.window.split(':').at(-1).trim().toLowerCase();
    if (executable === 'fortniteclient-win64-shipping.exe') return { frame: jpeg, game: 'Fortnite' };
    if (/^wow(?:classic)?[tb]?\.exe$/.test(executable)) {
        return { frame: jpeg, game: sourceName === 'WoW Forever | Game' ? 'World of Warcraft: Forever' : 'World of Warcraft' };
    }
    return { frame: jpeg };
}

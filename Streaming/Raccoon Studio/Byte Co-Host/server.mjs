import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { windowsVoice, warmVoice, stopVoice, closeVoice } from './voice.mjs';
import { randomBytes } from 'node:crypto';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { captureGameFrame, checkGameScene } from './obs.mjs';
import { model, backend, requireModel, askModel } from './model.mjs';
import { frameThumbnail, compareFrame } from './frame.mjs';
import { playInObs, stopInObs } from './native-audio.mjs';

const port = Number(process.env.BYTE_PORT ?? 4573);
const origin = 'http://127.0.0.1:' + port;
const folder = fileURLToPath(new URL('.', import.meta.url));
const sprites = join(folder, '../../../Studio Assets/Co-Host/Screen Faces');
const privateCollections = ['Raccoon Studio - Wide (Private)', 'Raccoon Studio - Vertical (Private)'];
const sourceName = 'Game Capture';
const demoLine = 'Byte online. This is an audio and animation check, not live gameplay commentary.';
const token = randomBytes(24).toString('hex');
const states = new Set(['Idle', 'Listening', 'Thinking', 'Speaking']);
const overlayDiagnostics = {
    pageLoads:0, obsPolls:0, otherPolls:0, voiceFetches:0, obsPlaySuccess:0, obsPlayFailure:0, lastObsPoll:0,
};
let status = 'Ready. Mic and automatic commentary are off.';
let muted = false;
let watch = false;
let busy = false;
let runningAction;
let activeRequest;
let nextManualTurn;
let activeAutoVoice = false;
const cooldownMs = 25000;
const nativeOutput = process.env.BYTE_OUTPUT === 'obs-native';
let phase = 'Idle';
let generation = 0;
let voiceId = 0;
let voiceUntil = 0;
let wave;

let lastComment = 0;
let previousFrame;
let history = [];

function waveDurationMs(audio) {
    if (audio.length < 44 || audio.toString('ascii', 0, 4) !== 'RIFF' ||
        audio.toString('ascii', 8, 12) !== 'WAVE') return 0;
    let bytesPerSecond = 0;
    for (let pos = 12; pos + 8 <= audio.length;) {
        const name = audio.toString('ascii', pos, pos + 4);
        const size = audio.readUInt32LE(pos + 4);
        const start = pos + 8;
        if (start + size > audio.length) return 0;
        if (name === 'fmt ' && size >= 16) bytesPerSecond = audio.readUInt32LE(start + 8);
        if (name === 'data' && bytesPerSecond) return Math.ceil(1000 * size / bytesPerSecond);
        pos = start + size + (size % 2);
    }
    return 0;
}
async function speak(line, ticket) {
    if (!line || muted || generation !== ticket) return;
    const audio = Buffer.from(await windowsVoice('Speak', line), 'base64');
    const durationMs = waveDurationMs(audio);
    const isCurrent = () => !muted && generation === ticket;
    if (isCurrent() && durationMs > 0) {
        if (nativeOutput && !await playInObs(audio, privateCollections, isCurrent)) return;
        if (!isCurrent()) return;
        wave = audio;
        voiceUntil = Date.now() + Math.min(18000, 500 + durationMs);
        voiceId++;
        phase = 'Speaking';
    }
}

function clearVoice() {
    if (nativeOutput && wave) void stopInObs(privateCollections);
    wave = undefined;
    voiceUntil = 0;
    activeAutoVoice = false;
    if (phase === 'Speaking') phase = 'Idle';
}

async function turn(action, text) {
    if (busy || muted || voiceUntil > Date.now()) return;
    busy = true;
    runningAction = action;
    activeRequest = new AbortController();
    const { signal } = activeRequest;
    const ticket = generation;
    const automatic = action === 'watch';
    try {
        if (action === 'demo') {
            status = 'Demo: scripted line, no mic, no game capture.';
            await speak(demoLine, ticket);
            return;
        }
        phase = 'Thinking';
        const vision = action === 'game' || automatic || action === 'game-mic';
        await requireModel(vision, signal);
        if (ticket !== generation || signal.aborted) return;
        if (action === 'mic' || action === 'game-mic') {
            if (vision) await checkGameScene(privateCollections);
            if (ticket !== generation || signal.aborted) return;
            phase = 'Listening';
            status = 'Listening to the default mic for one short utterance.';
            text = (await windowsVoice('Listen')).trim().slice(0, 300);
            if (!text) {
                status = 'No clear words detected. Try again or type.';
                return;
            }
            phase = 'Thinking';
        }
        if (ticket !== generation || signal.aborted) return;
        const jpeg = vision ? await captureGameFrame(privateCollections, sourceName) : '';
        if (ticket !== generation || signal.aborted) return;
        if (vision) {
            const frame = await frameThumbnail(jpeg, signal);
            const freshness = compareFrame(frame, previousFrame);
            if (freshness === 'blank' || (automatic && freshness === 'similar')) {
                status = freshness === 'blank' ? 'No usable game image yet.' : 'No notable frame change. Staying quiet.';
                return;
            }
            previousFrame = frame;
        }
        status = vision ? 'Analyzing one local OBS game frame.' : 'Thinking locally.';
        const question = text || 'Offer one useful comment only if this game frame clearly supports it; otherwise stay quiet.';
        const reply = await askModel(question, jpeg, automatic ? [] : history, {
            signal, commentary: !text, automatic,
        });
        if (ticket !== generation || signal.aborted) return;
        if (reply && vision) await checkGameScene(privateCollections);
        if (ticket !== generation || signal.aborted) return;
        if (reply && text) {
            history = [...history, {role:'user', content:text}, {role:'assistant', content:reply}].slice(-6);
        }
        await speak(reply, ticket);
        if (ticket !== generation || signal.aborted) return;
        activeAutoVoice = automatic && Boolean(wave);
        status = reply || 'No grounded comment for that frame.';
    } catch (error) {
        if (ticket !== generation || signal.aborted) return;
        if (error?.code !== 'BYTE_SCENE_PAUSED') watch = false;
        status = error.name === 'TimeoutError' ? 'Local AI took too long. No line played.' : error.message;
    } finally {
        busy = false;
        runningAction = undefined;
        activeRequest = undefined;
        // Give the host room after every reply or attempted check.
        lastComment = Math.max(Date.now(), voiceUntil);
        if (phase !== 'Speaking') phase = 'Idle';
        if (nextManualTurn && !muted) {
            const next = nextManualTurn;
            nextManualTurn = undefined;
            void turn(next.action, next.text);
        }
    }
}

function cancelAutomaticTurn() {
    if (runningAction === 'watch') {
        generation++;
        activeRequest?.abort();
        stopVoice();
    }
    if (activeAutoVoice) clearVoice();
}

function silence(toggleMute) {
    generation++;
    watch = false;
    previousFrame = undefined;
    history = [];
    wave = undefined;
    voiceUntil = 0;
    phase = 'Idle';
    stopVoice();
    muted = toggleMute;
    status = muted ? 'Muted. Mic and automatic commentary are off.' : 'Unmuted. Automatic commentary is still off.';
}

function data(response, code, contentType, body) {
    response.writeHead(code, {'Content-Type': contentType, 'Cache-Control':'no-store',
        'X-Content-Type-Options':'nosniff', 'Referrer-Policy':'no-referrer'});
    response.end(body);
}
function json(response, value, code = 200) {
    data(response, code, 'application/json', JSON.stringify(value));
}
async function command(request, response) {
    if (request.headers.origin !== origin || request.headers['x-byte-token'] !== token) return json(response, {}, 403);
    let body = '';
    for await (const part of request) {
        body += part;
        if (body.length > 4096) return json(response, {}, 413);
    }
    let input;
    try { input = JSON.parse(body); } catch { return json(response, {}, 400); }
    const { action } = input;
    const text = typeof input.text === 'string' ? input.text.trim().slice(0, 300) : '';
    if (action === 'mute' || action === 'unmute') silence(action === 'mute');
    else if (action === 'stop-watch') { watch = false; cancelAutomaticTurn(); status = 'Automatic commentary off.'; }
    else if (action === 'watch') {
        if (muted || busy) return json(response, { error: 'Unmute and wait for Byte to finish.' }, 409);
        watch = true;
        lastComment = Date.now();
        previousFrame = undefined;
        status = 'Automatic commentary armed. Next check in 25 seconds.';
    } else if (['text', 'mic', 'game', 'game-mic', 'demo'].includes(action)) {
        if (action === 'text' && !text) return json(response, {error:'Enter a line first.'}, 400);
        if (muted) return json(response, {error:'Byte is muted.'}, 409);
        if (runningAction === 'watch') {
            nextManualTurn = {action, text};
            cancelAutomaticTurn();
            status = 'Prioritizing your request over automatic commentary.';
        } else {
            if (activeAutoVoice) clearVoice();
            if (busy || voiceUntil > Date.now()) return json(response, {error:'Wait for Byte to finish.'}, 409);
            void turn(action, text);
        }
    } else return json(response, {}, 400);
    return json(response, {ok:true});
}
function playback() {
    if (phase === 'Speaking' && Date.now() >= voiceUntil) clearVoice();
    return {phase, voiceId, voiceUntil, speaking: Boolean(wave) && !muted, browserAudio: !nativeOutput};
}

const server = createServer(async (request, response) => {
    try {
        if (request.headers.host !== '127.0.0.1:' + port) return json(response, {}, 403);
        const url = new URL(request.url, origin);
        const path = url.pathname;
        if (request.method === 'POST' && path === '/command') return await command(request, response);
        if (request.method !== 'GET') return json(response, {}, 405);
        if (path === '/state') {
            if (url.searchParams.get('client') === 'obs') {
                overlayDiagnostics.obsPolls++;
                overlayDiagnostics.lastObsPoll = Date.now();
            } else if (url.searchParams.get('client') === 'browser') overlayDiagnostics.otherPolls++;
            return json(response, playback());
        }
        if (path === '/play/ok' || path === '/play/failed') {
            if (url.searchParams.get('client') === 'obs') {
                if (path.endsWith('/ok')) overlayDiagnostics.obsPlaySuccess++;
                else overlayDiagnostics.obsPlayFailure++;
            }
            return data(response, 204, 'text/plain', '');
        }
        if (path === '/control-state' && request.headers['x-byte-token'] === token) return json(response, {
            ...playback(), status, muted, watch, busy, model, backend, overlayDiagnostics,
        });
        if (!nativeOutput && path === '/voice/' + voiceId && playback().speaking) {
            overlayDiagnostics.voiceFetches++;
            return data(response, 200, 'audio/wav', wave);
        }
        if (path === '/overlay') {
            overlayDiagnostics.pageLoads++;
            return data(response, 200, 'text/html; charset=utf-8', await readFile(join(folder,'overlay.html')));
        }
        if (path === '/control') {
            const control = await readFile(join(folder,'control.html'), 'utf8');
            return data(response, 200, 'text/html; charset=utf-8', control.replace('__TOKEN__',token));
        }
        const sprite = path.startsWith('/sprite/') ? path.slice(8) : '';
        if (states.has(sprite)) {
            const png = await readFile(join(sprites, 'Byte - ' + sprite + '.png'));
            response.writeHead(200, {'Content-Type':'image/png','Cache-Control':'max-age=10'});
            return response.end(png);
        }
        json(response, {}, 404);
    } catch {
        if (!response.headersSent) json(response, {}, 404);
        else response.end();
    }
});
setInterval(() => {
    playback();
    if (!watch || busy || muted || voiceUntil > Date.now() || Date.now() - lastComment < cooldownMs) return;
    lastComment = Date.now();
    void turn('watch');
}, 250);
server.listen(port, '127.0.0.1', () => {
    warmVoice();
    console.log('Byte controls: ' + origin + '/control');
});
for (const signal of ['SIGTERM','SIGINT']) process.on(signal, () => { closeVoice(); process.exit(0); });

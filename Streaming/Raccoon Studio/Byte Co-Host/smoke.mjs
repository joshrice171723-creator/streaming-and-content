import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { setTimeout as delay } from 'node:timers/promises';

const port = 14573;
const base = 'http://127.0.0.1:' + port;
const child = spawn(process.execPath, ['server.mjs'], {
    cwd: new URL('.', import.meta.url), env: {...process.env, BYTE_PORT:String(port), BYTE_MODEL:''}, stdio: ['ignore','pipe','inherit'],
});
async function get(path, headers = {}) { return fetch(base + path, {headers}); }
async function until(check, description) {
    for (let index = 0; index < 500; index++) {
        const result = await check().catch(() => null);
        if (result) return result;
        await delay(150);
    }
    throw Error(description + ' timed out.');
}
try {
    const page = await until(async () => {
        const response = await get('/control');
        if (response.ok) return response.text();
    }, 'Startup');
    const token = page.match(/const token = '([a-f0-9]{48})';/)[1];
    const auth = {'x-byte-token':token};
    const control = async () => (await get('/control-state',auth)).json();
    const send = (action, origin = base, authHeaders = auth) => fetch(base + '/command', {
        method:'POST', headers: {'content-type':'application/json',origin,...authHeaders}, body:JSON.stringify({action}),
    });
    assert.equal((await get('/overlay')).status,200);
    assert.equal((await get('/control-state')).status,404);
    assert.equal((await send('demo','https://example.org')).status,403);
    assert.equal((await send('demo',base,{})).status,403);
    assert.equal((await control()).watch,false);
    assert.equal((await control()).phase,'Idle');
    assert.equal((await send('mic')).status,200);
    const postMic = await until(async () => {
        const state = await control();
        return state.status.includes('installed local AI model') && state;
    }, 'Missing-model guard');
    assert.equal(postMic.speaking,false);
    assert.equal((await send('demo')).status,200);
    const voice = await until(async () => {
        const state = await control();
        if (state.speaking) return get('/voice/' + state.voiceId);
    }, 'Scripted Windows voice');
    assert.equal(voice.headers.get('content-type'),'audio/wav');
    const wav = Buffer.from(await voice.arrayBuffer());
    assert.equal(wav.subarray(0,4).toString(),'RIFF');
    assert.equal(wav.subarray(8,12).toString(),'WAVE');
    assert.ok(wav.length > 10000);
    assert.equal((await send('mute')).status,200);
    const afterMute = await control();
    assert.equal(afterMute.muted,true);
    assert.equal(afterMute.speaking,false);
    assert.equal((await get('/voice/' + afterMute.voiceId)).status,404);
    assert.equal((await send('demo')).status,409);
    console.log('PASS: startup, stale silence, control authorization, missing-model mic guard, WAV output, immediate mute (' + wav.length + ' bytes).');
} finally {
    child.kill();
    if (child.exitCode === null && child.signalCode === null) await once(child,'close');
}

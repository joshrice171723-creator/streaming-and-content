import { spawn } from 'node:child_process';
import assert from 'node:assert/strict';
import { once } from 'node:events';
import { test } from 'node:test';

test('offline loopback controllers, art, origin gate and one playback', async t => {
    const env = {...process.env};
    delete env.GEMINI_API_KEY;
    const child = spawn(process.execPath, ['server.mjs'], {env,stdio:['ignore','pipe','pipe']});
    t.after(() => child.kill());
    const timer = AbortSignal.timeout(4000);
    const started = await Promise.race([
        once(child.stdout,'data',{signal:timer}),
        once(child,'exit',{signal:timer}).then(() => { throw Error('Offline test server could not start.'); }),
    ]);
    assert.match(started[0].toString(),/cloud off by default/);
    const origin = 'http://127.0.0.1:4574';
    const headers = {'Sec-Fetch-Site':'same-origin'};
    const controller = await fetch(origin+'/');
    assert.match(controller.headers.get('content-security-policy'), /style-src 'self'/);
    const html = await controller.text();
    assert.match(html,/Start Byte/);
    assert.doesNotMatch(html,/Pirate Voice/);
    assert.equal((await fetch(origin+'/pirate-mouth',{headers:{Origin:'http://127.0.0.1:17862'}})).status,404);
    assert.match(html,/Apply live/);
    assert.match(html,/id="max-reply-sentences" type="number"/);
    assert.match(html,/id="game-reactions"/);
    assert.match(html,/id="web-lookup"/);
    assert.match(html,/id="research-results"/);
    assert.match(html,/id="chat-connect"/);
    assert.match(html,/id="chat-auto-start"/);
    assert.match(html,/id="chat-auto-stop"/);
    assert.match(html,/id="chat-original"/);
    assert.match(html,/id="chat-original-preview"/);
    assert.doesNotMatch(html,/id="chat-original"[^>]* checked/);
    assert.match(html,/Recent sessions/);
    for (const path of ['/controller.css','/controller.js','/settings.mjs']) {
        assert.ok((await fetch(origin+path)).ok);
    }
    assert.match(await (await fetch(origin+'/body')).text(), /\/body\.webm/);
    const bodyClip = await fetch(origin+'/body.webm');
    assert.match(bodyClip.headers.get('content-type'), /^video\/webm/);
    await bodyClip.arrayBuffer();
    let req = await fetch(origin+'/face/Idle');
    const png = Buffer.from(await req.arrayBuffer());
    assert.equal(png.readUInt32BE(16),640);
    assert.equal(png.readUInt32BE(20),640);
    req = await fetch(origin+'/token');
    assert.equal(req.status,404);
    assert.equal((await fetch(origin+'/history')).status,404);
    req = await fetch(origin+'/history',{headers});
    assert.ok(Array.isArray(await req.json()));
    req = await fetch(origin+'/token',{headers});
    assert.ok(req.ok);
    const token = await req.text();
    const visuals = await fetch(origin+'/events',{headers});
    const visualReader = visuals.body.getReader();
    await visualReader.read();
    try {
        req = await fetch(origin+'/gesture',{method:'POST',headers:{Origin:origin,'x-byte-key':token}});
        assert.ok(req.ok);
        assert.equal((await req.json()).running, false);
        assert.match(new TextDecoder().decode((await visualReader.read()).value), /event: gesture/);
        const lookHeaders = { Origin: origin, 'x-byte-key': token };
        req = await fetch(origin+'/look', { method:'POST', headers:lookHeaders, body:'{"face":"Heart Eyes","wearable":"Headset"}' });
        assert.ok(req.ok);
        assert.deepEqual((await req.json()).look, {face:'Heart Eyes',halo:'Amber',wearable:'Headset',prop:'Empty'});
        const emitted = new TextDecoder().decode((await visualReader.read()).value);
        assert.match(emitted, /"face":"Heart Eyes"/);
        req = await fetch(origin+'/look', { method:'POST', headers:lookHeaders, body:'{"face":"Angry","wearable":"unknown"}' });
        assert.equal(req.status,400);
        req = await fetch(origin+'/look', { method:'POST', headers:lookHeaders, body:'{"prop":"Coffee Mug"}' });
        assert.deepEqual((await req.json()).look, {face:'Heart Eyes',halo:'Amber',wearable:'Headset',prop:'Coffee Mug'});

    } finally { await visualReader.cancel(); }
    req = await fetch(origin+'/start',{method:'POST',headers:{Origin:'http://untrusted.invalid','x-byte-key':token},body:'{}'});
    assert.equal(req.status,404);
    const feed = await fetch(origin+'/events?role=playback',{headers});
    const reader = feed.body.getReader();
    const packet = await reader.read();
    assert.match(new TextDecoder().decode(packet.value),/"keyAvailable":false/);
    assert.match(new TextDecoder().decode(packet.value),/"running":false/);
    try {
        req = await fetch(origin+'/events?role=playback',{headers});
        assert.equal(req.status,409);
        req = await fetch(origin+'/events?role=obs-playback',{headers});
        assert.equal(req.status,409);
        req = await fetch(origin+'/start',{method:'POST',headers:{Origin:origin,'x-byte-key':token},body:'{"mic":true}'});
        assert.equal(req.status,400);
    } finally { await reader.cancel(); }
    const obs = await fetch(origin+'/events?role=obs-playback',{headers});
    assert.equal(obs.status,200);
    try {
        req = await fetch(origin+'/chat-auto-start',{ method:'POST', headers:{Origin:origin,'x-byte-key':token},
            body:'{"rate":1,"thankGifts":true}' });
        assert.equal(req.status,409);
        assert.match(await req.text(), /Connect chat/);
        req = await fetch(origin+'/chat-original-preview',{method:'POST',headers:{Origin:origin,'x-byte-key':token},
            body:'{"sample":"That rotation took forever"}'});
        assert.equal(req.status,409);
        assert.match(await req.text(), /Gemini API key/);
        req = await fetch(origin+'/chat-auto-stop',{method:'POST',headers:{Origin:origin,'x-byte-key':token}});
        assert.ok(req.ok);
    } finally { await obs.body.cancel(); }
});


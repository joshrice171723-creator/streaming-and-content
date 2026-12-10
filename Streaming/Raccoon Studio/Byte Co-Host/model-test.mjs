import assert from 'node:assert/strict';

process.env.BYTE_MODEL = 'qwen3-vl:2b';
const { requireModel, askModel } = await import('./model.mjs');
const installed = {name:'qwen3-vl:2b', digest:'f'.repeat(64)};
let registry = [installed];
let capabilities = ['vision', 'completion'];
const calls = [];
globalThis.fetch = async (url, request) => {
    assert.match(url, /^http:\/\/127\.0\.0\.1:11434\//);
    assert.equal(request.redirect, 'error');
    calls.push({url, body: request.body && JSON.parse(request.body)});
    if (url.endsWith('/api/tags')) return {ok:true, json:async () => ({models:registry})};
    if (url.endsWith('/api/show')) return {ok:true, json:async () => ({capabilities})};
    if (url.endsWith('/api/chat')) return {ok:true, json:async () => ({message:{content:'{"say":"Nice recovery."}'}})};
    throw Error('Unexpected request.');
};
await requireModel(true);
assert.equal(await askModel('What just happened?', 'fixture-image', []), 'Nice recovery.');
assert.deepEqual(calls.at(-1).body.messages.at(-1).images, ['fixture-image']);
capabilities = ['completion'];
await assert.rejects(requireModel(true), /no vision/);
registry = [{...installed, remote_host:'ollama.com'}];
await assert.rejects(requireModel(false), /locally/);
console.log('PASS: loopback-only model mock, vision capability check, frame schema, and remote model refusal. No model inference run.');

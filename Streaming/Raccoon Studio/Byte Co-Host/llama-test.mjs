import assert from 'node:assert/strict';
import { compareFrame } from './frame.mjs';

process.env.BYTE_BACKEND = 'llama';
process.env.BYTE_MODEL = 'byte-vision';
const { requireModel, askModel, gradeReply } = await import('./model.mjs');
const sample = (say,grounded,evidence) => JSON.stringify({say,grounded,evidence});
const grounded = sample('That bridge looks exposed.',true,'bridge across a river');
let output = grounded;
let calls = [];
globalThis.fetch = async (url, request) => {
    assert.match(url, /^http:\/\/127\.0\.0\.1:4581\//);
    assert.equal(request.redirect,'error');
    calls.push({url, payload: request.body && JSON.parse(request.body)});
    const response = url.endsWith('/models') ? {data: [{id:'byte-vision'}]} : {choices:[{message:{content:output}}]};
    return {ok:true,json:async () => response};
};
await requireModel(true);
assert.equal(await askModel('Comment on this.','imagefixture',[],{commentary:true}), 'That bridge looks exposed.');
assert.deepEqual(calls.at(-1).payload.messages.at(-1).content.at(-1),{
    type:'image_url',image_url:{url:'data:image/jpeg;base64,imagefixture'},
});
assert.equal(calls.at(-1).payload.model,'byte-vision');
output = sample('Nice kill!',false,'');
assert.equal(await askModel('Comment.','imagefixture',[],{commentary:true}), '');
assert.equal(gradeReply(sample('Nice kill!',true,'x'),true),'');
assert.equal(gradeReply('This is not JSON',true),'');
output = sample('Good to see you, Josh.',false,'');
assert.equal(await askModel('Hello!',null,[]),'Good to see you, Josh.');
assert.equal(calls.at(-1).payload.messages.at(-1).content,'Hello!');

const dark = Buffer.alloc(16 * 9);
const detailed = Buffer.from(dark);
detailed.fill(100, 0, 28);
assert.equal(compareFrame(dark),'blank');
assert.equal(compareFrame(detailed),'fresh');
assert.equal(compareFrame(detailed,detailed),'similar');
const moved = Buffer.from(detailed);
moved.fill(100,32,44);
assert.equal(compareFrame(moved,detailed),'fresh');
console.log('PASS: local llama protocol, commentary grade, and blank/repeat/motion thresholds. Model calls mocked.');

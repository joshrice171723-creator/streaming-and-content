import { spawn } from 'node:child_process';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';

const voiceScript = fileURLToPath(new URL('./voice.ps1', import.meta.url));
let worker;
let pending;
let ready = false;
let stopping = false;

export function warmVoice() {
    if (worker || stopping) return;
    const process = spawn('powershell.exe', ['-NoLogo','-NoProfile','-NonInteractive','-File',
        voiceScript,'-Action','Worker'], {windowsHide:true});
    worker = process;
    process.stderr.resume();
    process.stdin.on('error', () => {});
    function disconnect() {
        if (worker !== process) return;
        worker = undefined;
        ready = false;
        complete(Error('Windows voice worker is unavailable.'));
    }
    process.once('error',disconnect);
    process.once('close',disconnect);
    createInterface({input:process.stdout}).on('line', line => {
        if (worker !== process) return;
        let value;
        try { value = JSON.parse(line); } catch { return; }
        if (value.ready) { ready = true; sendPending(); }
        else if (value.ok) complete(undefined, value.output ?? '');
        else complete(Error(pending?.action === 'Listen' ?
            'Windows could not use the default mic and speech recognizer.' : 'Windows voice synthesis failed.'));
    });
}

function complete(error, value) {
    if (!pending) return;
    const {resolve,reject,timeout} = pending;
    pending = undefined;
    clearTimeout(timeout);
    if (error) reject(error);
    else resolve(value);
}
function sendPending() {
    if (ready && pending) worker.stdin.write(JSON.stringify({action:pending.action,text:pending.text}) + '\n');
}

export function windowsVoice(action, text = '') {
    if (pending) return Promise.reject(Error('Windows voice is busy.'));
    warmVoice();
    return new Promise((resolve,reject) => {
        const timeout = setTimeout(() => {
            const timedOutWorker = worker;
            worker = undefined;
            ready = false;
            complete(Error('Windows voice took too long.'));
            timedOutWorker?.kill();
            warmVoice();
        }, ready ? 14000 : 65000);
        pending = {action,text,resolve,reject,timeout};
        sendPending();
    });
}
export function stopVoice() {
    if (!pending) return;
    const process = worker;
    worker = undefined;
    ready = false;
    complete(Error('Windows voice stopped.'));
    process?.kill();
    warmVoice();
}
export function releaseVoice() {
    const process = worker;
    worker = undefined;
    ready = false;
    complete(Error('Windows voice stopped.'));
    process?.kill();
}

export function closeVoice() {
    stopping = true;
    releaseVoice();
}

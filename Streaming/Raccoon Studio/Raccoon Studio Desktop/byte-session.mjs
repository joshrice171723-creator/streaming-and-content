import { spawn } from 'node:child_process';
import { join } from 'node:path';
import { createInterface } from 'node:readline';

const url = 'http://127.0.0.1:4574/';

export async function openByteController({ byteDir }) {
    const child = spawn('powershell.exe', [
        '-NoLogo', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
        '-File', join(byteDir, 'Start Private Gemini.ps1'), '-Desktop',
    ], { cwd: byteDir, windowsHide: true, stdio: ['pipe', 'pipe', 'ignore'] });
    const exited = new Promise(resolve => child.once('close', resolve));
    child.stdin.on('error', () => {});

    let closing;
    function close() {
        closing ??= closeOwnedController();
        return closing;
    }

    async function closeOwnedController() {
        child.stdin.end();
        let timer;
        try {
            const code = await Promise.race([
                exited,
                new Promise((_, reject) => {
                    timer = setTimeout(() => {
                        child.kill();
                        reject(Error('Byte did not stop within 15 seconds.'));
                    }, 15_000);
                }),
            ]);
            if (code !== 0) throw Error('Byte could not finish shutdown.');
        } finally {
            clearTimeout(timer);
        }
    }

    let timer;
    const ready = new Promise((resolve, reject) => {
        child.on('error', () => reject(Error('The Byte launcher could not start.')));
        const lines = createInterface({ input: child.stdout, crlfDelay: Infinity });
        lines.on('line', line => {
            if (line === 'BYTE_DESKTOP_READY') resolve();
            if (line === 'BYTE_DESKTOP_PORT_IN_USE') {
                reject(Error('Another controller uses port 4574. Close it and retry.'));
            }
        });
        void exited.then(() => reject(Error('The Byte controller could not start.')));
        timer = setTimeout(() => reject(Error('The Byte controller did not start within 10 seconds.')), 10_000);
    });
    try {
        await ready;
    } catch (error) {
        await close().catch(() => {});
        throw error;
    } finally {
        clearTimeout(timer);
    }
    return { url, close };
}

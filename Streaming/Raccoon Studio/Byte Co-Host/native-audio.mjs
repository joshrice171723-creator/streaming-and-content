import { mkdtemp, writeFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { playNativeAudio, stopNativeAudio } from './obs.mjs';

let directory;
let lastFile;
let counter = 0;

export async function playInObs(wave, collections, isCurrent) {
    if (!isCurrent()) return false;
    directory ??= await mkdtemp(join(tmpdir(), 'ByteVoice-'));
    const file = join(directory, 'line-' + ++counter + '.wav');
    await writeFile(file, wave, {flag:'wx'});
    try {
        const played = await playNativeAudio(collections,file,isCurrent);
        if (!played || !isCurrent()) {
            if (played) await stopNativeAudio(collections);
            await rm(file,{force:true}).catch(() => {});
            return false;
        }
        if (lastFile) await rm(lastFile,{force:true}).catch(() => {});
        lastFile = file;
        return true;
    } catch (error) {
        await rm(file,{force:true}).catch(() => {});
        throw error;
    }
}

export async function stopInObs(collections) {
    await stopNativeAudio(collections).catch(() => {});
    if (!lastFile) return;
    const file = lastFile;
    lastFile = undefined;
    await rm(file,{force:true}).catch(() => {});
}

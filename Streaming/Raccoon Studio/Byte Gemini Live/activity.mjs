import { appendFile, mkdir, readFile } from 'node:fs/promises';
import { homedir } from 'node:os';
import { join } from 'node:path';

const directory = join(process.env.LOCALAPPDATA || join(homedir(), 'AppData', 'Local'), 'Byte Gemini Live');
const historyPath = join(directory, 'rehearsals.ndjson');

export function mediaUsage({ sentAudioBytes = 0, frames = 0, outBytes = 0 } = {}) {
    const micSeconds = sentAudioBytes / 32_000;
    const voiceSeconds = outBytes / 48_000;
    const paidEstimate = (micSeconds * 0.005 + frames * 0.002 + voiceSeconds * 0.018) / 60;
    return { micSeconds, frames, voiceSeconds, paidEstimate };
}

export function sessionRecord(session, endedAt) {
    return {
        startedAt: new Date(session.startedAt).toISOString(),
        seconds: Math.max(0, Math.round((endedAt - session.startedAt) / 1000)),
        mode: session.modes?.size > 1 ? 'mixed' : session.modes?.values().next().value ?? session.mode,
        ...mediaUsage(session),
    };
}

export async function recordSession(record) {
    await mkdir(directory, { recursive: true });
    await appendFile(historyPath, JSON.stringify(record) + '\n', 'utf8');
}

export async function recentSessions() {
    let file;
    try { file = await readFile(historyPath, 'utf8'); }
    catch (error) {
        if (error.code === 'ENOENT') return [];
        throw error;
    }
    return file.trim().split('\n').slice(-12).reverse().flatMap(line => {
        try { return [JSON.parse(line)]; } catch { return []; }
    });
}

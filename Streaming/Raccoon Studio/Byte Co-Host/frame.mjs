import { spawn } from 'node:child_process';

const frameSize = 16 * 9;
const command = ['-hide_banner','-loglevel','error','-threads','1','-f','mjpeg','-i','pipe:0',
    '-frames:v','1','-filter_threads','1','-vf','scale=16:9:flags=area,format=gray',
    '-c:v','rawvideo','-threads','1','-f','rawvideo','pipe:1'];

export async function frameThumbnail(jpeg, signal) {
    return await new Promise((resolve, reject) => {
        const ffmpeg = spawn('ffmpeg', command, {windowsHide:true, signal});
        const timeout = setTimeout(() => ffmpeg.kill(),4000);
        const chunks = [];
        ffmpeg.stdout.on('data', chunk => chunks.push(chunk));
        ffmpeg.stderr.resume();
        ffmpeg.stdin.on('error', () => {});
        ffmpeg.on('error', reject);
        ffmpeg.on('close', code => {
            clearTimeout(timeout);
            const thumbnail = Buffer.concat(chunks);
            if (code === 0 && thumbnail.length === frameSize) resolve(thumbnail);
            else reject(Error('Byte skipped an unreadable game frame.'));
        });
        ffmpeg.stdin.end(Buffer.from(jpeg, 'base64'));
    });
}

export function compareFrame(frame, previous) {
    const spread = Math.max(...frame) - Math.min(...frame);
    if (spread < 20) return 'blank';
    if (!previous) return 'fresh';
    let changedPixels = 0;
    for (let index = 0; index < frame.length; index++) {
        if (Math.abs(frame[index] - previous[index]) >= 18) changedPixels++;
    }
    return changedPixels >= 12 ? 'fresh' : 'similar';
}

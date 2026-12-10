const role = document.body.dataset.role;
const byId = id => document.getElementById(id);

if (role === 'rig') {
    import('/rig-view.mjs').catch(error => {
        console.error('Byte modular viewer:', error);
        if (new URLSearchParams(location.search).has('debug')) {
            const diagnostic = document.createElement('pre');
            diagnostic.style.cssText = 'position:absolute;inset:0;white-space:pre-wrap;color:white;background:#311';
            diagnostic.textContent = String(error.stack ?? error);
            document.body.append(diagnostic);
        }
    });
}

if (role === 'body') {
    const body = byId('body');
    let speaking = false;
    const gesture = () => {
        if (!body.paused) return;
        body.currentTime = 0;
        void body.play().catch(() => {});
    };
    const feed = new EventSource('/events');
    feed.addEventListener('gesture', gesture);
    feed.addEventListener('status', event => {
        const next = JSON.parse(event.data).phase === 'Speaking';
        if (next && !speaking) gesture();
        speaking = next;
    });
}

if (role === 'overlay') {
    const feed = new EventSource('/events');
    feed.addEventListener('status', event => {
        const phase = JSON.parse(event.data).phase;
        if (byId('face').getAttribute('src') !== '/face/' + phase) byId('face').src = '/face/' + phase;
    });
}
if (role === 'playback') {
    const params = new URLSearchParams(location.search);
    const obsPlayback = params.get('arm') === 'obs';
    byId('arm').onclick = async () => {
        if (byId('arm').disabled) return;
        byId('arm').disabled = true;
        try {
            const context = new AudioContext();
            await context.resume();
            const scheduled = new Set();
            const meter = context.createAnalyser();
            meter.fftSize = 1024;
            meter.connect(context.destination);
            const samples = new Float32Array(meter.fftSize);
            const levels = new BroadcastChannel('byte-playback-level');
            let wasAudible = false;
            const sendLevel = () => {
                let level = 0;
                if (scheduled.size && context.state === 'running') {
                    meter.getFloatTimeDomainData(samples);
                    let power = 0;
                    for (const sample of samples) power += sample * sample;
                    const rms = Math.sqrt(power / samples.length);
                    level = Math.min(1, Math.sqrt(Math.max(0, rms - .007)) * 2.4);
                }
                if (level || wasAudible) levels.postMessage(level);
                wasAudible = level > 0;
            };
            const meterTimer = setInterval(sendLevel, 33);
            let next = 0;
            let inReply = false;
            let playbackRevision = 0;
            const flush = () => {
                ++playbackRevision;
                for (const clip of scheduled) { try { clip.stop(); } catch {} }
                scheduled.clear();
                next = 0;
                inReply = false;
                sendLevel();
            };
            const feed = new EventSource('/events?role=' + (obsPlayback ? 'obs-playback' : 'playback'));
            feed.onopen = () => { byId('arm').hidden = true; byId('status').textContent = ''; };
            feed.onerror = () => {
                flush();
                if (obsPlayback && feed.readyState !== EventSource.CLOSED) {
                    byId('status').textContent = 'Reconnecting OBS audio…';
                    return;
                }
                feed.close();
                clearInterval(meterTimer);
                levels.close();
                void context.close();
                byId('arm').hidden = false;
                byId('arm').disabled = false;
                byId('status').textContent = 'Output not connected. Close any duplicate output and try again.';
                if (obsPlayback) setTimeout(() => void byId('arm').onclick(), 2500);
            };
            feed.addEventListener('flush', flush);
            feed.addEventListener('audio-turn', () => { inReply = false; });
            const play = (buffer, destination = meter) => {
                // Buffer once after silence. Keep successive chunks contiguous while audio is queued.
                const now = context.currentTime;
                if (next <= now) next = now + (inReply ? .26 : .16);
                inReply = true;
                const clip = context.createBufferSource();
                clip.buffer = buffer;
                clip.connect(destination);
                scheduled.add(clip);
                clip.onended = () => scheduled.delete(clip);
                clip.start(next);
                next += buffer.duration;
            };
            feed.addEventListener('pcm', event => {
                const raw = atob(JSON.parse(event.data));
                if (raw.length % 2 !== 0 || !raw.length || context.state !== 'running') return;
                const buffer = context.createBuffer(1, raw.length / 2, 24000);
                const voice = buffer.getChannelData(0);
                for (let i = 0; i < voice.length; i++) voice[i] = ((raw.charCodeAt(i*2) | (raw.charCodeAt(i*2+1)<<8)) << 16 >> 16) / 32768;
                play(buffer);
            });
            let chatGain;
            feed.addEventListener('chat-wave', event => {
                const revision = playbackRevision;
                const bytes = Uint8Array.from(atob(JSON.parse(event.data)), value => value.charCodeAt(0));
                void context.decodeAudioData(bytes.buffer).then(buffer => {
                    if (revision === playbackRevision && context.state === 'running') {
                        if (!chatGain) {
                            chatGain = context.createGain();
                            chatGain.gain.value = 0.65;
                            chatGain.connect(meter);
                        }
                        inReply = false;
                        play(buffer, chatGain);
                        inReply = false;
                    }
                }).catch(() => {});
            });
        } catch {
            byId('arm').disabled = false;
            byId('status').textContent = 'Browser audio could not start.';
        }
    };
    if (obsPlayback) void byId('arm').onclick();
}

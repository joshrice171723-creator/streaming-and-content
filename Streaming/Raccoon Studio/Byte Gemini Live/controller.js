import { LOOKS, DEFAULT_LOOK } from '/look.mjs';
import { AUTO_EGO, DEFAULT_TUNING, NOTES_LIMIT, PRESETS, PROMPT_EDIT_LIMIT, TUNING, normalizeTuning, tuningOffLevel, tuningPrompt } from '/settings.mjs';

const byId = id => document.getElementById(id);
const start = byId('start');
const stop = byId('stop');
const reconnect = byId('reconnect');
const comment = byId('comment');
const note = byId('status');
const appearance = byId('appearance-settings');
const appearanceStatus = byId('appearance-status');
let savingLook = false;
const capture = byId('capture');
const mode = byId('mode');
const preset = byId('preset');
const notes = byId('notes');
const gameReactions = byId('game-reactions');
const egoTarget = byId('ego-target');
const webLookup = byId('web-lookup');
const replyLimit = byId('max-reply-sentences');
const storageKey = 'byte-controller-v1';
const micDevice = byId('mic-device-choice');
const modeLabels = { playing: 'Playing a game', watching: 'Watching a video', mixed: 'Playing and watching', unspecified: 'Unspecified' };
const money = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', minimumFractionDigits: 2, maximumFractionDigits: 3 });
const dates = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });
const sliders = new Map();
let active = false, busy = false, context, stream, worklet, sending = false;
let preferredMic = '';
let promptEdits = {};
const controllerId = crypto.randomUUID();
let status, message = '', key, historyRevision, commenting = false, pending = [];
let appliedPersonality, tuningMessage = '', applying = false;
let chat = { connected:false, connecting:false, messages:[] };
let chatBusy = false, chatError = '';

for (const name of Object.keys(PRESETS)) preset.add(new Option(name));
for (const [name, { label, levels, example }] of Object.entries(TUNING)) {
    const wrapper = document.createElement('div');
    const row = document.createElement('label');
    row.className = 'slider';
    const heading = document.createElement('span');
    const title = document.createElement('strong');
    title.textContent = label;
    const value = document.createElement('output');
    const input = document.createElement('input');
    input.id = 'tune-' + name;
    input.type = 'range';
    input.min = tuningOffLevel(name);
    input.max = levels.length - 1;
    input.setAttribute('aria-label', label);
    input.setAttribute('aria-describedby', 'help-' + name);
    value.htmlFor = input.id;
    heading.append(title, value);
    row.append(heading, input);
    const help = document.createElement('details');
    help.className = 'field-help';
    const summary = document.createElement('summary');
    summary.textContent = 'Example';
    summary.setAttribute('aria-label', label + ' example');
    const detail = document.createElement('p');
    detail.id = 'help-' + name;
    detail.textContent = example;
    help.append(summary, detail);
    const promptBox = document.createElement('div');
    promptBox.className = 'slider-prompt';
    const promptLabel = document.createElement('label');
    const prompt = document.createElement('textarea');
    prompt.id = 'prompt-' + name;
    prompt.rows = 3;
    prompt.maxLength = PROMPT_EDIT_LIMIT;
    prompt.setAttribute('aria-label', label + ' prompt');
    promptLabel.htmlFor = prompt.id;
    const reset = document.createElement('button');
    reset.type = 'button';
    reset.textContent = 'Reset prompt';
    const controls = document.createElement('div');
    controls.className = 'slider-prompt-controls';
    controls.append(promptLabel, reset);
    promptBox.append(controls, prompt);
    wrapper.append(row, help, promptBox);
    if (name === 'ego') wrapper.append(byId('ego-target-setting'), byId('ego-auto-target'));
    byId('tuning').insertBefore(wrapper, replyLimit.parentElement);
    sliders.set(name, { input, value, prompt, promptLabel, reset });
}
notes.maxLength = NOTES_LIMIT;

function currentTuning() {
    return {
        ...Object.fromEntries([...sliders].map(([name, { input }]) => [name, Number(input.value)])),
        egoTarget: egoTarget.value,
        maxReplySentences: replyLimit.valueAsNumber,
        ...(Object.keys(promptEdits).length ? { promptEdits } : {}),
    };
}

function renderTuning() {
    const tuning = currentTuning();
    for (const [name, { input, value, prompt, promptLabel, reset }] of sliders) {
        const level = tuning[name];
        const off = level === tuningOffLevel(name);
        const label = off ? 'Off' : TUNING[name].levels[level];
        value.textContent = label;
        input.setAttribute('aria-valuetext', label);
        promptLabel.textContent = off ? 'What Off does' : 'Prompt for ' + label;
        prompt.value = tuningPrompt(name, level, promptEdits);
        prompt.disabled = off;
        reset.disabled = off || !promptEdits[name]?.[level];
        reset.setAttribute('aria-label', 'Reset ' + TUNING[name].label + ' prompt for ' + label);
    }
    egoTarget.disabled = tuning.ego === tuningOffLevel('ego');
    byId('ego-target-setting').hidden = tuning.ego === AUTO_EGO;
    byId('ego-auto-target').hidden = tuning.ego !== AUTO_EGO;
    preset.value = Object.keys(PRESETS).find(name => Object.keys(PRESETS[name]).every(key => PRESETS[name][key] === tuning[key])) ?? '';
}

function applyTuning(tuning) {
    const normalized = normalizeTuning(tuning);
    for (const [name, { input }] of sliders) input.value = normalized[name];
    egoTarget.value = normalized.egoTarget;
    replyLimit.value = normalized.maxReplySentences;
    renderTuning();
}

function settings() {
    return {
        mic: byId('mic').checked, micDevice: preferredMic, speakers: byId('speakers').checked, capture: capture.value,
        mode: mode.value, voice: byId('voice').value, notes: notes.value, tuning: currentTuning(),
        obsCommands: byId('obs-commands').checked, gameReactions: gameReactions.checked, webLookup: webLookup.checked,
    };
}

function personalityOf({ tuning, notes, mode, gameReactions, webLookup }) {
    return JSON.stringify({ tuning, notes, mode, gameReactions, webLookup });
}

function saveSettings() {
    if (!validReplyLimit()) return;
    try { localStorage.setItem(storageKey, JSON.stringify({ ...settings(), autoActivityVersion: 1, autoEgoVersion: 1 })); } catch {}
}

function validReplyLimit() {
    return replyLimit.validity.valid && Number.isSafeInteger(replyLimit.valueAsNumber);
}

function restoreSettings() {
    let saved;
    try { saved = JSON.parse(localStorage.getItem(storageKey)); } catch {}
    byId('mic').checked = saved?.mic === true;
    promptEdits = normalizeTuning(saved?.tuning).promptEdits ?? {};
    preferredMic = typeof saved?.micDevice === 'string' ? saved.micDevice : '';
    byId('speakers').checked = saved?.speakers !== false;
    byId('obs-commands').checked = saved?.obsCommands === true;
    gameReactions.checked = saved?.gameReactions === true;
    webLookup.checked = saved?.webLookup === true;
    for (const id of ['capture', 'mode', 'voice']) {
        const field = byId(id);
        if (Array.from(field.options).some(option => option.value === saved?.[id])) field.value = saved[id];
    }
    if (saved?.autoActivityVersion !== 1) mode.value = 'auto';
    if (typeof saved?.notes === 'string') notes.value = saved.notes.slice(0, NOTES_LIMIT);
    if (saved?.pirate === true) {
        const { roastMe, maxReplySentences } = normalizeTuning(saved.tuning);
        applyTuning({ ...DEFAULT_TUNING, roastMe, maxReplySentences });
        gameReactions.checked = false;
        saveSettings();
    } else {
        const tuning = saved?.tuning ?? DEFAULT_TUNING;
        applyTuning(saved?.autoEgoVersion === 1 ? tuning : { ...tuning, ego: AUTO_EGO });
    }
}

async function refreshMicDevices() {
    const devices = await navigator.mediaDevices.enumerateDevices().catch(() => []);
    const microphones = devices.filter(({ kind, label, deviceId }) =>
        kind === 'audioinput' && label && deviceId && deviceId !== 'default' && deviceId !== 'communications');
    const options = [new Option('Browser default', ''), ...microphones.map(({ label, deviceId }) => new Option(label, deviceId))];
    if (preferredMic && !microphones.some(({ deviceId }) => deviceId === preferredMic)) {
        options.push(new Option('Selected microphone unavailable', preferredMic));
    }
    micDevice.replaceChildren(...options);
    micDevice.value = preferredMic;
}

function duration(seconds) {
    return Math.floor(seconds / 60) + ':' + String(Math.floor(seconds % 60)).padStart(2, '0');
}

async function showHistory() {
    const info = byId('history-message');
    const table = byId('history-table');
    try {
        const response = await fetch('/history');
        if (!response.ok) throw Error();
        const sessions = await response.json();
        const rows = sessions.map(record => {
            const row = document.createElement('tr');
            for (const value of [dates.format(new Date(record.startedAt)), modeLabels[record.mode],
                duration(record.seconds), duration(record.micSeconds), record.frames, duration(record.voiceSeconds), money.format(record.paidEstimate)]) {
                const cell = document.createElement('td');
                cell.textContent = value;
                row.append(cell);
            }
            return row;
        });
        byId('history-rows').replaceChildren(...rows);
        table.hidden = rows.length === 0;
        info.textContent = rows.length ? '' : 'No sessions recorded yet.';
    } catch { info.textContent = 'Could not load session history.'; }
}

function readOnlyWindow() {
    return Boolean(status?.running && status.control !== 'owner');
}

function render() {
    const readOnly = readOnlyWindow();
    const phase = status?.paused ? 'Paused' : status?.ready ? status.phase : busy || status?.running ? 'Connecting' : 'Off';
    const badge = byId('session-state');
    badge.textContent = phase === 'Listening' && !status?.micOn
        ? (status?.micEnabled ? 'Waiting for mic' : 'Watching') : phase;
    badge.dataset.state = status?.ready ? 'live' : phase === 'Connecting' ? 'connecting' : 'off';
    const portrait = byId('portrait');
    const face = '/face/' + (status?.phase ?? 'Idle');
    if (portrait.getAttribute('src') !== face) portrait.src = face;
    note.textContent = message || status?.note || 'Connecting to the local controller.';
    const windowControl = byId('window-control');
    windowControl.hidden = !status?.running;
    windowControl.textContent = status?.control === 'owner' ? 'This window controls Byte.'
        : status?.control === 'available' ? 'The active window closed. Reconnect here to resume.'
            : 'Another window controls Byte. Settings here are read-only.';
    byId('mic-state').textContent = status?.micPaused ? 'Paused' : status?.micOn ? (readOnly ? 'Sharing from another window' : 'Sharing')
        : status?.micEnabled ? 'No audio reaching Gemini' : 'Off';
    byId('video-state').textContent = status?.capture
        ? (status.game ?? status.capture) + ' · ' + modeLabels[status.mode]
        : status?.running && status.captureRequested !== 'off' ? 'Waiting for OBS' : 'Off';
    byId('frames').textContent = status?.running ? status.frames : '—';
    byId('latency').textContent = status?.latencyMs == null ? '—' : status.latencyMs + ' ms';
    byId('time').textContent = status?.running ? duration(status.elapsedSeconds) : '—';
    byId('session-cost').textContent = money.format(status?.usage?.paidEstimate ?? 0);
    const output = byId('output-state');
    output.textContent = status ? (status.outputAvailable ? 'Armed' : 'Needs arming') : 'Checking';
    output.dataset.armed = String(Boolean(status?.outputAvailable));
    start.disabled = busy || Boolean(status?.running) || !status?.keyAvailable || !status?.outputAvailable || !validReplyLimit();
    stop.disabled = busy || (!status?.running && !chat.automatic);
    reconnect.hidden = status?.control !== 'available';
    reconnect.disabled = busy || !status?.outputAvailable;
    comment.disabled = busy || readOnly || commenting || !status?.canComment;
    byId('gesture').disabled = readOnly;
    byId('input-settings').disabled = busy || Boolean(status?.running);
    byId('personality-settings').disabled = busy || readOnly;
    byId('voice').disabled = Boolean(status?.running);
    appearance.disabled = !status || readOnly || savingLook;
    if (!savingLook) {
        for (const [slot, value] of Object.entries(status?.look ?? DEFAULT_LOOK)) byId('appearance-' + slot).value = value;
    }
    byId('apply').disabled = busy || readOnly || applying || !status?.ready || !validReplyLimit() || personalityOf(settings()) === appliedPersonality;
    byId('tuning-status').textContent = tuningMessage;
    byId('speakers').disabled = !byId('mic').checked;
    micDevice.disabled = !byId('mic').checked;
    byId('obs-commands').disabled = !byId('mic').checked;
    showChatControls();
    showRaccoonLook();
}

async function getKey() {
    if (!key) {
        const response = await fetch('/token');
        if (!response.ok) throw Error('Cannot authorize local controls.');
        key = await response.text();
    }
    return key;
}

async function post(path, body) {
    const response = await fetch(path, { method: 'POST', headers: { 'x-byte-key': await getKey(), 'x-byte-controller': controllerId }, body });
    if (!response.ok) throw Error(await response.text() || 'The controller could not complete that request.');
    return response.json();
}

function clearMic() {
    if (worklet) worklet.port.onmessage = null;
    if (stream) for (const track of stream.getTracks()) track.stop();
    if (context) void context.close();
    stream = context = worklet = undefined;
    pending = [];
    byId('mic-check').hidden = true;
    byId('mic-device').textContent = '';
    byId('last-heard').textContent = '';
}

async function pump(buffer) {
    if (!status?.ready || !active) return;
    if (pending.length >= 4) pending.shift();
    pending.push(buffer);
    if (sending) return;
    sending = true;
    try {
        while (status?.ready && active && pending.length) await post('/pcm', pending.shift());
    } catch { pending = []; }
    finally { sending = false; }
}

async function armMic(deviceId) {
    context = new AudioContext({ sampleRate: 16000 });
    await context.resume();
    if (context.sampleRate !== 16000) throw Error('This browser could not capture at 16 kHz.');
    stream = await navigator.mediaDevices.getUserMedia({ audio: {
        ...(deviceId ? { deviceId: { exact: deviceId } } : {}),
        channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true,
    }, video: false });
    void refreshMicDevices();
    byId('mic-device').textContent = stream.getAudioTracks()[0]?.label || 'Default browser microphone';
    byId('last-heard').textContent = 'Waiting for speech.';
    byId('mic-check').hidden = false;
    await context.audioWorklet.addModule('/pcm-worklet.js');
    worklet = new AudioWorkletNode(context, 'byte-mic', { numberOfOutputs: 0 });
    context.createMediaStreamSource(stream).connect(worklet);
    worklet.port.onmessage = event => void pump(event.data);
}

function releaseSession() {
    active = false;
    clearMic();
    appliedPersonality = undefined;
    tuningMessage = '';
}

async function requestStop() {
    releaseSession();
    busy = true;
    message = '';
    render();
    try { status = await post('/stop'); }
    catch { message = 'Could not reach Byte. Mic capture stopped here.'; }
    finally { busy = false; render(); }
}

restoreSettings();
void refreshMicDevices();
navigator.mediaDevices.addEventListener('devicechange', () => void refreshMicDevices());
micDevice.addEventListener('change', () => {
    preferredMic = micDevice.value;
    message = '';
    saveSettings();
    render();
});
for (const field of [byId('mic'), byId('speakers'), byId('voice'), byId('obs-commands'), mode, notes, egoTarget, gameReactions, webLookup]) {
    field.addEventListener('input', () => { message = ''; tuningMessage = ''; saveSettings(); render(); });
}
capture.addEventListener('change', () => {
    message = '';
    saveSettings();
    render();
});
preset.addEventListener('change', () => {
    if (Object.hasOwn(PRESETS, preset.value)) {
        const { ego, egoTarget } = currentTuning();
        applyTuning({ ...PRESETS[preset.value], ego, egoTarget });
    }
    tuningMessage = '';
    saveSettings();
    render();
});
for (const { input } of sliders.values()) input.addEventListener('input', () => {
    tuningMessage = '';
    renderTuning();
    saveSettings();
    render();
});
for (const [name, { input, prompt, reset }] of sliders) {
    const savePrompt = value => {
        const level = Number(input.value);
        const edited = value.trim();
        const levels = { ...promptEdits[name] };
        if (edited && edited !== tuningPrompt(name, level)) levels[level] = edited;
        else delete levels[level];
        if (Object.keys(levels).length) promptEdits[name] = levels;
        else delete promptEdits[name];
        reset.disabled = !levels[level];
        tuningMessage = '';
        saveSettings();
        render();
    };
    prompt.addEventListener('input', () => savePrompt(prompt.value));
    prompt.addEventListener('blur', () => { prompt.value = tuningPrompt(name, Number(input.value), promptEdits); });
    reset.addEventListener('click', () => {
        prompt.value = tuningPrompt(name, Number(input.value));
        savePrompt('');
    });
}
replyLimit.addEventListener('input', () => {
    tuningMessage = validReplyLimit() ? '' : 'Enter a whole number of 0 or more.';
    renderTuning();
    saveSettings();
    render();
});


for (const [slot, choices] of Object.entries(LOOKS)) {
    const field = byId('appearance-' + slot);
    for (const choice of choices) field.add(new Option(choice));
    field.onchange = async () => {
        savingLook = true;
        appearanceStatus.textContent = '';
        render();
        try { status = await post('/look', JSON.stringify({ [slot]: field.value })); }
        catch (error) { appearanceStatus.textContent = error.message; }
        finally { savingLook = false; render(); }
    };
}

const raccoonFields = Object.fromEntries(['headset', 'goggles', 'gloves'].map(name => [name, byId('raccoon-' + name)]));
const raccoonPanel = byId('raccoon-look');
const raccoonMessage = byId('raccoon-look-status');
let raccoonLook;
let raccoonBusy = false;

function showRaccoonLook() {
    raccoonPanel.disabled = !raccoonLook || raccoonBusy || readOnlyWindow();
    if (raccoonLook && !raccoonBusy) {
        for (const [name, field] of Object.entries(raccoonFields)) field.value = String(raccoonLook[name]);
    }
}

async function loadRaccoonLook() {
    if (raccoonBusy) return;
    try {
        const response = await fetch('/raccoon-look');
        if (!response.ok) throw Error(await response.text());
        raccoonLook = await response.json();
        raccoonMessage.textContent = '';
    } catch (error) {
        raccoonLook = undefined;
        raccoonMessage.textContent = error.message;
    }
    showRaccoonLook();
}

for (const [name, field] of Object.entries(raccoonFields)) {
    field.onchange = async () => {
        raccoonBusy = true;
        raccoonMessage.textContent = '';
        showRaccoonLook();
        try {
            const value = name === 'headset' ? field.value : field.value === 'true';
            raccoonLook = await post('/raccoon-look', JSON.stringify({[name]: value}));
        } catch (error) {
            raccoonMessage.textContent = error.message;
        } finally {
            raccoonBusy = false;
            showRaccoonLook();
        }
    };
}

function researchLink(address, title) {
    try {
        const url = new URL(address);
        if (url.protocol !== 'https:' || url.username || url.password) return null;
        const link = document.createElement('a');
        link.href = url.href;
        link.textContent = title.trim().slice(0, 160) || url.hostname;
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        return link;
    } catch {
        return null;
    }
}

function showChatControls() {
    const readOnly = readOnlyWindow();
    byId('chat-connect').disabled = readOnly || chatBusy || chat.connected || chat.connecting;
    byId('chat-disconnect').disabled = readOnly || chatBusy || (!chat.connected && !chat.connecting);
    byId('chat-status').textContent = chatError || chat.note || 'Connect Streamer.bot to read viewer chat.';
    const rate = byId('chat-rate');
    const gifts = byId('chat-thank-gifts');
    rate.disabled = gifts.disabled = readOnly || chat.automatic === true || chatBusy;
    byId('chat-original').disabled = rate.disabled || rate.value === '0' || !status?.keyAvailable;
    byId('chat-auto-start').disabled = readOnly || chatBusy || chat.automatic || !chat.connected || !chat.obsPlayback ||
        (rate.value === '0' && !gifts.checked);
    byId('chat-auto-stop').disabled = readOnly || !chat.automatic;
    byId('chat-auto-preview').disabled = chatBusy || chat.automatic || !chat.obsPlayback || status?.running;
    byId('auto-chat-status').textContent = chat.autoNote || 'Automatic chat is off.';
    const canPreviewOriginal = !chatBusy && !chat.automatic && chat.obsPlayback && status?.keyAvailable && !status.running;
    byId('chat-original-preview').disabled = !canPreviewOriginal || byId('chat-sample').value.trim().length < 5;
    for (const button of byId('chat-messages').querySelectorAll('button')) {
        const original = byId('chat-original').checked;
        button.textContent = original ? 'Preview comeback' : 'Preview reply';
        button.disabled = readOnly || chatBusy || !chat.connected || (original ? !canPreviewOriginal : !status?.canComment);
    }
}

async function chatAction(path, body) {
    chatBusy = true;
    chatError = '';
    showChatControls();
    try { status = await post(path, body); }
    catch (error) { chatError = error.message; }
    finally { chatBusy = false; render(); }
}

byId('chat-connect').onclick = () => chatAction('/chat-connect');
byId('chat-disconnect').onclick = () => chatAction('/chat-disconnect');
byId('chat-rate').onchange = byId('chat-thank-gifts').onchange = showChatControls;
byId('chat-original').onchange = byId('chat-sample').oninput = showChatControls;
function chatEgoSettings() {
    const { ego, egoTarget } = currentTuning();
    return { ego, egoTarget };
}

byId('chat-auto-start').onclick = () => chatAction('/chat-auto-start', JSON.stringify({
    rate: Number(byId('chat-rate').value),
    thankGifts: byId('chat-thank-gifts').checked,
    original: byId('chat-original').checked,
    ...chatEgoSettings(),
}));
byId('chat-auto-stop').onclick = () => chatAction('/chat-auto-stop');
byId('chat-auto-preview').onclick = () => chatAction('/chat-auto-preview');
byId('chat-original-preview').onclick = () => chatAction('/chat-original-preview', JSON.stringify({
    sample: byId('chat-sample').value,
    ...chatEgoSettings(),
}));

const feed = new EventSource('/events?role=controller&controller=' + controllerId);
feed.addEventListener('heard', event => {
    if (active) byId('last-heard').textContent = JSON.parse(event.data);
});
feed.addEventListener('chat', event => {
    chat = JSON.parse(event.data);
    const rows = chat.messages.map(entry => {
        const row = document.createElement('li');
        const text = document.createElement('div');
        const attribution = document.createElement('strong');
        attribution.textContent = entry.viewer ? entry.platform + ' · ' + entry.viewer : entry.platform;
        const message = document.createElement('p');
        message.textContent = entry.text;
        const reply = document.createElement('button');
        reply.type = 'button';
        reply.onclick = () => {
            const original = byId('chat-original').checked;
            return chatAction(original ? '/chat-original-preview' : '/chat-preview',
                JSON.stringify({ id:entry.id, ...(original ? chatEgoSettings() : {}) }));
        };
        text.append(attribution, message);
        row.append(text, reply);
        return row;
    });
    byId('chat-messages').replaceChildren(...rows);
    render();
});
feed.addEventListener('research', event => {
    const { sources, suggestions } = JSON.parse(event.data);
    const list = byId('research-sources');
    const search = byId('research-suggestions');
    const rows = sources.flatMap(source => {
        const link = researchLink(source.uri, source.title);
        if (!link) return [];
        const row = document.createElement('li');
        row.append(link);
        return [row];
    });
    const template = document.createElement('template');
    template.innerHTML = suggestions;
    const links = [...template.content.querySelectorAll('a[href]')].slice(0, 5).flatMap(item => {
        const link = researchLink(item.getAttribute('href'), item.textContent);
        return link ? [link] : [];
    });
    if (!rows.length && !links.length) return;
    list.replaceChildren(...rows);
    search.replaceChildren(...links);
    byId('research-results').hidden = false;
});
feed.addEventListener('status', event => {
    const next = JSON.parse(event.data);
    if (next.control !== 'owner' && active && !busy) releaseSession();
    if (next.ready && !status?.ready) message = '';
    status = next;
    if (historyRevision !== status.historyRevision) {
        historyRevision = status.historyRevision;
        void showHistory();
    }
    if (status.historyError) byId('history-message').textContent = 'Could not save the last session.';
    render();
});
feed.onerror = () => {
    chat = { connected:false, connecting:false, messages:[] };
    byId('chat-messages').replaceChildren();
    raccoonLook = undefined;
    showRaccoonLook();
    key = undefined;
    status = undefined;
    message = active ? 'Reconnecting to the local controller.' : 'Disconnected from the local controller.';
    render();
};
feed.onopen = () => { message = ''; void loadRaccoonLook(); };

start.onclick = async () => {
    if (busy || active) return;
    const selected = settings();
    byId('research-results').hidden = true;
    const visual = selected.capture !== 'off';
    if (!selected.mic && !visual) {
        message = 'Enable the microphone or select an OBS capture.';
        render();
        return;
    }
    busy = true;
    message = '';
    render();
    try {
        if (selected.mic) await armMic(selected.micDevice);
        active = true;
        const { micDevice: _micDevice, ...inputs } = selected;
        const result = await post('/start', JSON.stringify({ ...inputs, visual, chrome: selected.capture === 'chrome' }));
        if (!result.running) throw Error(result.note);
        if (!status?.ready) status = result;
        appliedPersonality = personalityOf(selected);
    } catch (error) {
        releaseSession();
        message = selected.micDevice && ['NotFoundError', 'OverconstrainedError'].includes(error.name)
            ? 'Selected microphone is unavailable. Choose another microphone.'
            : error.message || 'Cannot start the rehearsal.';
    } finally { busy = false; render(); }
};
reconnect.onclick = async () => {
    if (busy || status?.control !== 'available') return;
    busy = true;
    message = '';
    render();
    try {
        if (status.micEnabled) await armMic(preferredMic);
        active = true;
        const { input, personality, ...next } = await post('/take-control');
        status = next;
        byId('mic').checked = input.mic;
        byId('speakers').checked = input.speakers;
        byId('obs-commands').checked = input.obsCommands;
        capture.value = input.capture;
        byId('voice').value = input.voice ?? 'Fenrir';
        mode.value = personality.mode ?? 'auto';
        notes.value = personality.notes ?? '';
        gameReactions.checked = personality.gameReactions;
        webLookup.checked = personality.webLookup;
        promptEdits = normalizeTuning(personality.tuning).promptEdits ?? {};
        applyTuning(personality.tuning);
        appliedPersonality = personalityOf(settings());
    } catch (error) {
        releaseSession();
        message = error.message;
    } finally { busy = false; render(); }
};
stop.onclick = requestStop;
byId('apply').onclick = async () => {
    const selected = personalityOf(settings());
    applying = true;
    tuningMessage = '';
    render();
    try {
        status = await post('/tune', selected);
        appliedPersonality = selected;
        tuningMessage = 'Changes take effect after the current reply.';
    } catch (error) { tuningMessage = error.message; }
    finally { applying = false; render(); }
};
comment.onclick = async () => {
    commenting = true;
    message = '';
    render();
    try { status = await post('/comment'); }
    catch (error) { message = error.message; }
    finally { commenting = false; render(); }
};
byId('gesture').onclick = async () => {
    try {
        await post('/gesture');
        if (!status?.running) message = 'Preview cue sent. Google is still disconnected.';
    } catch (error) { message = error.message; }
    render();
};
addEventListener('pagehide', () => {
    if (!active) return;
    releaseSession();
});
render();

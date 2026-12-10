const reactionRules = [
    [/\b(?:hello|hey|hi)\b/i, 'Hey, chat. Good to have you here.'],
    [/\b(?:gg|good game|clutch|nice shot|let.?s go)\b/i, 'Chat saw that play. That was clean!'],
    [/\b(?:weapon|loadout|build|gear|loot)\b/i, 'Chat is talking loadouts. What would everybody bring into this one?'],
    [/\b(?:push|rotate|high ground|flank|hot drop)\b/i, 'Chat has a plan. Let us see if that rotation pays off.'],
    [/\b(?:boss|raid|dungeon)\b/i, 'Chat is already planning the next encounter. I like the confidence.'],
];

export const previewLine = 'Thanks for the support, chat. Glad you are here!';
export const chatIntervalMs = rate => rate === 1 ? 60_000 : rate === 2 ? 30_000 : 0;

export function chooseChatLine(messages, after, { lastLine, random = Math.random } = {}) {
    const choices = messages.flatMap(message => {
        if (message.receivedAt <= after) return [];
        const response = reactionRules.find(([pattern]) => pattern.test(message.text));
        return response && response[1] !== lastLine ? [response[1]] : [];
    });
    return choices[Math.floor(random() * choices.length)];
}

export function thankSupportLine(entries) {
    if (entries.length > 1) return 'Thanks for all the gifts and support, chat!';
    if (entries[0]?.kind === 'tip') return 'Thank you for the tip. I really appreciate the support!';
    if (entries[0]?.kind === 'subscription') return 'Thanks for gifting subscriptions. Welcome to the crew!';
    if (entries[0]) return 'Thanks for the gift, chat. That is generous!';
}

export function waveDurationMs(base64) {
    const wave = Buffer.from(base64, 'base64');
    if (wave.length > 300_000 || wave.toString('ascii', 0, 4) !== 'RIFF' ||
        wave.toString('ascii', 8, 12) !== 'WAVE') throw Error('Windows did not return a short WAV clip.');
    let bytesPerSecond = 0;
    for (let start = 12; start + 8 <= wave.length;) {
        const kind = wave.toString('ascii', start, start + 4);
        const length = wave.readUInt32LE(start + 4);
        if (start + 8 + length > wave.length) break;
        if (kind === 'fmt ' && length >= 16) bytesPerSecond = wave.readUInt32LE(start + 16);
        if (kind === 'data' && bytesPerSecond && length) {
            const duration = 1000 * length / bytesPerSecond;
            if (duration <= 10_000) return duration;
            break;
        }
        start += 8 + length + (length % 2);
    }
    throw Error('Windows did not return a short WAV clip.');
}

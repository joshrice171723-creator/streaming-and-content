// Match broad conversation cues. The caller sends only the chosen pose to OBS.
const cues = [
    [/\b(?:flip me off|flip him off|middle finger|give me the finger)\b/i, 'Middle Finger', 'retort'],
    [/\b(?:what the heck|no way|surprised|did that just happen)\b/i, 'Surprised', 'think'],
    [/\b(?:shut up|busted toaster|angry|mad at|pissed|bad aim|you (?:suck|stink)|trash talk)\b/i, 'Angry', 'retort'],
    [/\b(?:heart eyes|love (?:it|that|you)|nice job|great job|good job|well played|awesome|nailed it|we won|pretty good)\b/i, 'Heart Eyes', 'celebrate'],
    [/\b(?:i(?:'m| am) dead|skull|i(?:'m| am) dying|that was brutal)\b/i, 'Skull', 'laugh'],
    [/\b(?:go to sleep|sleeping|sleepy|take a nap)\b/i, 'Sleeping', 'settle'],
    [/\b(?:what do you think|think about|let me think|any idea|how would you|loading face)\b/i, 'Loading', 'think'],
    [/\b(?:smug|show off|sarcastic|funny|good one|roast me)\b/i, 'Smug', 'retort'],
];

export function conversationReaction(text) {
    if (typeof text !== 'string') return null;
    const match = cues.find(([pattern]) => pattern.test(text.slice(-400)));
    return match ? { face: match[1], gesture: match[2] } : null;
}

const replyCues = [
    [/\b(?:holy crap|holy shit|whoa|no way|what just happened|that was close)\b/i, 'Surprised', 'think'],
    [/\b(?:nicely done|well done|impressive|proud of you|love that|you nailed that|that's awesome)\b/i, 'Heart Eyes', 'celebrate'],
    [/\b(?:you got me|i(?:'m| am) dead|i can't breathe|i almost died)\b/i, 'Skull', 'laugh'],
    [/\b(?:nice try|bold of you|your aim|champ|toaster|buddy|skill issue|for the record)\b/i, 'Smug', 'retort'],
    [/\b(?:unbelievable|give me a break|are you kidding|that pisses me off)\b/i, 'Angry', 'retort'],
    [/\b(?:good question|let me think|hold on|give me a second)\b/i, 'Loading', 'think'],
];

export function spokenReaction(text) {
    if (typeof text !== 'string') return null;
    const match = replyCues.find(([pattern]) => pattern.test(text.slice(-360)));
    return match ? { face: match[1], gesture: match[2] } : null;
}

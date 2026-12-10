import { createHash } from 'node:crypto';

const messageEvents = { Twitch: 'ChatMessage', YouTube: 'Message', Kick: 'ChatMessage' };
const supportEvents = {
    Twitch: { Cheer:'gift', CoinCheer:'gift', GiftSub:'subscription', GiftBomb:'subscription' },
    YouTube: { SuperChat:'tip', SuperSticker:'tip', MembershipGift:'subscription' },
    Kick: { KicksGifted:'gift', GiftSubscription:'subscription', MassGiftSubscription:'subscription' },
    Streamlabs: { Donation:'tip' },
    StreamElements: { Tip:'tip' },
};
const events = Object.fromEntries(Object.entries(supportEvents).map(([source, types]) =>
    [source, [...(Object.hasOwn(messageEvents, source) ? [messageEvents[source]] : []), ...Object.keys(types)]]));
const hash = value => createHash('sha256').update(value).digest('base64');

export function viewerMessage(packet) {
    const { event, data } = packet;
    if (!event || !data || !Object.hasOwn(messageEvents, event.source) || messageEvents[event.source] !== event.type ||
        data.isTest || data.isInternal || data.meta?.internal || data.isFromSharedChatGuest) return null;
    const id = data.messageId ?? data.eventId;
    const text = event.source === 'YouTube' ? data.message : data.text;
    if (typeof id !== 'string' || !id || id.length > 180 || typeof text !== 'string') return null;
    const clean = text.normalize('NFKC').replace(/[\p{Cc}\p{Cf}]/gu, ' ').replace(/\s+/g, ' ').trim();
    if (!clean || clean.length > 250 || /https?:|www\.|@|(?:\d[\s().-]*){7,}/i.test(clean)) return null;
    const name = data.user?.name ?? data.user?.login;
    const viewer = typeof name === 'string' ? name.replace(/[\p{Cc}\p{Cf}]/gu, '').slice(0, 60) : '';
    return { id: event.source + ':' + id, platform: event.source, viewer, text: clean };
}

export function paidSupport(packet) {
    const { event, data } = packet;
    if (!event || !data || typeof data !== 'object' || data.isTest || data.isInternal || data.isFromSharedChatGuest) return null;
    if (typeof event.source !== 'string' || typeof event.type !== 'string') return null;
    const platform = Object.keys(supportEvents).find(source => source.toLowerCase() === event.source.toLowerCase());
    if (!platform || !Object.hasOwn(supportEvents[platform], event.type)) return null;
    if (event.type === 'GiftSub' && data.fromCommunitySubGift) return null;
    const id = data.messageId ?? data.eventId ?? data.donationId ?? data.id;
    const identity = typeof id === 'string' || typeof id === 'number' ? String(id) : hash(JSON.stringify(data));
    return { id: platform + ':' + event.type + ':' + identity.slice(0, 180), kind: supportEvents[platform][event.type] };
}

export function connectStreamChat({ status, message, support, password }, makeSocket = url => new WebSocket(url)) {
    const socket = makeSocket('ws://127.0.0.1:8080/');
    let closed = false;
    let subscribed = false;
    const send = value => socket.send(JSON.stringify(value));
    const subscribe = () => send({ request:'Subscribe', id:'byte-chat', events });
    function disconnect(note = 'Chat disconnected.') {
        if (closed) return;
        closed = true;
        clearTimeout(timeout);
        socket.close();
        status(false, note);
    }
    const timeout = setTimeout(() => disconnect('Streamer.bot did not accept the chat subscription.'), 4000);
    timeout.unref?.();
    socket.addEventListener('message', event => {
        if (closed || typeof event.data !== 'string' || event.data.length > 64_000) return;
        let packet;
        try { packet = JSON.parse(event.data); }
        catch { return; }
        if (!packet || typeof packet !== 'object') return;
        if (packet.request === 'Hello') {
            const { salt, challenge } = packet.authentication ?? {};
            if (password && typeof salt === 'string' && typeof challenge === 'string') {
                send({ request:'Authenticate', id:'byte-chat-auth', authentication:hash(hash(password + salt) + challenge) });
            } else subscribe();
        } else if (packet.id === 'byte-chat-auth') {
            if (packet.status === 'ok') subscribe();
            else disconnect('Streamer.bot rejected the local WebSocket password.');
        } else if (packet.id === 'byte-chat') {
            if (packet.status !== 'ok') return disconnect('Streamer.bot denied the chat subscription.');
            clearTimeout(timeout);
            subscribed = true;
            status(true, 'Connected. Waiting for viewer chat.');
        } else if (subscribed) {
            const entry = viewerMessage(packet);
            if (entry) message(entry);
            else if (support) {
                const gift = paidSupport(packet);
                if (gift) support(gift);
            }
        }
    });
    socket.addEventListener('error', () => disconnect('Open Streamer.bot and start its local WebSocket server on port 8080.'));
    socket.addEventListener('close', () => disconnect());
    return disconnect;
}

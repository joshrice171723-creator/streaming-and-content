const personalName = /\bj[\s._-]*o[\s._-]*s[\s._-]*h/i;
const directInsult = /\b(?:you\s+(?:suck|are\s+(?:(?:a|an|such\s+an?)\s+)?(?:idiot|moron|loser|pathetic|worthless|garbage|trash))|you['’]re\s+(?:(?:a|an|such\s+an?)\s+)?(?:idiot|moron|loser|pathetic|worthless|garbage|trash)|you\s+(?:(?:fucking|absolute)\s+)?(?:idiot|moron|loser))\b/i;
const spanishMarkers = new Set([
    'ahora', 'aquí', 'buenas', 'claro', 'cómo', 'cuando', 'dale', 'donde', 'entonces', 'eres',
    'escucha', 'español', 'está', 'estás', 'esto', 'gracias', 'hablar', 'hacer', 'haces', 'hola',
    'juego', 'mira', 'muchas', 'muy', 'nada', 'pero', 'porque', 'puedes', 'qué', 'quieres',
    'señor', 'siento', 'también', 'tienes', 'vamos',
]);

export function isSuitableLiveReply(text) {
    const reply = text.normalize('NFKC').trim();
    if (!reply || personalName.test(reply) || directInsult.test(reply) || /[¿¡]/u.test(reply)) return false;
    const words = reply.toLowerCase().match(/\p{L}+/gu) ?? [];
    const markers = new Set(words.filter(word => spanishMarkers.has(word)));
    return markers.size < 2 || markers.size * 4 < words.length;
}

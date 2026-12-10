export const FACE_VARIANT = Object.freeze({
    Auto: 0, Smug: 1, Angry: 2, Sleeping: 3, Loading: 4, Skull: 5, 'Heart Eyes': 6,
    'Middle Finger': 8, Surprised: 9,
});

export const LOOKS = Object.freeze({
    face: Object.freeze(Object.keys(FACE_VARIANT)),
    halo: Object.freeze(['Off', 'Amber', 'Cyan', 'Red']),
    wearable: Object.freeze(['None', 'Headset', 'Antenna']),
    prop: Object.freeze(['Empty', 'Coffee Mug', 'Remote']),
});
export const DEFAULT_LOOK = Object.freeze({ face: 'Auto', halo: 'Amber', wearable: 'None', prop: 'Empty' });

export function lookChange(current, patch) {
    if (!patch || typeof patch !== 'object' || Array.isArray(patch)) return null;
    const entries = Object.entries(patch);
    if (entries.length === 0 || entries.some(([slot, value]) => !Object.hasOwn(LOOKS, slot) || !LOOKS[slot].includes(value))) {
        return null;
    }
    return { ...current, ...patch };
}

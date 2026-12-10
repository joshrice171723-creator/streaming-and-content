import { parameterLimits, trackingDefaults } from "./tracking.mjs";

export const expressions = {
  laugh: { label: "Laugh", key: "F7", pose: {
    ParamEyeLSmile: 1, ParamEyeRSmile: 1, ParamMouthForm: .85, ParamMouthOpenY: .13,
    ParamBrowLY: .42, ParamBrowRY: .42,
  } },
  frustration: { label: "Frustration", key: "F8", pose: {
    ParamBrowLY: -.84, ParamBrowRY: -.84, ParamMouthForm: -.44,
    ParamEyeLSmile: .33, ParamEyeRSmile: .33,
  } },
  surprise: { label: "Surprise", key: "F9", pose: {
    ParamBrowLY: .92, ParamBrowRY: .92, ParamMouthForm: -.73, ParamMouthOpenY: .22,
  } },
  concentration: { label: "Concentration", key: "F10", pose: {
    ParamBrowLY: -.42, ParamBrowRY: -.34, ParamMouthForm: -.13, ParamEyeLSmile: .38, ParamEyeRSmile: .42,
  } },
};

export const framingPresets = {
  close: { zoom: 1.72, x: 0, y: .30 },
  bust: { zoom: 1.26, x: 0, y: .11 },
  half: { zoom: 1, x: 0, y: 0 },
};

const range = (value, min, max, fallback) => Number.isFinite(value) ? Math.max(min, Math.min(max, value)) : fallback;
const flag = (value, fallback) => typeof value === "boolean" ? value : fallback;
export const validKeys = Array.from({ length: 12 }, (_, i) => `F${i + 1}`);
export const anchoringRanges = {
  bodyFollowRatioX: [0, .60],
  bodyFollowRatioY: [0, .60],
  bodyFollowRatioZ: [0, .60],
  headTurnMaxX: [15, 30],
  headTurnMaxY: [15, 30],
  headCenterCompensationX: [-20, 20],
};

/**
 * @typedef {object} StudioConfig
 * @property {Partial<typeof trackingDefaults>} [tracking]
 * @property {Partial<typeof framingPresets.half>} [frame]
 * @property {Record<string, string>} [hotkeys]
 * @property {boolean} [globalHotkeys]
 */
/** @param {StudioConfig} input @param {StudioConfig} current */
export function studioSettings(input = {}, current = {}) {
  const tracking = { ...trackingDefaults, ...current.tracking, ...input.tracking };
  const frame = { ...framingPresets.half, ...current.frame, ...input.frame };
  const hotkeys = { ...current.hotkeys, ...input.hotkeys };
  const used = new Set();
  const keys = {};
  for (const [name, { key }] of Object.entries(expressions)) {
    let selected = validKeys.includes(hotkeys[name]) ? hotkeys[name] : key;
    if (used.has(selected)) selected = validKeys.find(candidate => !used.has(candidate));
    keys[name] = selected;
    used.add(selected);
  }
  return {
    tracking: {
      turnRange: range(tracking.turnRange, 30, 65, trackingDefaults.turnRange),
      swivelRange: range(tracking.swivelRange, 30, 65, trackingDefaults.swivelRange),
      smoothing: range(tracking.smoothing, 0, 1, trackingDefaults.smoothing),
      headMovementScale: range(tracking.headMovementScale, 0, 1, trackingDefaults.headMovementScale),
      bodyMovementScale: range(tracking.bodyMovementScale, 0, 1, trackingDefaults.bodyMovementScale),
      lipGain: range(tracking.lipGain, .45, 2, trackingDefaults.lipGain),
      noiseGate: range(tracking.noiseGate, -65, -20, trackingDefaults.noiseGate),
      linkBlinks: flag(tracking.linkBlinks, trackingDefaults.linkBlinks),
      mirror: flag(tracking.mirror, trackingDefaults.mirror),
      microphone: flag(tracking.microphone, trackingDefaults.microphone),
      cleanFrontMode: flag(tracking.cleanFrontMode, trackingDefaults.cleanFrontMode),
      trackShoulders: flag(tracking.trackShoulders, trackingDefaults.trackShoulders),
      ...Object.fromEntries(Object.entries(anchoringRanges).map(([id, [min, max]]) =>
        [id, range(tracking[id], min, max, trackingDefaults[id])])),
    },
    frame: {
      zoom: range(frame.zoom, .65, 2.35, 1),
      x: range(frame.x, -.7, .7, 0),
      y: range(frame.y, -.7, .7, 0),
    },
    hotkeys: keys,
    globalHotkeys: flag(input.globalHotkeys, current.globalHotkeys ?? true),
  };
}

export function expressionPose(pose, weights) {
  const result = { ...pose };
  for (const [name, weight] of Object.entries(weights)) {
    if (weight < .001) continue;
    for (const [id, offset] of Object.entries(expressions[name].pose)) {
      if (id === "ParamMouthOpenY" && pose.ParamMouthOpenY > .08) continue;
      const [min, max] = parameterLimits[id];
      const amount = id === "ParamMouthForm" && pose.ParamMouthOpenY > .08 ? weight * .25 : weight;
      result[id] = Math.max(min, Math.min(max, result[id] + offset * amount));
    }
  }
  return result;
}

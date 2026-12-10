const clamp = (value, low = 0, high = 1) => Math.max(low, Math.min(high, value));

export const parameterLimits = {
  ParamAngleX: [-90, 90, 0],
  ParamAngleY: [-30, 30, 0],
  ParamAngleZ: [-30, 30, 0],
  ParamBodyAngleX: [-10, 10, 0],
  ParamBodyAngleY: [-10, 10, 0],
  ParamBodyAngleZ: [-10, 10, 0],
  ParamEyeLOpen: [0, 1, 1],
  ParamEyeROpen: [0, 1, 1],
  ParamEyeLSmile: [0, 1, 0],
  ParamEyeRSmile: [0, 1, 0],
  ParamEyeBallX: [-1, 1, 0],
  ParamEyeBallY: [-1, 1, 0],
  ParamBrowLY: [-1, 1, 0],
  ParamBrowRY: [-1, 1, 0],
  ParamBrowLAngle: [-1, 1, 0],
  ParamBrowRAngle: [-1, 1, 0],
  ParamMouthOpenY: [0, 1, 0],
  ParamMouthForm: [-1, 1, 0],
  ParamMouthSmileL: [-1, 1, 0],
  ParamMouthSmileR: [-1, 1, 0],
  ParamMouthPucker: [0, 1, 0],
  ParamCheekPuff: [0, 1, 0],
  ParamShoulderLeft: [-1, 1, 0],
  ParamShoulderRight: [-1, 1, 0],
};

export const neutralPose = Object.fromEntries(
  Object.entries(parameterLimits).map(([id, limits]) => [id, limits[2]]),
);

export const trackingDefaults = {
  turnRange: 45,
  swivelRange: 45,
  smoothing: .45,
  headMovementScale: 1,
  bodyMovementScale: 1,
  lipGain: 1,
  noiseGate: -48,
  linkBlinks: false,
  mirror: true,
  microphone: true,
  cleanFrontMode: true,
  trackShoulders: false,
  bodyFollowRatioX: .30,
  bodyFollowRatioY: .30,
  bodyFollowRatioZ: .30,
  headTurnMaxX: 24,
  headTurnMaxY: 24,
  headCenterCompensationX: 0,
};

export function softClampHeadAngle(angle, limit = trackingDefaults.headTurnMaxX) {
  const end = 30;
  const magnitude = Math.abs(angle);
  // Preserve small movements. The cubic meets the cap with zero slope.
  const start = Math.min(limit * .76, (3 * limit - end) / 2);
  if (magnitude <= start) return angle;
  const span = end - start;
  const t = clamp((magnitude - start) / span);
  return Math.sign(angle) * (start + (limit - start) * t * t * (3 - 2 * t) +
    span * t * (1 - t) ** 2);
}

export function profileAngle(degrees, fullTurn = trackingDefaults.turnRange) {
  const input = Math.min(Math.abs(degrees), fullTurn);
  const front = Math.min(22, fullTurn * .6);
  const outer = Math.max(0, input - front) / (fullTurn - front);
  return Math.sign(degrees) * Math.min(90, input * 1.15 + (90 - fullTurn * 1.15) * outer ** 2);
}

export function trackingWeight(age, hold, fade) {
  const progress = clamp((age - hold) / fade);
  return 1 - progress * progress * (3 - 2 * progress);
}

export function adaptiveFilter(speedGain = .08, restCutoff = smoothing => 12 - 10 * smoothing) {
  let time, raw, value;
  let speed = 0;
  return (next, capturedAt, smoothing) => {
    const seconds = (capturedAt - time) / 1000;
    if (time === undefined || seconds > .45 || smoothing === 0) {
      time = capturedAt;
      raw = value = next;
      speed = 0;
    } else if (seconds > 0) {
      const alpha = hz => 1 - Math.exp(-2 * Math.PI * hz * seconds);
      speed += ((next - raw) / seconds - speed) * alpha(1.5);
      value += (next - value) * alpha(restCutoff(smoothing) + speedGain * Math.abs(speed));
      time = capturedAt;
      raw = next;
    }
    return value;
  };
}

export function headAngleFilter() {
  // Reduce rest jitter and raise the cutoff as the measured head speed rises.
  return adaptiveFilter(.40, smoothing => .8 + 11.2 / (1 + 96 * smoothing ** 2));
}

export function medianFace(samples) {
  return Object.fromEntries(Object.keys(samples[0]).map((key) => {
    if (key === "headBasis") {
      // Use an observed rotation. Independently averaging its axes can skew the frame.
      const bases = samples.map((sample) => sample.headBasis);
      const distance = (a, b) => a.reduce((sum, n, i) => sum + Math.abs(n - b[i]), 0);
      const costs = bases.map((a) => bases.reduce((sum, b) => sum + distance(a, b), 0));
      return [key, bases[costs.indexOf(Math.min(...costs))]];
    }
    const values = samples.map((sample) => sample[key]).sort((a, b) => a - b);
    return [key, values[Math.floor(values.length / 2)]];
  }));
}

export function faceToPose(face, center, settings = trackingDefaults) {
  // Project the current head axes into the calibrated frame. This also works with an angled webcam.
  const base = center.headBasis;
  const head = face.headBasis;
  const relative = (row, col) => base[row] * head[col] +
    base[row + 3] * head[col + 3] + base[row + 6] * head[col + 6];
  const forwardX = relative(0, 2), forwardY = relative(1, 2), forwardZ = relative(2, 2);
  const degrees = 180 / Math.PI;
  const eyeOpen = (axis) => 1 - clamp((face[axis] - center[axis] - .04) / .50);
  const gaze = (axis) => clamp((face[axis] - center[axis]) * 1.36, -1, 1);
  const aperture = Math.max(0, face.lipGap - center.lipGap - .005);
  const opening = clamp(aperture / .10);
  // Small landmark errors at a resting lip seam must not become an open vowel.
  const gap = opening * opening * (3 - 2 * opening);
  const jaw = clamp((face.jaw - center.jaw - .012) / .25) ** .78;
  const spread = (face.lipWidth - center.lipWidth) * 4 + (face.lipSpread - center.lipSpread) * 1.4;
  const round = (face.lipRound - center.lipRound) * 1.85;
  const change = key => (face[key] ?? 0) - (center[key] ?? 0);
  let eyeLeft = eyeOpen("blinkLeft"), eyeRight = eyeOpen("blinkRight");
  if (settings.linkBlinks) eyeLeft = eyeRight = Math.min(eyeLeft, eyeRight);
  const mirrored = settings.mirror ? 1 : -1;
  const browSideL = settings.mirror ? "Left" : "Right";
  const browSideR = settings.mirror ? "Right" : "Left";
  const browAngle = side => clamp(
    (change("browInner") * .95 - change(`browOuter${side}`) * .85 - change(`browDown${side}`) * 1.15) * 1.4,
    -1, 1,
  );
  const smileSide = side => clamp((change(`smile${side}`) - change(`frown${side}`)) * 1.45, -1, 1);
  return {
    ParamAngleX: profileAngle(-mirrored * Math.atan2(forwardX, forwardZ) * degrees, settings.turnRange),
    ParamAngleY: clamp(Math.atan2(forwardY, Math.hypot(forwardX, forwardZ)) * degrees * 1.15, -30, 30),
    ParamAngleZ: clamp(mirrored * Math.atan2(relative(1, 0), relative(1, 1)) * degrees, -30, 30),
    ParamEyeLOpen: settings.mirror ? eyeLeft : eyeRight,
    ParamEyeROpen: settings.mirror ? eyeRight : eyeLeft,
    ParamEyeLSmile: clamp(change(settings.mirror ? "squintLeft" : "squintRight") + change("smile") * .65),
    ParamEyeRSmile: clamp(change(settings.mirror ? "squintRight" : "squintLeft") + change("smile") * .65),
    ParamEyeBallX: mirrored * gaze("gazeX"),
    ParamEyeBallY: gaze("gazeY"),
    ParamBrowLY: clamp(change(`brow${browSideL}`) * 1.8, -1, 1),
    ParamBrowRY: clamp(change(`brow${browSideR}`) * 1.8, -1, 1),
    ParamBrowLAngle: browAngle(browSideL),
    ParamBrowRAngle: browAngle(browSideR),
    // A lowered jaw also occurs behind closed lips on M, B, and P.
    ParamMouthOpenY: Math.max(gap, jaw * .88 * clamp(aperture / .025)),
    ParamMouthForm: clamp(spread - round, -1, 1),
    ParamMouthSmileL: smileSide(browSideL),
    ParamMouthSmileR: smileSide(browSideR),
    ParamMouthPucker: clamp(change("pucker") * 1.5, 0, 1),
    ParamCheekPuff: clamp(change("cheekPuff") * 1.5, 0, 1),
  };
}

export function shoulderLift(current, neutral) {
  const displacement = current - neutral;
  return clamp(Math.sign(displacement) * Math.max(0, Math.abs(displacement) - .006) / .060, -1, 1);
}

export function shouldersToPose(sample, center, settings = trackingDefaults) {
  const mirror = settings.mirror ? 1 : -1;
  const turn = mirror * (sample.turn - center.turn);
  const corrected = Math.sign(turn) * Math.max(0, Math.abs(turn) - 2);
  return {
    ParamBodyAngleX: profileAngle(corrected, settings.swivelRange - 2) / 9,
    ParamBodyAngleY: clamp((center.height - sample.height) * 65, -10, 10),
    ParamBodyAngleZ: clamp(mirror * (sample.tilt - center.tilt) * .42, -10, 10),
    ParamShoulderLeft: settings.mirror ? shoulderLift(sample.right, center.right) : shoulderLift(sample.left, center.left),
    ParamShoulderRight: settings.mirror ? shoulderLift(sample.left, center.left) : shoulderLift(sample.right, center.right),
  };
}

// The camera maps chair swivels and head turns onto independent art angles.
// Share excess opposing rotation and a larger chair swivel under a forward head.
export function coupleOpposingTurns(pose) {
  const head = pose.ParamAngleX, torso = pose.ParamBodyAngleX * 9;
  const difference = head - torso, magnitude = Math.abs(difference);
  if (magnitude <= 62 || (head * torso >= 0 && Math.abs(head) >= Math.abs(torso))) return;
  const allowed = 62 + 22 * Math.tanh((magnitude - 62) / 22);
  const excess = Math.sign(difference) * (magnitude - allowed);
  pose.ParamAngleX -= excess * .32;
  pose.ParamBodyAngleX += excess * .68 / 9;
}

export function limitBodyMovement(pose, scale = 1) {
  const strength = clamp(scale);
  for (const id of ["ParamBodyAngleX", "ParamBodyAngleY", "ParamBodyAngleZ",
    "ParamShoulderLeft", "ParamShoulderRight"]) {
    pose[id] *= strength;
  }
}

export function limitHeadMovement(pose, scale = 1) {
  const strength = clamp(scale);
  for (const id of ["ParamAngleX", "ParamAngleY", "ParamAngleZ"]) pose[id] *= strength;
}

export function speechMouth(visible, voice, gain = 1, visualConfidence = 1) {
  const lips = clamp(visible * Math.sqrt(gain));
  const sound = clamp(voice * gain) * .72;
  const assisted = lips + Math.max(0, sound - lips) * .32 * clamp(lips / .20);
  return assisted * visualConfidence + sound * (1 - visualConfidence);
}

const headAngles = ["ParamAngleX", "ParamAngleY", "ParamAngleZ"];

export function bodyFollow() {
  const axes = ["X", "Y", "Z"];
  const offset = [0, 0, 0];
  let time;

  function apply(pose, now, settings = trackingDefaults) {
    const elapsed = time === undefined ? 0 : Math.max(0, now - time);
    time = now;
    const weight = 1 - Math.exp(-elapsed / 115);
    for (const [i, axis] of axes.entries()) {
      const head = headAngles[i];
      const body = `ParamBodyAngle${axis}`;
      const measured = pose[body];
      const target = pose[head] / parameterLimits[head][1] * 10 * settings[`bodyFollowRatio${axis}`];
      offset[i] += (target - offset[i]) * weight;
      // Keep the full range of a measured swivel or lean available.
      pose[body] = measured + offset[i] * (1 - Math.abs(measured) / 10);
    }
  }

  function reset() {
    time = undefined;
    offset.fill(0);
  }
  return { apply, reset };
}

export function headMotion() {
  let previous;
  let sampleTime = 0;
  const velocity = [0, 0, 0];

  function observe(pose, capturedAt) {
    const interval = capturedAt - sampleTime;
    if (previous && interval <= 0) return;
    for (const [i, id] of headAngles.entries()) {
      const change = previous ? pose[id] - previous[id] : 0;
      if (interval < 12 || interval > 185 || Math.abs(change) < .55) velocity[i] = 0;
      else {
        const rate = clamp(change / interval, -.24, .24);
        velocity[i] = rate * velocity[i] < 0 ? 0 : rate * .75 + velocity[i] * .25;
      }
    }
    previous = pose;
    sampleTime = capturedAt;
  }

  function apply(motion, now, receivedAt, bodyHeading = 0) {
    if (!previous) return;
    const age = now - receivedAt;
    const sampleAge = Math.max(0, now - sampleTime);
    // Brief occlusions happen during turns. Hold the last orientation, then ease back to center.
    const hold = trackingWeight(Math.max(age, sampleAge - 120), 300, 420);
    const lead = Math.min(sampleAge, 34) * trackingWeight(sampleAge, 55, 75) * trackingWeight(age, 35, 75);
    for (const [i, id] of headAngles.entries()) {
      const [low, high] = parameterLimits[id];
      motion[id] = clamp(previous[id] + clamp(velocity[i] * lead, -4, 4), low, high) * hold;
    }
    motion.ParamAngleX += bodyHeading * (1 - hold);
  }

  return { observe, apply };
}

function responseTime(id, value, next) {
  if (id === "ParamMouthOpenY") return next >= value ? 8 : 9;
  if (id === "ParamMouthForm") return 13;
  if (id === "ParamEyeLOpen" || id === "ParamEyeROpen") return next < value ? 10 : 19;
  if (id.startsWith("ParamShoulder")) return 65;
  if (id.startsWith("ParamBody")) return 36;
  if (id.startsWith("ParamAngle")) return 16;
  return 23;
}

export function followPose(pose, target, elapsed) {
  for (const [id, value] of Object.entries(pose)) {
    const next = target[id] ?? neutralPose[id];
    const coefficient = 1 - Math.exp(-elapsed / responseTime(id, value, next));
    pose[id] += (next - value) * coefficient;
  }
}

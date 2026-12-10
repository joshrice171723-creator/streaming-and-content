import { turnOffset } from "./registration.mjs";

const clamp = (value, low, high) => Math.max(low, Math.min(high, value));

function smoothstep(low, high, value) {
  const t = clamp((value - low) / (high - low), 0, 1);
  return t * t * (3 - 2 * t);
}

const torsoParts = ["Shirt_and_Waistcoat", "Sleeve_L", "Sleeve_R"];
const mouthParts = ["Neutral_Lips", "Open_Lips_and_Liner", "Mouth_Interior", "Upper_Teeth", "Tongue"];
const neckName = "Neck_and_Chest_Underpaint";
const faceName = "Face_Skin_and_Beard";
const waist = -.56;
const headPivot = .143;
const radians = Math.PI / 180;

// The side plates and the Cubism model share this original art coordinate system.
export const neckRegistration = { x: 668, y: 619, pixelsPerUnit: 1336 };
const neckY = (768 - neckRegistration.y) / neckRegistration.pixelsPerUnit;

export function frontTorso(pose, time) {
  const left = pose.ParamShoulderLeft;
  const right = pose.ParamShoulderRight;
  const yaw = pose.ParamBodyAngleX / 10;
  const bodyMovementScale = clamp(pose.bodyMovementScale ?? 1, 0, 1);
  const breath = (.5 - .5 * Math.cos(time * 2 * Math.PI / 4300)) * bodyMovementScale;
  const lift = (left + right) * .023 + breath * .020;
  const shear = (left - right) * .010 + yaw * .062;
  const height = pose.ParamBodyAngleY * .00228;
  return {
    yaw, breath, lift, shear, height,
    tilt: (left - right) * .040 - pose.ParamBodyAngleZ * .0118,
    width: 1 + breath * .022 - Math.abs(yaw) * .19,
    neckX: (neckY - waist) * shear,
    neckY: (neckY - waist) * lift + height,
  };
}

function center(positions, dimension, points) {
  let sum = 0;
  for (const index of points) sum += positions[index + dimension];
  return sum / points.length;
}

function jawTransform(rest, current, points) {
  const x = center(rest, 0, points);
  const y = center(rest, 1, points);
  const movedX = center(current, 0, points);
  const movedY = center(current, 1, points);
  let dot = 0;
  let cross = 0;
  let length = 0;
  for (const index of points) {
    const dx = rest[index] - x;
    const dy = rest[index + 1] - y;
    const newX = current[index] - movedX;
    const newY = current[index + 1] - movedY;
    dot += dx * newX + dy * newY;
    cross += dx * newY - dy * newX;
    length += dx * dx + dy * dy;
  }
  return { x, y, movedX, movedY, cos: dot / length, sin: cross / length };
}

function middle(positions, dimension) {
  let low = Infinity;
  let high = -Infinity;
  for (let i = dimension; i < positions.length; i += 2) {
    low = Math.min(low, positions[i]);
    high = Math.max(high, positions[i]);
  }
  return (low + high) * .5;
}

function makePart(name, source, eyeLine) {
  const neck = name === neckName;
  const tail = name === "Ponytail";
  const fringe = name.startsWith("Fringe_");
  const hairline = fringe || name === "Crown_and_Hairline";
  const back = tail || name === "Back_Hair_Cap" || name.startsWith("Ear_Skin");
  const chain = name === "Chain";
  const pendant = name === "Pendant";
  const torso = torsoParts.includes(name);
  const collar = name === "Shirt_and_Waistcoat";
  const weights = new Float32Array(source.length / 2);
  const depth = new Float32Array(weights.length);
  const eyeForeshortening = new Float32Array(weights.length);
  const collarWeights = new Float32Array(weights.length);
  const turnLeft = new Float32Array(source.length), turnRight = new Float32Array(source.length);
  const isHead = !(neck || torso || chain || pendant);
  for (let point = 0; point < weights.length; point++) {
    const x = source[point * 2];
    const y = source[point * 2 + 1];
    for (const [angle, offsets] of [[-45, turnLeft], [45, turnRight]]) {
      const [dx, dy] = turnOffset(isHead, 0, angle, 668 + 1336 * x, 768 - 1336 * y);
      offsets[point * 2] = dx / 1336;
      offsets[point * 2 + 1] = -dy / 1336;
    }
    if (neck) {
      collarWeights[point] = smoothstep(.010, .164, y);
    }
    if (tail) weights[point] = 1 - smoothstep(.047, .164, y);
    if (fringe) weights[point] = 1 - smoothstep(.162, .285, y);
    if (chain) weights[point] = 1 - smoothstep(-.049, .079, y);
    if (pendant) weights[point] = 1;
    // Use the same curved surface for the face, its features, hair, and clipping masks.
    const surface = 1 - (x / .178) ** 2 - ((y - .216) / .235) ** 2;
    depth[point] = back ? -.016 : .011 + .087 * smoothstep(0, 1, surface);
    const eyeOffset = y - eyeLine;
    if (!back && !hairline) {
      eyeForeshortening[point] = -.12 * eyeOffset * (1 - smoothstep(.018, .058, Math.abs(eyeOffset)));
    }
  }
  return {
    name, neck, tail, fringe, hairline, torso, collar, weights, depth, eyeForeshortening, collarWeights, turnLeft, turnRight,
    eyeSide: /^(Iris|Pupil|Highlight)_[LR]$/.test(name) ? name.at(-1) : null,
    lowerLidSide: /^Lower_Lid_[LR]$/.test(name) ? name.at(-1) : null,
    browSide: /^Eyebrow_[LR]$/.test(name) ? name.at(-1) : null,
    sleeveSide: /^Sleeve_[LR]$/.test(name) ? name.at(-1) : null,
    jewelry: chain || pendant,
    mouth: mouthParts.includes(name),
    rest: source.slice(),
    positions: new Float32Array(source.length),
  };
}

export function createDeformer(core) {
  const vertices = core.getDrawableVertices.bind(core);
  const hasChanged = core.getDrawableDynamicFlagVertexPositionsDidChange.bind(core);
  const opacity = core.getDrawableOpacity.bind(core);
  const eyeLine = .5 * (middle(vertices(core.getDrawableIndex("Sclera_L")), 1) +
    middle(vertices(core.getDrawableIndex("Sclera_R")), 1));
  const parts = Array.from({ length: core.getDrawableCount() }, (_, index) =>
    makePart(core.getDrawableId(index), vertices(index), eyeLine));
  const face = core.getDrawableIndex(faceName);
  const mouth = core.getDrawableIndex("Mouth_Interior");
  const faceRest = parts[face].rest;
  const jawPoints = [];
  for (let i = 0; i < faceRest.length; i += 2) {
    if (faceRest[i + 1] < .133) jawPoints.push(i);
  }

  let drawing = false;
  let drawGroup;
  let openOpacity = 0;
  let teethOpacity = 1;
  let previousTime;
  let hairYaw = 0;
  let hairNod = 0;
  let hairRoll = 0;
  let pendantAngle = 0;
  let pendantSpeed = 0;
  let frontOpacity = { head: 1, body: 1, headShift: 0, mountX: 0, mountY: 0, neckX: 0, neckY: 0, neckTilt: 0 };

  // Use the same posed geometry for each part and its clipping mask.
  // Keep the Cubism buffers intact for the next SDK update.
  core.getDrawableVertices = (index) => drawing ? parts[index].positions : vertices(index);
  core.getDrawableDynamicFlagVertexPositionsDidChange = (index) => drawing || hasChanged(index);
  core.getDrawableOpacity = (index) => {
    if (!drawing) return opacity(index);
    const part = parts[index];
    const group = part.torso || part.neck || part.jewelry ? "body" : "head";
    const visibility = drawGroup ? Number(drawGroup === group) : frontOpacity[group];
    const animationOpacity = part.mouth
      ? part.name === "Neutral_Lips" ? 1 - openOpacity : part.name === "Upper_Teeth" ? openOpacity * teethOpacity : openOpacity
      : opacity(index);
    return visibility * animationOpacity;
  };

  let lastPose, lastTime, lastFront;
  function render(pose, time, draw, front = frontOpacity, group) {
    function submit() {
      drawing = true;
      drawGroup = group;
      try { draw(); } finally { drawing = false; drawGroup = undefined; }
    }
    if (pose === lastPose && time === lastTime && front === lastFront) { submit(); return; }
    lastPose = pose; lastTime = time; lastFront = front;
    frontOpacity = front;
    const elapsed = previousTime === undefined ? 0 : clamp(time - previousTime, 0, 85);
    previousTime = time;
    if (front.head === 0 && front.body === 0) return;
    const frontYaw = clamp(pose.ParamAngleX, -30, 30);
    const yaw = frontYaw / 30;
    const nod = pose.ParamAngleY / 30;
    const roll = pose.ParamAngleZ / 30;
    const left = pose.ParamShoulderLeft;
    const right = pose.ParamShoulderRight;
    const { yaw: bodyYaw, breath, tilt: shoulderTilt, lift: shoulderLift,
      shear: torsoShear, width: torsoWidth, height: bodyLift } = frontTorso(pose, time);
    const ppu = neckRegistration.pixelsPerUnit;
    const sideWeight = 1 - front.head;
    const turnSide = Math.sign(frontYaw);
    const headX = torsoShear * (headPivot - waist) + yaw * .004 + ((front.mountX ?? 0) + (front.headShift ?? 0)) / ppu;
    const upward = Math.max(0, nod);
    const headY = shoulderLift * (headPivot - waist) + bodyLift - (front.mountY ?? 0) / ppu - .006 * upward;
    const pitchDetail = (1 - Math.abs(yaw)) * Math.abs(nod);
    const profileNeckX = clamp((front.neckX ?? 0) / ppu, -.026, .026);
    const profileNeckY = clamp(-(front.neckY ?? 0) / ppu, -.021, .021);
    const profileNeckTilt = clamp(-(front.neckTilt ?? 0), -.38, .38);
    const turn = frontYaw * radians * .55;
    const pitch = pose.ParamAngleY * radians;
    // The exported rig supplies about 40 percent of the requested screen tilt.
    const extraRoll = -pose.ParamAngleZ * radians * .60;
    const ct = Math.cos(turn), st = Math.sin(turn);
    const cp = Math.cos(pitch), sp = Math.sin(pitch);
    const cr = Math.cos(extraRoll), sr = Math.sin(extraRoll);
    const hairFollow = 1 - Math.exp(-elapsed / 126);
    hairYaw += (yaw - hairYaw) * hairFollow;
    hairNod += (nod - hairNod) * hairFollow;
    hairRoll += (roll - hairRoll) * hairFollow;
    const hairSide = clamp((hairYaw - yaw) * .84 + (hairRoll - roll) * .37, -1, 1);
    const hairLift = clamp((hairNod - nod) * .76 + (hairRoll - roll) * .26, -1, 1);
    // The chain hangs from the collar. The free end lags on a turn and settles under gravity.
    const swingTarget = .15 * roll + .09 * yaw + .08 * (left - right) - .15 * bodyYaw +
      .26 * (hairYaw - yaw) + .22 * (hairRoll - roll);
    for (let remaining = elapsed / 1000; remaining > 0; remaining -= 1 / 120) {
      const step = Math.min(remaining, 1 / 120);
      pendantSpeed += ((swingTarget - pendantAngle) * 145 - pendantSpeed * 13) * step;
      pendantAngle += pendantSpeed * step;
    }
    const bodyMovementScale = clamp(pose.bodyMovementScale ?? 1, 0, 1);
    const swing = clamp(pendantAngle, -.36, .36) * bodyMovementScale;
    const swingCos = Math.cos(swing), swingSin = Math.sin(swing);
    const pendantLift = (.010 * hairNod + .004 * (left + right)) * bodyMovementScale;
    const mouthX = middle(vertices(mouth), 0);
    const mouthY = middle(vertices(mouth), 1);
    const mouthForm = pose.ParamMouthForm ?? 0;
    const pucker = pose.ParamMouthPucker ?? 0;
    const smileL = pose.ParamMouthSmileL ?? 0;
    const smileR = pose.ParamMouthSmileR ?? 0;
    const mouthWidth = (1 + mouthForm * (mouthForm < 0 ? .45 : .25)) * (1 - pucker * .26);
    const mouthHeight = 1.12 - mouthForm * .26 + pucker * .12;
    teethOpacity = (1 - .67 * Math.max(0, -mouthForm)) * (1 - pucker * .55);
    openOpacity = smoothstep(.025, .23, pose.ParamMouthOpenY);
    const headTurn = front.headTurn ?? 0, bodyTurn = front.bodyTurn ?? 0;
    const headShape = Math.abs(headTurn), bodyShape = Math.abs(bodyTurn);

    // Pose the head first so the throat follows the jaw that will actually be drawn.
    for (let index = 0; front.head > 0 && index < parts.length; index++) {
      const part = parts[index];
      if (part.torso || part.neck || part.jewelry) continue;
      const source = vertices(index);
      const registration = headTurn < 0 ? part.turnLeft : part.turnRight;
      const brow = part.browSide ? (part.browSide === "L" ? pose.ParamBrowLY : pose.ParamBrowRY) ?? 0 : 0;
      const browAngle = part.browSide ? (part.browSide === "L" ? pose.ParamBrowLAngle : pose.ParamBrowRAngle) ?? 0 : 0;
      const lidSmile = part.lowerLidSide ? (pose[`ParamEye${part.lowerLidSide}Smile`] ?? 0) : 0;
      // Keep vertical gaze inside the narrow eye opening, including during a nod.
      const eyeOpen = part.eyeSide ? pose[`ParamEye${part.eyeSide}Open`] *
        (1 - .38 * pose[`ParamEye${part.eyeSide}Smile`]) : 0;
      const eyeGazeCorrection = .0042 * pose.ParamEyeBallY * eyeOpen;
      for (let i = 0; i < source.length; i += 2) {
        const rawX = source[i], rawY = source[i + 1];
        let x = part.mouth ? mouthX + (rawX - mouthX) * mouthWidth : rawX;
        let y = (part.mouth ? mouthY + (rawY - mouthY) * mouthHeight : rawY) - eyeGazeCorrection;
        if (part.mouth) {
          // Independent left (x > mouthX) and right (x < mouthX) mouth corner smile / smirk curve
          const relX = (rawX - mouthX) / .062;
          const cornerWeight = clamp(Math.abs(relX), 0, 1.15) ** 1.35;
          const sideSmile = relX >= 0 ? smileL : smileR;
          y += cornerWeight * sideSmile * .011;
        }
        if (lidSmile > 0) {
          const lidMid = part.lowerLidSide === "L" ? .052 : -.052;
          const arch = Math.max(0, 1 - ((rawX - lidMid) / .048) ** 2);
          y += lidSmile * arch * .0055;
        }
        let browOffset = brow * .016;
        if (part.browSide && (browAngle !== 0 || brow !== 0)) {
          // Inner brow near x=0, outer brow near |x|=0.105: positive angle raises inner brow, negative furrows inward
          const outward = clamp(Math.abs(rawX) / .105, 0, 1);
          const arch = Math.sin(outward * Math.PI);
          browOffset += browAngle * (.5 - outward) * .018 + Math.max(0, brow) * arch * .005;
        }
        const z = part.depth[i / 2];
        const regScale = headShape * .45;
        const turnedX = ct * x + st * z + regScale * registration[i];
        const pitchedY = cp * (y - headPivot) + sp * (ct * z - st * x) +
          pitchDetail * part.eyeForeshortening[i / 2] + regScale * registration[i + 1];
        let nextX = headX + cr * turnedX - sr * pitchedY;
        let nextY = headPivot + headY + sr * turnedX + cr * pitchedY + browOffset;
        if (part.tail || part.fringe) {
          const weight = part.weights[i / 2];
          nextX += weight * (hairSide * (part.tail ? .034 : .011) + breath * .0013);
          nextY += weight * hairLift * (part.tail ? .015 : .006);
        }
        if (part.tail) nextY += upward * (.015 + .010 * (1 - part.weights[i / 2]));
        if (part.hairline) nextY += upward * .010 * (1 - .30 * smoothstep(0, .14, Math.abs(x)));
        part.positions[i] = nextX;
        part.positions[i + 1] = nextY;
      }
    }

    const jaw = front.head > 0 && front.body > 0 ? jawTransform(faceRest, parts[face].positions, jawPoints) : null;
    for (let index = 0; front.body > 0 && index < parts.length; index++) {
      const part = parts[index];
      if (!part.torso && !part.neck && !part.jewelry) continue;
      const source = part.neck ? part.rest : vertices(index);
      const registration = bodyTurn < 0 ? part.turnLeft : part.turnRight;
      for (let i = 0; i < source.length; i += 2) {
        let x = part.rest[i] + (source[i] - part.rest[i]) * bodyMovementScale;
        let y = part.rest[i + 1] + (source[i + 1] - part.rest[i + 1]) * bodyMovementScale;
        const weight = part.weights[i / 2];
        if (part.jewelry && weight > 0) {
          const dx = x - .004, dy = y - .079;
          x += weight * ((swingCos - 1) * dx - swingSin * dy);
          y += weight * (swingSin * dx + (swingCos - 1) * dy + pendantLift);
        }
        const taper = part.neck ? smoothstep(.042, .104, y) * (1 - smoothstep(.121, .171, y)) : 0;
        let nextX = x * torsoWidth + (y - waist) * torsoShear;
        let nextY = y + (y - waist) * shoulderLift + x * shoulderTilt + bodyLift;
        // Independent outer-shoulder & sleeve shrug articulation welded seamlessly at the waistcoat armhole
        if (part.sleeveSide || part.collar) {
          const sideShrug = (x >= 0 ? left : right) * bodyMovementScale;
          const outerWeight = smoothstep(.175, .360, Math.abs(x)) * smoothstep(-.42, -.02, y);
          nextY += sideShrug * outerWeight * .026;
          nextX -= Math.sign(x) * sideShrug * outerWeight * .006;
        }
        const collarWeight = part.collarWeights[i / 2] * (part.neck ? 1 : bodyMovementScale);
        if (collarWeight > 0) {
          if (jaw && part.neck) {
            // Keep the neck column upright and natural; gently translate upper throat behind the jaw without twisting or taffy-stretching
            const shiftX = clamp(jaw.movedX - jaw.x, -.028, .028);
            const shiftY = clamp(jaw.movedY - jaw.y, -.016, .014);
            const frontWeight = collarWeight * .48 * front.head;
            nextX += shiftX * frontWeight;
            nextY += shiftY * frontWeight;
          }
          if (part.neck && sideWeight > 0) {
            nextX += sideWeight * collarWeight * (.82 * profileNeckX - x * (.13 + .05 * Math.abs(nod)));
            const center = 1 - smoothstep(.037, .115, Math.abs(x));
            const slope = clamp(x * profileNeckTilt * .62, -.017, .017);
            const rise = (.013 + .80 * profileNeckY) * (.17 + .83 * center);
            nextY += sideWeight * collarWeight * (rise + slope * (.35 + .65 * center));
            const nape = smoothstep(.027, .115, -x * turnSide) * smoothstep(.052, .164, y);
            nextX += sideWeight * nape * turnSide * .022;
            nextY -= sideWeight * nape * .016;
          }
        }
        if (part.collar && sideWeight > 0) {
          // Hide the inner rim under the neck when a profile exposes the front collar's top edge.
          const rim = smoothstep(.110, .170, y) * (1 - smoothstep(.093, .145, Math.abs(x)));
          nextX -= sideWeight * rim * x * .21;
          nextY -= sideWeight * rim * .029;
        }
        nextX -= x * .097 * upward * taper;
        nextY += .007 * upward * taper * (1 - smoothstep(.025, .094, Math.abs(x)));
        part.positions[i] = nextX + bodyShape * registration[i];
        part.positions[i + 1] = nextY + bodyShape * registration[i + 1];
      }
    }

    submit();
  }

  return { render };
}

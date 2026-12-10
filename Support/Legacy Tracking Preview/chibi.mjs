const query = new URLSearchParams(location.search);
const output = query.has("output") || query.get("stream") === "1";
const staticPose = query.has("pose");
if (output) document.documentElement.dataset.output = "";
if (query.has("chroma")) document.documentElement.dataset.chroma = "";

const stage = document.getElementById("stage");
const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
const lerp = (a, b, t) => a + (b - a) * t;
const centered = (value, margin) => Math.sign(value) * Math.max(0, Math.abs(value) - margin);
const rad = Math.PI / 180;

let target = {
  ParamAngleX: 0, ParamAngleY: 0, ParamAngleZ: 0,
  ParamBodyAngleX: 0, ParamBodyAngleY: 0, ParamBodyAngleZ: 0,
  ParamShoulderLeft: 0, ParamShoulderRight: 0,
  ParamEyeLOpen: 1, ParamEyeROpen: 1, ParamEyeLSmile: 0, ParamEyeRSmile: 0,
  ParamEyeBallX: 0, ParamEyeBallY: 0,
  ParamBrowLY: 0, ParamBrowRY: 0, ParamBrowLAngle: 0, ParamBrowRAngle: 0,
  ParamMouthOpenY: 0, ParamMouthForm: 0, ParamMouthSmileL: 0, ParamMouthSmileR: 0,
  ParamMouthPucker: 0, ParamCheekPuff: 0,
};
let expression = null;
let viewerVersion = null;
let lastMotionAt = 0;

if (staticPose) {
  try {
    Object.assign(target, JSON.parse(query.get("pose")));
    lastMotionAt = Infinity;
  } catch { /* ignore invalid test pose */ }
}

function stepSpring(pos, vel, goal, k, d, dt) {
  const nv = vel + ((goal - pos) * k - vel * d) * dt;
  return [pos + nv * dt, nv];
}

function settleGaze(axis, input, dt, held) {
  if (held) {
    axis.direction = 0;
    axis.seconds = 0;
    return axis.value;
  }
  const measured = centered(clamp(input, -1, 1), 0.20) / 0.80;
  const change = measured - axis.target;
  const direction = Math.sign(centered(change, 0.12));
  axis.seconds = direction && direction === axis.direction ? axis.seconds + dt : 0;
  axis.direction = direction;
  if (axis.seconds >= 0.085) axis.target = measured;
  if (measured === 0 && Math.abs(axis.target) <= 0.12) axis.target = 0;
  const speed = Math.abs(axis.target - axis.value) > 0.35 ? 11 : 7;
  axis.value += (axis.target - axis.value) * (1 - Math.exp(-dt * speed));
  return axis.value;
}

function loadTex(PIXI, url) {
  return new Promise((resolve, reject) => {
    const tex = PIXI.Texture.from(url);
    if (tex.baseTexture.valid) resolve(tex);
    else {
      tex.baseTexture.once("loaded", () => resolve(tex));
      tex.baseTexture.once("error", reject);
    }
  });
}

// Build a sub-rectangle SimpleMesh from a 512x512 texture
function createGridMesh(PIXI, tex, rect, cols, rows) {
  const [rx, ry, rw, rh] = rect;
  const W = tex.baseTexture.realWidth || 512;
  const H = tex.baseTexture.realHeight || 512;
  const stride = cols + 1;
  const count = stride * (rows + 1);
  const rest = new Float32Array(count * 2);
  const verts = new Float32Array(count * 2);
  const uvs = new Float32Array(count * 2);
  const indices = new Uint16Array(cols * rows * 6);

  let ptr = 0;
  for (let r = 0; r <= rows; r++) {
    const v = r / rows;
    const py = ry + v * rh;
    for (let c = 0; c <= cols; c++) {
      const u = c / cols;
      const px = rx + u * rw;
      const idx = (r * stride + c) * 2;
      rest[idx] = verts[idx] = px;
      rest[idx + 1] = verts[idx + 1] = py;
      uvs[idx] = px / W;
      uvs[idx + 1] = py / H;
      if (r < rows && c < cols) {
        const tl = r * stride + c;
        indices[ptr++] = tl;
        indices[ptr++] = tl + 1;
        indices[ptr++] = tl + stride;
        indices[ptr++] = tl + 1;
        indices[ptr++] = tl + stride + 1;
        indices[ptr++] = tl + stride;
      }
    }
  }
  const mesh = new PIXI.SimpleMesh(tex, verts, uvs, indices);
  return { mesh, rest, verts, uvs, cols, rows, rect };
}

async function main() {
  const PIXI = window.PIXI;
  const app = new PIXI.Application({
    width: 512,
    height: 512,
    antialias: true,
    backgroundAlpha: 0,
    resolution: 1,
    powerPreference: "high-performance",
    preserveDrawingBuffer: staticPose,
  });
  app.ticker.maxFPS = output ? (window.obsstudio ? 0 : 30) : 30;
  app.stage.interactiveChildren = false;
  stage.append(app.view);

  if (output && window.obsstudio) {
    window.obsstudio.onVisibilityChange = visible => {
      if (visible) app.start();
      else app.stop();
    };
  }

  const manifest = await fetch("/chibi/manifest.json", { cache: "no-store" }).then(r => r.json());
  const rev = manifest.revision || Date.now();
  const texNames = [
    "torso", "arm-l", "arm-r", "ear-l", "ponytail", "head-base",
    "eye-open-l", "eye-open-r", "eye-blink-l", "eye-blink-r", "eye-happy-l", "eye-happy-r",
    "brow-l", "brow-r", "mouth-closed", "mouth-talk", "mouth-laugh", "idle",
  ];
  const tex = Object.fromEntries(
    await Promise.all(texNames.map(async n => [n, await loadTex(PIXI, `/chibi/${n}.png?v=${rev}`)])),
  );

  // 1. Floating warm ember sparks behind Chibi Boromar
  const sparkLayer = new PIXI.Container();
  app.stage.addChild(sparkLayer);
  const sparks = Array.from({ length: 7 }, (_, i) => {
    const g = new PIXI.Graphics();
    const r = 2.2 + (i % 3) * 0.9;
    g.beginFill(0xffae38, 0.45);
    g.drawCircle(0, 0, r * 2.1);
    g.endFill();
    g.beginFill(0xfff2be, 0.85);
    g.drawCircle(0, 0, r * 0.9);
    g.endFill();
    sparkLayer.addChild(g);
    return {
      g,
      x: 110 + (i * 43) % 290,
      y: 110 + (i * 61) % 340,
      vy: 16 + (i % 4) * 6,
      phase: i * 1.15,
    };
  });

  // 2. Main articulated Chibi Root
  const root = new PIXI.Container();
  app.stage.addChild(root);

  const bodyGroup = new PIXI.Container();
  root.addChild(bodyGroup);

  // Articulated Left & Right Chibi Arms (behind waistcoat armholes)
  const [armLX, armLY] = manifest.armLJoint;
  const [armRX, armRY] = manifest.armRJoint;
  const armLSprite = new PIXI.Sprite(tex["arm-l"]);
  armLSprite.pivot.set(armLX, armLY);
  armLSprite.position.set(armLX, armLY);

  const armRSprite = new PIXI.Sprite(tex["arm-r"]);
  armRSprite.pivot.set(armRX, armRY);
  armRSprite.position.set(armRX, armRY);
  bodyGroup.addChild(armLSprite, armRSprite);

  // The arm images include stray beard fragments above the shoulder line.
  for (const arm of [armLSprite, armRSprite]) {
    const mask = new PIXI.Graphics();
    mask.beginFill(0xffffff).drawRect(0, 315, 512, 197).endFill();
    arm.addChild(mask);
    arm.mask = mask;
  }

  // 3D Deformable Chibi Torso Mesh
  const [torsoX, , torsoWidth] = manifest.torsoRect;
  const torsoGrid = createGridMesh(PIXI, tex.torso, [torsoX, 315, torsoWidth, 167], 18, 16);
  bodyGroup.addChild(torsoGrid.mesh);

  // Glowing Chest Pendant Aura
  const [pendBaseX, pendBaseY] = manifest.pendant;
  const pendantGlow = new PIXI.Graphics();
  pendantGlow.beginFill(0xff941a, 0.28);
  pendantGlow.drawCircle(0, 0, 15);
  pendantGlow.endFill();
  pendantGlow.beginFill(0xffe694, 0.45);
  pendantGlow.drawCircle(0, 0, 7);
  pendantGlow.endFill();
  pendantGlow.blendMode = PIXI.BLEND_MODES.ADD;
  bodyGroup.addChild(pendantGlow);


  // 3. Articulated Chibi Head Group (anchored cleanly at neckPivot!)
  const [neckX, neckY] = manifest.neckPivot;
  const headGroup = new PIXI.Container();
  headGroup.pivot.set(neckX, neckY);
  headGroup.position.set(neckX, neckY);
  bodyGroup.addChild(headGroup);

  // Back ponytail with a mask for the detached pixels below its tip.
  const [ponyX, ponyY] = manifest.ponyAnchor;
  const ponySprite = new PIXI.Sprite(tex.ponytail);
  ponySprite.pivot.set(ponyX, ponyY);
  ponySprite.position.set(ponyX, ponyY);
  const ponyMask = new PIXI.Graphics();
  ponyMask.beginFill(0xffffff).drawPolygon([320, 250, 390, 250, 390, 340, 354, 340, 354, 324, 320, 324]).endFill();
  ponySprite.addChild(ponyMask);
  ponySprite.mask = ponyMask;


  // Keep both ears behind the cheeks.
  const [earLX, earLY] = manifest.earLAnchor;
  const [earRX, earRY] = manifest.earRAnchor;
  const earLSprite = new PIXI.Sprite(tex["ear-l"]);
  earLSprite.pivot.set(earLX, earLY);
  earLSprite.position.set(earLX, earLY);

  const earRSprite = new PIXI.Sprite(tex.idle);
  earRSprite.pivot.set(earRX, earRY);
  earRSprite.position.set(earRX, earRY);
  const earRMask = new PIXI.Graphics();
  earRMask.beginFill(0xffffff).drawEllipse(355, 236, 22, 30).endFill();
  earRSprite.addChild(earRMask);
  earRSprite.mask = earRMask;


  // Compose the face, ears, and hair before applying the head projection.
  const headRT = PIXI.RenderTexture.create({ width: 512, height: 512 });
  const headCompose = new PIXI.Container();
  headCompose.addChild(ponySprite, earLSprite, earRSprite);

  const headBaseSprite = new PIXI.Sprite(tex["head-base"]);
  headCompose.addChild(headBaseSprite);

  // Use the intact painted forehead. The extracted underpaint has rectangular edges.
  const forehead = createGridMesh(PIXI, tex.idle, [88, 34, 336, 178], 42, 24);
  headCompose.addChild(forehead.mesh);

  function makeEyeRig(side, [cx, cy, width, height]) {
    const top = cy - height / 2 - 3;
    const bottom = cy + height / 2 + 4;
    const open = createGridMesh(PIXI, tex["eye-open-" + side],
      [cx - width / 2 - 2, top, width + 4, bottom - top], 24, 24);
    const blink = new PIXI.Sprite(tex["eye-blink-" + side]);
    const happy = new PIXI.Sprite(tex["eye-happy-" + side]);
    headCompose.addChild(open.mesh, blink, happy);
    return { open, blink, happy, cx, cy, width, top, bottom, aperture: 1, holdUntil: 0, wasClosed: false };
  }

  const eyeLRig = makeEyeRig("l", manifest.eyeL);
  const eyeRRig = makeEyeRig("r", manifest.eyeR);

  // Separate Left & Right Painted Chibi Eyebrows (curved 8x2 WebGL meshes for independent lift + tilt + arch!)
  const browLGrid = createGridMesh(PIXI, tex["brow-l"], manifest.browLRect, 8, 2);
  const browRGrid = createGridMesh(PIXI, tex["brow-r"], manifest.browRRect, 8, 2);
  headCompose.addChild(browLGrid.mesh, browRGrid.mesh);
  browLGrid.mesh.visible = false;
  browRGrid.mesh.visible = false;

  // Painted Chibi Mouth Meshes (closed smile/smirk + open talking + wide laugh!)
  const mouthClosedGrid = createGridMesh(PIXI, tex["mouth-closed"], manifest.mouthRect, 8, 4);
  const mouthTalkGrid = createGridMesh(PIXI, tex["mouth-talk"], manifest.mouthRect, 8, 4);
  const mouthLaughGrid = createGridMesh(PIXI, tex["mouth-laugh"], manifest.mouthRect, 8, 4);
  headCompose.addChild(mouthClosedGrid.mesh, mouthTalkGrid.mesh, mouthLaughGrid.mesh);

  // Include the ponytail tip in the same projection as its root and the ears.
  const [headX, headY, headWidth, headHeight] = manifest.headRect;
  const headGrid = createGridMesh(PIXI, headRT, [headX, headY, headWidth, headHeight + 24], 28, 30);
  headGroup.addChild(headGrid.mesh);

  // Connect live tracking & studio SSE streams
  if (!staticPose) {
    fetch("/studio", { cache: "no-store" }).then(r => r.json()).then(st => {
      viewerVersion = st.viewerVersion;
      expression = st.expression ?? null;
    }).catch(() => {});

    const motion = new EventSource("/motion/live");
    motion.onmessage = e => {
      const data = JSON.parse(e.data);
      if (data && typeof data === "object") {
        target = { ...target, ...data,
          ParamChibiGazeX: data.ParamChibiGazeX,
          ParamChibiGazeY: data.ParamChibiGazeY };
        lastMotionAt = performance.now();
      }
    };
    motion.onerror = () => { target = { ...target, ParamMouthOpenY: 0 }; };

    const studio = new EventSource("/studio/live");
    studio.onmessage = e => {
      const data = JSON.parse(e.data);
      if (data?.viewerVersion && viewerVersion && data.viewerVersion !== viewerVersion) {
        location.reload();
        return;
      }
      viewerVersion = data?.viewerVersion ?? viewerVersion;
      if (data && data.expression !== undefined) expression = data.expression;
    };
  }

  // Spring physics state
  const s = {
    yaw: 0, yawV: 0, pitch: 0, pitchV: 0, roll: 0, rollV: 0,
    bodyYaw: 0, bodyYawV: 0, bodyPitch: 0, bodyPitchV: 0, bodyRoll: 0, bodyRollV: 0,
    shL: 0, shLV: 0, shR: 0, shRV: 0,
    ponyX: 0, ponyXV: 0, pendX: 0, pendXV: 0,
    gazeX: 0, gazeY: 0,
    browLY: 0, browRY: 0, browLA: 0, browRA: 0,
    mouthOpen: 0, mouthForm: 0, smileL: 0, smileR: 0, pucker: 0,
    bounce: 0, bounceV: 0,
  };
  const gazeAxes = Array.from({ length: 2 }, () => ({ value: 0, target: 0, direction: 0, seconds: 0 }));
  let gazeHoldUntil = 0;
  let mouthTalking = false;
  let nextBlink = performance.now() + 3200, blinkUntil = 0;
  let lastNow = performance.now();

  const [faceCX, faceCY] = manifest.faceCenter;
  const faceR = manifest.faceRadius;
  const skullR = manifest.skullRadius;
  const torsoCX = 256;
  const torsoR = manifest.torsoRadius || 135;

  // Volume-preserving 3D Chibi Head projection:
  // Interior facial features swing wide across the 3D face dome (for clear 3-monitor head turns!),
  // while the outer hair/skull silhouette stays round, full, and adorable!
  function projectHead3D(x, y, yawRad, pitchRad, extraZ = 0, jawDrop = 0) {
    const dx = x - faceCX;
    const dy = y - faceCY;
    const normR = Math.hypot(dx / (faceR * 1.08), dy / (faceR * 1.15));
    const domeWeight = Math.exp(-Math.pow(Math.max(0, normR - 0.55) / 0.62, 2));

    // Spherical face dome Z depth
    const faceTheta = Math.asin(clamp(dx / skullR, -0.94, 0.94));
    const zDome = (Math.cos(faceTheta) * skullR - skullR * 0.72) * (0.42 + 0.68 * domeWeight) + extraZ;
    const xSphere = Math.sin(faceTheta) * skullR * Math.cos(yawRad) + zDome * Math.sin(yawRad);

    // Preserve full round chibi hair/head width at outer silhouette while shifting interior features strongly!
    const xOut = faceCX + lerp(dx + Math.sin(yawRad) * 15, xSphere, 0.42 + 0.54 * domeWeight);
    const zRot = -Math.sin(faceTheta) * skullR * Math.sin(yawRad) + zDome * Math.cos(yawRad);
    let yOut = faceCY + dy * Math.cos(pitchRad * 0.85) - zRot * Math.sin(pitchRad) * 0.42;

    // Smooth lower-jaw drop synced to speech
    if (jawDrop > 0 && y > manifest.mouthCenter[1] - 4) {
      const jawW = clamp((y - (manifest.mouthCenter[1] - 4)) / 36, 0, 1) * Math.exp(-Math.pow(dx / (faceR * 0.62), 2));
      yOut += jawDrop * jawW;
    }
    return [xOut, yOut];
  }

  function projectTorsoX(x, bodyYawRad) {
    const dx = x - torsoCX;
    const theta = Math.asin(clamp(dx / torsoR, -0.92, 0.92));
    const z0 = Math.cos(theta) * torsoR - torsoR * 0.74;
    const xCyl = Math.sin(theta) * torsoR * Math.cos(bodyYawRad) + z0 * Math.sin(bodyYawRad);
    return torsoCX + lerp(dx + Math.sin(bodyYawRad) * 9, xCyl, 0.68);
  }

  function updateBrowMesh(grid, box, lift, angle, isRight) {
    const [cx] = box;
    const halfW = Math.max(18, box[2] * 0.42);
    const dir = isRight ? 1 : -1;
    const { rest, verts } = grid;
    for (let i = 0; i < rest.length; i += 2) {
      const rx = rest[i], ry = rest[i + 1];
      const rel = clamp((rx - cx) / halfW, -1.2, 1.2); // negative = left, positive = right
      const outward = rel * dir; // -1 = inner brow, +1 = outer tail
      const arch = (1 - Math.min(1, rel * rel)) * (lift * 3.2 + Math.max(0, angle) * 2.2);
      const tiltY = -angle * outward * 5.2;
      verts[i] = rx + angle * dir * -1.2;
      verts[i + 1] = ry - lift * 8.5 + tiltY - arch;
    }
  }

  function updateMouthMesh(grid, center, openScaleY, widthScale, smileL, smileR) {
    const [mcx, mcy] = center;
    const halfW = Math.max(16, manifest.mouthRect[2] * 0.36);
    const { rest, verts } = grid;
    for (let i = 0; i < rest.length; i += 2) {
      const rx = rest[i], ry = rest[i + 1];
      const dx = rx - mcx;
      const dy = ry - mcy;
      const relX = clamp(dx / halfW, -1.2, 1.2);
      const sideSmile = relX < 0 ? smileL : smileR;
      const cornerCurve = Math.pow(Math.abs(relX), 1.35) * (-sideSmile * 5.2);
      verts[i] = mcx + dx * widthScale;
      verts[i + 1] = mcy + dy * openScaleY + cornerCurve + (dy > 0 ? Math.max(0, openScaleY - 1) * 2.2 : 0);
    }
  }

  function tick() {
    const now = performance.now();
    const dt = staticPose ? 0.016 : clamp((now - lastNow) / 1000, 0.001, 0.05);
    lastNow = now;

    // Expression hotkeys
    let eBL = 0, eBR = 0, eBLA = 0, eBRA = 0, eSL = 0, eSR = 0, eEye = 0, eOpen = 0;
    if (expression === "laugh") { eEye = 0.95; eSL = eSR = 0.9; eBL = eBR = 0.35; eOpen = 0.55; }
    else if (expression === "frustration") { eBL = eBR = -0.75; eBLA = eBRA = -0.85; eSL = eSR = -0.45; }
    else if (expression === "surprise") { eBL = eBR = 0.92; eBLA = eBRA = 0.35; eOpen = 0.6; }
    else if (expression === "concentration") { eBL = -0.45; eBR = -0.35; eBLA = -0.55; eBRA = -0.45; eEye = 0.25; }

    // Wide, responsive 3-monitor head & body turn targets!
    const rawYaw = centered(target.ParamAngleX || 0, 8);
    const gYaw = 38 * Math.tanh(rawYaw / 34);
    const gPitch = clamp((target.ParamAngleY || 0) * 0.95, -22, 22);
    const gRoll = clamp(centered(target.ParamAngleZ || 0, 2.5) * 0.95, -22, 22);

    const gBYaw = clamp((target.ParamBodyAngleX || 0) * 1.9 + gYaw * 0.28, -22, 22);
    const gBPitch = clamp((target.ParamBodyAngleY || 0) * 1.15 + gPitch * 0.16, -12, 12);
    const gBRoll = clamp((target.ParamBodyAngleZ || 0) * 1.1 + gRoll * 0.22, -12, 12);
    const gShL = clamp(target.ParamShoulderLeft || 0, -1, 1);
    const gShR = clamp(target.ParamShoulderRight || 0, -1, 1);

    if (staticPose) {
      Object.assign(s, {
        yaw: gYaw, pitch: gPitch, roll: gRoll,
        bodyYaw: gBYaw, bodyPitch: gBPitch, bodyRoll: gBRoll,
        shL: gShL, shR: gShR,
        ponyX: -gYaw * 0.8 - gRoll * 0.4,
        pendX: -gBRoll * 0.6 - gBYaw * 0.25,
      });
    } else {
      [s.yaw, s.yawV] = stepSpring(s.yaw, s.yawV, gYaw, 230, 21, dt);
      [s.pitch, s.pitchV] = stepSpring(s.pitch, s.pitchV, gPitch, 220, 20, dt);
      [s.roll, s.rollV] = stepSpring(s.roll, s.rollV, gRoll, 200, 19, dt);
      [s.bodyYaw, s.bodyYawV] = stepSpring(s.bodyYaw, s.bodyYawV, gBYaw, 145, 17, dt);
      [s.bodyPitch, s.bodyPitchV] = stepSpring(s.bodyPitch, s.bodyPitchV, gBPitch, 145, 17, dt);
      [s.bodyRoll, s.bodyRollV] = stepSpring(s.bodyRoll, s.bodyRollV, gBRoll, 140, 16, dt);
      [s.shL, s.shLV] = stepSpring(s.shL, s.shLV, gShL, 180, 18, dt);
      [s.shR, s.shRV] = stepSpring(s.shR, s.shRV, gShR, 180, 18, dt);
      [s.ponyX, s.ponyXV] = stepSpring(s.ponyX, s.ponyXV, -s.yaw * 0.82 - s.roll * 0.45, 95, 10, dt);
      [s.pendX, s.pendXV] = stepSpring(s.pendX, s.pendXV, -s.bodyRoll * 0.7 - s.bodyYaw * 0.3, 110, 9.5, dt);
    }

    const fFast = staticPose ? 1 : 1 - Math.exp(-dt * 36);
    const fClose = staticPose ? 1 : 1 - Math.exp(-dt * 50);

    // Use idle blinks only when live tracking is unavailable.
    if (!staticPose && now - lastMotionAt > 1500 && now >= nextBlink) {
      blinkUntil = now + 145;
      nextBlink = now + 3100 + Math.random() * 2500;
    }
    const trackingIdle = !staticPose && now - lastMotionAt > 1500;

    const eyeL = trackingIdle ? Number(now >= blinkUntil) : clamp(target.ParamEyeLOpen ?? 1, 0, 1);
    const eyeR = trackingIdle ? Number(now >= blinkUntil) : clamp(target.ParamEyeROpen ?? 1, 0, 1);
    // Partial openness varies even when both eyes are resting. Only a clear closure drives the lids.
    const blink = !staticPose && Math.max(eyeL, eyeR) <= 0.22;
    const gazeX = target.ParamChibiGazeX ?? target.ParamEyeBallX ?? 0;
    const gazeY = target.ParamChibiGazeY ?? target.ParamEyeBallY ?? 0;
    // Iris measurements can jump as an eyelid covers the pupil.
    if (!trackingIdle && Math.min(eyeL, eyeR) < 0.28) {
      gazeHoldUntil = now + 95;
    }
    s.gazeX = staticPose ? gazeX : settleGaze(gazeAxes[0], gazeX, dt, now < gazeHoldUntil);
    s.gazeY = staticPose ? gazeY : settleGaze(gazeAxes[1], gazeY, dt, now < gazeHoldUntil);

    s.browLY += (clamp((target.ParamBrowLY ?? 0) + eBL, -1, 1) - s.browLY) * fFast;
    s.browRY += (clamp((target.ParamBrowRY ?? 0) + eBR, -1, 1) - s.browRY) * fFast;
    s.browLA += (clamp((target.ParamBrowLAngle ?? 0) + eBLA, -1, 1) - s.browLA) * fFast;
    s.browRA += (clamp((target.ParamBrowRAngle ?? 0) + eBRA, -1, 1) - s.browRA) * fFast;

    s.smileL += (clamp((target.ParamMouthSmileL ?? 0) + eSL, -1, 1) - s.smileL) * fFast;
    s.smileR += (clamp((target.ParamMouthSmileR ?? 0) + eSR, -1, 1) - s.smileR) * fFast;
    s.pucker += ((target.ParamMouthPucker ?? 0) - s.pucker) * fFast;
    s.mouthForm += ((target.ParamMouthForm ?? 0) - s.mouthForm) * fFast;

    // Follow the measured mouth opening without inventing speech motion.
    const rawOpen = clamp(Math.max(target.ParamMouthOpenY ?? 0, eOpen), 0, 1);
    s.mouthOpen += (rawOpen - s.mouthOpen) * (rawOpen > s.mouthOpen ? fFast : fClose);
    [s.bounce, s.bounceV] = stepSpring(s.bounce, s.bounceV, s.mouthOpen > 0.14 ? Math.min(5.5, s.mouthOpen * 7) : 0, 210, 18, dt);

    const breath = staticPose ? 0 : Math.sin(now * 0.0024);
    const yawRad = s.yaw * rad;
    const pitchRad = s.pitch * rad;
    const rollRad = s.roll * rad;
    const bYawRad = s.bodyYaw * rad;

    // Update floating sparks
    for (const sp of sparks) {
      if (!staticPose) {
        sp.y -= sp.vy * dt * (1 + s.mouthOpen * 0.7);
        if (sp.y < 48) { sp.y = 465; sp.x = 105 + Math.random() * 300; }
      }
      sp.g.position.set(sp.x + Math.sin(now * 0.0018 + sp.phase) * 12, sp.y);
      sp.g.alpha = clamp(Math.sin(((sp.y - 48) / 420) * Math.PI), 0, 1) * (0.55 + s.mouthOpen * 0.35);
    }

    for (const [rig, openness, otherEye, smile] of [
      [eyeLRig, eyeL, eyeR, target.ParamEyeLSmile],
      [eyeRRig, eyeR, eyeL, target.ParamEyeRSmile],
    ]) {
      const happy = (staticPose ? (smile ?? 0) > 0.65 : eEye >= 0.9) ? 1 : 0;
      const wink = openness <= 0.12 && otherEye >= 0.45;
      const trackedClosed = !staticPose && (blink || wink || (rig.wasClosed && openness < 0.38));
      if (trackedClosed && !rig.wasClosed) rig.holdUntil = now + 150;
      rig.wasClosed = trackedClosed;
      const goal = happy ? 0 : (staticPose ? openness : trackedClosed || now < rig.holdUntil ? 0 : 1);

      // Give brief tracking pulses several visible frames in each direction.
      const maxStep = dt / (goal < rig.aperture ? 0.12 : 0.16);
      rig.aperture = staticPose ? goal : rig.aperture + clamp(goal - rig.aperture, -maxStep, maxStep);
      const aperture = rig.aperture;
      const closed = aperture < 0.14 ? 1 : 0;
      rig.blink.alpha = closed * (1 - happy);
      rig.happy.alpha = closed * happy;
      rig.open.mesh.visible = closed === 0;

      // Move the lid inside the painted eye patch. Keep the patch edges fixed.
      const { mesh, rest, verts, uvs } = rig.open;
      for (let i = 0; i < rest.length; i += 2) {
        const x = rest[i], y = rest[i + 1];
        const along = clamp((x - rig.cx) / (rig.width * 0.5), -1, 1);
        const across = 1 - along * along;
        const upper = rig.cy - 20 * across;
        const lower = rig.cy + 16 * across;
        const seam = rig.cy + 4 * across;
        const squeeze = (1 - aperture) * 0.97;
        const topLid = lerp(upper, seam, squeeze);
        const bottomLid = lerp(lower, seam, squeeze);
        // Slide the painted iris inside the eye. The lash line and skin stay fixed.
        const irisTop = rig.cy - 15 * across;
        const irisBottom = rig.cy + 18 * across;
        const lidDistance = clamp(Math.min(y - irisTop, irisBottom - y) / 8, 0, 1);
        const irisWeight = lidDistance * lidDistance * (3 - 2 * lidDistance) * across;
        uvs[i] = (x - clamp(s.gazeX, -1, 1) * 3.2 * irisWeight) / 512;
        uvs[i + 1] = (y + clamp(s.gazeY, -1, 1) * 1.65 * irisWeight) / 512;
        verts[i] = x;
        if (y < upper) {
          verts[i + 1] = lerp(rig.top, topLid, (y - rig.top) / (upper - rig.top));
        } else if (y > lower) {
          verts[i + 1] = lerp(bottomLid, rig.bottom, (y - lower) / (rig.bottom - lower));
        } else {
          verts[i + 1] = seam + (y - seam) * (1 - squeeze);
        }

      }
      mesh.geometry.getBuffer("aTextureCoord").update();
    }

    // Update Separate Painted Eyebrow Meshes
    updateBrowMesh(browLGrid, manifest.browL, s.browLY, s.browLA, false);
    updateBrowMesh(browRGrid, manifest.browR, s.browRY, s.browRA, true);
    // Move each painted brow with its neighboring skin, without cutout edges.
    for (let i = 0; i < forehead.rest.length; i += 2) {
      const x = forehead.rest[i], y = forehead.rest[i + 1];
      let offset = 0;
      for (const [box, lift, angle] of [[manifest.browL, s.browLY, s.browLA],
                                        [manifest.browR, s.browRY, s.browRA]]) {
        const dx = (x - box[0]) / 38, dy = (y - box[1]) / 15;
        const weight = Math.exp(-(dx * dx + dy * dy) * 1.4) * clamp((212 - y) / 14, 0, 1);
        offset += (-lift * 5 - angle * dx * 2) * weight;
      }
      forehead.verts[i + 1] = y + offset;
    }

    // Update Continuous Painted Mouth Meshes
    const avgSmile = (s.smileL + s.smileR) * 0.5;
    const widthScale = clamp(1 + s.mouthForm * 0.08 + avgSmile * 0.06 - s.pucker * 0.18, 0.78, 1.18);
    const openAmt = clamp(s.mouthOpen, 0, 1);
    // Overlapping painted mouth outlines created double teeth and beard edges.
    mouthTalking = mouthTalking ? openAmt > 0.09 : openAmt >= 0.17;
    const isLaughing = mouthTalking && avgSmile >= 0.65;
    mouthClosedGrid.mesh.alpha = mouthTalking ? 0 : 1;
    mouthTalkGrid.mesh.alpha = mouthTalking && !isLaughing ? 1 : 0;
    mouthLaughGrid.mesh.alpha = isLaughing ? 1 : 0;

    const openScaleY = lerp(0.45, 1.12, clamp(openAmt / 0.85, 0, 1));
    updateMouthMesh(mouthClosedGrid, manifest.mouthCenter, 1, widthScale, s.smileL, s.smileR);
    updateMouthMesh(mouthTalkGrid, manifest.mouthCenter, openScaleY, widthScale, s.smileL * 0.6, s.smileR * 0.6);
    updateMouthMesh(mouthLaughGrid, manifest.mouthCenter, openScaleY, widthScale, s.smileL * 0.6, s.smileR * 0.6);

    // Rotate the ponytail about its root before projecting the head.
    ponySprite.rotation = clamp(-s.ponyX * 0.004, -0.16, 0.16);

    // Render composed painted head into headRT
    app.renderer.render(headCompose, { renderTexture: headRT, clear: true });

    // Deform 28x28 Head Sphere Mesh + Jaw Drop
    const jawDrop = openAmt * 5.2;
    for (let i = 0; i < headGrid.rest.length; i += 2) {
      const [px, py] = projectHead3D(headGrid.rest[i], headGrid.rest[i + 1], yawRad, pitchRad, 0, jawDrop);
      headGrid.verts[i] = px;
      headGrid.verts[i + 1] = py;
    }

    // Update Articulated Chibi Body & Independent Left/Right Shoulders!
    // Keep waist & arms flush at bottom border (never floating with chopped-off bottom edge)
    const bodyRot = clamp(s.bodyRoll * 0.65, -8, 8) * rad;
    const bodyTx = clamp(s.bodyYaw * 0.65, -12, 12);
    const bodyTy = clamp(-breath * 1.6 - s.bounce * 0.15 - clamp(s.bodyPitch * 0.65, -5, 5), 0, 14) + 12;
    const breathScaleY = 1 + breath * 0.011;

    bodyGroup.pivot.set(256, manifest.waistBottomY || 512);
    bodyGroup.position.set(256 + bodyTx, (manifest.waistBottomY || 512) + bodyTy);
    bodyGroup.rotation = bodyRot;
    bodyGroup.scale.set((1 / Math.sqrt(breathScaleY)) * 1.06, breathScaleY * 1.06);

    const liftL = -s.shL * 9 - breath * 1.1;
    const liftR = -s.shR * 9 - breath * 1.1;

    armLSprite.position.set(projectTorsoX(armLX, bYawRad), armLY + liftL);
    armLSprite.rotation = s.shL * 0.11 - bodyRot * 0.28;
    armLSprite.scale.set(clamp(1 + Math.sin(bYawRad) * 0.16, 0.78, 1.18), 1);

    armRSprite.position.set(projectTorsoX(armRX, bYawRad), armRY + liftR);
    armRSprite.rotation = -s.shR * 0.11 - bodyRot * 0.28;
    armRSprite.scale.set(clamp(1 - Math.sin(bYawRad) * 0.16, 0.78, 1.18), 1);

    // Deform 18x16 Torso Waistcoat Mesh (3D chair swivel + connected shoulder-strap shrug!)
    const tSpan = Math.max(45, (manifest.torsoRect[2] || 180) * 0.38);
    for (let i = 0; i < torsoGrid.rest.length; i += 2) {
      const rx = torsoGrid.rest[i], ry = torsoGrid.rest[i + 1];
      const wl = clamp((242 - rx) / tSpan, 0, 1);
      const wr = clamp((rx - 270) / tSpan, 0, 1);
      const topFade = clamp((manifest.waistBottomY - ry) / Math.max(80, manifest.waistBottomY - neckY), 0, 1);
      const shY = (wl * wl * (3 - 2 * wl) * liftL + wr * wr * (3 - 2 * wr) * liftR) * 0.68 * topFade;
      const arcY = -Math.sin(bYawRad) * ((rx - torsoCX) / 90) * 3.5 * topFade;
      torsoGrid.verts[i] = projectTorsoX(rx, bYawRad);
      torsoGrid.verts[i + 1] = ry + shY + arcY;
    }

    // Swing glowing chest pendant
    pendantGlow.position.set(projectTorsoX(pendBaseX, bYawRad) + clamp(s.pendX * 0.45, -5, 5), pendBaseY);
    pendantGlow.alpha = 0.55 + 0.25 * Math.sin(now * 0.0045) + openAmt * 0.35;

    // Keep the projected base of the jaw seated in the collar during turns.
    const [jointX, jointY] = projectHead3D(neckX, neckY, yawRad, pitchRad, 0, jawDrop);
    headGroup.pivot.set(jointX, jointY);
    headGroup.position.set(projectTorsoX(neckX + 2, bYawRad), neckY + 10);

    headGroup.rotation = rollRad * 0.88 - bodyRot * 0.32;
  }

  if (staticPose) {
    for (let i = 0; i < 4; i++) tick();
    app.render();
    app.stop();
    window.__chibiReady = true;
  } else {
    app.ticker.add(tick);
  }
}

window.addEventListener("load", () => {
  main().catch(err => console.error("Boromar Chibi WebGL Mesh failed:", err));
});

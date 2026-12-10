import assert from "node:assert/strict";
import childProcess from "node:child_process";
import { EventEmitter } from "node:events";
import { syncBuiltinESMExports } from "node:module";
import { PassThrough } from "node:stream";
import { mkdtemp, readFile, rm, rmdir, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { setTimeout as wait } from "node:timers/promises";
import vm from "node:vm";
import { adaptiveFilter, bodyFollow, coupleOpposingTurns, faceToPose, headAngleFilter, headMotion, limitBodyMovement, limitHeadMovement, medianFace, neutralPose, profileAngle,
  shouldersToPose, softClampHeadAngle, speechMouth, trackingDefaults } from "./tracking.mjs";
import { createDeformer, frontTorso } from "./deform.mjs";
import { turnBlend } from "./profiles.mjs";
import { expressionPose, studioSettings } from "./settings.mjs";
import { createStudio } from "./studio.mjs";
import { sceneResolution } from "./output-size.mjs";
import { avatarSceneTransform } from "./obs-scene.mjs";
import { cameraController } from "./camera.mjs";

const rad = Math.PI / 180;

test("changing shoulder tracking restarts the camera with the selected mode", t => {
  const children = [];
  const argsSeen = [];
  t.mock.method(childProcess, "spawn", (_exe, args) => {
    const child = new EventEmitter();
    child.stdin = new PassThrough();
    child.stdout = new PassThrough();
    children.push(child);
    argsSeen.push(args);
    return child;
  });
  syncBuiltinESMExports();
  const settings = { ...trackingDefaults, microphone: false, trackShoulders: false };
  const controller = cameraController("unused", "unused", () => {}, settings);
  t.after(() => {
    controller.stop();
    for (const child of children) { child.stdout.end(); child.stdin.destroy(); }
    t.mock.restoreAll();
    syncBuiltinESMExports();
  });
  controller.start();
  assert.equal(argsSeen[0].includes("--shoulders"), false);
  controller.configure({ ...settings, trackShoulders: true });
  children[0].emit("close", 0);
  assert.equal(argsSeen[1].includes("--shoulders"), true);
  controller.configure(settings);
  children[1].emit("close", 0);
  assert.equal(argsSeen[2].includes("--shoulders"), false);
});

test("the Hero Wars desk corrects its OBS source tilt without changing other scenes", () => {
  assert.equal(avatarSceneTransform("Hero Wars Raid Desk + Ember"), "rotate(5.555384159088135deg) scale(0.9)");
  assert.equal(avatarSceneTransform("Hero Wars + Boromar"), "");
  assert.equal(avatarSceneTransform(""), "");
});

test("small head motion keeps the face forward without changing eyes or mouth", () => {
  for (const sign of [-1, 1]) {
    const pose = { ...neutralPose, ParamAngleX: sign * 90, ParamAngleY: sign * 30,
      ParamAngleZ: sign * 30, ParamEyeBallX: .8, ParamMouthOpenY: .7 };
    limitHeadMovement(pose, .1);
    assert.ok(Math.abs(pose.ParamAngleX) <= 9);
    assert.ok(Math.abs(pose.ParamAngleY) <= 3);
    assert.ok(Math.abs(pose.ParamAngleZ) <= 3);
    assert.equal(turnBlend(pose.ParamAngleX, true).front, 1);
    assert.equal(pose.ParamEyeBallX, .8);
    assert.equal(pose.ParamMouthOpenY, .7);
  }
  assert.equal(studioSettings({ tracking: { headMovementScale: 2 } }).tracking.headMovementScale, 1);
  assert.equal(studioSettings({ tracking: { headMovementScale: -.1 } }).tracking.headMovementScale, 0);
});

test("zero body movement also stops idle torso breathing", () => {
  const pose = { ...neutralPose, bodyMovementScale: 0 };
  assert.deepEqual(frontTorso(pose, 0), frontTorso(pose, 2150));
  assert.equal(frontTorso(pose, 2150).breath, 0);
  assert.ok(frontTorso(neutralPose, 2150).breath > .99);
});

test("body movement limit preserves facial tracking and restores the full range", () => {
  const original = { ...neutralPose, ParamBodyAngleX: 8, ParamBodyAngleY: -4, ParamBodyAngleZ: 6,
    ParamShoulderLeft: .8, ParamShoulderRight: -.4, ParamAngleX: 25, ParamMouthOpenY: .7 };
  const limited = { ...original };
  limitBodyMovement(limited, .25);
  assert.equal(limited.ParamBodyAngleX, 2);
  assert.equal(limited.ParamBodyAngleY, -1);
  assert.equal(limited.ParamBodyAngleZ, 1.5);
  assert.equal(limited.ParamShoulderLeft, .2);
  assert.equal(limited.ParamShoulderRight, -.1);
  assert.equal(limited.ParamAngleX, 25);
  assert.equal(limited.ParamMouthOpenY, .7);
  const restored = { ...original };
  limitBodyMovement(restored);
  assert.deepEqual(restored, original);
  assert.equal(studioSettings({ tracking: { bodyMovementScale: 2 } }).tracking.bodyMovementScale, 1);
  assert.equal(studioSettings({ tracking: { bodyMovementScale: -.1 } }).tracking.bodyMovementScale, 0);
  assert.equal(studioSettings({ tracking: { bodyMovementScale: .25 } }).tracking.bodyMovementScale, .25);
});

test("camera calibration and mouth authority use source time through delayed delivery", t => {
  const child = new EventEmitter();
  child.stdin = new PassThrough();
  child.stdout = new PassThrough();
  let clock = 1800000000000;
  let captured = clock;
  const face = { headBasis: [1, 0, 0, 0, 1, 0, 0, 0, 1], blinkLeft: 0, blinkRight: 0,
    gazeX: 0, gazeY: 0, jaw: 0, lipGap: .008, lipWidth: .6, lipRound: 0, lipSpread: 0 };
  t.mock.method(childProcess, "spawn", () => child);
  t.mock.method(Date, "now", () => clock);
  syncBuiltinESMExports();
  const controller = cameraController("unused", "unused", () => {}, { ...trackingDefaults, microphone: false });
  t.after(() => {
    controller.stop();
    child.emit("close", 0);
    child.stdout.end();
    child.stdin.destroy();
    t.mock.restoreAll();
    syncBuiltinESMExports();
  });
  const emit = packet => child.stdout.write(JSON.stringify(packet) + "\n");
  const observe = gap => {
    captured += gap;
    clock = captured + 80;
    emit({ event: "face", face, captured_at_ms: captured, processing_ms: 80 });
  };
  controller.start();
  emit({ event: "ready" });
  for (const gap of [100, 500, 800, 100, 700, 300, 900, 500]) observe(gap);
  assert.equal(controller.snapshot().calibrated, false);
  const accepted = controller.snapshot().faceSequence;
  for (const sourceTime of [captured, captured - 1, captured - 3000, clock + 1000]) {
    emit({ event: "face", face, captured_at_ms: sourceTime, processing_ms: 80 });
  }
  assert.equal(controller.snapshot().faceSequence, accepted);
  assert.equal(controller.snapshot().calibrated, false);
  observe(900);
  assert.equal(controller.snapshot().calibrated, true);

  controller.calibrate();
  assert.equal(controller.snapshot().calibrated, false);
  for (let i = 0; i < 4; i++) observe(700);
  observe(2100);
  for (let i = 0; i < 7; i++) observe(600);
  assert.equal(controller.snapshot().calibrated, false);
  observe(700);
  assert.equal(controller.snapshot().calibrated, true);

  controller.configure({ ...trackingDefaults, microphone: true });
  emit({ event: "microphone", state: "ready" });
  observe(100);
  emit({ event: "voice", level: .6 });
  assert.equal(controller.snapshot().pose.ParamMouthOpenY, 0, "Fresh closed lips must win over speech.");

  captured += 100;
  clock = captured + 400;
  emit({ event: "face", face, captured_at_ms: captured, processing_ms: 400 });
  emit({ event: "voice", level: .6 });
  assert.equal(controller.snapshot().rawPose.ParamMouthOpenY, 0, "Camera-only holding retains the closed sample.");
  assert.ok(Math.abs(controller.snapshot().pose.ParamMouthOpenY - .432) < 1e-9,
    "A just-delivered old closure must admit current speech.");

  captured = clock + 100;
  clock = captured + 20;
  emit({ event: "face", face, captured_at_ms: captured, processing_ms: 20 });
  emit({ event: "voice", level: .6 });
  assert.equal(controller.snapshot().pose.ParamMouthOpenY, 0, "A current closure must regain authority.");
});

test("shoulder tracking reduces rest jitter and follows a deliberate lift", t => {
  const child = new EventEmitter();
  child.stdin = new PassThrough();
  child.stdout = new PassThrough();
  let clock = 1800000000000;
  t.mock.method(childProcess, "spawn", () => child);
  t.mock.method(Date, "now", () => clock);
  syncBuiltinESMExports();
  const controller = cameraController("unused", "unused", () => {}, { ...trackingDefaults, microphone: false, trackShoulders: true });
  t.after(() => {
    controller.stop();
    child.emit("close", 0);
    child.stdout.end();
    child.stdin.destroy();
    t.mock.restoreAll();
    syncBuiltinESMExports();
  });
  const emit = packet => child.stdout.write(JSON.stringify(packet) + "\n");
  const sample = right => {
    clock += 150;
    emit({ event: "shoulders", left: 0, right, turn: 0, tilt: 0, height: .5, processing_ms: 20 });
  };
  controller.start();
  emit({ event: "ready" });
  for (let i = 0; i < 4; i++) sample(0);
  assert.equal(controller.snapshot().shoulders, true);
  let rawJitter = 0, filteredJitter = 0;
  for (let i = 0; i < 10; i++) {
    sample(i % 2 ? -.012 : .012);
    const frame = controller.snapshot();
    rawJitter += frame.rawPose.ParamShoulderLeft ** 2;
    filteredJitter += frame.pose.ParamShoulderLeft ** 2;
  }
  assert.ok(filteredJitter < rawJitter * .8, "Rest jitter should decrease.");
  sample(.054);
  assert.ok(controller.snapshot().pose.ParamShoulderLeft > .55, "A deliberate lift should remain responsive.");
  assert.equal(controller.snapshot().pose.ParamShoulderRight, 0);
  controller.configure({ ...trackingDefaults, microphone: false, mirror: false, trackShoulders: true });
  assert.ok(controller.snapshot().pose.ParamShoulderRight > .55, "Mirror settings should select the other side.");
  clock += 1000;
  assert.equal(controller.snapshot().pose.ParamShoulderRight, 0, "Lost shoulder tracking must fade to rest.");
});

function multiply(a, b) {
  return Array.from({ length: 9 }, (_, i) => {
    const row = 3 * Math.floor(i / 3), col = i % 3;
    return a[row] * b[col] + a[row + 1] * b[col + 3] + a[row + 2] * b[col + 6];
  });
}

function rotation(yaw, pitch, roll) {
  const [y, p, r] = [yaw, pitch, roll].map(n => n * rad);
  const cy = Math.cos(y), sy = Math.sin(y), cp = Math.cos(p), sp = Math.sin(p);
  const cr = Math.cos(r), sr = Math.sin(r);
  return multiply(multiply([cy, 0, sy, 0, 1, 0, -sy, 0, cy], [1, 0, 0, 0, cp, -sp, 0, sp, cp]),
    [cr, -sr, 0, sr, cr, 0, 0, 0, 1]);
}

test("turn, nod, and tilt keep their directions with an angled webcam", () => {
  const rest = { headBasis: rotation(18, -14, 9), blinkLeft: 0, blinkRight: 0, gazeX: 0,
    gazeY: 0, jaw: 0, lipGap: 0, lipWidth: .6, lipRound: 0, lipSpread: 0 };
  const center = medianFace([rest, { ...rest, headBasis: rotation(45, 20, 2) }, rest]);
  for (const [turn, nod, tilt] of [[0, 0, 0], [18, -12, 20], [-18, 12, -20], [0, -22, 0], [0, 22, 0]]) {
    const headBasis = multiply(rest.headBasis, rotation(-turn, -nod, tilt));
    const pose = faceToPose({ ...rest, headBasis }, center);
    for (const [id, expected] of [["ParamAngleX", turn * 1.15], ["ParamAngleY", nod * 1.15], ["ParamAngleZ", tilt]]) {
      assert.ok(Math.abs(pose[id] - expected) < 1e-6, id);
    }
    assert.equal(pose.ParamMouthOpenY, 0);
  }
});

test("head tracking limits prediction and holds through a short loss of the face", () => {
  const head = headMotion();
  function tilt(now, received) {
    const out = { ...neutralPose };
    head.apply(out, now, received);
    return out.ParamAngleZ;
  }
  head.observe(neutralPose, 1000);
  head.observe({ ...neutralPose, ParamAngleZ: 17 }, 1100);
  assert.ok(tilt(1180, 1180) > 17 && tilt(1180, 1180) <= 21);
  assert.equal(tilt(1460, 1180), 17);
  assert.ok(tilt(1600, 1180) > 0 && tilt(1600, 1180) < 17);
  assert.equal(tilt(1900, 1180), 0);
  head.observe({ ...neutralPose, ParamAngleZ: -10 }, 1960);
  assert.equal(tilt(2020, 2020), -10);
  head.observe({ ...neutralPose, ParamAngleZ: -10 }, 2010);
  assert.equal(tilt(2050, 2050), -10);
});

test("independent shoulder depth reaches both full profiles and falls back when the face is lost", () => {
  const center = { turn: 6, height: .64, tilt: 0, left: .18, right: .18 };
  for (const sign of [-1, 1]) {
    const sample = { ...center, turn: center.turn + sign * 45 };
    const shoulders = shouldersToPose(sample, center);
    assert.equal(shoulders.ParamBodyAngleX, sign * 10);
    assert.equal(shoulders.ParamShoulderLeft, 0);
    assert.equal(shoulders.ParamShoulderRight, 0);
    for (const id of ["ParamAngleX", "ParamAngleY", "ParamAngleZ"]) assert.equal(shoulders[id], undefined);
    const head = headMotion();
    head.observe({ ...neutralPose, ParamAngleX: -15 * sign }, 1000);
    const pose = { ...neutralPose, ...shoulders };
    head.apply(pose, 1130, 1100, shoulders.ParamBodyAngleX * 9);
    assert.equal(pose.ParamAngleX, -15 * sign);
    head.apply(pose, 1900, 1100, shoulders.ParamBodyAngleX * 9);
    assert.equal(pose.ParamAngleX, sign * 90);
  }
  assert.equal(shouldersToPose({ ...center, turn: 7.5 }, center).ParamBodyAngleX, 0);
});

test("profile angle is continuous and the artwork weights sum to a full pose", () => {
  let previous = 0;
  for (let n = 0; n <= 65; n++) {
    const angle = profileAngle(n);
    assert.ok(angle >= previous && angle - previous < 5);
    assert.ok(Math.abs(profileAngle(-n) + angle) < 1e-10);
    for (const head of [false, true]) {
      const weights = Object.values(turnBlend(angle, head));
      assert.ok(weights.every(value => value >= 0 && value <= 1));
      assert.ok(Math.abs(weights.reduce((sum, value) => sum + value, 0) - 1) < 1e-10);
    }
    previous = angle;
  }
  assert.deepEqual(turnBlend(90, true), { front: 0, quarter: 0, side: 1 });
  assert.equal(profileAngle(45), 90);
});

test("the torso follows all head axes when shoulders are out of view", () => {
  const follow = bodyFollow();
  const head = { ParamAngleX: 90, ParamAngleY: -30, ParamAngleZ: 15 };
  const sample = (now, measured = {}, settings = trackingDefaults) => {
    const pose = { ...neutralPose, ...head, ...measured };
    follow.apply(pose, now, settings);
    return pose;
  };
  assert.equal(sample(1000).ParamBodyAngleX, 0);
  const eased = sample(1115);
  assert.ok(eased.ParamBodyAngleX > 0 && eased.ParamBodyAngleX < 3);
  assert.equal(eased.ParamBodyAngleY, -eased.ParamBodyAngleX);
  assert.equal(eased.ParamBodyAngleZ, .5 * eased.ParamBodyAngleX);
  const measured = sample(2400, { ParamBodyAngleX: -10, ParamBodyAngleY: 5 });
  assert.equal(measured.ParamBodyAngleX, -10);
  assert.ok(measured.ParamBodyAngleY > 3.49 && measured.ParamBodyAngleY < 3.51);
  const customized = sample(3500, {}, { ...trackingDefaults, bodyFollowRatioZ: .60, bodyFollowRatioX: 0 });
  assert.ok(customized.ParamBodyAngleZ > 2.99 && customized.ParamBodyAngleX < .01);
  follow.reset();
  assert.equal(sample(3600).ParamBodyAngleX, 0);
});

test("fresh closed lips win over voice and the microphone takes over through a loss", () => {
  assert.equal(speechMouth(0, .5, 1, 1), 0);
  assert.equal(speechMouth(0, .5, 1, 0), .36);
  assert.equal(speechMouth(0, .5, 1, .5), .18);
  assert.ok(speechMouth(.15, .4, 1, 1) >= .15);
});

test("opposing full head and chair turns share the excessive rotation across the spine", () => {
  for (const sign of [-1, 1]) {
    const pose = { ...neutralPose, ParamAngleX: -45 * sign, ParamBodyAngleX: 8 * sign };
    coupleOpposingTurns(pose);
    assert.ok(pose.ParamAngleX * sign < -30 && pose.ParamBodyAngleX * sign > 5);
    assert.ok(Math.abs(pose.ParamAngleX - 9 * pose.ParamBodyAngleX) < 84.01);
    const profile = { ...neutralPose, ParamAngleX: 90 * sign };
    coupleOpposingTurns(profile);
    assert.equal(profile.ParamAngleX, 90 * sign);
  }
});

test("a full chair swivel limits the neck twist when the head faces forward", () => {
  for (const sign of [-1, 1]) {
    for (const head of [0, 5 * sign]) {
      const pose = { ...neutralPose, ParamAngleX: head, ParamBodyAngleX: 10 * sign };
      coupleOpposingTurns(pose);
      assert.ok(Math.abs(pose.ParamAngleX - pose.ParamBodyAngleX * 9) <= 84,
        "A forward-facing head must not leave the neck twisted through 90 degrees.");
      assert.ok(pose.ParamBodyAngleX * sign > 8.5, "The body must retain its side view.");
    }
  }
});

test("a fractional head turn never switches all artwork at once", () => {
  for (const head of [false, true]) {
    let previous = turnBlend(-90, head);
    for (let i = -449; i <= 450; i++) {
      const current = turnBlend(i / 5, head);
      for (const view of Object.keys(current)) assert.ok(Math.abs(current[view] - previous[view]) < .04);
      previous = current;
    }
  }
});

test("the gameplay overlay retains texture detail and a full-frame scene uses full resolution", () => {
  const src = { id: "browser_source", name: "Ember", settings: { url: "http://127.0.0.1:17838/?output", height: 920 } };
  const scene = (name, item) => ({ id: "scene", name, settings: { items: [{ name: "Ember", ...item }] } });
  const collection = { sources: [src, scene("Game", { bounds_type: 0, scale: { x: .32, y: .32 } }),
    scene("Camera", { bounds_type: 2, bounds: { x: 1280, y: 720 } }),
    scene("Forge live", { bounds_type: 2, bounds: { x: 216.5, y: 260 } })] };
  assert.equal(sceneResolution(collection, "Game"), .5);
  assert.equal(sceneResolution(collection, "Camera"), 1);
  assert.equal(sceneResolution(collection, "Forge live"), .5);
  assert.equal(sceneResolution(collection, "Unknown"), 1);
});

test("the front rig caps both signs with a continuous turn near each limit", () => {
  for (let limit = 15; limit <= 30; limit++) {
    let previous = 0;
    for (let angle = 0; angle <= 90; angle += .25) {
      const value = softClampHeadAngle(angle, limit);
      assert.ok(value >= previous - 1e-10 && value <= limit + 1e-10);
      assert.equal(value + softClampHeadAngle(-angle, limit), 0);
      previous = value;
    }
    assert.equal(softClampHeadAngle(7, limit), 7);
    assert.equal(softClampHeadAngle(90, limit), limit);
    assert.ok(limit - softClampHeadAngle(29.99, limit) < .0001);
  }
});

test("anchoring settings survive a legacy config, JSON import, and a studio restart", async () => {
  const dir = await mkdtemp(join(tmpdir(), "ember-anchoring-"));
  const file = join(dir, "Studio.json");
  const notify = () => {};
  let studio;
  try {
    await writeFile(file, JSON.stringify({ tracking: { lipGain: 1.25 }, globalHotkeys: false }));
    studio = await createStudio(file, undefined, undefined, notify);
    assert.equal(studio.snapshot().anchoringSaved, false);
    assert.equal(studio.snapshot().settings.tracking.bodyFollowRatioX, .30);
    const imported = { bodyFollowRatioX: .38, bodyFollowRatioY: .72, bodyFollowRatioZ: .15,
      headTurnMaxX: 9, headTurnMaxY: 29, headCenterCompensationX: -13 };
    await studio.configure({ tracking: imported });
    const exported = JSON.parse(await readFile(file, "utf8"));
    assert.equal(exported.tracking.lipGain, 1.25);
    assert.deepEqual(Object.fromEntries(Object.keys(imported).map(id => [id, exported.tracking[id]])),
      { ...imported, bodyFollowRatioY: .60, headTurnMaxX: 15 });
    studio.close();
    studio = await createStudio(file, undefined, undefined, notify);
    assert.equal(studio.snapshot().anchoringSaved, true);
    assert.deepEqual(studio.snapshot().settings, exported);
  } finally {
    studio?.close();
    await rm(file, { force: true });
    await rmdir(dir);
  }
});

test("movement smoothing ignores late samples and responds to a deliberate turn", () => {
  for (const createFilter of [adaptiveFilter, headAngleFilter]) {
    const filter = createFilter();
    assert.equal(filter(0, 1000, .8), 0);
    const small = filter(.75, 1033, .8);
    assert.ok(small > 0 && small < .75);
    assert.equal(filter(12, 1016, .8), small);
    assert.ok(filter(44, 1070, .8) > 24);
    assert.equal(filter(0, 1900, .8), 0);
    assert.equal(filter(.75, 1933, 0), .75);
  }
});

test("expression presets preserve a tracked mouth opening and hotkeys remain distinct", () => {
  const speech = expressionPose({ ...neutralPose, ParamMouthOpenY: .58 }, { surprise: 1 });
  assert.equal(speech.ParamMouthOpenY, .58);
  assert.ok(speech.ParamBrowLY > .8);
  const settings = studioSettings({ hotkeys: { laugh: "F9", frustration: "F9" } });
  assert.equal(new Set(Object.values(settings.hotkeys)).size, 4);
  assert.equal(studioSettings({ tracking: { swivelRange: 11 } }).tracking.swivelRange, 30);
});

async function loadInstalledRig() {
  const sdk = join(process.env.LOCALAPPDATA, "WoW Broadcast", "Live2D", "CubismCore.js");
  const context = vm.createContext({ console, setTimeout, clearTimeout, atob });
  vm.runInContext(await readFile(sdk, "utf8"), context);
  const api = context.Live2DCubismCore;
  for (let tries = 0; ; tries++) {
    try { api.Version.csmGetVersion(); break; } catch (error) {
      if (tries >= 100) throw error;
      await wait(20);
    }
  }
  const bytes = await readFile(new URL("../runtime/Boromar/Boromar.moc3", import.meta.url));
  const moc = api.Moc.fromArrayBuffer(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.length));
  const model = api.Model.fromMoc(moc);
  model.update();
  return { model, close() { model.release(); moc._release(); } };
}

test("the rendered eyes tilt and nod, and the pendant swings relative to its chain anchors", async () => {
  const rig = await loadInstalledRig();
  try {
    const { drawables, parameters } = rig.model;
    const core = {
      getDrawableVertices: i => drawables.vertexPositions[i],
      getDrawableDynamicFlagVertexPositionsDidChange: () => false,
      getDrawableOpacity: i => drawables.opacities[i],
      getDrawableId: i => drawables.ids[i], getDrawableCount: () => drawables.count,
      getDrawableIndex: id => drawables.ids.indexOf(id),
    };
    const render = createDeformer(core);
    function center(id, upperOnly = false) {
      const i = core.getDrawableIndex(id), vertices = core.getDrawableVertices(i);
      let x = 0, y = 0, count = 0;
      for (let j = 0; j < vertices.length; j += 2) {
        if (upperOnly && drawables.vertexPositions[i][j + 1] < .079) continue;
        x += vertices[j]; y += vertices[j + 1]; count++;
      }
      return { x: x / count, y: y / count };
    }
    let time = 0;
    function measure(tilt, pitch, frames = 90, bodyMovementScale = 1) {
      const pose = { ...neutralPose, ParamAngleZ: tilt, ParamAngleY: pitch, bodyMovementScale };
      parameters.values[parameters.ids.indexOf("ParamAngleZ")] = tilt;
      parameters.values[parameters.ids.indexOf("ParamAngleY")] = pitch;
      rig.model.update();
      for (let frame = 1; frame < frames; frame++) render.render(pose, time += 1000 / 60, () => {});
      let result;
      render.render(pose, time += 1000 / 60, () => {
        const a = center("Sclera_R"), b = center("Sclera_L"), anchor = center("Chain", true);
        const pendant = center("Pendant");
        result = { angle: -Math.atan2(b.y - a.y, b.x - a.x) / rad,
          eyes: (a.y + b.y) / 2 - center("Shirt_and_Waistcoat").y, swing: pendant.x - anchor.x };
      });
      return result;
    }
    const home = measure(0, 0), left = measure(-20, 0), right = measure(20, 0);
    assert.ok(Math.abs(left.angle - home.angle + 20) < 1);
    assert.ok(Math.abs(right.angle - home.angle - 20) < 1);
    assert.ok(right.swing - left.swing > .020);
    const fixedLeft = measure(-20, 0, 90, 0), fixedRight = measure(20, 0, 90, 0);
    assert.ok(Math.abs(fixedRight.swing - fixedLeft.swing) < .002, "A still body must keep the pendant still.");
    assert.ok(measure(0, 22).eyes - measure(0, -22).eyes > .075);
    assert.ok(Math.abs(measure(0, 0).swing - home.swing) < .003);
  } finally { rig.close(); }
});

test("vertical gaze stays within open eyes during a nod and blinks still close", async () => {
  const rig = await loadInstalledRig();
  try {
    const { drawables, parameters } = rig.model;
    const core = {
      getDrawableVertices: i => drawables.vertexPositions[i],
      getDrawableDynamicFlagVertexPositionsDidChange: () => false,
      getDrawableOpacity: i => drawables.opacities[i],
      getDrawableId: i => drawables.ids[i], getDrawableCount: () => drawables.count,
      getDrawableIndex: id => drawables.ids.indexOf(id),
    };
    const deformer = createDeformer(core);
    function measure(gaze, pitch, open = 1) {
      const pose = { ...neutralPose, ParamEyeBallY: gaze, ParamAngleY: pitch,
        ParamEyeLOpen: open, ParamEyeROpen: open };
      for (const [id, value] of Object.entries(pose)) {
        const i = parameters.ids.indexOf(id);
        if (i >= 0) parameters.values[i] = value;
      }
      rig.model.update();
      let result;
      deformer.render(pose, 1000, () => {
        function bounds(id) {
          const v = core.getDrawableVertices(core.getDrawableIndex(id));
          const y = Array.from(v).filter((_, i) => i % 2);
          return [Math.min(...y), Math.max(...y)];
        }
        result = Object.fromEntries(["R", "L"].map(side => {
          const eye = bounds(`Sclera_${side}`), pupil = bounds(`Pupil_${side}`);
          return [side, { offset: (pupil[0] + pupil[1] - eye[0] - eye[1]) / 2,
            aperture: eye[1] - eye[0] }];
        }));
        result.lips = bounds("Neutral_Lips");
      });
      return result;
    }
    for (const pitch of [0, 25]) {
      const down = measure(-1, pitch), center = measure(0, pitch), up = measure(1, pitch);
      for (const side of ["R", "L"]) {
        assert.ok(down[side].offset < center[side].offset && center[side].offset < up[side].offset);
        assert.ok(up[side].offset - down[side].offset > .002);
        assert.ok(Math.abs(up[side].offset) < .005, `${side} pupil moves too far above the eye`);
      }
      assert.deepEqual(up.lips, center.lips);
      assert.deepEqual(down.lips, center.lips);
    }
    const open = measure(0, 0), closed = measure(0, 0, 0);
    for (const side of ["R", "L"]) assert.ok(closed[side].aperture < open[side].aperture * .12);
  } finally { rig.close(); }
});

test("cleanFrontMode defaults on and trackShoulders gates the --shoulders worker flag", t => {
  const defaults = studioSettings();
  assert.equal(defaults.tracking.cleanFrontMode, true);
  assert.equal(defaults.tracking.trackShoulders, false);
  const custom = studioSettings({ tracking: { cleanFrontMode: false, trackShoulders: true } });
  assert.equal(custom.tracking.cleanFrontMode, false);
  assert.equal(custom.tracking.trackShoulders, true);
  const spawnedArgs = [];
  t.mock.method(childProcess, "spawn", (_cmd, args) => {
    spawnedArgs.push(args);
    const child = new EventEmitter();
    child.stdin = new PassThrough();
    child.stdout = new PassThrough();
    return child;
  });
  syncBuiltinESMExports();
  t.after(() => { t.mock.restoreAll(); syncBuiltinESMExports(); });
  const fast = cameraController("py", "capture.py", () => {}, defaults.tracking);
  fast.start();
  fast.stop();
  const full = cameraController("py", "capture.py", () => {}, custom.tracking);
  full.start();
  full.stop();
  assert.ok(!spawnedArgs[0].includes("--shoulders"));
  assert.ok(spawnedArgs[1].includes("--shoulders"));
});

import * as THREE from "three";
import { GLTFLoader } from "/three/examples/jsm/loaders/GLTFLoader.js";

const byId = id => document.getElementById(id);
const capture = location.pathname === "/capture";
const query = new URLSearchParams(location.search);
const verify = query.get("verify") === "1";
const linearFace = verify && query.get("linearFace") === "1";
const expectedHash = query.get("sha");
document.body.classList.toggle("capture", capture);
const stage = byId("stage");
const renderer = new THREE.WebGLRenderer({
  alpha: true, antialias: true, preserveDrawingBuffer: verify,
});
renderer.setPixelRatio(1);
renderer.setClearColor(0x000000, 0);
renderer.toneMapping = THREE.NeutralToneMapping;
renderer.toneMappingExposure = 1.00;
stage.appendChild(renderer.domElement);

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(32, 1, 0.05, 12);
camera.position.set(0, .81, 1.52);
camera.lookAt(0, .732, .025);

const ambient = new THREE.HemisphereLight(0xdbeff0, 0x7c6d63, 1.36);
scene.add(ambient);
const directLights = [];
for (const [color, power, xyz] of [
  [0xffe7d0, 1.75, [-1.3, 2.1, 2.6]],
  [0xb7e8ff, .66, [1.4, 1.15, 1.6]],
  [0x75d9bb, .9, [.75, 1.7, -1.35]],
]) {
  const light = new THREE.DirectionalLight(color, power);
  light.position.set(...xyz);
  scene.add(light);
  directLights.push(light);
}

const rig = new Map();
const morphs = new Map();
const slots = new Map();
const bodyCovers = [];
const names = new Set(["Hoodie", "Crewneck", "Vest", "CargoPants", "Gloves", "Goggles",
  "Headset_Teal", "Headset_B", "BodyHoodie", "BodyCrewneck", "BodyCargoPants", "BodyGloves",
  "BodyBothTops"]);
let packet;
let changeAt = 0;
let rigReady = false;
let loadedHash;
let avatar;
let proofPose;
let v4Lighting = false;

function resize() {
  const width = Math.max(1, stage.clientWidth);
  const height = Math.max(1, stage.clientHeight);
  renderer.setSize(width, height, false);
  camera.aspect = width / height;
  camera.fov = camera.aspect < .8 ? 36 / Math.max(.6, camera.aspect / .8) : 32;
  camera.updateProjectionMatrix();
}
new ResizeObserver(resize).observe(stage);

function loadRig(root) {
  root.traverse(object => {
    if (object.isBone) rig.set(object.name, { object, rest: object.quaternion.clone() });
    if (object.morphTargetDictionary) {
      for (const [name, index] of Object.entries(object.morphTargetDictionary)) {
        const targets = morphs.get(name) ?? [];
        targets.push({ object, index });
        morphs.set(name, targets);
      }
    }
    if (names.has(object.name)) slots.set(object.name, object);
    if (object.material?.name?.startsWith("BodyCover_")) {
      const garments = object.material.name.slice(10).replace(/\.\d+$/, "").split("_");
      bodyCovers.push({ object, garments });
    }
    if (linearFace && object.material?.name?.startsWith("RaccoonFace_PBR")) {
      for (const texture of [object.material.map, object.material.roughnessMap]) {
        if (!texture) continue;
        texture.minFilter = THREE.LinearFilter;
        texture.generateMipmaps = false;
        texture.needsUpdate = true;
      }
    }
    if (object.isSkinnedMesh) object.frustumCulled = false;
  });
  const needed = ["Head", "Chest", "UpperArm_L", "Forearm_L", "UpperArm_R", "Forearm_R",
    "Eye_L", "Eye_R"];
  const missing = needed.filter(name => !rig.has(name));
  if (missing.length) throw new Error("Export is missing rig bones " + missing.join(", "));
  scene.add(root);
  avatar = root;
  rigReady = true;
}

async function loadAvatar() {
  const loader = new GLTFLoader();
  if (!verify && !expectedHash) return loader.loadAsync("/avatar.glb");
  const response = await fetch("/avatar.glb");
  if (!response.ok) throw new Error("The avatar export is unavailable.");
  const sha = response.headers.get("X-Avatar-Sha256");
  const bytes = await response.arrayBuffer();
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  loadedHash = Array.from(digest, value => value.toString(16).padStart(2, "0")).join("");
  if (loadedHash !== sha || (expectedHash && loadedHash !== expectedHash)) {
    throw new Error("The avatar export has changed. Restart the private preview with the approved file.");
  }
  return loader.parseAsync(bytes, location.origin + "/");
}

loadAvatar().then(({ scene: root }) => {
  loadRig(root);
  byId("load").hidden = true;
  applyOutfit(packet?.outfit ?? {
    top: "Hoodie", headset: "Headset_Teal", vest: true, goggles: true, pants: true, gloves: true,
  });
}).catch(error => {
  byId("load").textContent = "Could not load the rigged avatar.";
  byId("error").textContent = error.message;
  console.error(error);
});

function visible(name, show) {
  const slot = slots.get(name);
  if (slot) slot.visible = show;
}

function applyOutfit(outfit) {
  const selected = new Set([outfit.top]);
  if (outfit.vest && outfit.top !== "Off") selected.add("Vest");
  if (outfit.pants) selected.add("CargoPants");
  if (outfit.gloves) selected.add("Gloves");
  for (const { object, garments } of bodyCovers) {
    object.visible = !garments.some(name => selected.has(name));
  }
  visible("Hoodie", outfit.top === "Hoodie");
  visible("Crewneck", outfit.top === "Crewneck");
  visible("Vest", outfit.vest && outfit.top !== "Off");
  for (const [name, selected] of [
    ["CargoPants", outfit.pants], ["Gloves", outfit.gloves], ["Goggles", outfit.goggles],
    ["Headset_Teal", outfit.headset === "Headset_Teal"], ["Headset_B", outfit.headset === "Headset_B"],
    ["BodyHoodie", outfit.top !== "Hoodie"], ["BodyCrewneck", outfit.top !== "Crewneck"],
    ["BodyCargoPants", !outfit.pants], ["BodyGloves", !outfit.gloves],
    ["BodyBothTops", outfit.top === "Off"],
  ]) visible(name, selected);
}

function lightV4() {
  v4Lighting = true;
  renderer.toneMapping = THREE.AgXToneMapping;
  renderer.toneMappingExposure = 1.25;
  ambient.color.setHex(0xe8edf0);
  ambient.groundColor.setHex(0xaaa29d);
  ambient.intensity = 1.46;
  const [key, fill, rim] = directLights;
  key.color.setHex(0xffe3c4);
  key.position.set(1.5, 1.8, 2.5);
  key.intensity = 2.1;
  fill.color.setHex(0xe4ebff);
  fill.position.set(-1.45, 1.35, 2.3);
  fill.intensity = 1.35;
  rim.color.setHex(0x79cbb7);
  rim.position.set(-1.3, 1.5, -1.4);
  rim.intensity = 1.7;
}

const connection = new EventSource("/motion/live");
connection.addEventListener("message", event => {
  const next = JSON.parse(event.data);
  changeAt = performance.now();
  const selectionChanged = JSON.stringify(next.outfit) !== JSON.stringify(packet?.outfit);
  packet = next;
  if (next.v4 && !v4Lighting) lightV4();
  if (selectionChanged && rigReady) applyOutfit(next.outfit);
  if (verify && next.v4 && !window.raccoonProof) {
    window.raccoonProof = Object.freeze({
      select: selectProofPose, inspect: inspectProof, capture: captureProofFrame,
    });
  }
  if (capture) return;
  if (selectionChanged) {
    for (const [key, value] of Object.entries(next.outfit)) {
      const control = byId(key);
      if (control.type === "checkbox") control.checked = value;
      else control.value = value;
    }
  }
  const tracking = next.outfit.demo ? "Test motion active"
    : next.state === "ready"
      ? next.face && next.calibrated ? (next.shoulders ? "Face and arms tracked" : "Face tracked")
        : "Look at the camera to calibrate"
      : next.state === "starting" ? "Starting camera"
        : next.state === "stopping" ? "Stopping camera" : "Camera off";
  byId("tracking").textContent = next.message || tracking;
  byId("start").disabled = ["starting", "ready", "stopping"].includes(next.state);
  byId("stop").disabled = !["starting", "ready"].includes(next.state);
  byId("calibrate").disabled = next.state !== "ready";
});
connection.addEventListener("error", () => {
  if (!capture) byId("tracking").textContent = "Trying to reconnect";
});

async function post(route, body = {}) {
  try {
    const response = await fetch(route, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    const result = await response.json();
    byId("error").textContent = result.error ?? "";
  } catch (error) {
    byId("error").textContent = error.message;
  }
}
if (!capture) {
  for (const action of ["start", "stop", "calibrate"]) {
    byId(action).addEventListener("click", () => post("/camera/" + action));
  }
  for (const name of ["demo", "top", "headset", "vest", "goggles", "pants", "gloves"]) {
    byId(name).addEventListener("change", ({ target }) =>
      post("/outfit", { [name]: target.type === "checkbox" ? target.checked : target.value }));
  }
}

const localY = new THREE.Vector3(0, 1, 0);
const from = new THREE.Vector3();
const to = new THREE.Vector3();
const delta = new THREE.Quaternion();
const parentWorld = new THREE.Quaternion();
const target = new THREE.Quaternion();
const euler = new THREE.Euler(0, 0, 0, "YXZ");
const gazeLocal = new THREE.Quaternion();
const gazeRotation = new THREE.Euler(0, 0, 0, "YXZ");
const rad = THREE.MathUtils.degToRad;
const clamp = THREE.MathUtils.clamp;
let damping = .35;

function rotate(name, pitch, yaw, roll) {
  const bone = rig.get(name);
  if (!bone) return;
  euler.set(rad(pitch), rad(yaw), rad(roll));
  target.copy(bone.rest).multiply(delta.setFromEuler(euler));
  bone.object.quaternion.slerp(target, damping);
}

function directArm(name, segment) {
  const bone = rig.get(name);
  if (!bone) return;
  if (!segment || !Array.isArray(segment.direction) || segment.weight <= 0) {
    bone.object.quaternion.slerp(bone.rest, damping);
    return;
  }
  bone.object.parent.getWorldQuaternion(parentWorld).invert();
  from.copy(localY).applyQuaternion(bone.rest);
  to.set(...segment.direction).normalize().applyQuaternion(parentWorld);
  delta.setFromUnitVectors(from, to);
  target.copy(delta).multiply(bone.rest);
  target.slerp(bone.rest, 1 - clamp(segment.weight, 0, 1));
  bone.object.quaternion.slerp(target, damping);
  bone.object.updateMatrixWorld(true);
}

function morph(name, value, amount = damping) {
  for (const { object, index } of morphs.get(name) ?? []) {
    const influences = object.morphTargetInfluences;
    influences[index] = THREE.MathUtils.lerp(influences[index], clamp(value, 0, 1), amount);
  }
}

function blink(side, amount) {
  const name = "Blink_" + side;
  morph(name, amount);
  for (const { object, index } of morphs.get(name) ?? []) {
    const arcIndex = object.morphTargetDictionary["BlinkArc_" + side];
    if (arcIndex === undefined) continue;
    const influences = object.morphTargetInfluences;
    const closed = influences[index];
    influences[arcIndex] = 4 * closed * (1 - closed);
  }
}

function fitLidsToPitch(side) {
  const eye = rig.get("Eye_" + side);
  if (!eye) return;
  gazeLocal.copy(eye.rest).invert().multiply(eye.object.quaternion);
  gazeRotation.setFromQuaternion(gazeLocal, "YXZ");
  const pitch = gazeRotation.x / rad(12);
  morph("GazePitchUp_" + side, -pitch, 1);
  morph("GazePitchDown_" + side, pitch, 1);
}

const armsRaised = {
  left: { upper: { direction: [.83, .49, .1], weight: 1 }, lower: { direction: [.35, .78, .4], weight: 1 } },
  right: { upper: { direction: [-.83, .49, .1], weight: 1 }, lower: { direction: [-.35, .78, .4], weight: 1 } },
};
function raisedArmTurn(side) {
  const sign = side === "left" ? 1 : -1;
  return {
    ParamAngleX: -20 * sign, ParamAngleY: 8, ParamAngleZ: -8 * sign,
    ParamBodyAngleX: 10 * sign / .9,
    boromarArms: {
      [side]: {
        upper: { direction: [.73 * sign, .68, .10], weight: 1 },
        lower: { direction: [.20 * sign, .79, .58], weight: 1 },
      },
    },
  };
}

const reviewPoses = {
  neutral: {},
  "left-wink": { ParamEyeLOpen: 0 },
  "right-wink": { ParamEyeROpen: 0 },
  "quarter-blink": { ParamEyeLOpen: .75, ParamEyeROpen: .75 },
  "half-blink-gaze": { ParamEyeLOpen: .5, ParamEyeROpen: .5, ParamEyeBallX: 1, ParamEyeBallY: .2 },
  "half-blink-gaze-up": { ParamEyeLOpen: .5, ParamEyeROpen: .5, ParamEyeBallX: -.7, ParamEyeBallY: .7 },
  "half-blink-gaze-down": { ParamEyeLOpen: .5, ParamEyeROpen: .5, ParamEyeBallX: .7, ParamEyeBallY: -.7 },
  "half-blink-pitch-up": { ParamEyeLOpen: .5, ParamEyeROpen: .5, ParamEyeBallY: 1 },
  "half-blink-pitch-down": { ParamEyeLOpen: .5, ParamEyeROpen: .5, ParamEyeBallY: -1 },
  "three-quarter-blink": { ParamEyeLOpen: .25, ParamEyeROpen: .25 },
  "closed-blink": { ParamEyeLOpen: 0, ParamEyeROpen: 0 },
  "closed-blink-side-gaze": {
    ParamEyeLOpen: 0, ParamEyeROpen: 0, ParamEyeBallX: Math.cos(rad(15)), ParamEyeBallY: Math.sin(rad(15)),
  },
  "jaw-smile": { ParamMouthOpenY: .9, ParamMouthForm: .55 },
  "portrait-smile": { ParamMouthOpenY: .32, ParamMouthForm: .72, ParamEyeBallX: -1 / 3 },
  "head-left": { ParamAngleX: -36, ParamAngleY: 8, ParamEyeBallX: -.8 },
  "head-right": { ParamAngleX: 36, ParamAngleY: -6, ParamEyeBallY: -.8 },
  "arms-up": { ParamShoulderLeft: .6, ParamShoulderRight: .6, boromarArms: armsRaised },
  "raised-arm-turn-left": raisedArmTurn("left"),
  "raised-arm-turn-right": raisedArmTurn("right"),
  "tail-sweep": { TailSway: .65, TailCurl: .4 },
};

function selectProofPose(name) {
  if (!Object.hasOwn(reviewPoses, name)) throw new Error("Unknown review pose.");
  proofPose = name;
  if (name === "portrait-smile") {
    const angle = rad(34);
    const distance = 1.1;
    camera.position.set(-distance * Math.sin(angle), .911, .035 + distance * Math.cos(angle));
    camera.lookAt(0, .85, .035);
  } else {
    camera.position.set(0, .81, 1.52);
    camera.lookAt(0, .732, .025);
  }
  if (rigReady) drawFrame(performance.now());
}

function inspectProof() {
  return {
    ready: rigReady,
    hash: loadedHash,
    pose: proofPose,
    avatar: avatar?.uuid,
    bones: Object.fromEntries(Array.from(rig, ([name, { object, rest }]) =>
      [name, object.quaternion.angleTo(rest)])),
    morphs: Object.fromEntries(Array.from(morphs, ([name, targets]) =>
      [name, targets.map(({ object, index }) => object.morphTargetInfluences[index])])),
    slots: Object.fromEntries(Array.from(slots, ([name, object]) => [name, object.visible])),
    covers: bodyCovers.map(({ object, garments }) => ({ garments, visible: object.visible })),
  };
}

function captureProofFrame() {
  if (!rigReady || !proofPose) throw new Error("Select a pose before capturing it.");
  return renderer.domElement.toDataURL("image/png");
}

function testMotion(seconds) {
  const tick = (seconds % 5) / 5;
  const blink = Math.max(0, 1 - Math.abs(tick - .38) * 48);
  const lift = Math.pow(.5 - .5 * Math.cos(seconds * 1.22), 2);
  return {
    ParamAngleX: 34 * Math.sin(seconds * 1.1),
    ParamAngleY: 9 * Math.sin(seconds * 1.7),
    ParamAngleZ: 8 * Math.cos(seconds * 1.4),
    ParamEyeLOpen: 1 - blink,
    ParamEyeROpen: 1 - blink,
    ParamEyeBallX: .6 * Math.sin(seconds * 1.5),
    ParamMouthOpenY: Math.max(0, .8 * Math.sin(seconds * 6.5)),
    ParamMouthForm: .45,
    ParamBodyAngleZ: 4 * Math.sin(seconds * 1.1),
    boromarArms: {
      left: {
        upper: { direction: [.68, -.72 + lift * 1.13, .12], weight: 1 },
        lower: { direction: [.24, -.82 + lift * 1.6, .49], weight: 1 },
      },
      right: {
        upper: { direction: [-.69, -.73, .12], weight: 1 },
        lower: { direction: [-.33, -.87, .35], weight: 1 },
      },
    },
  };
}

function positionTail(value, seconds, active, versionFour) {
  if (!versionFour) {
    rotate("Tail_1", 0, 0, 4 * Math.sin(seconds * 1.05));
    rotate("Tail_2", 0, 0, 5 * Math.sin(seconds * 1.05 - .54));
    return;
  }
  const sway = value("TailSway", active ? .24 * Math.sin(seconds * 1.05) : 0);
  const curl = value("TailCurl", 0);
  for (const [name, swayRadians, curlRadians] of [
    ["Tail_1", .16, .12], ["Tail_2", .22, .20], ["Tail_3", .28, .28],
  ]) {
    rotate(name, THREE.MathUtils.radToDeg(curl * curlRadians), 0,
      THREE.MathUtils.radToDeg(sway * swayRadians));
  }
}

let previous = 0;
let rateStart = 0;
let frames = 0;
function drawFrame(now) {
  const seconds = now / 1000;
  const dt = clamp((now - previous) / 1000, 1 / 240, .1);
  previous = now;
  damping = proofPose ? 1 : 1 - Math.exp(-dt * 21);
  const connected = packet && now - changeAt < 600;
  const motion = reviewPoses[proofPose] ??
    ((connected && (packet.outfit.demo ? testMotion(seconds) : packet.pose)) || {});
  const value = (id, neutral = 0) => Number.isFinite(motion[id]) ? motion[id] : neutral;
  const gazeX = value("ParamEyeBallX");
  const gazeY = value("ParamEyeBallY");
  const gazeRange = packet?.v4 ? Math.max(1, Math.hypot(gazeX, gazeY)) : 1;

  rotate("Chest", -value("ParamBodyAngleY") * .3, -value("ParamBodyAngleX") * .9,
    -value("ParamBodyAngleZ") * .75);
  const yaw = packet?.polished ? clamp(value("ParamAngleX"), -64, 64) : value("ParamAngleX");
  rotate("Neck", value("ParamAngleY") * .22, -yaw * .22, -value("ParamAngleZ") * .22);
  rotate("Head", value("ParamAngleY") * .78, -yaw * .78, -value("ParamAngleZ") * .78);
  for (const side of ["L", "R"]) {
    // Camera arm names follow the screen. The L bone is on the avatar's left.
    const cameraPacket = packet?.polished && !packet.outfit.demo && !proofPose;
    const streamLeft = cameraPacket ? side === "R" : side === "L";
    const arm = motion.boromarArms?.[streamLeft ? "left" : "right"];
    rotate("Collar_" + side, 0, 0, value(streamLeft ? "ParamShoulderLeft" : "ParamShoulderRight") *
      (side === "L" ? 7 : -7));
    directArm("UpperArm_" + side, arm?.upper);
    directArm("Forearm_" + side, arm?.lower);
    rotate("Eye_" + side, -gazeY * (packet?.v4 ? 12 : 14) / gazeRange,
      -gazeX * (packet?.v4 ? 15 : 16) / gazeRange, 0);
    blink(side, 1 - value("ParamEye" + side + "Open", 1));
    if (packet?.v4) fitLidsToPitch(side);
  }
  morph("JawOpen", value("ParamMouthOpenY"));
  morph("MouthSmile", Math.max(0, value("ParamMouthForm")));
  positionTail(value, seconds, connected && !proofPose && (packet.face || packet.outfit.demo), packet?.v4);
  renderer.render(scene, camera);
  frames++;
  if (!capture && now - rateStart >= 1000) {
    const fps = Math.round(frames * 1000 / (now - rateStart));
    const trackingFps = packet?.frames?.trackingFps;
    byId("frame-rate").textContent =
      fps + " preview fps" + (trackingFps ? " · " + Math.round(trackingFps) + " tracking fps" : "");
    rateStart = now;
    frames = 0;
  }
}

function animate(now) {
  drawFrame(now);
  requestAnimationFrame(animate);
}
if (!verify) requestAnimationFrame(animate);





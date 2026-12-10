import { preview } from "./preview-profile.mjs";
import { createHash } from "node:crypto";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const config = JSON.parse(await readFile(join(process.env.APPDATA,
  "obs-studio/plugin_config/obs-websocket/config.json"), "utf8"));
const sceneName = preview.scene;
const sourceName = preview.source;
const allowedCollection = "Raccoon Studio - Private Preview";
const origin = "http://127.0.0.1:" + preview.port;
const captureUrl = origin + "/capture";
const runtime = dirname(fileURLToPath(import.meta.url));
const reviewFolder = resolve(runtime, "../../../Studio Assets/Raccoon Avatar/Tencent HY 3D",
  "Stylized Modular - Active/05 - Review Previews", preview.versionFolder);
const socket = new WebSocket("ws://127.0.0.1:" + config.server_port);
const pending = new Map();
let nextId = 0;
const sha = value => createHash("sha256").update(value).digest("base64");

function rpc(requestType, requestData = {}) {
  const requestId = String(++nextId);
  return new Promise((resolve, reject) => {
    const timeout = setTimeout(() => {
      pending.delete(requestId);
      reject(new Error("OBS did not respond to " + requestType));
    }, 7000);
    pending.set(requestId, { resolve, reject, timeout });
    socket.send(JSON.stringify({ op: 6, d: { requestType, requestData, requestId } }));
  });
}
await new Promise((resolve, reject) => {
  const timeout = setTimeout(() => reject(new Error("OBS WebSocket connection timed out.")), 6000);
  socket.addEventListener("error", () => reject(new Error("OBS WebSocket is unavailable.")), { once: true });
  socket.addEventListener("message", event => {
    const { op, d } = JSON.parse(event.data);
    if (op === 0) {
      const identify = { rpcVersion: 1, eventSubscriptions: 0 };
      if (d.authentication) {
        const { challenge, salt } = d.authentication;
        identify.authentication = sha(sha(config.server_password + salt) + challenge);
      }
      socket.send(JSON.stringify({ op: 1, d: identify }));
    } else if (op === 2) {
      clearTimeout(timeout);
      resolve();
    } else if (op === 7) {
      const request = pending.get(d.requestId);
      if (!request) return;
      clearTimeout(request.timeout);
      pending.delete(d.requestId);
      if (d.requestStatus.result) request.resolve(d.responseData ?? {});
      else request.reject(new Error(d.requestType + ": " + d.requestStatus.comment));
    }
  });
});

async function inspect() {
  const [collection, scenes, video, stream, record, profiles] = await Promise.all([
    rpc("GetSceneCollectionList"), rpc("GetSceneList"), rpc("GetVideoSettings"),
    rpc("GetStreamStatus"), rpc("GetRecordStatus"), rpc("GetProfileList"),
  ]);
  return {
    collection: collection.currentSceneCollectionName, scene: scenes.currentProgramSceneName,
    profile: profiles.currentProfileName,
    scenes: scenes.scenes.map(scene => scene.sceneName), video,
    streaming: stream.outputActive, recording: record.outputActive,
    recordingTimecode: record.outputTimecode,
  };
}

function confirmPrivate(state) {
  if (state.collection !== allowedCollection || state.streaming) {
    throw new Error("Select the idle Raccoon Studio private collection.");
  }
}

async function setup(state) {
  confirmPrivate(state);
  if (state.recording) throw new Error("Wait for the current recording to finish.");
  const model = await fetch(origin + "/avatar.glb", { method: "HEAD" });
  if (!model.ok || model.headers.get("content-type") !== "model/gltf-binary") {
    throw new Error("Start the selected preview with its rigged avatar export.");
  }
  if (!state.scenes.includes(sceneName)) await rpc("CreateScene", { sceneName });
  const items = await rpc("GetSceneItemList", { sceneName });
  if (!items.sceneItems.some(item => item.sourceName === sourceName)) {
    await rpc("CreateInput", {
      sceneName, inputName: sourceName, inputKind: "browser_source",
      inputSettings: {
        url: captureUrl, width: state.video.baseWidth, height: state.video.baseHeight,
        fps_custom: true, fps: 30, shutdown: false,
      },
      sceneItemEnabled: true,
    });
  }
  const source = await rpc("GetInputSettings", { inputName: sourceName });
  if (source.inputKind !== "browser_source" || source.inputSettings.url?.split("?")[0] !== captureUrl) {
    throw new Error("An existing source uses the private avatar name and another URL.");
  }
  const stamp = preview.v4 ? "sha=" + requiredAvatarHash(model) : "bytes=" + model.headers.get("content-length");
  await rpc("SetInputSettings", { inputName: sourceName,
    inputSettings: { url: captureUrl + "?" + stamp }, overlay: true,
  });
  await rpc("SetCurrentProgramScene", { sceneName });
  console.log(JSON.stringify(await inspect()));
}

async function screenshot(state) {
  confirmPrivate(state);
  if (preview.v4) await verifyV4Source();
  const result = await rpc("GetSourceScreenshot", {
    sourceName: sceneName, imageFormat: "png", imageWidth: 1280, imageHeight: 720,
  });
  const filename = process.argv[3];
  if (!["obs-dressed", "obs-alternate", "obs-live", "obs-scripted"].includes(filename)) {
    throw new Error("Select an OBS review render name.");
  }
  const output = join(reviewFolder, filename + ".png");
  const png = Buffer.from(result.imageData.split(",")[1], "base64");
  await writeFile(output, png);
  console.log(output, png.length);
}

async function outfit(body) {
  const result = await fetch(origin + "/outfit", {
    method: "POST", headers: { Origin: origin, "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!result.ok) throw new Error("The preview did not accept the outfit change.");
}

const pause = ms => new Promise(resolve => setTimeout(resolve, ms));

function requiredAvatarHash(response) {
  const hash = response.headers.get("X-Avatar-Sha256");
  if (!response.ok || !/^[0-9a-f]{64}$/.test(hash ?? "")) {
    throw new Error("Start the V4 preview with its saved avatar export.");
  }
  return hash;
}

async function verifyV4Source() {
  const model = await fetch(origin + "/avatar.glb", { method: "HEAD" });
  const hash = requiredAvatarHash(model);
  const source = await rpc("GetInputSettings", { inputName: sourceName });
  if (source.inputKind !== "browser_source" || source.inputSettings.url !== captureUrl + "?sha=" + hash) {
    throw new Error("The private OBS source must load the verified V4 export.");
  }
  return hash;
}

function trackingSample(tracker, elapsedMs) {
  const sample = {
    seconds: Math.round(elapsedMs) / 1000,
    face: tracker.face,
    calibrated: tracker.calibrated,
    shoulders: tracker.shoulders,
    top: tracker.outfit.top,
    headset: tracker.outfit.headset,
  };
  if (!sample.face || !sample.calibrated) return sample;
  const pose = tracker.pose;
  return {
    ...sample,
    yaw: pose.ParamAngleX, pitch: pose.ParamAngleY,
    gazeX: pose.ParamEyeBallX, gazeY: pose.ParamEyeBallY,
    leftEyeOpen: pose.ParamEyeLOpen, rightEyeOpen: pose.ParamEyeROpen,
    jaw: pose.ParamMouthOpenY, smile: pose.ParamMouthForm,
    leftShoulder: pose.ParamShoulderLeft, rightShoulder: pose.ParamShoulderRight,
    leftUpperArm: pose.boromarArms?.left?.upper, rightUpperArm: pose.boromarArms?.right?.upper,
  };
}

async function recording(state, demo) {
  confirmPrivate(state);
  if (state.scene !== sceneName || state.recording) throw new Error("The private scene must be idle.");
  const { outputWidth, outputHeight, fpsNumerator, fpsDenominator } = state.video;
  if (outputWidth !== 1280 || outputHeight !== 720 || fpsNumerator / fpsDenominator !== 30) {
    throw new Error("Existing OBS output is not 720p30.");
  }
  const tracking = await fetch(origin + "/status").then(response => response.json());
  if (!demo && !(tracking.calibrated && tracking.face)) {
    throw new Error("The live camera needs a calibrated face.");
  }
  const avatarSha256 = preview.v4 ? await verifyV4Source() : undefined;
  const before = await rpc("GetStats");
  let started = false;
  let startedAt;
  const summary = { demo, avatarSha256, collection: state.collection, scene: state.scene,
    profile: state.profile, video: state.video, samples: [] };
  if (preview.v4 && !demo) {
    summary.trackingTimebase = "Seconds since OBS acknowledged StartRecord";
    summary.trackingSamples = [];
  }
  const motions = { count: 0, yawLeft: 0, yawRight: 0, jawMax: 0, leftEyeMin: 1, rightEyeMin: 1,
    gazeMax: 0, smileMax: 0, shoulderMax: 0, leftWink: false, rightWink: false,
    highestLeftArm: -1, highestRightArm: -1, lostAndFound: false };
  let polling = false;
  let previousSeen = false;
  let lostAt = 0;
  const trackerCheck = setInterval(async () => {
    if (polling || (preview.v4 && !started)) return;
    polling = true;
    try {
      const tracker = await fetch(origin + "/status").then(response => response.json());
      if (preview.v4 && !started) return;
      summary.trackingSamples?.push(trackingSample(tracker, performance.now() - startedAt));
      if (!tracker.face || (preview.v4 && !tracker.calibrated)) {
        if (previousSeen && !lostAt) lostAt = Date.now();
        return;
      }
      if (lostAt && Date.now() - lostAt > 350) motions.lostAndFound = true;
      lostAt = 0;
      previousSeen = true;
      const pose = tracker.pose;
      motions.count++;
      motions.yawLeft = Math.min(motions.yawLeft, pose.ParamAngleX ?? 0);
      motions.yawRight = Math.max(motions.yawRight, pose.ParamAngleX ?? 0);
      motions.jawMax = Math.max(motions.jawMax, pose.ParamMouthOpenY ?? 0);
      motions.leftEyeMin = Math.min(motions.leftEyeMin, pose.ParamEyeLOpen ?? 1);
      motions.rightEyeMin = Math.min(motions.rightEyeMin, pose.ParamEyeROpen ?? 1);
      motions.gazeMax = Math.max(motions.gazeMax, Math.abs(pose.ParamEyeBallX ?? 0), Math.abs(pose.ParamEyeBallY ?? 0));
      motions.smileMax = Math.max(motions.smileMax, pose.ParamMouthForm ?? 0);
      motions.shoulderMax = Math.max(motions.shoulderMax, Math.abs(pose.ParamShoulderLeft ?? 0),
        Math.abs(pose.ParamShoulderRight ?? 0));
      motions.leftWink ||= (pose.ParamEyeLOpen ?? 1) < .3 && (pose.ParamEyeROpen ?? 1) > .6;
      motions.rightWink ||= (pose.ParamEyeROpen ?? 1) < .3 && (pose.ParamEyeLOpen ?? 1) > .6;
      for (const [side, entry] of [["left", "highestLeftArm"], ["right", "highestRightArm"]]) {
        const arm = pose.boromarArms?.[side]?.upper;
        if (arm?.weight > .5) motions[entry] = Math.max(motions[entry], arm.direction[1]);
      }
    } catch (error) {
      if (!motions.pollError) motions.pollError = error.message;
    } finally {
      polling = false;
    }
  }, 85);
  summary.motion = motions;
  const dressed = { top: "Hoodie", headset: "Headset_Teal", vest: true };
  if (preview.v4) Object.assign(dressed, { goggles: true, pants: true, gloves: true });
  try {
    await outfit({ ...dressed, demo });
    await rpc("StartRecord");
    startedAt = performance.now();
    started = true;
    console.log("Private recording started");
    let record;
    for (let run = 1; run <= 12; run++) {
      await pause(10000);
      record = await rpc("GetRecordStatus");
      if (!record.outputActive) {
        started = false;
        throw new Error("The recording stopped during the test.");
      }
      if (preview.v4) {
        if (record.outputPaused) throw new Error("The private recording paused during the test.");
        const current = await inspect();
        confirmPrivate(current);
        if (current.scene !== sceneName) throw new Error("The private recording scene changed.");
      }
      const tracker = await fetch(origin + "/status").then(response => response.json());
      const stats = await rpc("GetStats");
      summary.samples.push({ timecode: record.outputTimecode, face: tracker.face,
        shoulders: tracker.shoulders, trackingFps: tracker.frames?.trackingFps,
        renderFps: stats.activeFps, top: tracker.outfit.top, headset: tracker.outfit.headset,
      });
      if (run === 5) await outfit({ top: "Crewneck", headset: "Headset_B", vest: false });
      if (run === 9) await outfit(dressed);
      console.log(JSON.stringify(summary.samples.at(-1)));
    }
    if (preview.v4) {
      // OBS can acknowledge StartRecord before the encoder starts producing frames.
      const remainingMs = 120000 - record.outputDuration;
      if (remainingMs > 0) {
        await pause(remainingMs + 100);
        record = await rpc("GetRecordStatus");
      }
      if (!record.outputActive) {
        started = false;
        throw new Error("The recording stopped during the test.");
      }
      if (record.outputPaused || record.outputDuration < 120000) {
        throw new Error("The private test needs 120 seconds of recorded output.");
      }
      summary.outputDurationMs = record.outputDuration;
    }
  } finally {
    clearInterval(trackerCheck);
    if (started) {
      const record = await rpc("StopRecord");
      started = false;
      summary.outputPath = record.outputPath;
    }
    await outfit({ ...dressed, demo: false });
  }
  const after = await rpc("GetStats");
  summary.renderSkipped = after.renderSkippedFrames - before.renderSkippedFrames;
  summary.outputSkipped = after.outputSkippedFrames - before.outputSkippedFrames;
  if (preview.v4) {
    if (await verifyV4Source() !== avatarSha256) throw new Error("The V4 export changed during recording.");
    const stamp = new Date().toISOString().replaceAll(":", "-");
    await mkdir(reviewFolder, { recursive: true });
    await writeFile(join(reviewFolder, "OBS " + (demo ? "scripted" : "live") + " " + stamp + ".json"),
      JSON.stringify(summary, null, 2) + "\n", { flag: "wx" });
  }
  const { trackingSamples, ...receipt } = summary;
  if (trackingSamples) receipt.trackingSampleCount = trackingSamples.length;
  console.log(JSON.stringify(receipt, null, 2));
}

try {
  const state = await inspect();
  const action = process.argv[2] ?? "status";
  if (action === "status") console.log(JSON.stringify(state, null, 2));
  else if (action === "setup") await setup(state);
  else if (action === "screenshot") await screenshot(state);
  else if (action === "record-demo" || action === "record-live") await recording(state, action === "record-demo");
  else throw new Error("Unknown private preview action.");
} finally {
  socket.close();
}





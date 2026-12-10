import { spawn } from "node:child_process";
import { createInterface } from "node:readline";
import { adaptiveFilter, bodyFollow, faceToPose, headAngleFilter, headMotion, medianFace, neutralPose, shoulderLift, shouldersToPose,
  speechMouth, trackingDefaults, trackingWeight } from "./tracking.mjs";

const channels = ["blinkLeft", "blinkRight", "gazeX", "gazeY", "jaw",
  "lipGap", "lipWidth", "lipRound", "lipSpread"];
const shoulderChannels = ["left", "right", "turn", "tilt", "height"];
const headChannels = ["ParamAngleX", "ParamAngleY", "ParamAngleZ"];
// Observed inference gaps reach one second under load. Longer losses restart calibration.
const faceContinuityMs = 2000;

export function cameraController(python, script, onMotion, settings = trackingDefaults) {
  let worker;
  let restartForShoulders = false;
  let state = "off";
  let message = "";
  let microphone = "off";
  let useMicrophone = settings.microphone;
  let recentFace = 0;
  let faceReadAt = 0;
  let faceSequence = 0;
  let featureReadAt = 0, featureReceivedAt = 0, featureSequence = 0;
  let visualFeatures, lastFullFace, lastIris;
  let recentShoulders = 0;
  let recentVoice = 0;
  /** @type {number | null} */
  let processingMs = null;
  let frameReport;
  let faceSamples = [];
  let shoulderSamples = [];
  let center;
  let shoulderCenter;
  let lastShoulders;
  const arms = { left: {}, right: {} };
  let filteredShoulders;
  /** @type {number | null} */
  let shoulderMs = null;
  let pose = neutralPose;
  let rawFace = neutralPose;
  let voice = 0;
  let voiceDb = -90;
  let voiceShape = 0;
  let head = headMotion();
  const torsoFollow = bodyFollow();
  let headFilters = headChannels.map(headAngleFilter);
  let shoulderFilter = adaptiveFilter(.12);
  let shoulderLiftFilters = [headAngleFilter(), headAngleFilter()];
  let filteredLifts;

  function calibrate() {
    if (!worker || state === "stopping") return;
    faceSamples = [];
    shoulderSamples = [];
    center = shoulderCenter = undefined;
    recentFace = recentShoulders = 0;
    faceReadAt = 0;
    featureReadAt = featureReceivedAt = 0;
    visualFeatures = lastFullFace = lastIris = undefined;
    pose = rawFace = neutralPose;
    head = headMotion();
    torsoFollow.reset();
    headFilters = headChannels.map(headAngleFilter);
    shoulderFilter = adaptiveFilter(.12);
    shoulderLiftFilters = [headAngleFilter(), headAngleFilter()];
    filteredLifts = undefined;
    filteredShoulders = lastShoulders = undefined;
    arms.left = {};
    arms.right = {};
    onMotion();
  }

  function clearVoice(status) {
    microphone = status;
    voice = recentVoice = 0;
    voiceDb = -90;
    voiceShape = 0;
  }

  function enableMicrophone(enabled) {
    if (enabled === useMicrophone) return;
    useMicrophone = enabled;
    if (worker && state !== "stopping") {
      clearVoice(enabled ? "starting" : "off");
      worker.stdin.write(enabled ? "mic on\n" : "mic off\n");
    }
    onMotion();
  }

  function configure(next) {
    const gateChanged = settings.noiseGate !== next.noiseGate;
    const directionChanged = settings.mirror !== next.mirror;
    const shouldersChanged = Boolean(settings.trackShoulders) !== Boolean(next.trackShoulders);
    settings = next;
    enableMicrophone(next.microphone);
    if (worker && state !== "stopping" && gateChanged) worker.stdin.write(`gate ${next.noiseGate}\n`);
    if (shouldersChanged && !next.trackShoulders) {
      shoulderSamples = [];
      shoulderCenter = lastShoulders = filteredShoulders = filteredLifts = undefined;
      recentShoulders = 0;
    }
    if (shouldersChanged && worker) {
      restartForShoulders = true;
      if (state !== "stopping") {
        state = "stopping";
        worker.stdin.end();
      }
    }
    if (directionChanged) {
      headFilters = headChannels.map(headAngleFilter);
      head = headMotion();
      torsoFollow.reset();
    }
  }

  function readLine(line) {
    if (state === "stopping") return;
    let sample;
    try { sample = JSON.parse(line); } catch { return; }
    const now = Date.now();
    function acceptFeatures(mapped, captured) {
      if (captured < featureReadAt) return;
      featureReadAt = captured;
      featureReceivedAt = now;
      featureSequence++;
      visualFeatures = { ParamMouthOpenY: mapped.ParamMouthOpenY, ParamMouthForm: mapped.ParamMouthForm,
        ParamEyeLOpen: mapped.ParamEyeLOpen, ParamEyeROpen: mapped.ParamEyeROpen };
    }
    switch (sample.event) {
      case "starting":
        message = sample.message;
        break;
      case "ready":
        state = "ready";
        message = "";
        break;
      case "error":
        message = sample.message;
        state = "error";
        break;
      case "microphone":
        clearVoice(useMicrophone ? sample.state : "off");
        break;
      case "frames":
        frameReport = { cameraFps: sample.camera_fps, trackingFps: sample.tracking_fps,
          timing: sample.timing, dark: sample.dark, at: now };
        return;
      case "voice":
        if (!useMicrophone || microphone !== "ready" || !Number.isFinite(sample.level)) return;
        voice = sample.level;
        if (Number.isFinite(sample.db)) voiceDb = sample.db;
        if (Number.isFinite(sample.shape)) voiceShape = sample.shape;
        recentVoice = now;
        break;
      case "shoulders":
        if (!settings.trackShoulders) return;
        if (!shoulderChannels.every(channel => Number.isFinite(sample[channel]))) return;
        if (!shoulderCenter && now - recentShoulders > 500) shoulderSamples = [];
        recentShoulders = now;
        shoulderMs = Number.isFinite(sample.processing_ms) ? Math.max(0, sample.processing_ms) : 0;
        lastShoulders = Object.fromEntries(shoulderChannels.map(channel => [channel, sample[channel]]));
        if (!shoulderCenter) {
          shoulderSamples.push(lastShoulders);
          if (shoulderSamples.length >= 4) shoulderCenter = medianFace(shoulderSamples);
        }
        const capturedAt = now - (shoulderMs ?? 0);
        for (const side of ["left", "right"]) {
          for (const segment of ["upper", "lower"]) {
            const direction = sample.arms?.[side]?.[segment];
            if (Array.isArray(direction) && direction.length === 3 && direction.every(Number.isFinite)) {
              arms[side][segment] = { direction, at: capturedAt };
            }
          }
        }
        filteredShoulders = { ...lastShoulders, turn: shoulderFilter(sample.turn, capturedAt, settings.smoothing) };
        if (shoulderCenter) {
          filteredLifts = ["left", "right"].map((side, index) => shoulderLiftFilters[index](
            shoulderLift(lastShoulders[side], shoulderCenter[side]), capturedAt, settings.smoothing));
        }
        break;
      case "face_flow": {
        const measured = sample.face;
        if (!center || !lastFullFace || !Number.isFinite(sample.captured_at_ms) || sample.captured_at_ms <= featureReadAt ||
            !["lipGap", "lipWidth", "blinkLeft", "blinkRight"].every(key => Number.isFinite(measured?.[key]))) return;
        acceptFeatures(faceToPose({ ...lastFullFace, ...measured }, center, settings), sample.captured_at_ms);
        break;
      }
      case "face": {
        if (!channels.every((channel) => Number.isFinite(sample.face?.[channel]))) return;
        if (!Array.isArray(sample.face.headBasis) || sample.face.headBasis.length !== 9 ||
            !sample.face.headBasis.every(Number.isFinite)) return;
        const duration = Number.isFinite(sample.processing_ms) ? Math.max(0, sample.processing_ms) : 0;
        const capturedAt = sample.captured_at_ms ?? now - duration;
        if (!Number.isFinite(capturedAt) || capturedAt <= faceReadAt ||
            now - capturedAt > faceContinuityMs || capturedAt > now + 250) return;
        if (!center && capturedAt - faceReadAt > faceContinuityMs) faceSamples = [];
        recentFace = now;
        processingMs = duration;
        faceReadAt = capturedAt;
        faceSequence++;
        if (!center) {
          faceSamples.push(sample.face);
          if (faceSamples.length < 9) return;
          center = medianFace(faceSamples);
          const irisSamples = faceSamples.filter(f => Number.isFinite(f.irisX) && Number.isFinite(f.irisY));
          const irisCenter = irisSamples.length >= 5 ? medianFace(irisSamples) : {};
          center.irisX = irisCenter.irisX;
          center.irisY = irisCenter.irisY;
        }
        rawFace = faceToPose(sample.face, center, settings);
        lastFullFace = sample.face;
        if (Number.isFinite(sample.face.irisX) && Number.isFinite(sample.face.irisY)) {
          lastIris = { x: sample.face.irisX, y: sample.face.irisY, at: capturedAt };
        }
        acceptFeatures(rawFace, faceReadAt);
        pose = { ...rawFace };
        for (const [i, id] of headChannels.entries()) {
          pose[id] = headFilters[i](rawFace[id], faceReadAt, settings.smoothing);
        }
        head.observe(pose, faceReadAt);
        break;
      }
      default:
        return;
    }
    onMotion();
  }

  function start() {
    if (worker) return;
    state = "starting";
    message = "";
    processingMs = null;
    shoulderMs = null;
    frameReport = undefined;
    clearVoice(useMicrophone ? "starting" : "off");
    const args = ["-u", script];
    if (!useMicrophone) args.push("--no-mic");
    if (settings.trackShoulders) args.push("--shoulders");
    const child = spawn(python, args, { windowsHide: true, stdio: ["pipe", "pipe", "ignore"] });
    worker = child;
    calibrate();
    child.stdin.on("error", () => {});
    child.stdin.write(`gate ${settings.noiseGate}\n`);
    child.once("error", () => {
      state = "error";
      message = "The Windows camera tracker could not start.";
      onMotion();
    });
    child.once("close", (code) => {
      worker = undefined;
      pose = neutralPose;
      clearVoice("off");
      if (restartForShoulders) {
        restartForShoulders = false;
        start();
        onMotion();
        return;
      }
      if (state === "stopping" || code === 0) {
        state = "off";
        message = "";
      } else if (state !== "error") {
        state = "error";
        message ||= "The Windows camera tracker stopped.";
      }
      onMotion();
    });
    createInterface({ input: child.stdout }).on("line", readLine);
  }

  function stop() {
    restartForShoulders = false;
    if (!worker || state === "stopping") return;
    state = "stopping";
    worker.stdin.end();
    onMotion();
  }

  function snapshot() {
    const now = Date.now();
    const active = state === "ready";
    const faceAge = now - recentFace;
    const face = active && faceAge < 260;
    const shoulders = active && Boolean(shoulderCenter) && now - recentShoulders < 450;
    const featureAge = now - featureReceivedAt;
    const sourceAge = now - featureReadAt;
    const confidence = active && center ? trackingWeight(sourceAge, 145, 165) : 0;
    const motion = { ...neutralPose };
    if (active && center) {
      const hold = trackingWeight(faceAge, 180, 240);
      for (const [id, value] of Object.entries(pose)) {
        motion[id] = neutralPose[id] + (value - neutralPose[id]) * hold;
      }
    }
    const rawPose = { ...neutralPose, ...(face && center ? rawFace : {}) };
    if (active && Number.isFinite(center?.irisX) && lastIris) {
      const weight = trackingWeight(now - lastIris.at, 140, 240);
      const clampGaze = value => Math.max(-1, Math.min(1, value));
      motion.ParamChibiGazeX = clampGaze((lastIris.x - center.irisX) * (settings.mirror ? -6 : 6)) * weight;
      motion.ParamChibiGazeY = clampGaze((lastIris.y - center.irisY) * 8) * weight;
    }
    if (active && visualFeatures) {
      const hold = trackingWeight(featureAge, 160, 180);
      for (const [id, value] of Object.entries(visualFeatures)) {
        rawPose[id] = neutralPose[id] + (value - neutralPose[id]) * hold;
        motion[id] = rawPose[id];
      }
    }
    if (active && shoulderCenter && filteredShoulders) {
      const weight = trackingWeight(now - recentShoulders, 440, 450);
      const body = shouldersToPose(filteredShoulders, shoulderCenter, settings);
      if (filteredLifts) {
        body.ParamShoulderLeft = filteredLifts[settings.mirror ? 1 : 0];
        body.ParamShoulderRight = filteredLifts[settings.mirror ? 0 : 1];
      }
      for (const [id, value] of Object.entries(body)) motion[id] = value * weight;
      if (shoulders) Object.assign(rawPose, shouldersToPose(lastShoulders, shoulderCenter, settings));
      motion.boromarArms = {};
      for (const side of ["left", "right"]) {
        const sourceSide = settings.mirror ? (side === "left" ? "right" : "left") : side;
        const arm = {};
        for (const segment of ["upper", "lower"]) {
          const sample = arms[sourceSide][segment];
          if (!sample) continue;
          const weight = trackingWeight(now - sample.at, 200, 260);
          if (weight > 0) {
            const [x, y, z] = sample.direction;
            arm[segment] = { direction: [settings.mirror ? x : -x, y, z], weight };
          }
        }
        motion.boromarArms[side] = arm;
      }
    }
    if (active && center) {
      head.apply(motion, now, recentFace, motion.ParamBodyAngleX * 9);
      torsoFollow.apply(motion, now, settings);
    }
    const micActive = active && now - recentVoice < 130;
    const speech = micActive ? voice : 0;
    motion.ParamMouthOpenY = speechMouth(motion.ParamMouthOpenY, speech, settings.lipGain, confidence);
    if (speech > .09) {
      const audioShare = 1 - confidence * (1 - .12 * motion.ParamMouthOpenY);
      motion.ParamMouthForm += (voiceShape - motion.ParamMouthForm) * audioShare;
    }
    return {
      state,
      message,
      face,
      calibrated: active && Boolean(center),
      shoulders,
      microphone,
      useMicrophone,
      frames: active && frameReport ? {
        cameraFps: frameReport.cameraFps,
        trackingFps: frameReport.trackingFps,
        timing: frameReport.timing,
        dark: frameReport.dark,
        stalled: now - frameReport.at > 3000,
      } : null,
      processingMs: face ? processingMs : null,
      faceReadAt: active && center ? faceReadAt : 0,
      faceReceivedAt: active && center ? recentFace : 0,
      faceSequence,
      featureSequence, featureReadAt, featureReceivedAt,
      shoulderMs: shoulders ? shoulderMs : null,
      voiceDb: micActive ? voiceDb : -90,
      rawPose,
      pose: motion,
    };
  }

  return { start, stop, calibrate, enableMicrophone, configure, snapshot };
}

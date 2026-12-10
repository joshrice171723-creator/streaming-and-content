import { coupleOpposingTurns, followPose, limitBodyMovement, limitHeadMovement, neutralPose, parameterLimits, softClampHeadAngle } from "./tracking.mjs";
import { createDeformer } from "./deform.mjs";
import { loadProfiles } from "./profiles.mjs";
import { expressionPose, expressions, framingPresets } from "./settings.mjs";
import { originalModel } from "./model-files.mjs";
import { mountStudio } from "./studio-ui.mjs";
import { observeOutput } from "./frame-report.mjs";
import { avatarSceneTransform } from "./obs-scene.mjs";
import { turnSurface } from "./turn-surface.mjs";

const query = new URLSearchParams(location.search);
const output = query.has("output") || query.get("stream") === "1";
if (output) document.documentElement.dataset.output = "";

const stage = document.getElementById("stage");
const status = document.getElementById("status");
const camera = document.getElementById("camera");
const calibrate = document.getElementById("calibrate");
const reset = document.getElementById("reset");
const microphone = document.getElementById("microphone");
const motionStatus = document.getElementById("motion-status");
const voiceMeter = document.getElementById("voice-level");
const fieldset = document.getElementById("pose");
const sliders = document.getElementById("sliders");
const labels = {
  ParamAngleX: "Head turn",
  ParamAngleY: "Head up/down",
  ParamAngleZ: "Head tilt",
  ParamBodyAngleX: "Chair turn",
  ParamBodyAngleY: "Body height",
  ParamBodyAngleZ: "Body tilt",
  ParamEyeLOpen: "Left eye open",
  ParamEyeROpen: "Right eye open",
  ParamEyeLSmile: "Left eye smile",
  ParamEyeRSmile: "Right eye smile",
  ParamEyeBallX: "Eye gaze left/right",
  ParamEyeBallY: "Eye gaze up/down",
  ParamBrowLY: "Left brow",
  ParamBrowRY: "Right brow",
  ParamMouthOpenY: "Mouth open",
  ParamMouthForm: "Mouth shape",
  ParamShoulderLeft: "Avatar left shoulder",
  ParamShoulderRight: "Avatar right shoulder",
};
const values = { ...neutralPose };
const inputs = new Map();
const readings = new Map();
let target = { ...neutralPose };
let cameraState = "off";
let cameraPending = false;
let lastRelay = 0;
let relayPending = false;

function showStatus(message, element = status) {
  if (element.textContent !== message) element.textContent = message;
}

function displayCamera(snapshot) {
  const changed = snapshot.state !== cameraState;
  cameraState = snapshot.state;
  const live = cameraState === "ready";
  const waiting = cameraState === "starting" || cameraState === "stopping";
  camera.textContent = live ? "Stop camera" : "Start camera";
  camera.disabled = waiting || cameraPending;
  calibrate.disabled = !live || cameraPending;
  fieldset.disabled = reset.disabled = live || waiting;
  microphone.disabled = cameraPending || waiting;
  microphone.checked = snapshot.useMicrophone;
  voiceMeter.value = snapshot.voiceDb ?? -70;
  voiceMeter.title = `${snapshot.voiceDb ?? -90} dBFS`;
  if (live) {
    if (changed) target = snapshot.pose;
    for (const [id, input] of inputs) {
      const filtered = snapshot.pose[id] ?? neutralPose[id];
      const raw = snapshot.rawPose?.[id] ?? neutralPose[id];
      input.value = String(filtered);
      readings.get(id).value = `${raw.toFixed(1)} → ${filtered.toFixed(1)}`;
    }
    let faceStatus = "Move your face into the camera view.";
    if (snapshot.frames?.stalled) faceStatus = "Waiting for camera frames.";
    else if (snapshot.face) faceStatus = snapshot.calibrated
      ? "Camera tracking is active." : "Look at the camera with a relaxed face.";
    else if (snapshot.frames?.dark) faceStatus = "The camera image is dark. Check the camera cover and lighting.";
    showStatus(faceStatus);
    const mic = {
      off: "Microphone assist off.",
      ready: "Microphone assist on.",
      starting: "Starting microphone assist…",
      unavailable: "Microphone unavailable. Webcam lip tracking is active.",
    }[snapshot.microphone];
    const shoulders = snapshot.shoulders ? "Chair movement active." : "Keep both shoulders in view.";
    let rate = snapshot.frames && !snapshot.frames.stalled
      ? ` Camera ${snapshot.frames.cameraFps.toFixed(1)} FPS. Tracker ${snapshot.frames.trackingFps.toFixed(1)} FPS.` : "";
    const gap = snapshot.frames?.timing?.camera?.gap_ms?.p95;
    const result = snapshot.frames?.timing?.face_found?.result_age_ms?.p50;
    if (Number.isFinite(gap)) rate += ` Camera gap (95%): ${Math.round(gap)} ms.`;
    if (snapshot.face && Number.isFinite(result)) rate += ` Face result: ${Math.round(result)} ms median.`;
    showStatus(`${mic} ${shoulders}${rate}`, motionStatus);
  } else {
    showStatus("", motionStatus);
    if (changed) {
      target = { ...neutralPose };
      resetSliders();
    }
    if (waiting) showStatus(cameraState === "starting" ? snapshot.message || "Starting camera…" : "Stopping camera…");
    else showStatus(snapshot.message || "Model ready. Camera is off.");
  }
}

async function changeCamera(action) {
  if (cameraPending) return;
  cameraPending = true;
  camera.disabled = calibrate.disabled = microphone.disabled = true;
  try {
    const response = await fetch(`/camera/${action}`, { method: "POST" });
    if (!response.ok) throw new Error("Camera control is unavailable.");
    cameraPending = false;
    displayCamera(await response.json());
  } catch (error) {
    cameraPending = false;
    camera.disabled = microphone.disabled = false;
    showStatus(error.message);
  }
}

async function relay(now) {
  if (output || cameraPending || relayPending || now - lastRelay < 170) return;
  lastRelay = now;
  relayPending = true;
  try {
    const response = await fetch("/camera", { cache: "no-store" });
    if (!response.ok || cameraPending) return;
    displayCamera(await response.json());
    if (cameraState === "off" || cameraState === "error") {
      await fetch("/motion", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(target),
      });
    }
  } catch {
    showStatus("The local tracking server is unavailable.");
  } finally {
    relayPending = false;
  }
}

function connectMotion(observe) {
  const motion = new EventSource("/motion/live");
  motion.onmessage = (event) => {
    if (output || cameraState === "ready") {
      target = JSON.parse(event.data) ?? neutralPose;
      observe?.(event.lastEventId);
    }
  };
  motion.onerror = () => {
    if (output || cameraState === "ready") target = neutralPose;
  };
}

function addSliders(ids) {
  for (const id of ids) {
    const [low, high, initial] = parameterLimits[id];
    const label = document.createElement("label");
    label.className = "parameter";
    label.textContent = labels[id];
    const input = document.createElement("input");
    const value = document.createElement("output");
    value.title = "Raw and filtered values";
    value.value = initial.toFixed(1);
    Object.assign(input, { type: "range", min: low, max: high, step: high >= 30 ? 1 : high === 10 ? .1 : .01, value: initial });
    input.addEventListener("input", () => {
      target[id] = input.valueAsNumber;
      value.value = target[id].toFixed(1);
    });
    label.append(input, value);
    sliders.append(label);
    inputs.set(id, input);
    readings.set(id, value);
  }
}

function resetSliders() {
  for (const [id, input] of inputs) {
    input.value = String(neutralPose[id]);
    readings.get(id).value = neutralPose[id].toFixed(1);
  }
}

async function load() {
  const PIXI = window.PIXI;
  const app = new PIXI.Application({
    resizeTo: stage,
    antialias: true,
    backgroundAlpha: 0,
    autoDensity: true,
    resolution: output ? 1 : Math.min(window.devicePixelRatio, 1.5),
    powerPreference: output ? "high-performance" : "low-power",
  });
  // OBS already drives the browser at the source's requested frame rate.
  app.ticker.maxFPS = output ? (window.obsstudio ? 0 : 60) : 30;
  app.stage.interactiveChildren = false;
  stage.append(app.view);
  let obsScene = "";
  if (output && window.obsstudio) {
    let requestedScene = 0;
    const matchScene = async name => {
      const request = ++requestedScene;
      try {
        const response = await fetch(name ? "/output-resolution?scene=" + encodeURIComponent(name) : "/output-resolution");
        if (!response.ok) return;
        const { resolution } = await response.json();
        if (request !== requestedScene || !Number.isFinite(resolution) || resolution === app.renderer.resolution) return;
        app.renderer.resolution = resolution;
        app.renderer.resize(stage.clientWidth, stage.clientHeight);
      } catch { /* The current resolution remains usable during a server restart. */ }
    };
    const reportedScene = scene => {
      if (!scene?.name) return;
      obsScene = scene.name;
      app.view.style.transform = avatarSceneTransform(obsScene);
      matchScene(scene.name);
    };
    matchScene();
    window.obsstudio.getCurrentScene?.(reportedScene);
    window.addEventListener("obsSceneChanged", event => reportedScene(event.detail));
    window.obsstudio.onVisibilityChange = visible => { if (visible) app.start(); else app.stop(); };
  }

  async function newModel(url, revision) {
    const response = await fetch(url, { cache: "no-store" });
    if (!response.ok) throw new Error("The model file is unavailable.");
    const definition = await response.json();
    definition.url = response.url;
    if (revision) {
      definition.FileReferences.Textures = definition.FileReferences.Textures.map(file => `${file}?revision=${revision}`);
    }
    return PIXI.live2d.Live2DModel.from(definition, {
      autoUpdate: false,
      autoInteract: false,
      idleMotionGroup: "disabled",
    });
  }
  const avatar = new PIXI.Container();
  app.stage.addChild(avatar);
  let model, profiles, projection, nativeSurfaces;
  let usesDeformer = false;
  let cleanFrontMode = true;
  let profileMeshMode = "standard";
  let renderTime = performance.now();
  let renderedPose = values;
  let frame = framingPresets.half;
  let state;
  let panel;
  let generation = 0;
  const weights = Object.fromEntries(Object.keys(expressions).map(id => [id, 0]));
  let expression = null;
  let viewerVersion;
  if (!output) addSliders(Object.keys(labels));
  const size = next => {
    if (next) frame = next;
    if (!model) return;
    const width = stage.clientWidth;
    const height = stage.clientHeight;
    avatar.scale.set(Math.min(width / model.internalModel.originalWidth, height / model.internalModel.originalHeight) * .98 * frame.zoom);
    avatar.position.set(width * (.5 + frame.x), height * (.5 + frame.y));
  };
  new ResizeObserver(() => size()).observe(stage);

  async function displayModel(url, revision) {
    const serial = ++generation;
    const selected = await newModel(url, revision);
    const isOriginal = url === originalModel;
    const useSideViews = isOriginal && !cleanFrontMode;
    let sideViews;
    try {
      if (useSideViews) sideViews = await loadProfiles(PIXI, app.screen, profileMeshMode === "dense" ? 2 : 1);
      const internal = selected.internalModel;
      const core = internal.coreModel;
      const parameters = core.getModel().parameters;
      if (serial !== generation) {
        selected.destroy({ children: true });
        return;
      }
      let surfaceGroups, nativeBody, nativeHead;
      if (isOriginal) {
        core.update();
        const deformer = createDeformer(core);
        const draw = internal.draw.bind(internal);
        let drawGroup;
        internal.draw = gl => deformer.render(renderedPose, renderTime, () => draw(gl), projection, drawGroup);
        if (sideViews) {
          const group = name => {
            const proxy = new PIXI.Container();
            proxy.renderable = false;
            proxy._render = renderer => {
              drawGroup = name;
              selected.renderable = true;
              try { selected.render(renderer); } finally { selected.renderable = false; drawGroup = undefined; }
            };
            return proxy;
          };
          nativeBody = group("body"); nativeHead = group("head");
          const bodySurface = turnSurface(PIXI, nativeBody, false, app.screen);
          const headSurface = turnSurface(PIXI, nativeHead, true, app.screen);
          surfaceGroups = (view, transform) => {
            const split = view.head < 1 || view.body < 1;
            selected.renderable = !split;
            bodySurface(split ? view.body : 0, false, Math.sign(view.bodyTurn), transform);
            headSurface(split ? view.head : 0, false, Math.sign(view.headTurn), transform);
          };
        }
      }
      const active = Object.keys(labels).flatMap(id => {
        const i = parameters.ids.indexOf(id);
        return parameters.keyCounts[i] > 1 ? [[id, parameters.minimumValues[i], parameters.maximumValues[i]]] : [];
      });
      internal.on("beforeModelUpdate", () => {
        for (const [id, min, max] of active) {
          let value = renderedPose[id];
          if (isOriginal && (id === "ParamEyeLOpen" || id === "ParamEyeROpen")) {
            value *= 1 - renderedPose[id.replace("Open", "Smile")] * .38;
          }
          value = Math.max(min, Math.min(max, value));
          core.setParameterValueById(id, value);
          panel?.updateParameter(id, value);
        }
      });
      for (const previous of avatar.removeChildren()) previous.destroy({ children: true });
      model = selected;
      profiles = sideViews;
      nativeSurfaces = surfaceGroups;
      usesDeformer = isOriginal;
      selected.anchor.set(0);
      avatar.pivot.set(internal.originalWidth / 2, internal.originalHeight / 2);
      if (profiles) {
        const x = internal.originalWidth / profiles.width, y = internal.originalHeight / profiles.height;
        profiles.bodyLayer.scale.set(x, y);
        profiles.headLayer.scale.set(x, y);
        avatar.addChild(model, nativeBody, profiles.bodyLayer, nativeHead, profiles.headLayer);
      } else avatar.addChild(model);
      panel?.showParameters(parameters);
      size();
    } catch (error) {
      selected.destroy({ children: true });
      throw error;
    }
  }

  function showModelError(error) {
    showStatus(`Model could not load. ${error.message}`);
    console.error(error);
  }
  function readStudio(event) {
    const next = JSON.parse(event.data);
    if (next.meshMode) profileMeshMode = output && next.meshMode === "dense" ? "dense" : "standard";
    if (next.viewerVersion) {
      if (viewerVersion && viewerVersion !== next.viewerVersion) { location.reload(); return; }
      viewerVersion = next.viewerVersion;
    }
    const nextClean = next.settings?.tracking?.cleanFrontMode ?? true;
    const modeChanged = state && cleanFrontMode !== nextClean;
    cleanFrontMode = nextClean;
    if (state && (state.model !== next.model || state.modelRevision !== next.modelRevision || modeChanged)) {
      displayModel(next.model, next.modelRevision).catch(showModelError);
    }
    state = next;
    expression = state.expression;
    if (panel) panel.update(state);
    else size(state.settings.frame);
  }
  if (!output) {
    panel = mountStudio(stage, size, async url => {
      const candidate = await newModel(url);
      candidate.destroy({ children: true });
    });
  }
  const initial = await fetch("/studio").then(response => response.json());
  readStudio({ data: JSON.stringify(initial) });
  await displayModel(state.model, state.modelRevision);
  const scene = new EventSource("/studio/live");
  scene.onmessage = readStudio;
  app.ticker.add(() => {
    const now = performance.now();
    renderTime = now;
    const elapsed = Math.min(app.ticker.elapsedMS, 80);
    followPose(values, target, elapsed);
    const fade = 1 - Math.exp(-elapsed / 105);
    for (const id of Object.keys(weights)) weights[id] += ((expression === id ? 1 : 0) - weights[id]) * fade;
    renderedPose = expressionPose(values, weights);
    if (usesDeformer) {
      const tracking = state.settings.tracking;
      coupleOpposingTurns(renderedPose);
      const neckTwist = renderedPose.ParamAngleX - renderedPose.ParamBodyAngleX * 9;
      if (Math.abs(neckTwist) > 22) {
        const excess = neckTwist - Math.sign(neckTwist) * 22;
        renderedPose.ParamBodyAngleX = Math.max(-10, Math.min(10, renderedPose.ParamBodyAngleX + (excess * .82) / 9));
      }
      limitHeadMovement(renderedPose, tracking.headMovementScale);
      limitBodyMovement(renderedPose, tracking.bodyMovementScale);
      renderedPose.bodyMovementScale = tracking.bodyMovementScale;
      renderedPose.ParamAngleY = softClampHeadAngle(renderedPose.ParamAngleY, tracking.headTurnMaxY);
      if (profiles) {
        const transform = { x: avatar.x - avatar.pivot.x * avatar.scale.x, y: avatar.y - avatar.pivot.y * avatar.scale.y,
          scaleX: avatar.scale.x * profiles.headLayer.scale.x, scaleY: avatar.scale.y * profiles.headLayer.scale.y,
          resolution: app.renderer.resolution };
        projection = profiles.render(renderedPose, now, tracking.headCenterCompensationX, transform);
        nativeSurfaces(projection, transform);
        renderedPose.ParamAngleX = softClampHeadAngle(renderedPose.ParamAngleX, tracking.headTurnMaxX);
      } else {
        renderedPose.ParamAngleX = softClampHeadAngle(renderedPose.ParamAngleX, tracking.headTurnMaxX);
        projection = {
          head: 1, body: 1, headTurn: 0, bodyTurn: 0,
          headShift: -(tracking.headCenterCompensationX ?? 0) * renderedPose.ParamAngleX / 90,
          mountX: 0, mountY: 0, neckX: 0, neckY: 0, neckTilt: 0,
        };
      }
    }
    model?.update(elapsed);
    relay(now);
  });
  connectMotion(output ? observeOutput(app, viewerVersion, () => ({
    meshMode: profileMeshMode, profileVertices: profiles?.vertexCount ?? 0,
    obsScene, avatarTransform: app.view.style.transform,
  })) : undefined);
  camera.addEventListener("click", () => changeCamera(cameraState === "ready" ? "stop" : "start"));
  calibrate.addEventListener("click", () => changeCamera("calibrate"));
  microphone.addEventListener("change", () => changeCamera(microphone.checked ? "mic/on" : "mic/off"));
  reset.addEventListener("click", () => {
    target = { ...neutralPose };
    resetSliders();
  });
  showStatus("Model ready. Camera is off.");
  camera.disabled = fieldset.disabled = reset.disabled = false;
}

window.addEventListener("load", () => load().catch((error) => {
  showStatus(`Model could not load. ${error.message}`);
  console.error(error);
}));

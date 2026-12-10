"use strict";

const bridge = window.studio;
const element = id => document.getElementById(id);
const poses = {
  Shock: { name: "Shock", guide: "Raise your brows, open your eyes wide, and drop your jaw." },
  Glare: { name: "Angry Glare", guide: "Lower your brows, narrow your eyes, and hold your mouth tense." },
  Smirk: { name: "Skeptical Smirk", guide: "Lift one corner of your mouth. Keep the other side relaxed." },
  Tongue: { name: "Tongue Out", guide: "Face the camera and stick your tongue out past your lower lip." },
};
const motions = {
  jaw: "Jaw opening", smile: "Smile", gazeX: "Horizontal gaze", gazeY: "Vertical gaze",
  browL: "Left brow", browR: "Right brow", turn: "Head turn", tilt: "Head tilt", sway: "Sway",
};

let state = {};
let selectedTab = "face";
let selectedFitTab = "take";
let selectedPose = "Shock";
let selectedCamera = "";
let cameraSignature = "";
let referenceUrl = "";
let cameraAction = "";
let fitAction = "";
let readRequest;
let readTimer;
let pollEpoch = 0;
let byteBounds = "";
let strengthChanged = false;
let cueSignature = "";
let motionSignature = "";
let cueRows = new Map();
let motionRows = new Map();
const messages = {};
const comparison = {
  wanted: false, active: false, epoch: 0, startRequest: null, stopRequest: null,
  frameRequest: null, timer: null, nextFrame: 0,
};

function setText(id, value) {
  const target = element(id);
  if (target.textContent !== value) target.textContent = value;
}

function setMessage(id, text, error = false) {
  const target = element(id);
  target.hidden = !text;
  target.dataset.error = String(error);
  setText(id, text || "");
}

function showMessage(id, value) {
  setMessage(id, value?.text, value?.error);
}

function errorText(error) {
  const text = error?.message || String(error || "Request failed.");
  return text.replace(/^Error invoking remote method '[^']+': (?:Error: )?/, "");
}

function percent(value) {
  return Number.isFinite(value) ? (value * 100).toFixed(1) : "";
}

function isFaceVisible() {
  return selectedTab === "face" && document.visibilityState !== "hidden";
}

async function refreshState() {
  if (!bridge || !isFaceVisible()) return;
  if (readRequest) return readRequest;
  readRequest = Promise.resolve().then(() => bridge.read()).then(snapshot => {
    state = snapshot || {};
    messages.connection = null;
    renderFace();
  }).catch(error => {
    messages.connection = { text: errorText(error), error: true };
    renderFace();
  }).finally(() => { readRequest = null; });
  return readRequest;
}

function updatePolling() {
  window.clearTimeout(readTimer);
  const epoch = ++pollEpoch;
  async function poll() {
    if (epoch !== pollEpoch || !isFaceVisible()) return;
    await refreshState();
    if (epoch === pollEpoch && isFaceVisible()) readTimer = window.setTimeout(poll, 360);
  }
  void poll();
}

async function runAction(group, name, body = {}, success = "") {
  const isCamera = group === "camera";
  if (!bridge || (isCamera ? cameraAction : fitAction)) return false;
  if (isCamera) cameraAction = name;
  else fitAction = name;
  messages[group] = null;
  renderFace();
  try {
    await bridge.action(name, body);
    if (readRequest) await readRequest;
    await refreshState();
    if (success) messages[group] = { text: success };
    return true;
  } catch (error) {
    messages[group] = { text: errorText(error), error: true };
    return false;
  } finally {
    if (isCamera) cameraAction = "";
    else fitAction = "";
    renderFace();
  }
}

function renderCamera() {
  const tracker = state.tracker;
  const devices = state.cameras?.cameras || [];
  const committed = state.cameras?.selected?.id;
  const cameraSelect = element("camera-device");
  const signature = JSON.stringify(devices);
  if (signature !== cameraSignature) {
    cameraSignature = signature;
    if (!devices.some(device => device.id === selectedCamera)) {
      selectedCamera = devices.some(device => device.id === committed) ? committed : (devices[0]?.id || "");
    }
    cameraSelect.replaceChildren();
    if (!devices.length) cameraSelect.add(new Option("No camera selected", ""));
    for (const device of devices) cameraSelect.add(new Option(device.name, device.id));
    cameraSelect.value = selectedCamera;
  }

  const offline = !tracker || Boolean(messages.connection);
  const available = !offline && ["off", "error"].includes(tracker.state);
  const tracking = tracker?.state === "ready" && tracker.face && tracker.calibrated && !tracker.frames?.stalled;
  const stateLabel = offline ? "Unavailable" : ({
    off: "Webcam off", starting: "Starting webcam", stopping: "Stopping webcam", error: "Camera unavailable",
    ready: tracking ? "Tracking" : "Finding your face",
  }[tracker.state] || "Unavailable");
  const busyLabel = {
    "start-webcam": "Starting webcam", "stop-webcam": "Stopping webcam", recenter: "Recentering",
  }[cameraAction];
  setText("webcam-status", busyLabel || stateLabel);
  element("webcam-status").dataset.active = String(Boolean(tracking && !busyLabel));
  element("camera-device").disabled = !available || Boolean(cameraAction);
  element("refresh-cameras").disabled = !bridge || Boolean(cameraAction);
  element("start-webcam").disabled = !available || !selectedCamera || Boolean(cameraAction);
  element("stop-webcam").disabled = offline || !["starting", "ready", "error"].includes(tracker?.state) || Boolean(cameraAction);
  element("recenter").disabled = offline || tracker?.state !== "ready" || !tracker.face ||
    Boolean(cameraAction || state.fit?.recording || fitAction.startsWith("/take/"));

  let guide;
  if (offline) guide = "Open the private seated studio to connect the tracker.";
  else if (tracker.state === "error" && tracker.message) guide = tracker.message;
  else if (tracker.state === "off") guide = "Choose a camera, then select Start webcam.";
  else if (tracker.state === "stopping") guide = "";
  else if (!tracking) guide = "Look straight into the camera and hold still.";
  else if (tracker.forwardTarget === "desk-tablet") guide = "Look into the Logitech for the tablet. Turn right for the TV or left for the mic.";
  else guide = "Select Recenter to face the mic. Turn right to face the TV.";
  if (cameraAction === "refresh-cameras") guide = "Finding connected cameras...";
  setText("webcam-guide", guide);
  const mouth = tracker?.pose?.ParamMouthOpenY;
  const motionLabel = element("webcam-motion");
  motionLabel.hidden = !tracking || !Number.isFinite(mouth);
  if (!motionLabel.hidden) setText("webcam-motion", "Mouth open " + Math.round(mouth * 100) + "%");
  showMessage("webcam-message", messages.camera || messages.connection);
}

function renderReference(fit) {
  const lockedPose = fit?.recording?.pose || fit?.pendingFit?.pose;
  if (Object.hasOwn(poses, lockedPose)) selectedPose = lockedPose;
  const pose = poses[selectedPose];
  const picker = element("pose-select");
  picker.value = selectedPose;
  picker.disabled = Boolean(lockedPose || fitAction);
  setText("reference-name", pose.name);
  setText("pose-guide", pose.guide);
  element("reference-media").dataset.pose = selectedPose;
  const url = state.refs?.[selectedPose] || "";
  const image = element("reference-image");
  image.alt = pose.name + " reference";
  if (url !== referenceUrl) {
    referenceUrl = url;
    if (url) {
      image.src = url;
      image.hidden = false;
      element("reference-placeholder").hidden = true;
    } else {
      image.removeAttribute("src");
      image.hidden = true;
      element("reference-placeholder").hidden = false;
    }
  }
  if (!url) {
    setText("reference-placeholder", state.refs ? "Reference unavailable" : "Loading the pose reference");
  }
}

function renderPosePreview(fit) {
  const busy = Boolean(fitAction || fit?.recording || messages.connection);
  const override = state.tracker?.expression && state.tracker.expression !== "auto";
  element("preview-pose").disabled = !fit || busy || fit.preview === selectedPose;
  element("follow-webcam").disabled = !fit || busy || !(fit.preview || override);
  const slider = element("preview-strength");
  slider.disabled = !fit || busy;
  if (!strengthChanged && fit?.preview && Number.isFinite(fit.previewStrength)) {
    slider.value = String(Math.round(100 * fit.previewStrength));
  }
  setText("preview-strength-value", slider.value + "%");

  const status = messages.pose?.text || (fitAction === "/preview" ? "Updating pose preview..." : (
    fit?.preview ? "Previewing " + (poses[fit.preview]?.name || fit.preview)
      : override ? "Preview override active"
      : fit?.camera?.state === "ready" ? "Following webcam"
      : ""
  ));
  element("pose-preview-status").dataset.error = String(Boolean(messages.pose?.error));
  setText("pose-preview-status", status);
}

function renderTake(fit) {
  const recording = fit?.recording;
  const phase = recording?.phase;
  const requirements = fit?.captureRequirements;
  const controls = fit?.captureControls;
  const draft = fit?.pendingFit;
  const hasDraft = draft?.status === "draft" && draft.pose === selectedPose;
  const result = fit?.result?.pose === selectedPose ? fit.result : null;
  const showResult = result && (!recording || phase === "awaitPose");
  const camera = fit?.camera;
  const tracking = camera?.state === "ready" && camera.face && camera.calibrated;
  const fitReady = tracking && camera.fitReady;
  const tongue = selectedPose === "Tongue";
  const hasSignal = !tongue || camera?.tongueAvailable;
  const idle = !fitAction && !messages.connection;
  const canStart = idle && !cameraAction && fitReady && hasSignal && !hasDraft;
  const poseName = poses[selectedPose].name;

  element("start-neutral").disabled = !(canStart && controls?.startNeutral && (!recording || recording.pose === selectedPose));
  element("stop-neutral").disabled = !(idle && controls?.stopNeutral && phase === "neutral");
  element("start-active").disabled = !(canStart && controls?.startPose && phase === "awaitPose");
  element("stop-active").disabled = !(idle && controls?.stopPose && phase === "pose");
  element("cancel-take").disabled = !(idle && controls?.cancel && recording);
  element("save-fit").disabled = !(idle && hasDraft);
  element("discard-fit").disabled = !(idle && hasDraft);
  for (const id of ["start-neutral", "stop-neutral", "start-active", "stop-active"]) {
    element(id).classList.toggle("primary", !element(id).disabled && (id !== "start-neutral" || phase !== "awaitPose"));
  }

  let title = "Connecting to pose service";
  let guide = "";
  const currentAction = {
    "/take/start": ["Hold neutral", "Relax your face. Starting neutral capture..."],
    "/take/neutral/stop": ["Checking neutral samples", ""],
    "/take/active/start": ["Hold " + poseName, "Match the reference. Starting active capture..."],
    "/take/stop": ["Fitting pose", ""],
    "/take/cancel": ["Canceling take", ""],
    "/fit/save": ["Saving fit", ""],
    "/fit/discard": ["Discarding fit", ""],
  }[fitAction];
  if (currentAction) {
    [title, guide] = currentAction;
  } else if (hasDraft) {
    title = "Fit ready to save";
    guide = "Try the pose on the raccoon before saving.";
  } else if (showResult && ["saved", "discarded"].includes(result.status)) {
    title = result.status === "saved" ? "Fit saved" : "Fit discarded";
    guide = "Select Start neutral when you are ready for a new take.";
  } else if (phase === "neutral") {
    title = "Hold neutral";
    guide = !fitReady ? "Face the camera to resume collecting samples."
      : !hasSignal ? "Wait for tongue tracking to resume."
      : "Keep your face relaxed. Select Stop neutral when finished.";
  } else if (phase === "awaitPose") {
    title = "Neutral ready";
    guide = !fitReady ? "Face the camera before starting the active pose."
      : !hasSignal ? "Wait for tongue tracking before starting the active pose."
      : tongue ? "Stick your tongue out past your lower lip. Check tongue visibility, then select Start active pose."
      : "Match the reference, then select Start active pose.";
  } else if (phase === "pose") {
    title = "Hold " + poseName;
    guide = !fitReady ? "Face the camera to resume collecting samples."
      : !hasSignal ? "Wait for tongue tracking to resume."
      : "Hold the pose. Select Stop active pose & fit when finished.";
  } else if (messages.connection || (Object.hasOwn(state, "fit") && !controls)) {
    title = "Capture controls unavailable";
    guide = "Check that the private seated studio is open.";
  } else if (fit && !tracking) {
    title = "Waiting for webcam";
    guide = "Start the webcam. Face the camera until tracking starts.";
  } else if (fit && !fitReady) {
    title = "Face the camera";
    guide = "Look straight into the camera and hold still.";
  } else if (fit && !hasSignal) {
    title = "Tongue tracking unavailable";
    guide = "Keep your face centered or restart the webcam.";
  } else if (fit) {
    title = "Ready for neutral";
    guide = tongue ? "Keep your face relaxed and tongue inside your mouth. Select Start neutral when ready."
      : "Relax your face and look into the camera. Select Start neutral when ready.";
  }
  setText("take-heading", title);
  setText("take-guide", guide);
  element("take-guide").hidden = !guide;

  const progress = [];
  if (hasDraft) progress.push("Draft from " + draft.samples + " pose samples");
  if (phase === "neutral") {
    progress.push("Neutral samples " + recording.neutralCount);
    if (requirements?.neutral) progress.push("Minimum " + requirements.neutral);
  } else if (phase === "awaitPose") {
    progress.push("Neutral samples saved " + recording.neutralCount);
  } else if (phase === "pose") {
    progress.push("Active samples " + recording.count);
    if (requirements?.pose) progress.push("Minimum " + requirements.pose);
  }
  if (tongue && fit) {
    const visibility = fit.currentCues?.Tongue?.[0]?.value;
    progress.push(Number.isFinite(visibility) ? "Tongue visibility " + percent(visibility) + "%" : "Tongue visibility unavailable");
  }
  setText("take-progress", progress.join("   |   "));
  element("take-progress").hidden = !progress.length;

  const response = showResult && !["saved", "discarded"].includes(result.status) ? {
    text: result.message || result.summary, error: !result.ok,
  } : null;
  const help = fit && !recording && !hasDraft && !result ? { text: "Takes collect numeric tracking samples on this computer." } : null;
  showMessage("take-message", messages.take || (!currentAction && (response || help)));
}

function tableCell(tr, tag, text = "") {
  const cell = document.createElement(tag);
  cell.textContent = text;
  if (tag === "th") cell.scope = "row";
  tr.append(cell);
  return cell;
}

function percentInput(tr, label, value, min, max) {
  const input = document.createElement("input");
  input.type = "number";
  input.step = "0.1";
  input.min = String(min);
  input.max = String(max);
  input.inputMode = "decimal";
  input.className = "table-edit";
  input.setAttribute("aria-label", label);
  input.value = percent(value);
  input.title = label + " from " + min + "% to " + max + "%";
  tableCell(tr, "td").append(input);
  return input;
}

function readPercent(input, original, min, max, label) {
  if (Number.isFinite(original) && input.value === percent(original)) return original;
  const value = input.valueAsNumber;
  if (!Number.isFinite(value) || value < min || value > max) {
    throw new Error("Enter " + label + " from " + min + "% to " + max + "%.");
  }
  return value / 100;
}

function renderCues(fit) {
  const draft = fit?.pendingFit?.pose === selectedPose ? fit.pendingFit : null;
  const saved = fit?.profile?.[selectedPose];
  const live = fit?.currentCues?.[selectedPose] || [];
  const active = draft || saved;
  const cues = active?.cues || live.map(({ id, label }) => ({ id, label }));
  const signature = JSON.stringify([selectedPose, Boolean(draft), cues]);
  const editable = Boolean(saved && !draft && !fit?.recording && !fitAction && !messages.connection);
  setText("cue-summary", draft ? "Draft fit from " + draft.samples + " samples. Save or discard it in Webcam take."
    : saved ? "Saved fit from " + saved.samples + " samples. Edit Trigger and Full."
    : "Complete a take to set cue thresholds.");
  if (signature !== cueSignature) {
    cueSignature = signature;
    cueRows = new Map();
    const rows = element("cue-rows");
    rows.replaceChildren();
    for (const cue of cues) {
      const tr = document.createElement("tr");
      tableCell(tr, "th", cue.label);
      const liveCell = tableCell(tr, "td", "—");
      tableCell(tr, "td", percent(cue.neutral) || "—");
      const trigger = percentInput(tr, cue.label + " trigger", cue.start, 0, 300);
      const full = percentInput(tr, cue.label + " full", cue.full, 0, 300);
      if (Number.isFinite(cue.restHigh)) trigger.title = "Neutral floor " + percent(cue.restHigh) + "%";
      if (Number.isFinite(cue.max)) full.title = "Reachable limit " + percent(cue.max) + "%";
      cueRows.set(cue.id, { cue, liveCell, trigger, full });
      rows.append(tr);
    }
  }
  const liveById = new Map(live.map(cue => [cue.id, cue.value]));
  for (const [id, row] of cueRows) {
    const value = percent(liveById.get(id)) || "—";
    if (row.liveCell.textContent !== value) row.liveCell.textContent = value;
    row.trigger.disabled = !editable;
    row.full.disabled = !editable;
  }
  element("apply-cues").disabled = !editable;
  element("undo-fit").disabled = Boolean(draft || fit?.recording || fitAction || messages.connection || !fit?.canUndo?.[selectedPose]);
  showMessage("cue-message", messages.cues || (fitAction === "/fit/tune" || fitAction === "/fit/undo" ?
    { text: "Applying fit changes..." } : null));
}

async function saveCues() {
  try {
    let changed = false;
    const cues = [];
    for (const [id, { cue, trigger, full }] of cueRows) {
      const start = readPercent(trigger, cue.start, 0, 300, cue.label + " trigger");
      const end = readPercent(full, cue.full, 0, 300, cue.label + " full");
      if (start !== cue.start || end !== cue.full) {
        if (start < Math.max(0, cue.restHigh || 0)) {
          throw new Error("Raise " + cue.label + " trigger to " + Math.ceil(cue.restHigh * 1000) / 10 + "% or higher.");
        }
        if (end - start < .009999) throw new Error("Set " + cue.label + " full at least 1 point above its trigger.");
        if (end > (cue.max ?? 3) + .000001) {
          throw new Error("Set " + cue.label + " full to " + Math.floor((cue.max ?? 3) * 1000) / 10 + "% or lower.");
        }
        changed = true;
      }
      cues.push({ id, start, full: end });
    }
    if (!changed) throw new Error("No cue edits to save.");
    await runAction("cues", "/fit/tune", { pose: selectedPose, cues }, "Cue edits saved.");
  } catch (error) {
    messages.cues = { text: errorText(error), error: true };
    renderCues(state.fit);
  }
}

function renderMotion(fit) {
  const motion = fit?.motion;
  const ranges = fit?.motionRanges;
  const editable = Boolean(motion && ranges && !fit?.recording && !fitAction && !messages.connection);
  const signature = JSON.stringify([motion, ranges]);
  if (signature !== motionSignature) {
    motionSignature = signature;
    motionRows = new Map();
    const rows = element("motion-rows");
    rows.replaceChildren();
    if (motion && ranges) {
      for (const [id, label] of Object.entries(motions)) {
        const tr = document.createElement("tr");
        const range = ranges[id] || {};
        tableCell(tr, "th", label);
        const liveCell = tableCell(tr, "td", "—");
        const start = percentInput(tr, label + " start", range.start, 0, 100);
        const full = percentInput(tr, label + " full", range.full, 0, 100);
        const gain = percentInput(tr, label + " strength", motion[id], 0, 200);
        const speed = percentInput(tr, label + " speed", range.speed, 25, 250);
        motionRows.set(id, { label, liveCell, start, full, gain, speed, range, originalGain: motion[id] });
        rows.append(tr);
      }
    }
  }
  for (const [id, row] of motionRows) {
    const input = fit?.motionInput?.[id];
    const value = Number.isFinite(input) ? percent(Math.abs(input)) : "—";
    if (row.liveCell.textContent !== value) row.liveCell.textContent = value;
    for (const field of [row.start, row.full, row.gain, row.speed]) field.disabled = !editable;
  }
  element("apply-motion").disabled = !editable;
  element("motion-defaults").disabled = !editable;
  showMessage("motion-message", messages.motion || (fitAction === "/motion" ? { text: "Applying motion settings..." } : null));
}

async function saveMotion() {
  try {
    const motion = { ranges: {} };
    for (const [id, row] of motionRows) {
      const start = readPercent(row.start, row.range.start, 0, 100, row.label + " start");
      const full = readPercent(row.full, row.range.full, 0, 100, row.label + " full");
      if (full - start < .009999) throw new Error("Set " + row.label + " full at least 1 point above its start.");
      motion[id] = readPercent(row.gain, row.originalGain, 0, 200, row.label + " strength");
      motion.ranges[id] = { start, full, speed: readPercent(row.speed, row.range.speed, 25, 250, row.label + " speed") };
    }
    await runAction("motion", "/motion", motion, "Motion settings saved.");
  } catch (error) {
    messages.motion = { text: errorText(error), error: true };
    renderMotion(state.fit);
  }
}

function setFrame(id, data, prefix) {
  const image = element(id + "-frame");
  const placeholder = element(id + "-frame-placeholder");
  const valid = typeof data === "string" && data.startsWith(prefix);
  if (valid) {
    if (image.getAttribute("src") !== data) image.src = data;
  } else {
    image.removeAttribute("src");
  }
  image.hidden = !valid;
  placeholder.hidden = valid;
}

function clearComparisonFrames() {
  setFrame("webcam", null, "data:image/jpeg;base64,");
  setFrame("avatar", null, "data:image/png;base64,");
}

function renderComparison() {
  const fit = state.fit;
  const hasService = Boolean(fit?.comparison && !messages.connection);
  const visible = isFaceVisible() && comparison.wanted && comparison.active;
  element("reference-card").dataset.comparing = String(visible);
  element("comparison-panes").hidden = !visible;
  element("start-preview").disabled = !hasService || fit.camera?.state !== "ready" ||
    Boolean(comparison.wanted || comparison.startRequest || comparison.stopRequest || cameraAction);
  element("stop-preview").disabled = Boolean(comparison.stopRequest) || !(comparison.wanted || fit?.comparison?.active);
  const status = messages.comparison?.text || (comparison.stopRequest ? "Stopping preview..."
    : comparison.wanted && !comparison.active ? "Starting preview..."
    : visible ? "Preview is on."
    : !hasService ? "Comparison preview unavailable."
    : fit.camera?.state !== "ready" ? "Start the webcam to enable preview."
    : "Show your webcam and raccoon side by side.");
  element("comparison-status").dataset.error = String(Boolean(messages.comparison?.error));
  setText("comparison-status", status);
}

function queueFrame(epoch) {
  if (!comparison.wanted || !comparison.active || !isFaceVisible() || epoch !== comparison.epoch || comparison.frameRequest) return;
  window.clearTimeout(comparison.timer);
  comparison.timer = window.setTimeout(() => void readComparisonFrame(epoch),
    Math.max(0, comparison.nextFrame - performance.now()));
}

async function readComparisonFrame(epoch) {
  if (!comparison.wanted || !comparison.active || !isFaceVisible() || epoch !== comparison.epoch || comparison.frameRequest) return;
  comparison.nextFrame = performance.now() + 167;
  const request = Promise.resolve().then(() => {
    if (!comparison.wanted || !comparison.active || !isFaceVisible() || epoch !== comparison.epoch) return null;
    return bridge.comparisonFrame();
  });
  comparison.frameRequest = request;
  try {
    const frame = await request;
    if (!comparison.wanted || !isFaceVisible() || epoch !== comparison.epoch) return;
    if (!frame?.active) throw new Error("Preview disconnected. Select Start preview to reconnect.");
    setFrame("webcam", frame.camera, "data:image/jpeg;base64,");
    setFrame("avatar", frame.avatar, "data:image/png;base64,");
  } catch (error) {
    if (epoch === comparison.epoch) {
      messages.comparison = { text: errorText(error), error: true };
      void stopComparison({ keepMessage: true });
    }
  } finally {
    if (comparison.frameRequest === request) comparison.frameRequest = null;
    queueFrame(comparison.epoch);
  }
}

async function startComparison() {
  if (!bridge || comparison.wanted || comparison.startRequest || comparison.stopRequest || !isFaceVisible()) return;
  const epoch = ++comparison.epoch;
  comparison.wanted = true;
  messages.comparison = null;
  const request = Promise.resolve().then(() => bridge.action("/compare/start", {}));
  comparison.startRequest = request;
  renderComparison();
  try {
    await request;
    if (epoch !== comparison.epoch || !comparison.wanted || !isFaceVisible()) return;
    comparison.active = true;
    comparison.nextFrame = 0;
    queueFrame(epoch);
    await refreshState();
  } catch (error) {
    if (epoch === comparison.epoch) {
      comparison.wanted = false;
      comparison.active = false;
      messages.comparison = { text: errorText(error), error: true };
    }
  } finally {
    if (comparison.startRequest === request) comparison.startRequest = null;
    renderComparison();
  }
}

async function stopComparison({ keepMessage = false } = {}) {
  const shouldStop = comparison.wanted || comparison.active || state.fit?.comparison?.active || comparison.startRequest;
  comparison.wanted = false;
  comparison.active = false;
  comparison.epoch++;
  window.clearTimeout(comparison.timer);
  clearComparisonFrames();
  if (!keepMessage) messages.comparison = null;
  if (!bridge || !shouldStop || comparison.stopRequest) {
    renderComparison();
    return;
  }
  const startRequest = comparison.startRequest;
  const request = Promise.resolve().then(async () => {
    await startRequest?.catch(() => {});
    return bridge.action("/compare/stop", {});
  });
  comparison.stopRequest = request;
  renderComparison();
  try {
    await request;
    if (state.fit?.comparison) state.fit.comparison.active = false;
    if (readRequest) await readRequest;
    await refreshState();
  } catch (error) {
    messages.comparison = { text: errorText(error), error: true };
  } finally {
    if (comparison.stopRequest === request) comparison.stopRequest = null;
    renderComparison();
  }
}

function renderFace() {
  const fit = state.fit;
  renderCamera();
  renderReference(fit);
  renderPosePreview(fit);
  renderTake(fit);
  renderCues(fit);
  renderMotion(fit);
  renderComparison();
}

function reportByteBounds() {
  if (!bridge || selectedTab !== "byte") return;
  const rect = element("byte-surface").getBoundingClientRect();
  if (rect.width < 1 || rect.height < 1) return;
  const bounds = { x: rect.x, y: rect.y, width: rect.width, height: rect.height };
  const signature = JSON.stringify(bounds);
  if (signature === byteBounds) return;
  byteBounds = signature;
  void bridge.selectTab("byte", bounds).then(() => {
    if (selectedTab === "byte") setMessage("byte-message", "");
  }).catch(error => {
    byteBounds = "";
    if (selectedTab === "byte") setMessage("byte-message", errorText(error), true);
  });
}

function selectAppTab(tab) {
  if (tab === selectedTab) return;
  selectedTab = tab;
  byteBounds = "";
  for (const id of ["face", "byte"]) {
    element(id + "-tab").setAttribute("aria-selected", String(tab === id));
    element(id + "-view").hidden = tab !== id;
  }
  if (tab === "byte") {
    if (comparison.wanted || comparison.active || comparison.startRequest) void stopComparison();
    window.requestAnimationFrame(reportByteBounds);
  } else if (bridge) {
    void bridge.selectTab("face").catch(error => {
      messages.connection = { text: errorText(error), error: true };
      renderFace();
    });
  }
  updatePolling();
  renderFace();
}

function selectFitTab(tab) {
  selectedFitTab = tab;
  for (const id of ["take", "cues", "motion"]) {
    element(id + "-tab").setAttribute("aria-selected", String(tab === id));
    element(id + "-view").hidden = tab !== id;
  }
}

function bindTabs(ids, select, active) {
  for (const id of ids) {
    const tab = element(id + "-tab");
    tab.addEventListener("click", () => select(id));
    tab.addEventListener("keydown", event => {
      const index = ids.indexOf(active());
      const next = event.key === "ArrowRight" ? ids[(index + 1) % ids.length]
        : event.key === "ArrowLeft" ? ids[(index + ids.length - 1) % ids.length]
        : event.key === "Home" ? ids[0] : event.key === "End" ? ids.at(-1) : null;
      if (next) {
        event.preventDefault();
        select(next);
        element(next + "-tab").focus();
      }
    });
  }
}

const on = (id, event, handler) => element(id).addEventListener(event, handler);
const click = (id, handler) => on(id, "click", handler);

bindTabs(["face", "byte"], selectAppTab, () => selectedTab);
bindTabs(["take", "cues", "motion"], selectFitTab, () => selectedFitTab);
new ResizeObserver(reportByteBounds).observe(element("byte-surface"));
window.addEventListener("resize", reportByteBounds);
document.addEventListener("visibilitychange", () => {
  if (!isFaceVisible() && (comparison.wanted || comparison.active || comparison.startRequest)) void stopComparison();
  updatePolling();
});
on("reference-image", "error", () => {
  element("reference-image").hidden = true;
  element("reference-placeholder").hidden = false;
  setText("reference-placeholder", "Reference unavailable");
});
on("camera-device", "change", event => { selectedCamera = event.target.value; renderCamera(); });
on("pose-select", "change", event => {
  selectedPose = event.target.value;
  messages.pose = messages.take = messages.cues = null;
  renderFace();
});
click("refresh-cameras", () => runAction("camera", "refresh-cameras"));
click("start-webcam", () => runAction("camera", "start-webcam", { id: selectedCamera }));
click("recenter", () => runAction("camera", "recenter"));
click("stop-webcam", () => {
  if (comparison.wanted || comparison.active || comparison.startRequest) void stopComparison();
  void runAction("camera", "stop-webcam");
});

const currentStrength = () => Number(element("preview-strength").value) / 100;
on("preview-strength", "input", () => {
  strengthChanged = true;
  setText("preview-strength-value", element("preview-strength").value + "%");
});
on("preview-strength", "change", async () => {
  const preview = state.fit?.preview;
  if (preview) await runAction("pose", "/preview", { pose: preview, strength: currentStrength() });
  strengthChanged = false;
  renderPosePreview(state.fit);
});
click("preview-pose", () => runAction("pose", "/preview", { pose: selectedPose, strength: currentStrength() }));
click("follow-webcam", () => runAction("pose", "/preview", { pose: null }));
click("start-preview", startComparison);
click("stop-preview", () => stopComparison());

click("start-neutral", () => runAction("take", "/take/start", { pose: selectedPose }));
click("stop-neutral", () => runAction("take", "/take/neutral/stop"));
click("start-active", () => runAction("take", "/take/active/start"));
click("stop-active", () => runAction("take", "/take/stop"));
click("cancel-take", () => runAction("take", "/take/cancel", {}, "Take canceled."));
click("save-fit", () => runAction("take", "/fit/save", { pose: selectedPose }));
click("discard-fit", () => runAction("take", "/fit/discard", { pose: selectedPose }));
click("apply-cues", saveCues);
click("undo-fit", () => runAction("cues", "/fit/undo", { pose: selectedPose }, "Last fit change undone."));
click("apply-motion", saveMotion);
click("motion-defaults", () => {
  motionSignature = "";
  return runAction("motion", "/motion", { reset: true }, "Motion defaults restored.");
});

renderFace();
updatePolling();

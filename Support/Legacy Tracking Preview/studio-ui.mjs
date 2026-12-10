import { anchoringRanges, expressions, framingPresets, validKeys } from "./settings.mjs";
import { modelReferences } from "./model-files.mjs";

export async function studioPost(route, payload) {
  const response = await fetch(`/studio/${route}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "The studio could not save the change.");
  return result;
}

const percent = value => `${Math.round(value * 100)}%`;
const degrees = value => `${value}°`;
const anchoringKey = "ember-kettle-studio.anchoring";

const fields = {
  turnRange: degrees,
  swivelRange: degrees,
  smoothing: percent,
  headMovementScale: percent,
  bodyMovementScale: percent,
  lipGain: percent,
  noiseGate: value => `${value} dBFS`,
  bodyFollowRatioX: percent,
  bodyFollowRatioY: percent,
  bodyFollowRatioZ: percent,
  headTurnMaxX: degrees,
  headTurnMaxY: degrees,
  headCenterCompensationX: value => `${value} px`,
};

function readBase64(file) {
  return new Promise((resolve, reject) => {
    const stream = new FileReader();
    stream.onload = () => resolve(stream.result.slice(stream.result.indexOf(",") + 1));
    stream.onerror = () => reject(new Error(`Could not read ${file.name}.`));
    stream.readAsDataURL(file);
  });
}

async function fromDrop(transfer) {
  const entries = Array.from(transfer.items, item => item.webkitGetAsEntry?.()).filter(Boolean);
  if (!entries.some(entry => entry.isDirectory)) {
    return Array.from(transfer.files, file => [file.name, file]);
  }
  const files = [];
  async function scan(entry, prefix) {
    if (files.length >= 150) throw new Error("Drop only the folder with the Cubism export.");
    if (entry.isFile) {
      const file = await new Promise((resolve, reject) => entry.file(resolve, reject));
      files.push([`${prefix}${entry.name}`, file]);
      return;
    }
    const reader = entry.createReader();
    for (;;) {
      const batch = await new Promise((resolve, reject) => reader.readEntries(resolve, reject));
      if (!batch.length) break;
      for (const child of batch) await scan(child, `${prefix}${entry.name}/`);
    }
  }
  for (const entry of entries) await scan(entry, "");
  return files;
}

async function prepareExport(entries) {
  const fromFolder = new Map(entries);
  const manifests = [...fromFolder.keys()].filter(path => path.toLowerCase().endsWith(".model3.json"));
  if (manifests.length !== 1) throw new Error("Select a folder with exactly one model3.json file.");
  const manifest = manifests[0];
  const folder = manifest.slice(0, manifest.lastIndexOf("/") + 1);
  const name = manifest.slice(folder.length);
  const references = modelReferences(JSON.parse(await fromFolder.get(manifest).text()));
  let size = 0;
  const files = {};
  for (const path of [name, ...references]) {
    const file = fromFolder.get(folder + path);
    if (!file) throw new Error(`The export is missing ${path}.`);
    size += file.size;
    if (size > 35 * 1024 * 1024) throw new Error("The Cubism export exceeds 35 MB.");
    files[path] = await readBase64(file);
  }
  return { name, files };
}

export function mountStudio(stage, onFrame, testModel) {
  const byId = id => document.getElementById(id);
  const result = byId("studio-result");
  const parameterList = byId("model-parameters");
  const modelFields = new Map();
  const buttons = new Map();
  const selectors = new Map();
  let state;
  let frame;
  let drag;
  let zoomTimer;
  let busy = false;
  let checkedAnchoring = false;

  async function change(route, data) {
    try {
      const next = await studioPost(route, data);
      if (next.settings) update(next);
      return next;
    } catch (error) {
      result.textContent = error.message;
      throw error;
    }
  }

  function save(data) {
    change("settings", data).catch(() => {});
  }

  for (const [id, format] of Object.entries(fields)) {
    const input = byId(id);
    const label = input.previousElementSibling;
    input.addEventListener("input", () => { label.textContent = format(input.valueAsNumber); });
    input.addEventListener("change", () => save({ tracking: { [id]: input.valueAsNumber } }));
  }
  for (const id of ["mirror", "linkBlinks", "cleanFrontMode", "trackShoulders"]) {
    byId(id).addEventListener("change", event => save({ tracking: { [id]: event.target.checked } }));
  }
  byId("globalHotkeys").addEventListener("change", event => save({ globalHotkeys: event.target.checked }));

  for (const [id, { label }] of Object.entries(expressions)) {
    const row = document.createElement("div");
    row.className = "binding";
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = label;
    button.addEventListener("click", () => change("expression", { name: id }).catch(() => {}));
    const select = document.createElement("select");
    select.setAttribute("aria-label", `${label} shortcut`);
    for (const key of validKeys) select.add(new Option(`Alt + Shift + ${key}`, key));
    select.addEventListener("change", () => save({ hotkeys: { [id]: select.value } }));
    row.append(button, select);
    byId("expressions").append(row);
    selectors.set(id, select);
    buttons.set(id, button);
  }
  window.addEventListener("keydown", event => {
    if (event.repeat || !event.altKey || !event.shiftKey || event.ctrlKey || !state) return;
    const id = Object.keys(expressions).find(name => state.settings.hotkeys[name] === event.key);
    if (!id || state.registered.includes(id)) return;
    event.preventDefault();
    change("expression", { name: id }).catch(() => {});
  });
  for (const [id, label] of Object.entries({ close: "Close-up", bust: "Bust", half: "Half body" })) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = label;
    button.addEventListener("click", () => save({ frame: framingPresets[id] }));
    byId("presets").append(button);
  }
  const showFrame = next => { frame = next; onFrame(frame); };
  stage.addEventListener("wheel", event => {
    if (!frame) return;
    event.preventDefault();
    const zoom = Math.max(.65, Math.min(2.35, frame.zoom * Math.exp(-event.deltaY * .0015)));
    showFrame({ ...frame, zoom });
    clearTimeout(zoomTimer);
    zoomTimer = setTimeout(() => save({ frame }), 140);
  }, { passive: false });
  stage.addEventListener("pointerdown", event => {
    if (!frame || event.button !== 0) return;
    stage.setPointerCapture(event.pointerId);
    drag = { frame, x: event.clientX, y: event.clientY };
  });
  stage.addEventListener("pointermove", event => {
    if (!drag) return;
    showFrame({ ...frame, x: drag.frame.x + (event.clientX - drag.x) / stage.clientWidth,
      y: drag.frame.y + (event.clientY - drag.y) / stage.clientHeight });
  });
  function finishDrag() {
    if (!drag) return;
    drag = undefined;
    save({ frame });
  }
  stage.addEventListener("pointerup", finishDrag);
  stage.addEventListener("lostpointercapture", finishDrag);
  stage.addEventListener("dragover", event => {
    event.preventDefault();
    stage.classList.add("stage-drag");
  });
  stage.addEventListener("dragleave", () => stage.classList.remove("stage-drag"));
  stage.addEventListener("drop", event => {
    event.preventDefault();
    stage.classList.remove("stage-drag");
    result.closest("details").open = true;
    importModel(fromDrop(event.dataTransfer));
  });
  byId("model-folder").addEventListener("change", event => {
    importModel(Array.from(event.target.files, file => [file.webkitRelativePath || file.name, file]));
    event.target.value = "";
  });
  byId("choose-model").addEventListener("click", () => byId("model-folder").click());
  async function importModel(entries) {
    if (busy) return;
    busy = true;
    result.textContent = "Checking the Cubism export…";
    try {
      const candidate = await studioPost("model", await prepareExport(await entries));
      await testModel(candidate.url);
      await change("model/current", { id: candidate.id });
      result.textContent = "Model loaded.";
    } catch (error) {
      result.textContent = error.message || "Could not load the selected model.";
    } finally { busy = false; }
  }
  byId("reload-model").addEventListener("click", async () => {
    try { await change("model/reload", {}); result.textContent = "Reload requested."; }
    catch (error) { result.textContent = error.message || "Could not reload the model."; }
  });
  byId("restore-model").addEventListener("click", () => change("model/current", { id: null }).catch(() => {}));

  byId("export-settings").addEventListener("click", () => {
    if (!state) return;
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([JSON.stringify(state.settings, null, 2)], { type: "application/json" }));
    link.download = "Boromar Studio.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  });
  byId("import-settings").addEventListener("change", async event => {
    const [file] = event.target.files;
    event.target.value = "";
    if (!file) return;
    try {
      if (file.size > 8192) throw new Error("Select a Studio settings JSON file under 8 KB.");
      await change("settings", JSON.parse(await file.text()));
      result.textContent = "Settings imported.";
    } catch (error) { result.textContent = error.message; }
  });
  byId("choose-settings").addEventListener("click", () => byId("import-settings").click());

  function update(next) {
    state = next;
    try {
      const ids = Object.keys(anchoringRanges);
      if (next.anchoringSaved) {
        const anchoring = Object.fromEntries(ids.map(id => [id, next.settings.tracking[id]]));
        localStorage.setItem(anchoringKey, JSON.stringify(anchoring));
      } else if (!checkedAnchoring) {
        const cached = JSON.parse(localStorage.getItem(anchoringKey));
        const tracking = Object.fromEntries(ids.filter(id => Number.isFinite(cached?.[id]))
          .map(id => [id, cached[id]]));
        if (Object.keys(tracking).length) save({ tracking });
      }
    } catch { /* The studio file still works when browser storage is unavailable. */ }
    checkedAnchoring = true;
    if (!drag) showFrame(next.settings.frame);
    for (const [id, format] of Object.entries(fields)) {
      const input = byId(id);
      if (document.activeElement !== input) input.value = next.settings.tracking[id];
      input.previousElementSibling.textContent = format(input.valueAsNumber);
    }
    for (const id of ["mirror", "linkBlinks", "cleanFrontMode", "trackShoulders"]) byId(id).checked = next.settings.tracking[id];
    byId("globalHotkeys").checked = next.settings.globalHotkeys;
    byId("hotkey-status").textContent = next.settings.globalHotkeys
      ? next.registered.length === buttons.size ? "Hotkeys work while the game has focus."
        : `${next.registered.length} of ${buttons.size} gaming hotkeys available.`
      : "Hotkeys work when these controls have focus.";
    for (const [id, button] of buttons) {
      button.setAttribute("aria-pressed", String(next.expression === id));
      const select = selectors.get(id);
      select.value = next.settings.hotkeys[id];
      const assigned = Object.entries(next.settings.hotkeys).filter(([name]) => name !== id).map(([, key]) => key);
      for (const option of select.options) option.disabled = assigned.includes(option.value);
    }
  }

  function showParameters(parameters) {
    modelFields.clear();
    parameterList.replaceChildren();
    parameters.ids.forEach((id, i) => {
      const row = document.createElement("div");
      row.className = "model-parameter";
      const name = document.createElement("span"), value = document.createElement("output");
      name.textContent = id;
      value.textContent = parameters.keyCounts[i] ? parameters.defaultValues[i].toFixed(2) : "No keyforms";
      if (parameters.keyCounts[i]) modelFields.set(id, value);
      row.append(name, value);
      parameterList.append(row);
    });
  }

  function updateParameter(id, value) {
    if (byId("inspector").open && modelFields.has(id)) modelFields.get(id).textContent = value.toFixed(2);
  }

  return { update, showParameters, updateParameter };
}

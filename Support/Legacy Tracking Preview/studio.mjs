import { spawn } from "node:child_process";
import { randomUUID } from "node:crypto";
import { mkdir, readFile, rename, rm, writeFile } from "node:fs/promises";
import { dirname } from "node:path";
import { createInterface } from "node:readline";
import { anchoringRanges, expressions, studioSettings } from "./settings.mjs";
import { modelPath, modelReferences, originalModel, resourceType } from "./model-files.mjs";

export async function createStudio(settingsFile, python, shortcutScript, onSettings) {
  let saved;
  if (settingsFile) {
    try { saved = JSON.parse(await readFile(settingsFile, "utf8")); } catch { saved = undefined; }
  }
  let settings = studioSettings(saved ?? {});
  let anchoringSaved = Object.keys(anchoringRanges).some(id => Object.hasOwn(saved?.tracking ?? {}, id));
  let expression = null;
  let active, draft;
  let modelRevision = 0;
  let registered = [];
  let hotkeyWorker;
  let shortcutRevision = "";
  let closing = false;
  let save = Promise.resolve();
  const viewers = new Set();

  function snapshot() {
    const model = active ? `/import/${active.id}/${encodeURIComponent(active.name)}` : originalModel;
    return { settings, anchoringSaved, expression, model, modelRevision, registered };
  }

  function broadcast() {
    const event = `data: ${JSON.stringify(snapshot())}\n\n`;
    for (const viewer of viewers) {
      if (!viewer.writableNeedDrain) viewer.write(event);
    }
  }

  function setExpression(name, toggle = true) {
    if (name !== null && !Object.hasOwn(expressions, name)) throw new Error("Unknown expression.");
    expression = toggle && expression === name ? null : name;
    broadcast();
  }

  function syncHotkeys() {
    if (!settingsFile) return;
    const desired = !closing && settings.globalHotkeys ? JSON.stringify(settings.hotkeys) : "";
    if (hotkeyWorker) {
      if (shortcutRevision !== desired && !hotkeyWorker.stdin.writableEnded) hotkeyWorker.stdin.end();
      return;
    }
    registered = [];
    if (!desired) return;
    shortcutRevision = desired;
    const child = spawn(python, [shortcutScript, desired], { windowsHide: true, stdio: ["pipe", "pipe", "ignore"] });
    hotkeyWorker = child;
    child.stdin.on("error", () => {});
    child.on("error", () => {});
    createInterface({ input: child.stdout }).on("line", line => {
      if (child.stdin.writableEnded) return;
      try {
        const report = JSON.parse(line);
        if (Array.isArray(report.registered)) {
          registered = report.registered.filter(name => Object.hasOwn(expressions, name));
          broadcast();
        } else if (Object.hasOwn(expressions, report.expression)) {
          setExpression(report.expression);
        }
      } catch { /* Ignore incomplete reads from a stopped process. */ }
    });
    child.on("close", () => {
      hotkeyWorker = undefined;
      registered = [];
      broadcast();
      if (!closing && settings.globalHotkeys && JSON.stringify(settings.hotkeys) !== shortcutRevision) syncHotkeys();
    });
  }

  function configure(input) {
    if (!input || typeof input !== "object" || Array.isArray(input)) throw new Error("Invalid studio settings.");
    const change = save.then(async () => {
      const next = studioSettings(input, settings);
      if (settingsFile) {
        const temp = `${settingsFile}.tmp`;
        await mkdir(dirname(settingsFile), { recursive: true });
        try {
          await writeFile(temp, JSON.stringify(next, null, 2), "utf8");
          await rename(temp, settingsFile);
        } finally {
          await rm(temp, { force: true });
        }
      }
      settings = next;
      anchoringSaved = true;
      onSettings(settings.tracking);
      syncHotkeys();
      broadcast();
    });
    save = change.catch(() => {});
    return change;
  }

  function modelCandidate(input) {
    if (!input || !modelPath(input.name) || !input.name.endsWith(".model3.json") ||
        input.name.includes("/") || !input.files || typeof input.files !== "object") {
      throw new Error("Select a folder with one Cubism model export.");
    }
    const get = name => {
      const encoded = Object.hasOwn(input.files, name) && input.files[name];
      if (typeof encoded !== "string" || !encoded.length) throw new Error(`The export is missing ${name}.`);
      const data = Buffer.from(encoded, "base64");
      if (!data.length) throw new Error(`The export has an empty file named ${name}.`);
      return data;
    };
    const model = get(input.name);
    const definition = JSON.parse(model);
    const paths = modelReferences(definition);
    const files = new Map([[input.name, model]]);
    for (const name of paths) files.set(name, get(name));
    if (files.get(definition.FileReferences.Moc).subarray(0, 4).toString("ascii") !== "MOC3") {
      throw new Error("The selected MOC3 file is invalid.");
    }
    draft = { id: randomUUID(), name: input.name, files };
    return { id: draft.id, url: `/import/${draft.id}/${encodeURIComponent(draft.name)}` };
  }

  function applyModel(id) {
    if (id !== null && draft?.id !== id) throw new Error("The selected model preview expired.");
    active = id === null ? undefined : draft;
    draft = undefined;
    modelRevision++;
    setExpression(null, false);
  }

  function reloadModel() {
    modelRevision++;
    broadcast();
  }

  function importedAsset(pathname) {
    const [, , id, ...rest] = pathname.split("/");
    const filename = rest.join("/");
    const model = id === active?.id ? active : id === draft?.id ? draft : undefined;
    const data = model?.files.get(filename);
    return data && [data, resourceType(filename)];
  }

  function close() {
    closing = true;
    syncHotkeys();
    for (const viewer of viewers) viewer.end();
  }

  return { snapshot, configure, setExpression, modelCandidate, applyModel, reloadModel,
    importedAsset, viewers, syncHotkeys, close };
}

import { createServer } from "node:http";
import { startFigureServer } from "./figure360/server.mjs";
import { createHash } from "node:crypto";
import { createReadStream } from "node:fs";
import { readFile, realpath, stat } from "node:fs/promises";
import { isAbsolute, join, relative } from "node:path";
import { fileURLToPath } from "node:url";
import { parameterLimits } from "./tracking.mjs";
import { cameraController } from "./camera.mjs";
import { createStudio } from "./studio.mjs";
import { modelPath, modelReferences } from "./model-files.mjs";
import { sceneResolution } from "./output-size.mjs";

const preview = fileURLToPath(new URL(".", import.meta.url));
const modules = join(preview, "node_modules");
const models = join(preview, "../runtime/Boromar");
const broadcast = join(process.env.LOCALAPPDATA, "WoW Broadcast");
const port = Number(process.env.EMBER_PREVIEW_PORT ?? 17838);
const meshMode = process.env.EMBER_PROFILE_MESH === "dense" ? "dense" : "standard";
const host = `127.0.0.1:${port}`;
const origin = `http://${host}`;
const python = join(broadcast, "Tracking/.venv/Scripts/python.exe");
const studio = await createStudio(port === 17838 ? join(broadcast, "Live2D/Studio.json") : undefined,
  python, join(preview, "hotkeys.py"), settings => camera.configure(settings));
const camera = cameraController(python, join(preview, "capture.py"), relayMotion, studio.snapshot().settings.tracking);
const assets = new Map([
  ["/", [join(preview, "index.html"), "text/html; charset=utf-8"]],
  ["/preview.css", [join(preview, "preview.css"), "text/css; charset=utf-8"]],
  ["/preview.mjs", [join(preview, "preview.mjs"), "text/javascript"]],
  ["/tracking.mjs", [join(preview, "tracking.mjs"), "text/javascript"]],
  ["/deform.mjs", [join(preview, "deform.mjs"), "text/javascript"]],
  ["/profiles.mjs", [join(preview, "profiles.mjs"), "text/javascript"]],
  ["/registration.mjs", [join(preview, "registration.mjs"), "text/javascript"]],
  ["/turn-surface.mjs", [join(preview, "turn-surface.mjs"), "text/javascript"]],
  ["/articulation.mjs", [join(preview, "articulation.mjs"), "text/javascript"]],
  ["/frame-report.mjs", [join(preview, "frame-report.mjs"), "text/javascript"]],
  ["/obs-scene.mjs", [join(preview, "obs-scene.mjs"), "text/javascript"]],
  ["/settings.mjs", [join(preview, "settings.mjs"), "text/javascript"]],
  ["/model-files.mjs", [join(preview, "model-files.mjs"), "text/javascript"]],
  ["/studio-ui.mjs", [join(preview, "studio-ui.mjs"), "text/javascript"]],
  ["/chibi", [join(preview, "chibi.html"), "text/html; charset=utf-8"]],
  ["/chibi.css", [join(preview, "chibi.css"), "text/css; charset=utf-8"]],
  ["/chibi.mjs", [join(preview, "chibi.mjs"), "text/javascript"]],
  ["/chibi/body.png", [join(models, "chibi/body.png"), "image/png"]],
  ["/chibi/torso.png", [join(models, "chibi/torso.png"), "image/png"]],
  ["/chibi/arm-l.png", [join(models, "chibi/arm-l.png"), "image/png"]],
  ["/chibi/arm-r.png", [join(models, "chibi/arm-r.png"), "image/png"]],
  ["/chibi/ear-l.png", [join(models, "chibi/ear-l.png"), "image/png"]],
  ["/chibi/ear-r.png", [join(models, "chibi/ear-r.png"), "image/png"]],
  ["/chibi/manifest.json", [join(models, "chibi/manifest.json"), "application/json"]],
  ...["head-base", "eye-open-l", "eye-open-r", "eye-blink-l", "eye-blink-r", "eye-happy-l", "eye-happy-r",
    "brow-l", "brow-r", "mouth-closed", "mouth-talk", "mouth-laugh", "eye-l", "eye-r", "mouth"].map(
    n => [`/chibi/${n}.png`, [join(models, `chibi/${n}.png`), "image/png"]],
  ),
  ["/chibi/head-blank.png", [join(models, "chibi/head-blank.png"), "image/png"]],
  ["/chibi/ponytail.png", [join(models, "chibi/ponytail.png"), "image/png"]],
  ["/chibi/bangs.png", [join(models, "chibi/bangs.png"), "image/png"]],
  ...["idle", "talk", "talk_wide", "focus", "blink", "laugh", "grin", "intense"].flatMap(name => [
    [`/chibi/${name}.png`, [join(models, `chibi/${name}.png`), "image/png"]],
    [`/chibi/head-${name}.png`, [join(models, `chibi/head-${name}.png`), "image/png"]],
  ]),
  ["/vendor/pixi.js", [join(modules, "pixi.js/dist/browser/pixi.min.js"), "text/javascript"]],
  ["/vendor/three.module.js", [join(modules, "three/build/three.module.js"), "text/javascript"]],
  ["/vendor/three.core.js", [join(modules, "three/build/three.core.js"), "text/javascript"]],
  ["/3d", [join(preview, "figure/index.html"), "text/html; charset=utf-8"]],
  ["/3d.css", [join(preview, "figure/style.css"), "text/css; charset=utf-8"]],
  ["/3d.mjs", [join(preview, "figure/viewer.mjs"), "text/javascript"]],
  ...["model.mjs", "face.mjs"].map(name => [`/figure/${name}`, [join(preview, "figure", name), "text/javascript"]]),
  ...["head-atlas.webp", "head-nape.webp", "crown.webp", "body-atlas.webp"].map(name => [`/figure/${name}`, [join(preview, "figure", name), "image/webp"]]),
  ["/vendor/cubism.js", [join(broadcast, "Live2D/CubismCore.js"), "text/javascript"]],
  ["/vendor/live2d.js", [join(modules, "pixi-live2d-display/dist/cubism4.min.js"), "text/javascript"]],
  ["/model/Boromar.model3.json", [join(models, "Boromar.model3.json"), "application/json"]],
  ["/model/Boromar.cdi3.json", [join(models, "Boromar.cdi3.json"), "application/json"]],
  ["/model/Boromar.moc3", [join(models, "Boromar.moc3"), "application/octet-stream"]],
  ["/model/Boromar.2048/texture_00.png", [join(models, "Boromar.2048/texture_00.png"), "image/png"]],
  ["/turns/artwork.json", [join(models, "turns/artwork.json"), "application/json"]],
  ["/turns/speech-atlas.png", [join(models, "turns/speech-atlas.png"), "image/png"]],
]);
for (const angle of ["left45", "left90", "right45", "right90"]) {
  for (const part of ["head", "body"]) {
    const file = `${angle}-${part}.png`;
    assets.set(`/turns/${file}`, [join(models, "turns", file), "image/png"]);
  }
}
const cameraOperations = new Map([
  ["/camera/start", camera.start],
  ["/camera/stop", camera.stop],
  ["/camera/calibrate", camera.calibrate],
  ["/camera/mic/on", () => studio.configure({ tracking: { microphone: true } })],
  ["/camera/mic/off", () => studio.configure({ tracking: { microphone: false } })],
]);

const viewerHash = createHash("sha256");
const modelAssets = [...assets.keys()].filter(name => name.startsWith("/turns/") || name.startsWith("/model/"));
for (const name of ["/preview.mjs", "/profiles.mjs", "/deform.mjs", "/registration.mjs", "/turn-surface.mjs", "/articulation.mjs",
  "/frame-report.mjs", "/obs-scene.mjs", "/tracking.mjs", "/chibi.mjs", ...modelAssets]) {
  viewerHash.update(await readFile(assets.get(name)[0]));
}
for (const file of ["camera.mjs", "capture.py", "speech.py", "output-size.mjs"]) viewerHash.update(await readFile(join(preview, file)));
viewerHash.update(meshMode);
const viewerVersion = viewerHash.digest("hex").slice(0, 12);

let lastMotion = null;
let lastUpdate = 0;
const viewers = new Set();
let lastSent = "";
let lastFeature = 0;
const outputReports = new Map();

function currentMotion(live = camera.snapshot()) {
  if (live.state === "ready" || live.state === "starting" || live.state === "stopping") return live.pose;
  return Date.now() - lastUpdate < 650 ? lastMotion : null;
}

function relayMotion() {
  if (!viewers.size) return;
  const live = camera.snapshot();
  const packet = JSON.stringify(currentMotion(live));
  if (packet === lastSent && lastFeature === live.featureSequence) return;
  lastSent = packet;
  lastFeature = live.featureSequence;
  const id = live.state === "ready" && live.featureReadAt ? `id: ${lastFeature}/${live.featureReadAt}/${Date.now()}\n` : "";
  for (const viewer of viewers) {
    if (viewer.writableLength < 8192) viewer.write(`${id}data: ${packet}\n\n`);
  }
}

function send(response, status, data) {
  response.writeHead(status, { "Content-Type": "application/json", "Cache-Control": "no-store" });
  response.end(data === undefined ? "" : JSON.stringify(data));
}

async function exportedModelFile(pathname) {
  if (!pathname.startsWith("/model/")) return;
  const name = pathname.slice("/model/".length);
  const type = modelPath(name);
  if (!type) return;
  const manifest = JSON.parse(await readFile(join(models, "Boromar.model3.json"), "utf8"));
  if (!modelReferences(manifest).includes(name)) return;
  const path = await realpath(join(models, name));
  const fromRoot = relative(await realpath(models), path);
  if (fromRoot.startsWith("..") || isAbsolute(fromRoot)) return;
  return [path, type];
}

async function jsonBody(request, maxBytes) {
  if (!request.headers["content-type"]?.startsWith("application/json")) throw new Error("Expected JSON.");
  const buffers = [];
  let bytes = 0;
  for await (const part of request) {
    bytes += part.length;
    if (bytes > maxBytes) {
      const error = new Error("The upload is too large.");
      error.status = 413;
      throw error;
    }
    buffers.push(part);
  }
  return JSON.parse(Buffer.concat(buffers));
}

async function readMotion(request, response) {
  if (request.headers.origin !== origin || !request.headers["content-type"]?.startsWith("application/json")) {
    send(response, 403);
    return;
  }
  let body = "";
  for await (const part of request) {
    body += part;
    if (body.length > 2048) {
      send(response, 413);
      return;
    }
  }
  const input = JSON.parse(body);
  if (!input || typeof input !== "object" || Array.isArray(input)) {
    send(response, 400);
    return;
  }
  const next = {};
  for (const [id, [low, high]] of Object.entries(parameterLimits)) {
    if (Number.isFinite(input[id])) {
      next[id] = Math.max(low, Math.min(high, input[id]));
    }
  }
  lastMotion = next;
  lastUpdate = Date.now();
  relayMotion();
  send(response, 204);
}

const server = createServer(async (request, response) => {
  try {
    if (request.headers.host !== host) {
      send(response, 403);
      return;
    }
    const url = new URL(request.url, origin);
    const pathname = decodeURIComponent(url.pathname);
    if (request.method === "GET" && pathname === "/output-resolution") {
      let resolution = 1;
      try {
        const scenesDir = join(process.env.APPDATA, "obs-studio/basic/scenes");
        let file = "Boromar_Stream.json";
        try {
          const userIni = await readFile(join(process.env.APPDATA, "obs-studio/user.ini"), "utf8");
          const match = userIni.match(/^SceneCollectionFile=(.+)$/m);
          if (match?.[1]?.trim()) file = match[1].trim();
        } catch { /* Fall back to default scene collection file. */ }
        let saved = join(scenesDir, file);
        try { await stat(saved); } catch { saved = join(scenesDir, "WoW_Forge.json"); }
        const collection = JSON.parse(await readFile(saved, "utf8"));
        const current = port === 17838 ? collection.current_program_scene || collection.current_scene : undefined;
        resolution = sceneResolution(collection, url.searchParams.get("scene") || current);
      } catch { /* A different OBS installation can use full resolution. */ }
      send(response, 200, { resolution }); return;
    }
    if (pathname === "/performance") {
      const now = Date.now();
      for (const [id, report] of outputReports) if (now - report.at > 15000) outputReports.delete(id);
      if (request.method === "GET") { send(response, 200, [...outputReports.values()]); return; }
      if (request.method !== "POST" || request.headers.origin !== origin) { send(response, 403); return; }
      const report = await jsonBody(request, 2048);
      if (typeof report.id !== "string" || report.id.length > 64 || !["OBS", "Browser"].includes(report.source) ||
          !Number.isFinite(report.frameGapMs?.p95) || (!outputReports.has(report.id) && outputReports.size >= 12)) {
        send(response, 400); return;
      }
      outputReports.set(report.id, { ...report, at: now });
      send(response, 204); return;
    }
    if (request.method === "POST" && cameraOperations.has(pathname)) {
      if (request.headers.origin !== origin) {
        send(response, 403);
        return;
      }
      await cameraOperations.get(pathname)();
      send(response, 200, camera.snapshot());
      return;
    }
    if (pathname === "/motion" && request.method === "POST") {
      await readMotion(request, response);
      return;
    }
    if (pathname.startsWith("/studio/") && request.method === "POST") {
      if (request.headers.origin !== origin) {
        send(response, 403);
        return;
      }
      const data = await jsonBody(request, pathname === "/studio/model" ? 48 * 1024 * 1024 : 8192);
      if (pathname === "/studio/settings") await studio.configure(data);
      else if (pathname === "/studio/expression") studio.setExpression(data.name);
      else if (pathname === "/studio/model/current") studio.applyModel(data.id);
      else if (pathname === "/studio/model/reload") studio.reloadModel();
      else if (pathname === "/studio/model") {
        send(response, 200, studio.modelCandidate(data));
        return;
      } else {
        send(response, 404);
        return;
      }
      send(response, 200, studio.snapshot());
      return;
    }
    if (request.method !== "GET") {
      send(response, 405);
      return;
    }
    if (pathname === "/motion") {
      send(response, 200, currentMotion());
      return;
    }
    if (pathname === "/motion/live") {
      response.writeHead(200, {
        "Content-Type": "text/event-stream",
        "Cache-Control": "no-cache, no-transform",
      });
      viewers.add(response);
      response.on("close", () => viewers.delete(response));
      response.write(`retry: 150\ndata: ${JSON.stringify(currentMotion())}\n\n`);
      return;
    }
    if (pathname === "/camera") {
      send(response, 200, camera.snapshot());
      return;
    }
    if (pathname === "/studio") {
      send(response, 200, { ...studio.snapshot(), viewerVersion, meshMode });
      return;
    }
    if (pathname === "/studio/live") {
      response.writeHead(200, {
        "Content-Type": "text/event-stream",
        "Cache-Control": "no-cache, no-transform",
      });
      studio.viewers.add(response);
      response.on("close", () => studio.viewers.delete(response));
      response.write(`retry: 150\ndata: ${JSON.stringify({ ...studio.snapshot(), viewerVersion, meshMode })}\n\n`);
      return;
    }
    if (pathname === "/health") {
      send(response, 200, { service: "Boromar Live2D", liveMotion: true, studio: true, viewerVersion, meshMode });
      return;
    }
    if (pathname.startsWith("/import/")) {
      const asset = studio.importedAsset(pathname);
      if (!asset) {
        send(response, 404);
        return;
      }
      const [data, type] = asset;
      response.writeHead(200, { "Content-Type": type, "Content-Length": data.length,
        "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store" });
      response.end(data);
      return;
    }
    const asset = assets.get(pathname) ?? await exportedModelFile(pathname);
    if (!asset) {
      send(response, 404);
      return;
    }
    const [path, type] = asset;
    // Hide the control panel before OBS paints its first frame.
    const isOutput = url.searchParams.has("output") || url.searchParams.get("stream") === "1";
    const flags = url.searchParams.has("chroma") ? " data-output data-chroma" : " data-output";
    const outputPage = (pathname === "/" || pathname === "/chibi" || pathname === "/3d") && isOutput
      ? Buffer.from((await readFile(path, "utf8")).replace('<html lang="en">', `<html lang="en"${flags}>`))
      : null;
    const size = outputPage?.length ?? (await stat(path)).size;
    // OBS injects its configured Browser Source CSS after loading the output page.
    const styles = outputPage ? "'self' 'unsafe-inline'" : "'self'";
    response.writeHead(200, {
      "Content-Type": type,
      "Content-Length": size,
      "X-Content-Type-Options": "nosniff",
      "Cache-Control": "no-cache",
      "Content-Security-Policy": `default-src 'self'; script-src 'self' 'unsafe-eval'; style-src ${styles}; img-src 'self' blob: data:; frame-ancestors 'none'; base-uri 'none'`,
    });
    if (outputPage) response.end(outputPage);
    else createReadStream(path).on("error", () => response.destroy()).pipe(response);
  } catch (error) {
    if (!response.headersSent) send(response, error.status ?? (error.code === "ENOENT" ? 404 : 400), { error: error.message });
    else response.destroy();
  }
});

server.listen(port, "127.0.0.1", () => console.log(`Boromar Live2D ready at ${origin}/`));
let figure360;
if (port === 17838) server.once("listening", () => { figure360 = startFigureServer(); });
studio.syncHotkeys();
const expiry = setInterval(relayMotion, 35);
const keepalive = setInterval(() => {
  for (const viewer of viewers) if (viewer.writableLength < 8192) viewer.write(": keepalive\n\n");
  for (const viewer of studio.viewers) if (!viewer.writableNeedDrain) viewer.write(": keepalive\n\n");
}, 15000);

function stopServer() {
  clearInterval(expiry);
  clearInterval(keepalive);
  for (const viewer of viewers) viewer.end();
  studio.close();
  camera.stop();
  figure360?.close();
  server.close();
}

process.on("SIGINT", stopServer);
process.on("SIGTERM", stopServer);

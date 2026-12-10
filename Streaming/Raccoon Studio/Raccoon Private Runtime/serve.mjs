import { preview } from "./preview-profile.mjs";
import { createHash, randomUUID } from "node:crypto";
import { createSocket } from "node:dgram";
import { createReadStream, readFileSync } from "node:fs";
import { readFile, stat } from "node:fs/promises";
import { createServer } from "node:http";
import { homedir } from "node:os";
import { basename, dirname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { makeFaceReactions } from "./face-reactions.mjs";

const runtime = dirname(fileURLToPath(import.meta.url));
const workspace = resolve(runtime, "../../..");
const avatarFolder = join(workspace, "Studio Assets/Raccoon Avatar/Tencent HY 3D",
  "Stylized Modular - Active/03 - Character and Rig", preview.versionFolder);
const release = preview.v4 ? await readRelease(avatarFolder) : undefined;
const avatarFile = join(avatarFolder, release?.file ?? "Raccoon - OBS.glb");
const avatarHash = preview.v4 ? await fileHash(avatarFile) : undefined;
if (release && release.sha256 !== avatarHash) throw new Error("The V4 release does not match its saved export.");
const tracker = join(homedir(), "Documents/Codex/2026-11-28/set-up-a-professional-streaming-env",
  "live2d-work/preview");
const three = join(tracker, "node_modules/three");
const python = join(process.env.LOCALAPPDATA, "WoW Broadcast/Tracking/.venv/Scripts/python.exe");
const { cameraController } = await import(pathToFileURL(join(tracker, "camera.mjs")));
const { trackingDefaults } = await import(pathToFileURL(join(tracker, "tracking.mjs")));
const port = preview.port;
const origin = "http://127.0.0.1:" + port;
const clients = new Set();
const expressions = new Set(["auto","angry","evil","snarl"]);
let expression = "auto";
let reactions = makeFaceReactions();
const cameraPreviewKey = preview.v4 ? randomUUID() : null;
if (cameraPreviewKey) process.env.RACCOON_PREVIEW_KEY = cameraPreviewKey;
let cameraPreviewSession = null;
const signals = preview.v4 ? createSocket("udp4") : null;
if (signals) {
  await new Promise((ready, reject) => {
    signals.once("error",reject);
    signals.bind(0,"127.0.0.1",ready);
  });
  signals.removeAllListeners("error");
  signals.on("error", error => console.error("Local face reactions:",error.message));
  signals.unref();
  process.env.RACCOON_REACTION_PORT = String(signals.address().port);
  process.env.RACCOON_REACTION_KEY = randomUUID();
  signals.on("message",(message,sender)=>{
    if (sender.address !== "127.0.0.1" || message.length > 512) return;
    try {
      const [key,scores] = JSON.parse(message.toString());
      if (key === process.env.RACCOON_REACTION_KEY) reactions.ingest(scores,Date.now());
    } catch {}
  });
}
const sourceScript = preview.v4 ? join(runtime, "camera-device.py") : join(tracker, "capture.py");
const camera = cameraController(python, sourceScript, publish,
  { ...trackingDefaults, microphone: false, trackShoulders: true });
let cameraRequested = false;
let cameraRestartPending = false;
let lastCameraFrame = 0;

async function trackingWindowOpen() {
  if (!preview.v4) return true;
  try {
    const response = await fetch("http://127.0.0.1:17872/window-ready", { signal: AbortSignal.timeout(350) });
    return response.ok && (await response.json()).open === true;
  } catch {
    return false;
  }
}

function startCamera() {
  cameraRequested = true;
  lastCameraFrame = Date.now();
  camera.start();
}

function stopCamera() {
  cameraRequested = false;
  cameraRestartPending = false;
  cameraPreviewSession = null;
  camera.stop();
}

async function recoverCamera() {
  if (!cameraRequested) return;
  if (!(await trackingWindowOpen())) {
    stopCamera();
    return;
  }
  if (!cameraRequested) return;
  const { state, frames } = camera.snapshot();
  if (cameraRestartPending && state === "off") {
    cameraRestartPending = false;
    startCamera();
  } else if (state === "ready") {
    const now = Date.now();
    if (frames && !frames.stalled) lastCameraFrame = now;
    if (now - lastCameraFrame > 4_000) {
      cameraRestartPending = true;
      camera.stop();
    }
  }
}

const allowed = {
  top: ["Hoodie", "Crewneck", "Off"],
  headset: ["Headset_Teal", "Headset_B", "Off"],
  vest: [true, false],
  goggles: [true, false],
  pants: [true, false],
  gloves: [true, false],
  demo: [true, false],
};
let outfit = Object.fromEntries(Object.entries(allowed).map(([name, values]) => [name, values[0]]));
outfit.demo = false;

const staticRoutes = new Map([
  ["/", [join(runtime, "preview.html"), "text/html; charset=utf-8"]],
  ["/capture", [join(runtime, "preview.html"), "text/html; charset=utf-8"]],
  ["/viewer.mjs", [join(runtime, "viewer.mjs"), "text/javascript; charset=utf-8"]],
  ["/preview.css", [join(runtime, "preview.css"), "text/css; charset=utf-8"]],
  ["/avatar.glb", [avatarFile, "model/gltf-binary"]],
  ["/three/build/three.module.js", [join(three, "build/three.module.js"), "text/javascript"]],
  ["/three/build/three.core.js", [join(three, "build/three.core.js"), "text/javascript"]],
  ["/three/examples/jsm/loaders/GLTFLoader.js", [join(three, "examples/jsm/loaders/GLTFLoader.js"), "text/javascript"]],
  ["/three/examples/jsm/utils/BufferGeometryUtils.js", [join(three, "examples/jsm/utils/BufferGeometryUtils.js"), "text/javascript"]],
  ["/three/examples/jsm/utils/SkeletonUtils.js", [join(three, "examples/jsm/utils/SkeletonUtils.js"), "text/javascript"]],
]);

// Resolve the device actually opened by the worker once per capture session.
let opened;
function cameraTarget(state) {
  if (state !== "ready" || !preview.v4) { opened = undefined; return "desk-mic"; }
  if (!opened) {
    try { opened = JSON.parse(readFileSync(join(runtime, "Active camera.json"), "utf8")); }
    catch { return "desk-mic"; }
  }
  return opened.id === "f8c33dd6249569587eff1473" || opened.name === "1080P Pro Stream" ? "desk-tablet" : "desk-mic";
}

function snapshot() {
  const { state, message, face, calibrated, shoulders, frames, pose, microphone, useMicrophone, faceSequence } = camera.snapshot();
  return { outfit, state, message, face, calibrated, shoulders, frames, pose,
    polished: preview.polished, v4: preview.v4, avatarHash, cameraPicker: preview.v4, microphone, useMicrophone,
    faceSequence, forwardTarget: cameraTarget(state), ...(preview.v4 ? {
      faceTrackingWindowRequired: true,
      cameraPreviewAvailable: true,
      expression, reaction: state === "ready" && calibrated && face ? reactions.read(Date.now()) : null
    } : {}) };
}

async function fileHash(path) {
  const hash = createHash("sha256");
  for await (const chunk of createReadStream(path)) hash.update(chunk);
  return hash.digest("hex");
}

async function readRelease(folder) {
  let contents;
  try {
    contents = await readFile(join(folder, "V4 Runtime Release.json"), "utf8");
  } catch (error) {
    if (error.code === "ENOENT") return undefined;
    throw error;
  }
  const release = JSON.parse(contents.replace(/^\uFEFF/, ""));
  if (typeof release.file !== "string" || basename(release.file) !== release.file ||
      !release.file.endsWith(".glb") || !/^[a-f0-9]{64}$/.test(release.sha256 ?? "")) {
    throw new Error("V4 Runtime Release.json must name a local GLB and its SHA256.");
  }
  return release;
}

function publish() {
  if (clients.size === 0) return;
  const event = "data: " + JSON.stringify(snapshot()) + "\n\n";
  for (const response of clients) {
    if (response.writableLength < 8192) response.write(event);
  }
}

function json(response, code, value) {
  response.writeHead(code, { "Content-Type": "application/json", "Cache-Control": "no-store" });
  response.end(JSON.stringify(value));
}

async function cameraPreviewFrame(request,response) {
  const session=cameraPreviewSession;
  if (!session || session.expires<=Date.now() || request.headers["x-raccoon-preview-session"]!==session.token)
    return json(response,403,{error:"Select Start preview."});
  if (camera.snapshot().state!=="ready") return response.writeHead(204,{"Cache-Control":"no-store"}).end();
  session.expires=Date.now()+2400;
  try {
    const frame=await fetch("http://127.0.0.1:17871/preview.jpg",{
      headers:{"X-Raccoon-Preview-Key":cameraPreviewKey},
      cache:"no-store",signal:AbortSignal.timeout(350),
    });
    if (frame.ok && frame.headers.get("content-type")==="image/jpeg") {
      const jpeg=Buffer.from(await frame.arrayBuffer());
      if (cameraPreviewSession===session && jpeg.length>0 && jpeg.length<=180000) {
        return response.writeHead(200,{"Content-Type":"image/jpeg","Cache-Control":"no-store"}).end(jpeg);
      }
    }
  } catch {}
  return response.writeHead(204,{"Cache-Control":"no-store"}).end();
}

async function readControl(request) {
  let data = "";
  for await (const chunk of request) {
    data += chunk;
    if (data.length > 1024) throw new Error("Selection is too large.");
  }
  return JSON.parse(data);
}

async function readSelection(request) {
  const updates = Object.entries(await readControl(request));
  for (const [name, value] of updates) {
    if (!Object.hasOwn(allowed, name) || !allowed[name].includes(value)) {
      throw new Error("Invalid outfit selection.");
    }
  }
  return Object.fromEntries(updates);
}

const cameraControls = new Map([
  ["/camera/start", () => {
    if (["off","error"].includes(camera.snapshot().state)) reactions = makeFaceReactions();
    outfit.demo = false;
    startCamera();
  }],
  ["/camera/stop", stopCamera],
  ["/camera/calibrate", () => {
    if (camera.snapshot().state === "ready") reactions = makeFaceReactions();
    camera.calibrate();
  }],
]);

const server = createServer(async (request, response) => {
  if (request.headers.host !== "127.0.0.1:" + port) {
    json(response, 403, { error: "Open the loopback preview address." });
    return;
  }
  const path = new URL(request.url, origin).pathname;
  if (request.method === "POST") {
    if (request.headers.origin !== origin ||
        !request.headers["content-type"]?.startsWith("application/json")) {
      json(response, 403, { error: "Open the local preview to change controls." });
      return;
    }
    try {
      if (path === "/outfit") {
        outfit = { ...outfit, ...await readSelection(request) };
      } else if (path === "/expression" && preview.v4) {
        const selection = (await readControl(request))?.expression;
        if (!expressions.has(selection)) throw new Error("Invalid facial expression.");
        expression = selection;
      } else if (path === "/camera/preview/start" && preview.v4) {
        if (camera.snapshot().state!=="ready" || !(await trackingWindowOpen())) {
          return json(response,409,{error:"Start the webcam before starting preview."});
        }
        cameraPreviewSession={token:randomUUID(),expires:Date.now()+2400};
        return json(response,200,{token:cameraPreviewSession.token});
      } else if (path === "/camera/preview/stop" && preview.v4) {
        const {token}=await readControl(request) ?? {};
        if (cameraPreviewSession?.token===token) cameraPreviewSession=null;
        return json(response,200,{active:false});
      } else if (cameraControls.has(path)) {
        if (path === "/camera/start" && !(await trackingWindowOpen())) {
          json(response, 409, { error: "Open Raccoon Studio Face Tracking before starting the webcam." });
          return;
        }
        cameraControls.get(path)();
      } else {
        json(response, 404, { error: "Control is unavailable." });
        return;
      }
      json(response, 200, snapshot());
      publish();
    } catch (error) {
      json(response, 400, { error: error.message });
    }
    return;
  }
  if (request.method !== "GET" && request.method !== "HEAD") {
    json(response, 405, { error: "Method is unavailable." });
    return;
  }
  if (path === "/status") {
    json(response, 200, snapshot());
    return;
  }
  if (path==="/camera/preview.jpg" && request.method==="GET" && preview.v4) {
    await cameraPreviewFrame(request,response);
    return;
  }
  if (path === "/motion/live" && request.method === "GET") {
    response.writeHead(200, { "Content-Type": "text/event-stream", "Cache-Control": "no-store" });
    clients.add(response);
    response.on("close", () => clients.delete(response));
    response.write("retry: 500\n\n");
    publish();
    return;
  }
  const asset = staticRoutes.get(path);
  if (!asset) {
    json(response, 404, { error: "File is unavailable." });
    return;
  }
  try {
    const information = await stat(asset[0]);
    const headers = {
      "Content-Type": asset[1], "Content-Length": information.size, "Cache-Control": "no-store",
    };
    if (path === "/avatar.glb" && avatarHash) headers["X-Avatar-Sha256"] = avatarHash;
    response.writeHead(200, headers);
    if (request.method === "HEAD") response.end();
    else {
      const stream = createReadStream(asset[0]);
      stream.on("error", () => response.destroy());
      stream.pipe(response);
    }
  } catch (error) {
    json(response, 404, { error: path === "/avatar.glb" ? "The avatar export is missing." : "File is unavailable." });
  }
});

const tick = setInterval(publish, 50);
const cameraWatch = setInterval(recoverCamera, 2_000);
let shuttingDown = false;
function shutdown() {
  if (shuttingDown) return;
  shuttingDown=true;
  clearInterval(tick);
  clearInterval(cameraWatch);
  stopCamera();
  signals?.close();
  for (const response of clients) response.end();
  server.close();
  server.closeAllConnections();
}
for (const signal of ["SIGINT", "SIGTERM"]) {
  process.once(signal,shutdown);
}
if (process.argv.includes("--studio-parent")) {
  process.stdin.once("end",shutdown);
  process.stdin.resume();
}
server.listen(port, "127.0.0.1", () => console.log("Raccoon private preview " + origin + " · PID " + process.pid));





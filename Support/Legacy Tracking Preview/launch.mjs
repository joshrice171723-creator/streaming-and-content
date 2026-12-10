import { execFile, spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { open } from "node:fs/promises";
import { setTimeout as wait } from "node:timers/promises";
import { fileURLToPath } from "node:url";
import { join } from "node:path";
import { promisify } from "node:util";

const previewOrigin = "http://127.0.0.1:17838";
const previewUrl = `${previewOrigin}/`;
const folder = fileURLToPath(new URL(".", import.meta.url));
const files = join(process.env.LOCALAPPDATA, "WoW Broadcast");
const log = join(files, "Live2D/Preview.log");

async function ready() {
  try {
    const response = await fetch(previewUrl + "health", { signal: AbortSignal.timeout(750) });
    return response.ok && (await response.json()).service === "Boromar Live2D";
  } catch {
    return false;
  }
}

async function launch() {
  if (!await ready()) {
    if (!existsSync(join(folder, "node_modules/pixi.js/dist/browser/pixi.min.js"))) {
      throw new Error("Install the preview packages with npm ci in the preview folder.");
    }
    if (!existsSync(join(files, "Live2D/CubismCore.js")) ||
        !existsSync(join(files, "Tracking/face_landmarker.task"))) {
      throw new Error("The preview needs Cubism Core and the Face Landmarker model.");
    }
    const file = await open(log, "a");
    try {
      spawn(process.execPath, [join(folder, "serve.mjs")], {
        detached: true, windowsHide: true, stdio: ["ignore", file.fd, file.fd],
      }).unref();
    } finally {
      await file.close();
    }
    for (let attempt = 0; attempt < 15; attempt++) {
      if (await ready()) break;
      await wait(200);
    }
    if (!await ready()) throw new Error(`The preview server did not start. See ${log}`);
  }
  const camera = await fetch(previewUrl + "camera/start", {
    method: "POST",
    headers: { Origin: previewOrigin },
    signal: AbortSignal.timeout(3000),
  });
  if (!camera.ok) throw new Error("The preview could not start the camera.");

  if (process.argv.includes("--obs")) {
    const bin = join(process.env.ProgramFiles, "obs-studio", "bin", "64bit");
    const obs = join(bin, "obs64.exe");
    if (!existsSync(obs)) throw new Error("OBS Studio could not be found in Program Files.");
    const { stdout } = await promisify(execFile)("tasklist.exe", ["/FI", "IMAGENAME eq obs64.exe", "/FO", "CSV", "/NH"], { windowsHide: true });
    if (!/^"obs64\.exe"/im.test(stdout)) {
      spawn(obs, ["--profile", "WoW Forge", "--collection", "Warcraft 3 Hero Wars", "--scene", "Game Desk + Boromar"], {
        cwd: bin, detached: true, stdio: "ignore",
      }).unref();
    }
  } else if (!process.argv.includes("--no-controls")) {
    spawn("explorer.exe", [previewUrl], {
      detached: true, windowsHide: true, stdio: "ignore",
    }).unref();
  }
}

launch().catch((error) => {
  console.error(error.message);
  process.exitCode = 1;
});

import { createHash } from "node:crypto";
import { readFile, writeFile } from "node:fs/promises";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const folder = dirname(fileURLToPath(import.meta.url));
const asset = await readFile(join(folder, "Raccoon - OBS.glb"));
if (asset.toString("ascii", 0, 4) !== "glTF" || asset.readUInt32LE(4) !== 2 ||
    asset.readUInt32LE(8) !== asset.length) {
  throw new Error("Expected a self-contained GLB v2 file");
}
const manifest = JSON.parse(asset.toString("utf8", 20, 20 + asset.readUInt32LE(12)));
const morphs = manifest.meshes.filter(mesh => mesh.extras?.targetNames).map(mesh => ({
  name: mesh.name,
  targets: mesh.extras.targetNames,
  defaults: mesh.weights ?? mesh.extras.targetNames.map(() => 0),
}));
const supported = new Set(morphs.flatMap(mesh => mesh.targets));
const required = ["Blink_L", "Blink_R", "JawOpen", "MouthSmile"];
const missing = required.filter(name => !supported.has(name));
if (missing.length || morphs.some(mesh => mesh.defaults.some(value => value !== 0)) ||
    manifest.nodes.some(node => node.weights?.some(value => value !== 0))) {
  throw new Error("A facial morph is missing or starts outside neutral");
}
if (manifest.skins?.length !== 1) throw new Error("Expected one shared rig");
const names = new Set(manifest.nodes.map(node => node.name));
for (const name of ["Hoodie", "Crewneck", "Vest", "CargoPants", "Gloves"]) {
  if (!names.has(name)) throw new Error("Missing independent clothing slot " + name);
}
const head = manifest.nodes.find(node => node.name === "Head");
const headChildren = new Set(head?.children?.map(index => manifest.nodes[index].name) ?? []);
const headgear = ["Goggles", "Headset_Teal", "Headset_B"];
if (headgear.some(name => !headChildren.has(name))) {
  throw new Error("Every headgear slot must follow the Head bone directly");
}
if (manifest.images?.some(image => image.bufferView === undefined || image.uri) ||
    manifest.buffers?.some(buffer => buffer.uri)) {
  throw new Error("Runtime images and buffers must be embedded in the file");
}
const result = {
  sha256: createHash("sha256").update(asset).digest("hex"),
  bytes: asset.length,
  bones: manifest.skins[0].joints.length,
  skinCount: manifest.skins.length,
  headgear,
  embeddedImages: manifest.images.length,
  morphs,
};
const report = resolve(folder, "../../05 - Review Previews/Private Preview v3/export-check.json");
await writeFile(report, JSON.stringify(result, null, 2) + "\n");
console.log(JSON.stringify(result));


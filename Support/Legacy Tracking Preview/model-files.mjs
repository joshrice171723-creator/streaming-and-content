const manifestFile = "Boromar.model3.json";
export const originalModel = `/model/${encodeURIComponent(manifestFile)}`;

const resourceTypes = new Map([
  [".json", "application/json"], [".moc3", "application/octet-stream"],
  [".png", "image/png"], [".jpg", "image/jpeg"], [".jpeg", "image/jpeg"],
  [".webp", "image/webp"], [".wav", "audio/wav"], [".mp3", "audio/mpeg"], [".ogg", "audio/ogg"],
]);

export function resourceType(name) {
  return resourceTypes.get(name.slice(name.lastIndexOf(".")).toLowerCase());
}

export function modelPath(name) {
  return typeof name === "string" && name.length <= 180 &&
    name.split("/").every(segment => segment && segment !== "." && segment !== ".." && /^[^\s./][\p{L}\p{N} ._()[\]-]*$/u.test(segment)) &&
    resourceType(name);
}

export function modelReferences(model) {
  const file = model?.FileReferences;
  if (!file || typeof file.Moc !== "string" || !file.Moc.toLowerCase().endsWith(".moc3") ||
      !Array.isArray(file.Textures) || file.Textures.length === 0 || file.Textures.length > 8) {
    throw new Error("Select a Cubism export with a model, MOC3 file, and textures.");
  }
  const all = [file.Moc, ...file.Textures];
  for (const key of ["Physics", "Pose", "DisplayInfo", "UserData"]) {
    if (file[key]) all.push(file[key]);
  }
  for (const clip of file.Expressions ?? []) all.push(clip.File);
  for (const group of Object.values(file.Motions ?? {})) {
    for (const clip of group) {
      all.push(clip.File);
      if (clip.Sound) all.push(clip.Sound);
    }
  }
  if (all.length > 100 || all.some(name => !modelPath(name))) {
    throw new Error("The export has an unsupported file name or path.");
  }
  return [...new Set(all)];
}

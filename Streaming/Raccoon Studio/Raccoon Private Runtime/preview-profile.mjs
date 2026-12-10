const polished = process.argv.includes("--portrait-polish");
const v4 = process.argv.includes("--stylized-v4");

export const preview = Object.freeze(v4 ? {
  versionFolder: "Private Preview v4",
  port: 17849,
  scene: "Raccoon - V4 Tracking (Private)",
  source: "Raccoon - V4 Avatar (Private)",
  polished: true,
  v4: true,
} : {
  versionFolder: polished ? "Private Preview v3" : "Private Preview v1",
  port: polished ? 17848 : 17847,
  scene: polished ? "Raccoon - Portrait Polish (Private)" : "Raccoon - Live Tracking Test",
  source: polished ? "Raccoon - Portrait Avatar (Private)" : "Raccoon - Live Avatar (Private)",
  polished,
});



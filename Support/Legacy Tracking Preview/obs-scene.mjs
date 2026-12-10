// The imported Hero Wars desk has a rotated OBS source. Counter it only there.
export function avatarSceneTransform(sceneName) {
  return sceneName === "Hero Wars Raid Desk + Ember"
    ? "rotate(5.555384159088135deg) scale(0.9)"
    : "";
}

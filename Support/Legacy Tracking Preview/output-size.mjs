// Keep extra texture detail for scaling. An unknown layout always uses full resolution.
export function sceneResolution(collection, sceneName) {
  const sources = collection?.sources ?? [];
  const avatars = sources.filter(source => {
    if (source.id !== "browser_source") return false;
    try {
      const url = new URL(source.settings.url);
      return url.hostname === "127.0.0.1" && url.port === "17838" &&
        (url.searchParams.has("output") || url.searchParams.get("stream") === "1");
    } catch { return false; }
  });
  const scene = sources.find(s => s.id === "scene" && s.name === sceneName);
  const items = (scene?.settings?.items ?? []).filter(item => item.visible !== false && avatars.some(a => a.name === item.name));
  if (!items.length) return 1;
  const scale = Math.max(...items.map(item => {
    if (item.bounds_type === 0 && item.scale) return Math.max(Math.abs(item.scale.x), Math.abs(item.scale.y));
    if (item.bounds_type !== 2 || !item.bounds) return 1;
    const source = avatars.find(a => a.name === item.name);
    // OBS defaults for a browser source are 800 by 600 when the settings omit a dimension.
    const fit = Math.min(item.bounds.x / (source.settings.width || 800), item.bounds.y / (source.settings.height || 600));
    return fit > 0 ? fit : 1;
  }));
  return Number.isFinite(scale) ? Math.max(.5, Math.min(1, Math.ceil(scale * 1.5 * 4) / 4)) : 1;
}

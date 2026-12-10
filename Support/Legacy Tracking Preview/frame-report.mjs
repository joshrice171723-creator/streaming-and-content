function summarize(values) {
  if (!values.length) return null;
  const sorted = values.slice().sort((a, b) => a - b);
  const at = p => Math.round(sorted[Math.ceil(p * sorted.length) - 1] * 10) / 10;
  return { count: sorted.length, p50: at(.50), p95: at(.95), p99: at(.99), max: at(1) };
}

// postrender means the renderer submitted the frame. Monitor scanout is measured separately.
export function observeOutput(app, viewerVersion, profileDetails = () => ({})) {
  const id = crypto.randomUUID();
  let last = performance.now(), started = last, submittedAt = last, pending;
  let intervals = [], draw = [], delivery = [], capture = [];
  let sequence = "";
  app.ticker.add(() => { submittedAt = performance.now(); }, null, PIXI.UPDATE_PRIORITY.HIGH);
  app.renderer.on("postrender", () => {
    const now = performance.now();
    intervals.push(now - last);
    draw.push(now - submittedAt);
    last = now;
    if (pending) {
      capture.push(Date.now() - pending.readAt);
      delivery.push(Date.now() - pending.sentAt);
      pending = undefined;
    }
    if (now - started < 3000) return;
    const data = { id, viewerVersion, ...profileDetails(), source: window.obsstudio ? "OBS" : "Browser", width: app.screen.width, height: app.screen.height,
      bufferWidth: app.view.width, bufferHeight: app.view.height,
      elapsedMs: Math.round(now - started), frameGapMs: summarize(intervals), submitMs: summarize(draw),
      readToSubmitMs: summarize(capture), sendToSubmitMs: summarize(delivery) };
    started = now; intervals = []; draw = []; capture = []; delivery = [];
    fetch("/performance", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) }).catch(() => {});
  });
  return id => {
    if (!id) return;
    const [seq, read, sent] = id.split("/");
    const readAt = Number(read), sentAt = Number(sent);
    if (seq === sequence || !(readAt > 0 && sentAt >= readAt)) return;
    sequence = seq;
    pending = { readAt, sentAt };
  };
}

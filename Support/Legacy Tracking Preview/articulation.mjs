// The atlas contains Ember's painted lips, teeth and tongue. Each side view also
// has a small skin patch sampled from that drawing to hide its resting lip line.
export function profileMouth(PIXI, atlas, view, index, container, weightsAt) {
  const [x1, y1, x2, y2] = view.mouth;
  const width = x2 - x1, centerX = (x1 + x2) / 2;
  function surface(rect, columns, rows, point) {
    const texture = new PIXI.Texture(atlas.baseTexture, new PIXI.Rectangle(...rect));
    const count = (columns + 1) * (rows + 1);
    const positions = new Float32Array(2 * count), uv = new Float32Array(2 * count);
    const indices = [], weights = [];
    for (let row = 0; row <= rows; row++) {
      for (let col = 0; col <= columns; col++) {
        const k = row * (columns + 1) + col, u = col / columns, v = row / rows;
        uv[k * 2] = u; uv[k * 2 + 1] = v;
        weights.push(weightsAt(...point(u, v, 0, 0, 0)));
        if (row < rows && col < columns) indices.push(k, k + 1, k + columns + 1, k + 1, k + columns + 2, k + columns + 1);
      }
    }
    const mesh = new PIXI.SimpleMesh(texture, positions, uv, Uint16Array.from(indices));
    container.addChild(mesh);
    const projected = [0, 0];
    return (frame, project, opacity) => {
      mesh.visible = opacity > .002;
      if (!mesh.visible) return;
      mesh.alpha = opacity;
      for (let k = 0; k < count; k++) {
        const [x, y] = point(uv[2 * k], uv[2 * k + 1], frame.mouthOpen, frame.form, frame.pitch);
        project(x, y, weights[k], projected);
        positions[2 * k] = projected[0]; positions[2 * k + 1] = projected[1];
      }
    };
  }
  const top = Math.min(y1, y2) - 14, patchWidth = width + 17;
  const cover = surface([0, 80 + index * 36, patchWidth, 32], 4, 2,
    (u, v) => [x1 - 8 + u * patchWidth, top + v * 32]);
  const direction = Math.sign(view.angle);
  const lips = surface([0, 0, 132, 76], 8, 5, (u, v, open, form, pitch) => {
    const round = Math.max(0, -form), spread = Math.max(0, form);
    const lipWidth = width * (1.08 - round * .40 + spread * .22);
    const height = width * (.035 + open * (.49 + round * .22 - spread * .19));
    const x = centerX + (u - .5) * lipWidth + direction * open * (v - .32) * 5;
    const arc = (2 * u - 1) ** 2;
    const y = y1 + (y2 - y1) * u + (v - .32) * height + arc * (pitch * .069 - spread * 2);
    return [x, y];
  });
  return (frame, project) => {
    const t = Math.max(0, Math.min(1, (frame.mouthOpen - .012) / .13));
    const opacity = t * t * (3 - 2 * t);
    cover(frame, project, opacity);
    lips(frame, project, opacity);
  };
}

// Composite the already posed surface as one image. Multiplying each ArtMesh's
// opacity individually makes back hair, ears and eyelids visible through skin.
const fragment = `
precision highp float;
varying vec2 vTextureCoord;
uniform sampler2D uSampler;
uniform vec4 inputSize;
uniform vec4 outputFrame;
uniform vec2 origin;
uniform vec2 inverseScale;
uniform vec2 extent;
uniform float phase;
uniform float direction;
uniform float nextView;
void main() {
  vec2 art = (outputFrame.xy + vTextureCoord * inputSize.xy - origin) * inverseScale;
  float x = 668.0 + direction * (art.x - 668.0);
  float edge = mix(extent.y + 36.0, extent.x - 36.0, phase)
    + 13.0 * sin((art.y - 350.0) / 137.0);
  float reveal = smoothstep(edge - 8.5, edge + 8.5, x);
  // The older surface covers the feather until the new surface is opaque.
  float keep = 1.0 - smoothstep(edge + 8.0, edge + 10.0, x);
  gl_FragColor = texture2D(uSampler, vTextureCoord) * mix(keep, reveal, nextView);
}`;

export function turnSurface(PIXI, display, head, stage) {
  const filter = new PIXI.Filter(undefined, fragment, {
    origin: new Float32Array(2), inverseScale: new Float32Array(2),
    extent: new Float32Array(head ? [295, 1040] : [54, 1282]), phase: 0, direction: 1, nextView: 0,
  });
  const filters = [filter];
  return (fraction, isNext, sign, transform) => {
    display.renderable = fraction > 0;
    display.alpha = 1;
    if (fraction <= 0 || fraction >= 1) { if (display.filters) display.filters = null; return; }
    const u = filter.uniforms;
    u.phase = isNext ? fraction : 1 - fraction;
    u.direction = sign;
    u.nextView = isNext ? 1 : 0;
    u.origin[0] = transform.x; u.origin[1] = transform.y;
    u.inverseScale[0] = 1 / transform.scaleX; u.inverseScale[1] = 1 / transform.scaleY;
    filter.resolution = transform.resolution ?? 1;
    // Native Cubism proxies do not expose separate head/torso bounds to PIXI.
    display.filterArea = stage;
    if (!display.filters) display.filters = filters;
  };
}

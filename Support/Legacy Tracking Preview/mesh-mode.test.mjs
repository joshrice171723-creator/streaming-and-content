import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import { loadProfiles } from "./profiles.mjs";
import { neutralPose } from "./tracking.mjs";

class Container { children = []; addChild(item) { this.children.push(item); return item; } }
class Texture {
  constructor(baseTexture, rectangle) { this.baseTexture = baseTexture; this.rectangle = rectangle; }
  static from(url) { return { valid: true, url, baseTexture: {} }; }
}
class Mesh {
  constructor(texture, vertices, uvs, indices) { Object.assign(this, { texture, vertices, uvs, indices }); }
}
class Graphics { clear() {} }
class Filter { constructor(vertex, fragment, uniforms) { this.uniforms = uniforms; } }
class Rectangle { constructor(...values) { this.values = values; } }
const PIXI = { Container, Texture, SimpleMesh: Mesh, Graphics, Filter, Rectangle };

test("dense profile mode keeps the standard mesh available", async t => {
  const manifest = JSON.parse(await readFile(new URL("../runtime/Boromar/turns/artwork.json", import.meta.url), "utf8"));
  t.mock.method(globalThis, "fetch", async () => ({ ok: true, json: async () => manifest }));
  const standard = await loadProfiles(PIXI);
  const dense = await loadProfiles(PIXI, undefined, 2);
  assert.equal(standard.vertexCount, 7837);
  assert.equal(dense.vertexCount, 27620);
  for (const rig of [standard, dense]) {
    for (const angle of [-90, -33, 33, 90]) {
      rig.render({ ...neutralPose, ParamAngleX: angle, ParamBodyAngleX: angle / 9,
        ParamShoulderLeft: .5, ParamShoulderRight: .3, ParamMouthOpenY: .4 }, 1000);
      for (const layer of [...rig.headLayer.children, ...rig.bodyLayer.children]) {
        if (layer.visible) assert.ok(layer.children[0].vertices.every(Number.isFinite));
      }
    }
  }
});

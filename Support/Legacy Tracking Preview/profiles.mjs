import { frontTorso, neckRegistration } from "./deform.mjs";
import { turnOffset } from "./registration.mjs";
import { profileMouth } from "./articulation.mjs";
import { turnSurface } from "./turn-surface.mjs";

const root = "/turns/";
const { x: pivotX, y: pivotY, pixelsPerUnit } = neckRegistration;
const neckSampleY = pivotY - 50;
const radians = Math.PI / 180;
const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
const smooth = (start, stop, value) => {
  const t = clamp((value - start) / (stop - start), 0, 1);
  return t * t * (3 - 2 * t);
};

function turnGeometry(angle, isHead) {
  const magnitude = Math.abs(angle);
  return { quarter: smooth(isHead ? 18 : 10, 49, magnitude), side: smooth(49, 89, magnitude) };
}

export function turnBlend(angle, isHead, shapes = turnGeometry(angle, isHead)) {
  // Move corresponding features together before replacing their painted detail.
  const quarter = smooth(.31, .76, shapes.quarter);
  const side = smooth(.29, .78, shapes.side);
  return { front: 1 - quarter, quarter: quarter * (1 - side), side };
}

function gridAxis(start, length, divisions, features) {
  const axis = Array.from({ length: divisions + 1 }, (_, i) => start + length * i / divisions);
  for (const n of features) if (n > start + 2 && n < start + length - 2 && !axis.some(x => Math.abs(x - n) < 2)) axis.push(n);
  return axis.sort((a, b) => a - b);
}

function makeGrid(rect, columns, rows, eyes = []) {
  const [x, y, width, height] = rect;
  const xx = gridAxis(x, width, columns, eyes.flatMap(([a, , b]) => [a, (a + b) / 2, b]));
  const yy = gridAxis(y, height, rows, eyes.flatMap(([, a, , b]) => [-9, -4, 0, 4, 9].map(d => (a + b) / 2 + d)));
  columns = xx.length - 1; rows = yy.length - 1;
  const stride = columns + 1;
  const points = new Float32Array(2 * stride * (rows + 1));
  const uvs = new Float32Array(points.length);
  const indices = new Uint16Array(columns * rows * 6);
  for (let row = 0; row <= rows; row++) {
    for (let column = 0; column <= columns; column++) {
      const point = row * stride + column;
      uvs[point * 2] = (xx[column] - x) / width;
      uvs[point * 2 + 1] = (yy[row] - y) / height;
      points[point * 2] = xx[column];
      points[point * 2 + 1] = yy[row];
      if (row < rows && column < columns) {
        indices.set([point, point + 1, point + stride, point + 1, point + stride + 1, point + stride],
          (row * columns + column) * 6);
      }
    }
  }
  return { points, uvs, indices };
}

function feature(x, y, centerX, centerY, radiusX, radiusY) {
  const dx = (x - centerX) / radiusX, dy = (y - centerY) / radiusY;
  return Math.exp(-dx * dx - dy * dy);
}

function loadTexture(PIXI, url) {
  return new Promise((resolve, reject) => {
    const texture = PIXI.Texture.from(url);
    if (texture.valid) resolve(texture);
    else {
      texture.baseTexture.once("loaded", () => resolve(texture));
      texture.baseTexture.once("error", reject);
    }
  });
}

async function makeLayer(PIXI, view, part, atlas, index, meshDensity) {
  const head = part === "head";
  const texture = await loadTexture(PIXI, `${root}${view.id}-${part}.png`);
  const { points, uvs, indices } = meshDensity === 2
    ? makeGrid(view[part], head ? 60 : 48, head ? 60 : 56, head ? view.eyes : [])
    : makeGrid(view[part], head ? 30 : 24, head ? 30 : 28, head ? view.eyes : []);
  const mesh = new PIXI.SimpleMesh(texture, points.slice(), uvs, indices);
  const layer = new PIXI.Container();
  layer.addChild(mesh);
  const [mx1, my1, mx2, my2] = view.mouth;
  const mouthX = (mx1 + mx2) / 2;
  const mouthY = (my1 + my2) / 2;
  const [tailRootX, tailRootY, tailX, tailY] = view.tail;
  const [pendantX, pendantY] = view.pendant;
  const direction = Math.sign(view.angle);
  const quarter = Math.abs(view.angle) === 45;
  const noseTip = head && quarter ? [direction < 0 ? 463 : 873, 495] : null;
  // The quarter-to-front grid moves the tip outward while the lip moves inward.
  // Measure that extra projection so the overlap does not extend the painted nose.
  const noseOvershoot = noseTip ? Math.max(0, direction * (
    turnOffset(true, view.angle, 0, ...noseTip)[0] - turnOffset(true, view.angle, 0, mouthX, mouthY)[0])) : 0;
  function weightsAt(x, y) {
    const near = turnOffset(head, view.angle, quarter ? 0 : direction * 45, x, y);
    const far = quarter ? turnOffset(head, view.angle, direction * 90, x, y) : [0, 0];
    if (!head) return { near, far, pendant: feature(x, y, pendantX, pendantY, 72, 86),
      shoulder: smooth(570, 690, y) * (1 - smooth(800, 1320, y)) };
    return {
      near, far,
      noseTip: noseTip ? feature(x, y, noseTip[0], noseTip[1], 65, 22) : 0,
      upper: clamp((pivotY + 28 - y) / 260, 0, 1),
      depth: feature(x, y, mouthX - direction * 44, mouthY - 57, 154, 174),
      hairBase: feature(x, y, tailRootX, tailRootY, 100, 101),
      hairline: 1 - smooth(326, 500, y),
      // Only the skin overlap below the jaw follows the collar. Pinning the chin folds it into the mouth during a nod.
      neck: .26 * smooth(pivotY - 30, pivotY + 108, y) * (1 - smooth(76, 151, Math.abs(x - pivotX))),
      jaw: feature(x, y, mouthX, mouthY + 39, 103, 75) * smooth(mouthY - 8, mouthY + 24, y),
      tail: feature(x, y, tailX, tailY, 103, 101) * smooth(24, 110, Math.hypot(x - tailRootX, y - tailRootY)),
      brow: view.eyes.map(([a, b, c, d]) => feature(x, y, (a + c) / 2, (b + d) / 2 - 26, 36, 26)),
      iris: view.eyes.map(([a, b, c, d]) => feature(x, y, (a + c) / 2, (b + d) / 2, 23, 12)),
      lid: view.eyes.map(([a, b, c, d]) => {
        const u = clamp((x - a) / (c - a), 0, 1), mid = b + (d - b) * u;
        return (mid + 1.5 - y) * (1 - (2 * u - 1) ** 4) * (1 - smooth(9, 24, Math.abs(y - mid)));
      }),
    };
  }
  const weights = Array.from({ length: points.length / 2 }, (_, i) => weightsAt(points[i * 2], points[i * 2 + 1]));
  const animateMouth = head ? profileMouth(PIXI, atlas, view, index, layer, weightsAt) : undefined;
  const ink = head ? layer.addChild(new PIXI.Graphics()) : undefined;
  return { head, view, layer, mesh, points, weights, weightsAt, ink, animateMouth, noseOvershoot };
}

function paintFeatures(part, frame, project) {
  const { ink, view } = part;
  ink.clear();
  part.animateMouth(frame, project);
  for (const [i, [x1, y1, x2, y2]] of view.eyes.entries()) {
    const side = view.eyes.length === 1 ? view.angle < 0 ? 1 : 0 : i;
    const closed = 1 - frame.eyeOpen[side] * (1 - frame.eyeSmile[side] * .31);
    if (closed < .56) continue;
    const a = project(x1, y1), b = project(x2, y2);
    const x = (a[0] + b[0]) / 2, y = (a[1] + b[1]) / 2;
    const depth = (x2 - x1) * .21 * closed;
    const skin = view.angle < 0 ? 0xd8895f : 0xdb9069;
    ink.beginFill(skin, smooth(.56, .98, closed));
    ink.moveTo(...a).quadraticCurveTo(x, y - depth * 1.45, ...b)
      .quadraticCurveTo(x, y + depth * 1.35, ...a).endFill();
    ink.lineStyle(2, 0x4e2a26, smooth(.56, .9, closed));
    ink.moveTo(...a).quadraticCurveTo(x, y + depth * .62, ...b);
    ink.lineStyle(0);
  }
}

function poseLayer(part, frame, heading, opacity) {
  const { view, layer, mesh, points, weights, head } = part;
  layer.visible = opacity > .001;
  if (!layer.visible) return;
  layer.alpha = opacity;
  const side = Math.sin(heading * radians), facing = Math.cos(heading * radians);
  const pitchAngle = frame.pitch * radians, rollAngle = frame.headRoll * radians;
  const projectedTilt = Math.atan2(facing * Math.sin(rollAngle) * Math.cos(pitchAngle) -
    side * Math.sin(pitchAngle), Math.cos(rollAngle) * Math.cos(pitchAngle));
  const limit = (30 - 6 * Math.abs(side)) * radians;
  const shape = head ? frame.headShape : frame.bodyShape;
  // The quarter body starts at the front body's shoulder tilt. It reaches the
  // painted profile's full roll as the body turns toward that view.
  const bodyAngle = frame.frontBodyTilt + frame.bodyTurnWeight * (frame.bodyRoll * radians - frame.frontBodyTilt);
  const angle = head ? limit * Math.tanh(projectedTilt / limit) : bodyAngle;
  const sin = Math.sin(angle), cos = Math.cos(angle);
  // Pitch rotates the skull around the upper neck. The collar stays at the lower neck joint.
  const skullX = -side * 37, skullY = -80;
  // A chin tuck retracts and lowers the upper joint while the collar stays seated.
  const tuck = Math.max(0, -Math.sin(pitchAngle));
  const orbitX = skullX * (1 - cos) + skullY * sin - side * tuck * 38;
  const orbitY = skullY * (1 - cos) - skullX * sin + tuck * (42 + 30 * Math.abs(side));
  const facePitch = frame.pitch * (.14 + .86 * facing);
  const quarter = Math.abs(view.angle) === 45;
  const near = 1 - (quarter ? shape.quarter : shape.side);
  const far = quarter ? shape.side : 0;
  const socketSin = Math.sin(frame.bodyRoll * radians), socketCos = Math.cos(frame.bodyRoll * radians);
  const viewSide = Math.sign(view.angle);
  const upward = Math.max(0, frame.pitch);
  const noseRetraction = head && quarter ? near * part.noseOvershoot * smooth(.01, .12, frame.headQuarter)
    * (1 - smooth(.8, .95, shape.quarter)) : 0;
  function project(x, y, weight = part.weightsAt(x, y), result = []) {
    x += near * weight.near[0] + far * weight.far[0] - viewSide * noseRetraction * (weight.noseTip ?? 0);
    y += near * weight.near[1] + far * weight.far[1];
    const restX = x - pivotX, restY = y - pivotY;
    if (head) {
      x += facePitch * viewSide * weight.upper * .10;
      y -= facePitch * weight.upper * (.58 + weight.depth * .70 - weight.hairBase * .45);
      y -= upward * facing * (weight.hairline * .34 + weight.hairBase * .45);
      x += weight.tail * frame.hairX;
      y += weight.jaw * frame.mouthOpen * 18 + weight.tail * frame.hairY;
      for (let i = 0; i < weight.iris.length; i++) {
        const eye = weight.iris.length === 1 ? (view.angle < 0 ? 1 : 0) : i;
        const openness = frame.eyeOpen[eye] * (1 - .31 * frame.eyeSmile[eye]);
        y += weight.lid[i] * (1 - openness) - 10 * weight.brow[i] * frame.brows[eye];
        x += frame.gazeX * weight.iris[i] * openness * 7;
        y -= frame.gazeY * weight.iris[i] * openness * 4;
      }
      const headX = (x - pivotX) * cos - (y - pivotY) * sin + orbitX + frame.headShift;
      const headY = (x - pivotX) * sin + (y - pivotY) * cos + orbitY;
      // The lower neck shares the collar's pivot. The jaw and hair keep their own head rotation.
      const baseX = restX * socketCos - restY * socketSin;
      const baseY = restX * socketSin + restY * socketCos;
      result[0] = pivotX + frame.mountX + headX + weight.neck * (baseX - headX);
      result[1] = pivotY + frame.mountY + headY + weight.neck * (baseY - headY);
      return result;
    } else {
      x += restX * frame.breath * .019 + weight.pendant * frame.pendantX;
      const shoulder = frame.shoulders[0] + (frame.shoulders[1] - frame.shoulders[0]) * smooth(-200, 200, restX);
      y += weight.pendant * frame.pendantY - weight.shoulder * (frame.breath * 9 + shoulder * 24);
    }
    const dx = x - pivotX, dy = y - pivotY;
    result[0] = pivotX + dx * cos - dy * sin;
    result[1] = pivotY + dx * sin + dy * cos + frame.bodyLift;
    return result;
  }
  const vertices = mesh.vertices;
  const vertex = [0, 0];
  for (let i = 0; i < points.length; i += 2) {
    project(points[i], points[i + 1], weights[i / 2], vertex);
    vertices[i] = vertex[0];
    vertices[i + 1] = vertex[1];
  }
  if (head) paintFeatures(part, frame, project);
  if (!head) return project(pivotX, pivotY);
  const [x, y] = project(pivotX, neckSampleY);
  const [, left] = project(pivotX - 44, neckSampleY);
  const [, right] = project(pivotX + 44, neckSampleY);
  return [x, y, (right - left) / 88];
}

export async function loadProfiles(PIXI, screen, meshDensity = 1) {
  const response = await fetch(`${root}artwork.json`);
  if (!response.ok) throw new Error("Could not load the side profile artwork.");
  const { width, height, views } = await response.json();
  const atlas = await loadTexture(PIXI, root + "speech-atlas.png");
  const headLayer = new PIXI.Container();
  const bodyLayer = new PIXI.Container();
  const parts = await Promise.all(views.map(async (view, index) => ({
    view,
    head: await makeLayer(PIXI, view, "head", atlas, index, meshDensity),
    body: await makeLayer(PIXI, view, "body", undefined, undefined, meshDensity),
  })));
  // Always composite the incoming, wider-angle view over its neighbour.
  for (const { head, body } of [...parts].sort((a, b) => Math.abs(a.view.angle) - Math.abs(b.view.angle))) {
    head.layer.visible = body.layer.visible = false;
    headLayer.addChild(head.layer);
    bodyLayer.addChild(body.layer);
    head.surface = turnSurface(PIXI, head.layer, true, screen);
    body.surface = turnSurface(PIXI, body.layer, false, screen);
  }
  let lastTime;
  let followYaw = 0, followBody = 0, followPitch = 0;
  let swing = 0, velocity = 0;

  return {
    headLayer, bodyLayer, width, height,
    vertexCount: parts.reduce((count, part) => count + (part.head.mesh.vertices.length + part.body.mesh.vertices.length) / 2, 0),
    render(pose, now, compensation = 0, transform) {
      const dt = lastTime === undefined ? 0 : clamp(now - lastTime, 0, 70);
      lastTime = now;
      const head = pose.ParamAngleX;
      const body = pose.ParamBodyAngleX * 9;
      const pitch = pose.ParamAngleY;
      const follow = 1 - Math.exp(-dt / 120);
      followYaw += (head - followYaw) * follow;
      followBody += (body - followBody) * follow;
      followPitch += (pitch - followPitch) * follow;
      for (let time = dt / 1000; time > 0; time -= 1 / 120) {
        const step = Math.min(time, 1 / 120);
        const force = (followBody - body) * .75 + (followYaw - head) * .23;
        velocity += ((force - swing) * 152 - velocity * 13) * step;
        swing += velocity * step;
      }
      const bodyShape = turnGeometry(body, false), headShape = turnGeometry(head, true);
      const bodyBlend = turnBlend(body, false, bodyShape), headBlend = turnBlend(head, true, headShape);
      const frontBody = frontTorso(pose, now);
      const frontX = frontBody.neckX * pixelsPerUnit;
      const frontY = -frontBody.neckY * pixelsPerUnit;
      const frame = {
        pitch, mouthOpen: pose.ParamMouthOpenY, form: pose.ParamMouthForm,
        eyeOpen: [pose.ParamEyeROpen, pose.ParamEyeLOpen],
        eyeSmile: [pose.ParamEyeRSmile, pose.ParamEyeLSmile],
        gazeX: pose.ParamEyeBallX, gazeY: pose.ParamEyeBallY,
        brows: [pose.ParamBrowRY, pose.ParamBrowLY],
        bodyLift: -pose.ParamBodyAngleY * 3.5, bodyRoll: pose.ParamBodyAngleZ * 1.35,
        frontBodyTilt: -frontBody.tilt, bodyTurnWeight: 1 - bodyBlend.front,
        headShape, bodyShape, headQuarter: headBlend.quarter,
        headRoll: pose.ParamAngleZ, breath: frontBody.breath, headShift: -compensation * head / 90,
        mountX: frontX * bodyBlend.front, mountY: frontY * bodyBlend.front,
        shoulders: [pose.ParamShoulderRight, pose.ParamShoulderLeft],
        hairX: clamp((followYaw - head) * .67 + (followBody - body) * .23, -39, 39),
        hairY: clamp((followPitch - pitch) * 1.15, -15, 15),
        pendantX: clamp(swing, -28, 28), pendantY: Math.min(12, Math.abs(swing) * .22),
      };
      for (const part of parts) {
        const angle = part.view.angle;
        const key = Math.abs(angle) === 90 ? "side" : "quarter";
        const alpha = Math.sign(angle) === Math.sign(body) ? bodyBlend[key] : 0;
        const socket = poseLayer(part.body, frame, body, alpha);
        if (transform) part.body.surface(alpha, key === "side" || !bodyBlend.side, Math.sign(body), transform);
        if (socket) {
          frame.mountX += alpha * (socket[0] - pivotX);
          frame.mountY += alpha * (socket[1] - pivotY);
        }
      }
      let neckX = 0, neckY = 0, neckTilt = 0;
      for (const part of parts) {
        const angle = part.view.angle;
        const key = Math.abs(angle) === 90 ? "side" : "quarter";
        const alpha = Math.sign(angle) === Math.sign(head) ? headBlend[key] : 0;
        const neck = poseLayer(part.head, frame, head, alpha);
        if (transform) part.head.surface(alpha, key === "side" || !headBlend.side, Math.sign(head), transform);
        if (neck) {
          neckX += alpha * (neck[0] - pivotX - frame.mountX);
          neckY += alpha * (neck[1] - neckSampleY - frame.mountY);
          neckTilt += alpha * neck[2];
        }
      }
      const side = 1 - headBlend.front;
      return {
        head: headBlend.front, body: bodyBlend.front, headShift: frame.headShift,
        headTurn: Math.sign(head) * headShape.quarter, bodyTurn: Math.sign(body) * bodyShape.quarter,
        mountX: frame.mountX - frontX, mountY: frame.mountY - frontY,
        neckX: side > .001 ? neckX / side : 0, neckY: side > .001 ? neckY / side : 0,
        neckTilt: side > .001 ? neckTilt / side : 0,
      };
    },
  };
}

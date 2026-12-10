import * as THREE from 'three';
import { GLTFLoader } from '/three/examples/jsm/loaders/GLTFLoader.js';
import { FACE_VARIANT, LOOKS, DEFAULT_LOOK } from '/look.mjs';

const fallback = document.querySelector('#fallback');
let look = DEFAULT_LOOK;
let phase = 'Idle';
let gestureStarted = -Infinity;
let previewStarted = -Infinity;
let reactionStarted = -Infinity;
let reaction;
let voiceLevel = 0;
let levelAt = -Infinity;
const levels = new BroadcastChannel('byte-playback-level');
levels.onmessage = ({ data }) => {
    if (typeof data !== 'number' || !Number.isFinite(data) || data < 0 || data > 1) return;
    voiceLevel = data;
    levelAt = performance.now();
};
const gesture = () => {
    gestureStarted = performance.now();
    if (!fallback.hidden && fallback.paused) {
        fallback.currentTime = 0;
        void fallback.play().catch(() => {});
    }
};

const feed = new EventSource('/events');
feed.addEventListener('gesture', () => {
    previewStarted = performance.now();
    gesture();
});
const poses = {
    retort: [0, .10, .22, -.43, -.27],
    celebrate: [-.28, .32, .26, -.39, .17],
    laugh: [-.12, .21, .18, -.20, -.14],
    settle: [.12, -.12, -.10, .17, -.06],
    think: [0, .13, -.02, -.10, .23],
};
feed.addEventListener('reaction', event => {
    const next = JSON.parse(event.data);
    if (!(FACE_VARIANT[next.face] > 0) || !Object.hasOwn(poses, next.gesture)) return;
    reaction = next;
    reactionStarted = performance.now();
});
feed.addEventListener('status', event => {
    const next = JSON.parse(event.data);
    if (!next.running) reaction = undefined;
    if (next.phase === 'Speaking' && phase !== 'Speaking') gesture();
    phase = next.phase;
    look = next.look ?? DEFAULT_LOOK;
});

const { scene, cameras } = await new GLTFLoader().loadAsync('/rig.glb');
const camera = cameras[0];
const nodes = new Map();
scene.traverse(node => nodes.set(node.userData.name ?? node.name, node));
const root = nodes.get('ROOT');
const nearShoulder = nodes.get('NEAR • SHOULDER');
const nearElbow = nodes.get('NEAR • ELBOW');
const gestureShoulder = nodes.get('GESTURE • SHOULDER');
const gestureElbow = nodes.get('GESTURE • ELBOW');
const gestureWrist = nodes.get('GESTURE • WRIST');
const armJoints = [nearShoulder, nearElbow, gestureShoulder, gestureElbow, gestureWrist];
if (!camera?.isOrthographicCamera || !root || armJoints.some(joint => !joint)) {
    throw new Error('The Byte rig export is incomplete.');
}
const renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true, powerPreference: 'low-power' });
renderer.setClearColor(0, 0);
renderer.setPixelRatio(1);
renderer.toneMapping = THREE.AgXToneMapping;
renderer.toneMappingExposure = 1.24;
const light = new THREE.HemisphereLight(0xffe4c8, 0x142022, 1.30);
scene.add(light);
for (const [color, intensity, position] of [
    [0xffcc9c, 3.05, [-3, 6, 5]], [0xa8f2ed, 1.55, [4, 1, -3]], [0xff8d40, 1.10, [3, 4, 5]],
]) {
    const directional = new THREE.DirectionalLight(color, intensity);
    directional.position.set(...position);
    scene.add(directional);
}
const cabinet = nodes.get('TENCENT • CRT cabinet');
if (cabinet?.isMesh && cabinet.material.isMeshStandardMaterial) {
    cabinet.material.color.setHex(0xffdec0);
    cabinet.material.roughness = .46;
    cabinet.material.metalness = .26;
}
function addPixelGlow(face) {
    const phosphor = face.material.emissive.clone();
    face.material = new THREE.MeshBasicMaterial({ color: phosphor, toneMapped: false, side: THREE.DoubleSide });
    const geometry = face.geometry;
    geometry.computeBoundingBox();
    const { min, max } = geometry.boundingBox;
    const padding = .19;
    const width = max.x - min.x + padding * 2;
    const height = max.y - min.y + padding * 2;
    const canvas = document.createElement('canvas');
    canvas.width = 192;
    canvas.height = Math.ceil(canvas.width * height / width);
    const ink = canvas.getContext('2d');
    const position = geometry.getAttribute('position');
    const index = geometry.getIndex();
    const pixels = new Path2D();
    for (let i = 0; i < (index?.count ?? position.count); i += 3) {
        for (let j = 0; j < 3; j++) {
            const vertex = index ? index.getX(i + j) : i + j;
            const x = (position.getX(vertex) - min.x + padding) / width * canvas.width;
            const y = (max.y - position.getY(vertex) + padding) / height * canvas.height;
            if (j === 0) pixels.moveTo(x, y);
            else pixels.lineTo(x, y);
        }
        pixels.closePath();
    }
    ink.fillStyle = '#fff';
    ink.filter = 'blur(5px)';
    ink.fill(pixels);
    ink.filter = 'blur(2px)';
    ink.globalAlpha = .48;
    ink.fill(pixels);
    const glow = new THREE.Mesh(
        new THREE.PlaneGeometry(width, height),
        new THREE.MeshBasicMaterial({
            map: new THREE.CanvasTexture(canvas),
            color: phosphor,
            transparent: true,
            depthWrite: false,
            blending: THREE.AdditiveBlending,
            toneMapped: false,
            opacity: .65,
        }),
    );
    glow.position.set((min.x + max.x) / 2, (min.y + max.y) / 2, max.z + .005);
    face.add(glow);
}

const moving = armJoints.map(node => [node, node.quaternion.clone()]);
const rootRest = root.position.clone();
const rootFacing = root.quaternion.clone();
const handMount = nodes.get('MOUNT • Gesture Hand');
let gaze = 0;
let armEnergy = 0;
const modules = [];
scene.traverse(node => {
    if (node.userData.byteSlot === 'halo') node.visible = false;
    else if (node.userData.byteSlot) modules.push(node);
});
if (!['face', 'prop', 'wearable'].every(slot => modules.some(node => node.userData.byteSlot === slot))) {
    throw new Error('The Byte rig export is missing a module.');
}
function addExpression(name, rows, color, variant = FACE_VARIANT[name]) {
    const reference = modules.find(node => node.userData.byteSlot === 'face' && node.userData.byteVariant === FACE_VARIANT.Smug);
    if (!reference?.isMesh) throw new Error('The CRT display plane is missing.');
    const positions = [];
    const indices = [];
    const step = .072;
    const pixel = .033;
    const z = reference.geometry.getAttribute('position').getZ(0);
    for (const [row, line] of rows.entries()) {
        for (let col = 0; col < line.length; col++) {
            if (line[col] !== '#') continue;
            const x = (col - (line.length - 1) / 2) * step + .055;
            const y = ((rows.length - 1) / 2 - row) * step + .058;
            const start = positions.length / 3;
            positions.push(x-pixel,y-pixel,z, x+pixel,y-pixel,z, x+pixel,y+pixel,z, x-pixel,y+pixel,z);
            indices.push(start,start+1,start+2, start,start+2,start+3);
        }
    }
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
    geometry.setIndex(indices);
    geometry.computeVertexNormals();
    const face = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({
        color, emissive: color, roughness: .37, side: THREE.DoubleSide,
    }));
    face.name = 'FACE • ' + name;
    face.position.copy(reference.position);
    face.quaternion.copy(reference.quaternion);
    face.scale.copy(reference.scale);
    face.userData = { byteSlot: 'face', byteVariant: variant };
    reference.parent.add(face);
    modules.push(face);
}

const originalSmugAndSpeaking = modules.filter(node =>
    node.userData.byteSlot === 'face' && [FACE_VARIANT.Smug, 7].includes(node.userData.byteVariant));
const smugEyes = [
    '....###.........###....',
    '...#...##.....##...#...',
    '.......................',
    '..#######.....#######..',
    '...######.....######...',
    '....####.......####....',
    '.....##.........##.....',
    '.......................',
];
addExpression('Smug', [...smugEyes,
    '..............##.......',
    '..........####.........',
    '........##.............',
], 0xffa330);
addExpression('Speaking', [...smugEyes,
    '.........#####.........',
    '........##...##........',
    '.........#####.........',
], 0xffa330, 7);
for (const face of originalSmugAndSpeaking) {
    face.removeFromParent();
    modules.splice(modules.indexOf(face), 1);
}

addExpression('Middle Finger', [
    '.......###.......',
    '.......###.......',
    '.......###.......',
    '.......###.......',
    '.......###.......',
    '....##.###.##....',
    '....##.###.###...',
    '....##.###.###.#.',
    '.##.##.###.###.#.',
    '####.###########.',
    '.###############.',
    '..#############..',
    '....##########...',
    '.....########....',
], 0xffa72d);
addExpression('Surprised', [
    '...####...####...',
    '..##..##.##..##..',
    '..##..##.##..##..',
    '...####...####...',
    '.................',
    '.......###.......',
    '......#...#......',
    '......#...#......',
    '.......###.......',
], 0xffcf61);

for (const face of modules.filter(node => node.userData.byteSlot === 'face' && node.isMesh)) addPixelGlow(face);
const colors = { Amber: 0xff7d20, Cyan: 0x48d9ff, Red: 0xff3857 };
const haloLight = new THREE.PointLight(0xff7d20, 1, 5);
haloLight.position.set(-1.3, .7, .65);
scene.add(haloLight);
const cabinetRim = new THREE.PointLight(0xffa04b, 2.0, 4);
cabinetRim.position.set(1.34, 2.04, .29);
root.add(cabinetRim);
const history = new Uint8Array(40);
let displayLevel = 0;
const envelope = new THREE.DataTexture(history, history.length, 1, THREE.RedFormat);
envelope.minFilter = envelope.magFilter = THREE.LinearFilter;
envelope.needsUpdate = true;
const wave = new THREE.Mesh(new THREE.PlaneGeometry(4.45, 4.45), new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    uniforms: {
        hue: { value: new THREE.Color(colors.Amber) }, clock: { value: 0 },
        level: { value: 0 }, envelope: { value: envelope },
    },
    vertexShader: `
        varying vec2 ringPosition;
        void main() {
            ringPosition = position.xy;
            gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }
    `,
    fragmentShader: `
        varying vec2 ringPosition;
        uniform vec3 hue;
        uniform float clock;
        uniform float level;
        uniform sampler2D envelope;
        const float tau = 6.2831853;
        const float bars = 132.0;
        void main() {
            float radius = length(ringPosition);
            float track = fract(atan(ringPosition.y, ringPosition.x) / tau - clock * .085);
            float cell = track * bars;
            float column = (floor(cell) + .5) / bars;
            float age = abs(sin(column * tau));
            float recent = texture2D(envelope, vec2((.5 + age * 17.0) / 40.0, .5)).r;
            float lobe = pow(.5 + .5 * cos(column * tau * 8.0), 3.5);
            float detail = .5 + .5 * sin(column * tau * 19.0 + clock * 2.8);
            float halfBar = .024 + .023 * lobe + max(level * .24, recent) * (.036 + .34 * lobe + .035 * detail);
            float radial = abs(radius - 1.70);
            float aa = .65 * fwidth(radius);
            float barTip = 1.0 - smoothstep(halfBar - aa, halfBar + aa, radial);
            float barSide = 1.0 - smoothstep(.20, .39, abs(fract(cell) - .5));
            float core = barSide * barTip;
            float halo = exp(-pow(max(0.0, radial - halfBar) / .078, 2.0));
            float strength = core * (.72 + .28 * level);
            float bloom = exp(-pow(max(0.0, radial - halfBar) / .174, 2.0));
            float opacity = max(strength, halo * (.115 + recent * .53 + .10 * level) + bloom * (.038 + recent * .16));
            vec3 barColor = mix(hue, sqrt(hue), strength * .68);
            gl_FragColor = vec4(barColor, opacity);
            #include <colorspace_fragment>
        }
    `,
}));
const haloMount = nodes.get('MOUNT • Halo');
if (!haloMount) throw new Error('The Byte rig export is missing the halo mount.');
haloMount.add(wave);
wave.position.z = .035;

const xAxis = new THREE.Vector3(1, 0, 0);
const upAxis = new THREE.Vector3(0, 1, 0);
const zAxis = new THREE.Vector3(0, 0, 1);
const rotation = new THREE.Quaternion();
const start = performance.now();
let last = 0;
function resize() {
    const width = document.body.clientWidth;
    const height = document.body.clientHeight;
    const ratio = width / Math.max(height, 1);
    const half = 2.525;
    camera.left = -half * Math.max(1, ratio);
    camera.right = -camera.left;
    camera.top = half * Math.max(1, 1 / ratio);
    camera.bottom = -camera.top;
    camera.updateProjectionMatrix();
    renderer.setSize(width, height, false);
}
resize();
new ResizeObserver(resize).observe(document.body);

function draw(now) {
    const elapsed = (now - start) / 1000;
    const progress = (now - gestureStarted) / 850;
    const emphasis = progress > 0 && progress < 1 ? Math.sin(progress * Math.PI) : 0;
    const speech = now - levelAt < 150 ? voiceLevel : 0;
    const talking = speech > .02 || phase === 'Speaking';
    const age = (now - reactionStarted) / 1000;
    const acting = Boolean(reaction) && age < 4.2 && look.face === 'Auto';
    const reactionWeight = acting ? THREE.MathUtils.smoothstep(age, 0, .52) * (1 - THREE.MathUtils.smoothstep(age, 1.25, 3.1)) : 0;
    const face = look.face === 'Auto'
        ? (acting ? FACE_VARIANT[reaction.face] :
            talking || emphasis > .3 ? (Math.sin(elapsed * 24) > -.25 ? 7 : 1) : phase === 'Thinking' ? 4 : 1)
        : FACE_VARIANT[look.face];
    const visible = { face, halo: LOOKS.halo.indexOf(look.halo), wearable: LOOKS.wearable.indexOf(look.wearable), prop: LOOKS.prop.indexOf(look.prop) };
    for (const node of modules) node.visible = visible[node.userData.byteSlot] === node.userData.byteVariant;
    root.position.copy(rootRest);
    // The Blender root bone's long local axis points up.
    root.position.y += .13 * Math.sin(elapsed * 1.75);
    const targetGaze = phase === 'Listening' ? -.31 : phase === 'Thinking' ? -.23 : talking ? -.11 : 0;
    gaze += (targetGaze - .28 * emphasis - gaze) * .065;
    root.quaternion.copy(rootFacing).multiply(rotation.setFromAxisAngle(upAxis, gaze));
    if (handMount) handMount.scale.setScalar(look.prop === 'Remote' ? 1.88 : look.prop === 'Coffee Mug' ? 1.42 : 1);
    armEnergy += (speech - armEnergy) * .16;
    const beat = .58 + .42 * Math.sin(elapsed * 3.2);
    const angles = [
        -.068 * armEnergy, .028 * Math.sin(elapsed * 1.4 + .4) + .13 * armEnergy * beat,
        .10 * armEnergy, -.039 * Math.sin(elapsed * 1.7) - .19 * emphasis - .23 * armEnergy * beat,
        .039 * Math.sin(elapsed * 1.9) + .14 * emphasis + .19 * armEnergy * Math.sin(elapsed * 3.8),
    ];
    const pose = acting ? poses[reaction.gesture] : null;
    const motion = reactionWeight * .72;
    moving.forEach(([node, rest], index) => {
        const angle = angles[index] + (pose?.[index] ?? 0) * motion;
        node.quaternion.copy(rest).multiply(rotation.setFromAxisAngle(index % 2 === 0 ? zAxis : xAxis, angle));
    });
    const previewTime = (now - previewStarted) / 1000;
    const previewLevel = previewTime >= 0 && previewTime < 1.75
        ? Math.sin(Math.PI * previewTime / 1.75) * (.24 + .72 * Math.pow(Math.abs(Math.sin(previewTime * 14.8)), 3))
        : 0;
    const target = Math.max(now - levelAt < 150 ? voiceLevel : 0, previewLevel);
    displayLevel += (target - displayLevel) * (target > displayLevel ? .76 : .35);
    if (displayLevel < .004) displayLevel = 0;
    history.copyWithin(1, 0, history.length - 1);
    history[0] = Math.round(displayLevel * 255);
    envelope.needsUpdate = true;
    wave.visible = Boolean(visible.halo);
    wave.material.uniforms.hue.value.setHex(colors[look.halo] ?? colors.Amber);
    wave.material.uniforms.clock.value = elapsed;
    wave.material.uniforms.level.value = displayLevel;
    haloLight.color.setHex(colors[look.halo] ?? colors.Amber);
    haloLight.intensity = visible.halo ? .65 + 1.95 * displayLevel : 0;
    renderer.render(scene, camera);
}

draw(start);
document.body.append(renderer.domElement);
fallback.hidden = true;
renderer.setAnimationLoop(now => {
    if (now - last < 31) return;
    last = now;
    draw(now);
});

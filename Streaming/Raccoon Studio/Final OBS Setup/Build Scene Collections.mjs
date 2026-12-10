import { mkdirSync, writeFileSync, existsSync, readFileSync } from 'node:fs';
import { randomUUID, randomBytes } from 'node:crypto';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = dirname(fileURLToPath(import.meta.url));
const desktopProject = resolve(root, '..', '..', '..');
const portableConfig = join(root, 'Private OBS', 'config', 'obs-studio');
const stageDir = join(desktopProject, 'Studio Assets', 'Stage', 'Rooms and Backgrounds');
const recordingDir = join(root, 'Private Recordings');
const robotUrl = 'http://127.0.0.1:4573/overlay';
const previewPort = 4465;
const stageFiles = [
  { label: 'Wide', art: 'Landscape', w: 1920, h: 1080, gw: 1280, gh: 720, game: [608,96,1280,720], robot: [354,286,245,245], host: [0,250,535,830], playRobot: [1668,770,224,224] },
  { label: 'Vertical', art: 'Portrait', w: 1080, h: 1920, gw: 720, gh: 1280, game: [28,384,1024,576], robot: [652,1060,360,360], host: [25,1035,615,885], playRobot: [717,1400,300,300] }
];

function save(file, body) {
  mkdirSync(dirname(file), { recursive: true });
  writeFileSync(file, body, 'utf8');
}
function json(file, value) {
  save(file, JSON.stringify(value, null, 2) + '\n');
}
function source(id, name, settings, options = {}) {
  return {
    name, uuid: randomUUID(), id, versioned_id: options.versionedId ?? id, settings,
    mixers: options.mixers ?? 0, sync: 0, flags: 0, volume: options.volume ?? 1,
    balance: 0.5, enabled: true, muted: options.muted ?? false, hotkeys: {},
    monitoring_type: 0, private_settings: {}
  };
}
function item(input, id, rect, canvas, visible = true) {
  const [x, y, w, h] = rect;
  return {
    name: input.name, source_uuid: input.uuid, id, visible, locked: true, rot: 0,
    scale_ref: { x: canvas.w, y: canvas.h }, align: 5, bounds_type: 2,
    bounds_align: 0, bounds_crop: false,
    crop_left: 0, crop_top: 0, crop_right: 0, crop_bottom: 0,
    pos: { x, y }, pos_rel: { x: (2*x-canvas.w)/canvas.h, y: 2*y/canvas.h-1 },
    scale: { x: 1, y: 1 }, scale_rel: { x: 1, y: 1 },
    bounds: { x: w, y: h }, bounds_rel: { x: 2*w/canvas.h, y: 2*h/canvas.h },
    scale_filter: 'bicubic', blend_method: 'default', blend_type: 'normal', private_settings: {}
  };
}
function screenText(name, text, size) {
  return source('text_gdiplus', name, {text, font:{face:'Segoe UI Semibold', size, style:'Regular', flags:0}, color:16777215}, {versionedId:'text_gdiplus_v3'});
}
function collection(canvas) {
  const scene = (name, items) => source('scene', name, {
    id_counter: items.length, custom_size: false,
    items: items.map(([input, rect, visible], i) => item(input, i+1, rect, canvas, visible))
  });
  const full = [0,0,canvas.w,canvas.h];
  const stage = source('image_source','Stage - Teal Studio', {file:join(stageDir, 'Teal Studio - '+canvas.art+'.png'), unload:true});
  const game = source('game_capture','Game Capture',{
    capture_mode:'window', capture_audio:true, capture_cursor:false, limit_framerate:true, priority:2
  }, {mixers:3, volume:0.45});
  const mic = source('wasapi_input_capture','Host Mic',{device_id:'default'}, {mixers:5, muted:true});
  const robot = source('browser_source','Robot Co-Host',{url:robotUrl,width:640,height:640,fps:30,fps_custom:true,shutdown:true,restart_when_active:false,reroute_audio:true}, {mixers:9, volume:0.65});
  const host = screenText('Host Avatar - replace with tracking feed','HOST TRACKING SLOT',64);
  const standby = [
    ['01 - Starting Soon','STARTING SOON'],
    ['04 - Be Right Back','BE RIGHT BACK'],
    ['05 - Stream Ended','STREAM ENDED']
  ].map(([name,label])=>{
    const text = screenText('Card - '+label,label,100);
    return {text, scene:scene(name,[[stage,full],[text,[Math.round(canvas.w*.1),Math.round(canvas.h*.39),Math.round(canvas.w*.8),Math.round(canvas.h*.2)]]])};
  });
  const gameplay = canvas.label === 'Wide' ? full : [0,425,1080,607.5];
  const stageScene = scene('02 - Studio Desk', [[stage,full],[game,canvas.game],[host,canvas.host,false],[robot,canvas.robot],[mic,[0,0,0,0]]]);
  const gameScene = scene('03 - Gameplay Focus', [
    ...(canvas.label === 'Wide' ? [] : [[stage,full]]),[game,gameplay],
    [host,canvas.host,false],[robot,canvas.playRobot],[mic,[0,0,0,0]]
  ]);
  const scenes = [standby[0].scene,stageScene,gameScene,standby[1].scene,standby[2].scene];
  const active = stageScene.name;
  return {
    name:'Raccoon Studio - '+canvas.label+' (Private)', version:2, resolution:{ x:canvas.w, y:canvas.h },
    current_scene:active, current_program_scene:active, scene_order:scenes.map(({name})=>({name})),
    sources:[stage,game,mic,robot,host,...standby.map(({text})=>text),...scenes],
    groups:[], canvases:[], current_transition:'Fade', transition_duration:250, transitions:[], quick_transitions:[], modules:{}, saved_projectors:[]
  };
}
function profile(canvas) {
  return `[General]
Name=Private ${canvas.label} 30
[Video]
BaseCX=${canvas.w}
BaseCY=${canvas.h}
OutputCX=${canvas.gw}
OutputCY=${canvas.gh}
FPSType=0
FPSCommon=30
[Audio]
SampleRate=48000
ChannelSetup=Stereo
[Output]
Mode=Simple
[SimpleOutput]
FilePath=${recordingDir}
RecQuality=HQ
RecEncoder=qsv
RecFormat2=mkv
RecTracks=15
StreamEncoder=qsv
VBitrate=4500
ABitrate=160
`;
}
mkdirSync(recordingDir, {recursive:true});
for (const canvas of stageFiles) {
  const base = 'Studio_'+canvas.label;
  const layout = collection(canvas);
  json(join(root,'Scene Collections',base+'.json'), layout);
  json(join(portableConfig,'basic','scenes',base+'.json'), layout);
  save(join(portableConfig,'basic','profiles',base,'basic.ini'), profile(canvas));
}
const websocket = join(portableConfig,'plugin_config','obs-websocket','config.json');
if (!existsSync(websocket)) {
  json(websocket,{alerts_enabled:false,auth_required:true,first_load:false,
    server_enabled:true,server_password:randomBytes(24).toString('base64url'),server_port:previewPort});
} else if (JSON.parse(readFileSync(websocket,'utf8')).server_port !== previewPort) {
  throw new Error('Preview port configuration changed. Not overwriting it.');
}
console.log('Prepared two scene collections and separate private OBS profiles. No destinations configured.');

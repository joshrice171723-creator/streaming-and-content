import {
  app, BrowserWindow, dialog, ipcMain, Menu, net, protocol, session, WebContentsView,
} from 'electron';
import { basename, dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { openByteController } from './byte-session.mjs';
import { openFaceTracking } from './face-session.mjs';

const desktopDir = dirname(fileURLToPath(import.meta.url));
const raccoonDir = dirname(desktopDir);
const byteDir = join(raccoonDir, 'Byte Gemini Live');
const studioDir = join(raccoonDir, 'Final OBS Setup');
const runtimeDir = join(raccoonDir, 'Raccoon Private Runtime');
const icon = join(byteDir, 'Stream Controller.ico');
const shellOrigin = 'studio://app';
const shellURL = `${shellOrigin}/index.html`;
const byteOrigin = 'http://127.0.0.1:4574';
const byteURL = `${byteOrigin}/`;
const playbackURL = `${byteOrigin}/playback`;
const referenceDir = resolve(raccoonDir, '../../Studio Assets/Raccoon Avatar/Tencent HY 3D',
  'Stylized Modular - Active/05 - Review Previews/V06 Seated - Expression Concepts');
const referenceURLs = new Map();
const shellFiles = new Map(['index.html', 'styles.css', 'app.js'].map(file => [
  `${shellOrigin}/${file}`, join(desktopDir, 'renderer', file),
]));

for (const file of [
  'Individual References/02 Shock - Front.png',
  'Individual References/03 Angry Glare - Front.png',
  'Individual References/04 Skeptical Smirk - Front.png',
  'V06 Seated - Tongue Out Reference.png',
]) {
  const source = join(referenceDir, file);
  const url = `${shellOrigin}/references/${encodeURIComponent(basename(file))}`;
  referenceURLs.set(pathToFileURL(source).href, url);
  shellFiles.set(url, source);
}

const publicErrors = new Set([
  'Close the separate Raccoon Studio Face Tracking window before opening Raccoon Studio.',
  'The private webcam tracker needs the Raccoon Studio preview update.',
  'Stop the existing webcam session before opening Raccoon Studio.',
  'Select a connected webcam.',
  'Stop the webcam before changing devices.',
  'The selected webcam is unavailable.',
  'Face the webcam until it says Ready.',
  'Start the webcam to enable tongue tracking.',
  'Wait for the pose cues, then start capture.',
  'Another controller uses port 4574. Close it and retry.',
  'The Byte launcher could not start.',
  'The Byte controller did not start within 10 seconds.',
]);

const lockedPreferences = {
  contextIsolation: true,
  sandbox: true,
  nodeIntegration: false,
  webviewTag: false,
};
const noComparison = { active: false, camera: null, avatar: null };

class StudioError extends Error {}

let window;
let playbackWindow;
let byteView;
let byteSession;
let faceOpening;
let byteOpening;
let byteLoading;
let micArmedUntil = 0;
let activeTab = 'face';
let byteBounds;
let closing;
let canQuit = false;

function safeMessage(error, fallback) {
  return error instanceof StudioError || publicErrors.has(error?.message) ? error.message : fallback;
}

function openService(open, fallback) {
  return Promise.resolve().then(open).then(
    value => ({ value }),
    error => ({ error: safeMessage(error, fallback) }),
  );
}

function openByte() {
  return openService(() => openByteController({ byteDir }), 'Could not start the Byte controller.');
}

async function requireFace() {
  const { value, error } = await faceOpening;
  if (error) throw new StudioError(error);
  return value;
}

function lockNavigation(contents) {
  contents.on('will-frame-navigate', event => event.preventDefault());
  contents.on('will-redirect', event => event.preventDefault());
  contents.setWindowOpenHandler(() => ({ action: 'deny' }));
}

function isMainFrame(event, contents, url) {
  return contents && !contents.isDestroyed() && event.sender === contents &&
    event.senderFrame === contents.mainFrame && event.senderFrame?.url === url;
}

function applyByteBounds() {
  if (!byteView || !window || window.isDestroyed()) return;
  if (activeTab !== 'byte' || !byteBounds || closing) {
    byteView.setVisible(false);
    return;
  }

  const [width, height] = window.getContentSize();
  const x = Math.max(0, Math.ceil(byteBounds.x));
  const y = Math.max(0, Math.ceil(byteBounds.y));
  const right = Math.min(width, Math.floor(byteBounds.x + byteBounds.width));
  const bottom = Math.min(height, Math.floor(byteBounds.y + byteBounds.height));
  if (right <= x || bottom <= y) {
    byteView.setVisible(false);
    return;
  }

  byteView.setBounds({ x, y, width: right - x, height: bottom - y });
  byteView.setVisible(true);
}

function createSessions() {
  const shellSession = session.fromPartition('raccoon-studio-shell');
  shellSession.setPermissionCheckHandler(() => false);
  shellSession.setPermissionRequestHandler((_contents, _permission, done) => done(false));
  shellSession.protocol.handle('studio', request => {
    const path = shellFiles.get(request.url);
    if (request.method !== 'GET' || !path) return new Response(null, { status: 404 });
    return net.fetch(pathToFileURL(path).href, { bypassCustomProtocolHandlers: true });
  });

  byteSession = session.fromPartition('persist:raccoon-studio-byte');
  const armedMicrophone = (contents, details) => activeTab === 'byte' && !closing &&
    Date.now() < micArmedUntil && contents === byteView?.webContents &&
    !contents.isDestroyed() && contents.mainFrame.url === byteURL && details.isMainFrame;

  byteSession.setPermissionCheckHandler((contents, permission, origin, details) =>
    permission === 'media' && details.mediaType === 'audio' && (origin === byteOrigin || origin === byteURL) &&
    armedMicrophone(contents, details));
  byteSession.setPermissionRequestHandler((contents, permission, done, details) => {
    done(permission === 'media' && details.mediaTypes?.length === 1 &&
      details.mediaTypes[0] === 'audio' && details.requestingUrl === byteURL &&
      armedMicrophone(contents, details));
  });
  byteSession.webRequest.onBeforeRequest((request, done) => {
    done({ cancel: new URL(request.url).origin !== byteOrigin });
  });

  return shellSession;
}

async function showPlayback() {
  if (playbackWindow && !playbackWindow.isDestroyed()) {
    playbackWindow.show();
    return;
  }

  const playback = new BrowserWindow({
    parent: window,
    title: 'Byte Audio Output',
    icon,
    width: 470,
    height: 230,
    show: false,
    autoHideMenuBar: true,
    webPreferences: { ...lockedPreferences, session: byteSession },
  });
  playbackWindow = playback;
  playback.once('closed', () => { playbackWindow = undefined; });
  lockNavigation(playback.webContents);
  try {
    await playback.loadURL(playbackURL);
    if (!closing && !playback.isDestroyed()) playback.show();
  } catch {
    if (!playback.isDestroyed()) playback.destroy();
    if (!closing) void dialog.showMessageBox(window, {
      type: 'error', message: 'Could not open Byte Audio Output.',
    }).catch(() => {});
  }
}

function closeByteView() {
  const view = byteView;
  byteView = undefined;
  if (!view) return;
  if (window && !window.isDestroyed()) window.contentView.removeChildView(view);
  if (!view.webContents.isDestroyed()) view.webContents.close({ waitForBeforeUnload: false });
}

function closeBytePlayback() {
  if (playbackWindow && !playbackWindow.isDestroyed()) playbackWindow.destroy();
}

async function closeByteController(starting) {
  const { value } = await starting ?? {};
  await value?.close();
}

async function loadByteView() {
  const opening = byteOpening ??= openByte();
  const { value, error } = await opening;
  if (error) {
    if (byteOpening === opening) byteOpening = undefined;
    throw new StudioError(error);
  }
  if (closing) return;
  if (value.url !== byteURL) throw new StudioError('The Byte controller address is unavailable.');

  const view = new WebContentsView({
    webPreferences: {
      ...lockedPreferences,
      session: byteSession,
      preload: join(desktopDir, 'preload.cjs'),
      additionalArguments: ['--raccoon-studio-byte'],
      backgroundThrottling: false,
    },
  });
  byteView = view;
  view.setVisible(false);
  lockNavigation(view.webContents);
  view.webContents.setWindowOpenHandler(({ url }) => {
    if (url === playbackURL && activeTab === 'byte' && !closing) void showPlayback();
    return { action: 'deny' };
  });
  view.webContents.on('render-process-gone', () => {
    if (closing || byteView !== view) return;
    closeByteView();
    closeBytePlayback();
    byteLoading = undefined;
    micArmedUntil = 0;
    byteOpening = closeByteController(byteOpening).then(
      () => closing ? {} : openByte(),
      () => ({ error: 'Could not restart the Byte controller.' }),
    );
    void dialog.showMessageBox(window, {
      type: 'error', message: 'Byte closed unexpectedly.', detail: 'Select Byte to reopen the controller.',
    }).catch(() => {});
  });

  window.contentView.addChildView(view);
  try {
    await view.webContents.loadURL(byteURL);
  } catch (error) {
    if (byteView === view) closeByteView();
    throw error;
  }
}

async function selectTab(tab, bounds) {
  if (!['face', 'byte'].includes(tab)) throw new StudioError('This tab is unavailable.');
  if (tab === 'byte' && (!bounds || !['x', 'y', 'width', 'height'].every(key => Number.isFinite(bounds[key])))) {
    throw new StudioError('Could not position the Byte controller.');
  }

  const previousTab = activeTab;
  activeTab = tab;
  byteBounds = bounds;
  if (tab === 'face') {
    micArmedUntil = 0;
    applyByteBounds();
    return { tab };
  }

  if (previousTab === 'face') {
    void requireFace().then(face => face.action('/compare/stop', {})).catch(() => {});
  }
  if (!byteLoading) {
    const loading = loadByteView();
    byteLoading = loading;
    void loading.catch(() => { if (byteLoading === loading) byteLoading = undefined; });
  }
  await byteLoading;
  applyByteBounds();
  return { tab };
}

function registerControls() {
  function handle(name, fallback, handler) {
    ipcMain.handle(`studio:${name}`, async (event, ...args) => {
      if (closing || !isMainFrame(event, window?.webContents, shellURL)) {
        return { error: 'Raccoon Studio is unavailable.' };
      }
      try {
        return { value: await handler(...args) };
      } catch (error) {
        return { error: safeMessage(error, fallback) };
      }
    });
  }

  handle('read', 'Could not read Face Tracking.', async () => {
    const face = await requireFace();
    const state = await face.read();
    const refs = Object.fromEntries(Object.entries(state.refs).map(([pose, source]) => [
      pose, referenceURLs.get(source) ?? null,
    ]));
    return { ...state, refs };
  });
  handle('action', 'Face Tracking could not complete this action.', async (name, body) => {
    const face = await requireFace();
    if (activeTab !== 'face' || closing) throw new StudioError('Select Face Tracking to use this control.');
    return face.action(name, body);
  });
  handle('comparison-frame', 'Could not read the preview frame.', async () => {
    if (activeTab !== 'face') return noComparison;
    const face = await requireFace();
    if (activeTab !== 'face' || closing) return noComparison;
    const frame = await face.comparisonFrame();
    return activeTab === 'face' ? frame : noComparison;
  });
  handle('select-tab', 'Could not open the Byte controller.', selectTab);

  ipcMain.on('studio:arm-byte-mic', event => {
    const accepted = activeTab === 'byte' && !closing &&
      isMainFrame(event, byteView?.webContents, byteURL);
    if (accepted) micArmedUntil = Date.now() + 15_000;
    event.returnValue = Boolean(accepted);
  });
}

function requestQuit() {
  if (closing) return;
  closing = Promise.allSettled([
    closeByteController(byteOpening),
    Promise.resolve(faceOpening).then(opening => opening?.value?.close()),
  ]).then(async results => {
    if (results.some(result => result.status === 'rejected') && window && !window.isDestroyed() &&
        window.isVisible() && !window.webContents.isCrashed()) {
      await dialog.showMessageBox(window, {
        type: 'warning', message: 'A studio service could not confirm shutdown.',
      }).catch(() => {});
    }
    canQuit = true;
    app.quit();
  });
  micArmedUntil = 0;
  closeByteView();
  closeBytePlayback();
}

function startApplication() {
  if (closing) return;
  Menu.setApplicationMenu(null);
  const shellSession = createSessions();
  registerControls();
  window = new BrowserWindow({
    title: 'Raccoon Studio',
    icon,
    width: 1310,
    height: 940,
    minWidth: 680,
    minHeight: 550,
    backgroundColor: '#171a1c',
    show: false,
    webPreferences: { ...lockedPreferences, session: shellSession, preload: join(desktopDir, 'preload.cjs') },
  });
  window.once('ready-to-show', () => { if (!closing) window.show(); });
  window.on('resize', applyByteBounds);
  window.on('close', event => {
    if (canQuit) return;
    event.preventDefault();
    requestQuit();
  });
  window.on('session-end', requestQuit);
  window.webContents.on('render-process-gone', requestQuit);
  lockNavigation(window.webContents);

  faceOpening = openService(() => openFaceTracking({ studioDir, runtimeDir }), 'Could not start Face Tracking.');
  byteOpening = openByte();
  return window.loadURL(shellURL);
}

protocol.registerSchemesAsPrivileged([{ scheme: 'studio', privileges: { standard: true, secure: true } }]);
app.setAppUserModelId('com.trashypanda.raccoonstudio');

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on('second-instance', () => {
    if (closing || !window || window.isDestroyed()) return;
    if (window.isMinimized()) window.restore();
    window.focus();
  });
  app.on('before-quit', event => {
    if (canQuit) return;
    event.preventDefault();
    requestQuit();
  });
  app.on('window-all-closed', () => app.quit());
  process.once('SIGINT', requestQuit);
  process.once('SIGTERM', requestQuit);
  void app.whenReady().then(startApplication).catch(() => {
    if (!closing) dialog.showErrorBox('Raccoon Studio', 'Could not open the studio window.');
    requestQuit();
  });
}

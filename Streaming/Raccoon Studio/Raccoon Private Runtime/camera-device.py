"""Select a DirectShow webcam for the private raccoon worker only."""
from pathlib import Path
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
from threading import Event

ROOT = Path(__file__).resolve().parent
CHOICE = ROOT / 'Camera choice.json'
ACTIVE = ROOT / 'Active camera.json'
SHARED = Path.home() / 'Documents/Codex/2026-11-28/set-up-a-professional-streaming-env/live2d-work/preview'
REACTION_CHANNELS = (
    'browDownLeft', 'browDownRight', 'eyeSquintLeft', 'eyeSquintRight',
    'mouthSmileLeft', 'mouthSmileRight', 'noseSneerLeft', 'noseSneerRight',
    'mouthUpperUpLeft', 'mouthUpperUpRight', 'mouthPressLeft', 'mouthPressRight',
)

def devices():
    # DirectShow enumerates video sources in the same category as OpenCV CAP_DSHOW.
    result = subprocess.run(['ffmpeg', '-hide_banner', '-list_devices', 'true', '-f', 'dshow', '-i', 'dummy'],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        creationflags=subprocess.CREATE_NO_WINDOW, timeout=6)
    lines = result.stderr.decode('utf-8', errors='replace').splitlines()
    out = []
    for i, line in enumerate(lines):
        match = re.search(r'\] "(.+)" \(video\)', line)
        if not match:
            continue
        name = match.group(1)
        path = re.search(r'Alternative name "(.*)"', lines[i+1] if i+1 < len(lines) else '')
        key = hashlib.sha256((path.group(1) if path else name).encode()).hexdigest()[:24]
        out.append(dict(index=len(out), name=name, id=key))
    # Do not feed OBS's own output back into itself.
    return [o for o in out if o['name'].casefold() != 'obs virtual camera']

def selection(items):
    if not CHOICE.exists():
        return items[0] if items else None
    saved = json.loads(CHOICE.read_text(encoding='utf-8-sig'))
    return next((i for i in items if i['id'] == saved['id']), None)

def choose(items, key):
    target = next((i for i in items if i['id'] == key), None)
    if not target:
        raise ValueError('Camera unavailable. Refresh the camera list.')
    tmp = CHOICE.with_suffix('.tmp')
    tmp.write_text(json.dumps({k:target[k] for k in ('id','name')},indent=2), encoding='utf-8')
    tmp.replace(CHOICE)

def start():
    if '--no-mic' not in sys.argv:
        raise RuntimeError('This tracker requires camera-only mode.')
    device = selection(devices())
    if device is None:
        raise RuntimeError('Selected webcam disconnected. Reconnect it or choose another camera.')
    from tongue_motion import TongueMotion, tongue_sample
    from tongue_signal import TongueSignal
    sys.path.insert(0,str(SHARED))
    import cv2
    import capture
    import mediapipe as mp
    # The shared worker always requests DirectShow camera 0. Redirect its opens,
    # including recovery attempts, only in this isolated private Python process.
    original = cv2.VideoCapture
    def selected(index,backend):
        if index != 0 or backend != cv2.CAP_DSHOW:
            raise RuntimeError('Unexpected camera backend.')
        current = selection(devices())
        if not current or current['id'] != device['id']:
            raise RuntimeError('The selected webcam is no longer connected.')
        camera = original(current['index'], backend)
        if camera.isOpened():
            tmp = ACTIVE.with_suffix('.tmp')
            tmp.write_text(json.dumps(current), encoding='utf-8')
            tmp.replace(ACTIVE)
        return camera
    original_features = capture.face_controls
    reaction_port = os.environ.get('RACCOON_REACTION_PORT')
    reaction_key = os.environ.get('RACCOON_REACTION_KEY')
    reactions = socket.socket(socket.AF_INET, socket.SOCK_DGRAM) if reaction_port and reaction_key else None
    if reactions:
        reactions.setblocking(False)
        destination = ('127.0.0.1', int(reaction_port))
    tracker_type = mp.tasks.vision.FaceLandmarker
    original_detection = tracker_type.detect_for_video
    motion = TongueMotion()
    current_image = None
    try:
        signal = TongueSignal(preview_key=os.environ.get('RACCOON_PREVIEW_KEY'))
    except (OSError, RuntimeError) as error:
        print(f'Tongue signal unavailable: {error}', file=sys.stderr, flush=True)
        signal = None

    def encode_preview(image):
        try:
            rgb = image.numpy_view()
            height, width = rgb.shape[:2]
            if width > 384:
                size = 384, max(1, round(height * 384 / width))
                rgb = cv2.resize(rgb, size, interpolation=cv2.INTER_AREA)
            bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
            success, jpeg = cv2.imencode('.jpg', bgr, (cv2.IMWRITE_JPEG_QUALITY, 76))
        except (ValueError, cv2.error):
            return None
        return jpeg.tobytes() if success else None

    def detect_with_frame(tracker, image, timestamp, *args, **kwargs):
        nonlocal current_image
        result = original_detection(tracker, image, timestamp, *args, **kwargs)
        current_image = image if result.face_landmarks else None
        if current_image is None:
            motion.update(None)
            signal.reset()
        signal.publish_preview(lambda: encode_preview(image))
        return result

    def face_controls(result, width, height):
        nonlocal current_image
        image, current_image = current_image, None
        measured = original_features(result, width, height)
        if signal is not None:
            score, side = 0., 0.
            if image is not None and abs(result.facial_transformation_matrixes[0][0, 2]) < .64:
                try:
                    score, side = tongue_sample(image.numpy_view(), result.face_landmarks[0], measured['jaw'])
                except (ValueError, cv2.error):
                    pass
            signal.publish(motion.update(score), round(score, 3), round(side, 3))
        if reactions:
            shapes = {shape.category_name: shape.score for shape in result.face_blendshapes[0]}
            scores = [round(shapes.get(name, 0), 4) for name in REACTION_CHANNELS]
            try:
                reactions.sendto(json.dumps([reaction_key, scores], separators=(',', ':')).encode(), destination)
            except OSError:
                pass
        return measured

    try:
        cv2.VideoCapture = selected
        if signal is not None:
            tracker_type.detect_for_video = detect_with_frame
        if signal is not None or reactions:
            capture.face_controls = face_controls
        capture.capture(Event(), Event())
    finally:
        if signal is not None:
            signal.close()
        if reactions:
            reactions.close()
        tracker_type.detect_for_video = original_detection
        capture.face_controls = original_features
        cv2.VideoCapture = original
        ACTIVE.unlink(missing_ok=True)

if __name__ == '__main__':
    try:
        if '--list' in sys.argv or '--select' in sys.argv:
            options = devices()
            if '--select' in sys.argv:
                choose(options, sys.argv[sys.argv.index('--select') + 1])
            print(json.dumps(dict(cameras=options, selected=selection(options))))
        else:
            start()
    except Exception as e:
        print(json.dumps({'event':'error', 'message':str(e)}), flush=True)
        sys.exit(1)

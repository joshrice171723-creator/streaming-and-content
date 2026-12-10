"""Send live face, shoulder, and speech controls. Keep frames and sound local."""

import json
from collections import deque
from math import atan2, degrees, hypot, isfinite
import os
from pathlib import Path
import sys
from threading import Condition, Event, Lock, Thread
from time import perf_counter, time

from speech import read_microphone


output_lock = Lock()


class TimingWindow:
    """Keep bounded timing samples without retaining camera frames."""

    def __init__(self):
        self.lock = Lock()
        self.count = 0
        self.previous = None
        self.gaps = deque(maxlen=180)
        self.inference = deque(maxlen=180)
        self.age = deque(maxlen=180)

    def record(self, now, inference=None, age=None):
        with self.lock:
            self.count += 1
            if self.previous is not None:
                self.gaps.append((now - self.previous) * 1000)
            self.previous = now
            if inference is not None:
                self.inference.append(inference * 1000)
            if age is not None:
                self.age.append(age * 1000)

    def snapshot(self, now):
        def percentiles(values):
            values = sorted(values)
            if not values:
                return None
            return {name: round(values[min(len(values) - 1, int((len(values) - 1) * fraction))], 2)
                    for name, fraction in (("p50", .50), ("p95", .95), ("p99", .99))}
        with self.lock:
            return {"count": self.count, "window_samples": len(self.gaps),
                    "last_age_ms": round((now - self.previous) * 1000, 2) if self.previous is not None else None,
                    "gap_ms": percentiles(self.gaps), "inference_ms": percentiles(self.inference),
                    "result_age_ms": percentiles(self.age)}


def emit(event, **data):
    with output_lock:
        print(json.dumps({"event": event, **data}, allow_nan=False), flush=True)


def watch_commands(stop, microphone, set_noise_gate):
    try:
        for line in sys.stdin:
            command = line.strip()
            if command == "mic on":
                microphone.set()
            elif command == "mic off":
                microphone.clear()
            elif command.startswith("gate "):
                try:
                    set_noise_gate(float(command[5:]))
                except ValueError:
                    pass
    finally:
        stop.set()
        microphone.set()


class LatestFrame:
    def __init__(self):
        self.condition = Condition()
        self.number = 0
        self.value = None
        self.error = None
        self.face_seconds = .06
        self.capture_timing = TimingWindow()
        self.face_timing = TimingWindow()
        self.face_found = TimingWindow()
        self.shoulder_timing = TimingWindow()
        self.flow_timing = TimingWindow()
        self.flow_anchor = None

    def read_camera(self, stop, open_camera):
        try:
            # Reopening restored capture when Windows fell to one frame per second.
            for attempt in range(3):
                camera = open_camera()
                try:
                    if not camera.isOpened():
                        raise RuntimeError("Close other apps that use the camera, then try again.")
                    failures = count = 0
                    start = perf_counter()
                    while not stop.is_set():
                        ok, frame = camera.read()
                        now = perf_counter()
                        if ok:
                            self.capture_timing.record(now)
                            failures = 0
                            count += 1
                            with self.condition:
                                self.number += 1
                                self.value = self.number, now, frame
                                self.condition.notify_all()
                        else:
                            failures += 1
                            if failures >= 6:
                                if attempt == 2:
                                    raise RuntimeError("Windows could not read a camera frame.")
                                break
                            stop.wait(.025)
                        if now - start >= 5:
                            if attempt < 2 and count / (now - start) < 3:
                                break
                            start, count = now, 0
                finally:
                    camera.release()
                if stop.wait(.3):
                    return
        except (OSError, RuntimeError) as error:
            with self.condition:
                self.error = error
                self.condition.notify_all()

    def set_face_anchor(self, anchor):
        with self.condition:
            self.flow_anchor = anchor
            self.condition.notify_all()

    def after(self, number, anchor_number=None):
        def has_update():
            return (self.number > number or self.error or
                    (anchor_number is not None and self.flow_anchor is not None and
                     self.flow_anchor[0] != anchor_number))
        with self.condition:
            self.condition.wait_for(has_update, timeout=.15)
            if self.error:
                raise self.error
            return self.value if has_update() else None


def iris_gaze(points, aspect):
    """Measure iris offsets in each eye's local frame. Positive y means up."""
    if len(points) < 478:
        return None, None
    eyes = []
    for outer, inner, upper, lower, iris in (
        (33, 133, 159, 145, 468), (362, 263, 386, 374, 473)
    ):
        left, right, top, bottom, pupil = (points[i] for i in (outer, inner, upper, lower, iris))
        dx = right.x - left.x
        dy = (right.y - left.y) * aspect
        width = hypot(dx, dy)
        if width < .012:
            continue
        height = ((bottom.y - top.y) * aspect * dx - (bottom.x - top.x) * dy) / width
        if height < width * .105:
            continue
        px = pupil.x - (left.x + right.x) * .5
        py = (pupil.y - (left.y + right.y) * .5) * aspect
        x = (px * dx + py * dy) / (width * width)
        y = (px * dy - py * dx) / (width * width)
        if isfinite(x) and isfinite(y) and abs(x) < .48 and abs(y) < .36:
            eyes.append((x, y))
    if not eyes:
        return None, None
    if len(eyes) == 2 and abs(eyes[0][0] - eyes[1][0]) > .26:
        return None, None
    return tuple(sum(eye[axis] for eye in eyes) / len(eyes) for axis in range(2))


def face_controls(result, width, height):
    scores = {shape.category_name: shape.score for shape in result.face_blendshapes[0]}

    def score(name):
        return scores.get(name, 0)

    def brow(side):
        return score("browOuterUp" + side) + .35 * score("browInnerUp") - score("browDown" + side)

    head_basis = result.facial_transformation_matrixes[0][:3, :3]
    points = result.face_landmarks[0]
    aspect = height / width
    iris_x, iris_y = iris_gaze(points, aspect)
    eye_span = max(hypot(points[33].x - points[263].x,
                         (points[33].y - points[263].y) * aspect), .02)
    # Measure the inner lips themselves. The jaw score alone misses small syllables.
    lip_gap = hypot(points[13].x - points[14].x, (points[13].y - points[14].y) * aspect)
    lip_width = hypot(points[61].x - points[291].x, (points[61].y - points[291].y) * aspect)
    return {
        "headBasis": head_basis.ravel().tolist(),
        "irisX": iris_x,
        "irisY": iris_y,
        "blinkLeft": score("eyeBlinkRight"),
        "blinkRight": score("eyeBlinkLeft"),
        "gazeX": (score("eyeLookInLeft") + score("eyeLookOutRight") -
                  score("eyeLookOutLeft") - score("eyeLookInRight")) * .85,
        "gazeY": (score("eyeLookUpLeft") + score("eyeLookUpRight") -
                  score("eyeLookDownLeft") - score("eyeLookDownRight")) * .64,
        "jaw": score("jawOpen"),
        "lipGap": lip_gap / eye_span,
        "lipWidth": lip_width / eye_span,
        "lipRound": .7 * score("mouthFunnel") + .5 * score("mouthPucker"),
        "lipSpread": .65 * (score("mouthStretchLeft") + score("mouthStretchRight")),
        "browLeft": brow("Right"),
        "browRight": brow("Left"),
        "browInner": score("browInnerUp"),
        "browOuterLeft": score("browOuterUpRight"),
        "browOuterRight": score("browOuterUpLeft"),
        "browDownLeft": score("browDownRight"),
        "browDownRight": score("browDownLeft"),
        "squintLeft": score("eyeSquintRight"),
        "squintRight": score("eyeSquintLeft"),
        "smile": .5 * (score("mouthSmileLeft") + score("mouthSmileRight")),
        "smileLeft": score("mouthSmileRight"),
        "smileRight": score("mouthSmileLeft"),
        "frownLeft": score("mouthFrownRight"),
        "frownRight": score("mouthFrownLeft"),
        "pucker": score("mouthPucker"),
        "cheekPuff": score("cheekPuff"),
    }


def next_timestamp(seconds, previous):
    # Windows can deliver two buffered frames within the same millisecond.
    return max(previous + 1, int(seconds * 1000))


def arm_directions(image, body):
    """Return upper and lower arm directions in the shoulder frame."""
    def point(index):
        p = body[index]
        return p.x, p.y, p.z

    def subtract(a, b):
        return tuple(x - y for x, y in zip(a, b))

    def dot(a, b):
        return sum(x * y for x, y in zip(a, b))

    def unit(v):
        size = hypot(*v)
        return tuple(x / size for x in v) if isfinite(size) and size > .04 else None

    def visible(index):
        p = image[index]
        return (p.visibility or 0) >= .55 and .015 < p.x < .985 and .015 < p.y < .985

    across = unit(subtract(point(11), point(12)))
    if across is None:
        return {}
    down = unit((-across[0] * across[1], 1 - across[1] ** 2, -across[2] * across[1]))
    if down is None:
        return {}
    forward = (
        down[1] * across[2] - down[2] * across[1],
        down[2] * across[0] - down[0] * across[2],
        down[0] * across[1] - down[1] * across[0],
    )

    arms = {}
    for side, shoulder, elbow, wrist in (("left", 11, 13, 15), ("right", 12, 14, 16)):
        for segment, start, end in (("upper", shoulder, elbow), ("lower", elbow, wrist)):
            direction = unit(subtract(point(end), point(start))) if visible(start) and visible(end) else None
            if direction is not None:
                arms.setdefault(side, {})[segment] = (
                    dot(direction, across), -dot(direction, down), dot(direction, forward)
                )
    return arms


def shoulder_controls(result):
    if not result.pose_world_landmarks or not result.pose_landmarks:
        return None
    image = result.pose_landmarks[0]
    body = result.pose_world_landmarks[0]
    image_left, image_right = image[11], image[12]
    if any((p.visibility or 0) < .45 or not .005 < p.x < .995 or not .005 < p.y < .99
           for p in (image_left, image_right)):
        return None
    left, right = body[11], body[12]
    width = abs(left.x - right.x)
    depth = right.z - left.z
    if not all(isfinite(v) for v in (width, depth, left.y, right.y)) or hypot(width, depth) < .14:
        return None
    return {
        "left": -left.y, "right": -right.y,
        "turn": degrees(atan2(depth, max(width, .025))),
        "tilt": degrees(atan2(image_right.y - image_left.y, abs(image_left.x - image_right.x) + .03)),
        "height": (image_left.y + image_right.y) / 2,
        "arms": arm_directions(image, body),
    }


def read_shoulders(stop, frames, tracker, frame_image):
    number = 0
    last_timestamp = -1
    while not stop.is_set():
        try:
            sample = frames.after(number)
        except (OSError, RuntimeError):
            return
        if sample is None:
            continue
        number, timestamp, frame = sample
        started = perf_counter()
        last_timestamp = next_timestamp(timestamp, last_timestamp)
        try:
            result = tracker.detect_for_video(frame_image(frame, 192), last_timestamp)
        except (OSError, RuntimeError, ValueError):
            emit("shoulder_unavailable")
            return
        shoulders = shoulder_controls(result)
        finished = perf_counter()
        frames.shoulder_timing.record(finished, finished - started, finished - timestamp)
        if shoulders:
            emit("shoulders", **shoulders, processing_ms=round((perf_counter() - timestamp) * 1000))
        # Fast, responsive shoulder & torso tracking while keeping face tracking unblocked.
        target_interval = .22 if frames.face_seconds > .055 else .11
        stop.wait(max(.03, target_interval - (perf_counter() - started)))


def read_face_flow(stop, frames, cv2, wall_clock_offset):
    """Measure fast lip and eyelid changes between recent full face detections."""
    import numpy as np

    indices = [33, 263, 13, 14, 61, 291, 159, 145, 386, 374, 133, 362]
    number = 0
    anchor_number = -1
    previous = points = reference = controls = None
    anchor_time = 0
    published_at_ms = 0

    def gray(frame):
        small = cv2.resize(frame, (320, round(frame.shape[0] * 320 / frame.shape[1])))
        return cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)

    def eye_ratio(p, top, bottom, left, right):
        return float(np.linalg.norm(p[top] - p[bottom]) / max(np.linalg.norm(p[left] - p[right]), 2))

    while not stop.is_set():
        try:
            sample = frames.after(number, anchor_number)
        except (OSError, RuntimeError):
            return
        if sample is None:
            continue
        number, timestamp, frame = sample
        started = perf_counter()
        with frames.condition:
            anchor = frames.flow_anchor
        changed_anchor = anchor is not None and anchor[0] != anchor_number
        if changed_anchor:
            anchor_number = anchor[0]
        if anchor is None or timestamp - anchor[1] > .25:
            previous = None
            continue
        if changed_anchor:
            anchor_number, anchor_time, anchor_frame, landmark, controls = anchor
            previous = gray(anchor_frame)
            scale = np.array([previous.shape[1], previous.shape[0]], dtype=np.float32)
            points = np.array([[landmark[i].x, landmark[i].y] for i in indices], dtype=np.float32) * scale
            points = points.reshape(-1, 1, 2)
            reference = points[:, 0].copy()
        if timestamp <= anchor_time or previous is None:
            continue
        current = gray(frame)
        moved, valid, _ = cv2.calcOpticalFlowPyrLK(previous, current, points, None,
            winSize=(21, 21), maxLevel=2,
            criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 15, .02))
        if moved is None:
            previous = None
            continue
        back, back_valid, _ = cv2.calcOpticalFlowPyrLK(current, previous, moved, None,
            winSize=(21, 21), maxLevel=2,
            criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 15, .02))
        error = np.linalg.norm(back - points, axis=2) if back is not None else np.array([np.inf])
        p = moved[:, 0]
        if (not valid.all() or back_valid is None or not back_valid.all() or error.max() > 1.0 or
                not np.isfinite(p).all() or (p < 0).any() or
                (p[:, 0] >= current.shape[1]).any() or (p[:, 1] >= current.shape[0]).any()):
            previous = None
            continue
        span = max(float(np.linalg.norm(p[0] - p[1])), 2)
        blink_left = controls['blinkLeft'] + (eye_ratio(reference, 8, 9, 11, 1) - eye_ratio(p, 8, 9, 11, 1)) / .20
        blink_right = controls['blinkRight'] + (eye_ratio(reference, 6, 7, 0, 10) - eye_ratio(p, 6, 7, 0, 10)) / .20
        finished = perf_counter()
        previous, points = current, moved
        captured_at_ms = round((timestamp + wall_clock_offset) * 1000)
        if captured_at_ms <= published_at_ms:
            continue
        published_at_ms = captured_at_ms
        frames.flow_timing.record(finished, finished - started, finished - timestamp)
        emit('face_flow', face={
            'lipGap': float(np.linalg.norm(p[2] - p[3])) / span,
            'lipWidth': float(np.linalg.norm(p[4] - p[5])) / span,
            'blinkLeft': min(1, max(0, blink_left)),
            'blinkRight': min(1, max(0, blink_right)),
        }, captured_at_ms=captured_at_ms,
             anchor_age_ms=round((timestamp - anchor_time) * 1000),
             processing_ms=round((finished - timestamp) * 1000),
             forward_backward_error_px=round(float(error.max()), 3))


def capture(stop, microphone):
    emit("starting", message="Loading the face tracker…")
    import cv2
    import mediapipe as mp

    cv2.setNumThreads(1)
    wall_clock_offset = time() - perf_counter()
    noise_gate = -48

    def open_camera():
        camera = cv2.VideoCapture(0, cv2.CAP_DSHOW)
        if camera.isOpened():
            camera.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
            camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            camera.set(cv2.CAP_PROP_FPS, 30)
        return camera

    def frame_image(frame, width):
        height = round(frame.shape[0] * width / frame.shape[1])
        resized = cv2.resize(frame, (width, height), interpolation=cv2.INTER_AREA)
        return mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(resized, cv2.COLOR_BGR2RGB))

    def set_noise_gate(value):
        nonlocal noise_gate
        if isfinite(value):
            noise_gate = min(-20, max(-65, value))
    installed = Path(os.environ["LOCALAPPDATA"], "WoW Broadcast")
    vision = mp.tasks.vision
    face_options = vision.FaceLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(installed / "Tracking/face_landmarker.task")),
        running_mode=vision.RunningMode.VIDEO,
        num_faces=1,
        output_face_blendshapes=True,
        output_facial_transformation_matrixes=True,
    )
    shoulder_model = installed / "Ember Rig/pose_landmarker_lite.task"
    track_shoulders = "--shoulders" in sys.argv
    with vision.FaceLandmarker.create_from_options(face_options) as tracker:
        shoulder_tracker = None
        if track_shoulders and shoulder_model.is_file():
            try:
                options = vision.PoseLandmarkerOptions(
                    base_options=mp.tasks.BaseOptions(model_asset_path=str(shoulder_model)),
                    running_mode=vision.RunningMode.VIDEO,
                    num_poses=1,
                )
                shoulder_tracker = vision.PoseLandmarker.create_from_options(options)
            except (OSError, RuntimeError, ValueError):
                emit("shoulder_unavailable")

        emit("starting", message="Opening the Windows camera…")
        frames = LatestFrame()
        reader = Thread(target=frames.read_camera, args=(stop, open_camera), daemon=True)
        speech = Thread(target=read_microphone, args=(stop, microphone, emit, lambda: noise_gate), daemon=True)
        commands = Thread(target=watch_commands, args=(stop, microphone, set_noise_gate), daemon=True)
        flow = Thread(target=read_face_flow, args=(stop, frames, cv2, wall_clock_offset), daemon=True)
        shoulders = None
        try:
            commands.start()
            reader.start()
            speech.start()
            flow.start()
            if shoulder_tracker is not None:
                shoulders = Thread(target=read_shoulders, args=(stop, frames, shoulder_tracker, frame_image), daemon=True)
                shoulders.start()
            number = 0
            last_timestamp = -1
            report_time = None
            report_number = checks = 0
            while not stop.is_set():
                sample = frames.after(number)
                if sample is None:
                    continue
                first = number == 0
                number, timestamp, frame = sample
                if report_time is None:
                    report_time, report_number = timestamp, number - 1
                last_timestamp = next_timestamp(timestamp, last_timestamp)
                started = perf_counter()
                result = tracker.detect_for_video(frame_image(frame, 288), last_timestamp)
                finished = perf_counter()
                frames.face_timing.record(finished, finished - started, finished - timestamp)
                frames.face_seconds += ((finished - started) - frames.face_seconds) * .16
                if first:
                    emit("ready")
                if result.face_landmarks:
                    frames.face_found.record(finished)
                    height, width = frame.shape[:2]
                    controls = face_controls(result, width, height)
                    frames.set_face_anchor((number, timestamp, frame, result.face_landmarks[0], controls))
                    emit("face", face=controls,
                         processing_ms=round((perf_counter() - timestamp) * 1000),
                         captured_at_ms=round((timestamp + wall_clock_offset) * 1000))
                checks += 1
                now = perf_counter()
                duration = now - report_time
                if duration >= 1:
                    light = cv2.cvtColor(frame[::12, ::12], cv2.COLOR_BGR2GRAY)
                    emit("frames", camera_fps=round((number - report_number) / duration, 1),
                         tracking_fps=round(checks / duration, 1), dark=bool(light.mean() + light.std() < 24),
                         timing={"camera": frames.capture_timing.snapshot(now),
                                 "face": frames.face_timing.snapshot(now),
                                 "face_found": frames.face_found.snapshot(now),
                                 "flow": frames.flow_timing.snapshot(now),
                                 "shoulders": frames.shoulder_timing.snapshot(now)})
                    report_time, report_number, checks = now, number, 0
        finally:
            stop.set()
            microphone.set()
            if shoulders is not None:
                shoulders.join()
            if shoulder_tracker is not None:
                shoulder_tracker.close()
            if reader.is_alive():
                reader.join(timeout=.8)
            if speech.is_alive():
                speech.join(timeout=.45)
            if flow.is_alive():
                flow.join(timeout=.3)


if __name__ == "__main__":
    stop, microphone = Event(), Event()
    if "--no-mic" not in sys.argv:
        microphone.set()
    try:
        capture(stop, microphone)
    except (ImportError, OSError, ValueError, RuntimeError) as error:
        emit("error", message=str(error))
        sys.exit(1)

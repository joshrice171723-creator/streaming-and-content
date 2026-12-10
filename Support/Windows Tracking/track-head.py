"""Track one face locally and pass only short-lived movement values to OBS."""

import ctypes
from ctypes import wintypes
from math import atan2, degrees, hypot
from pathlib import Path
import sys
from time import monotonic, sleep

import cv2
import mediapipe as mp


FOLDER = Path(__file__).resolve().parent
MODEL = FOLDER / "face_landmarker.task"
REQUEST = FOLDER / "active.txt"
POSE = FOLDER / "pose.txt"
STATUS = FOLDER / "status.txt"
SYSTEM = ctypes.WinDLL("kernel32", use_last_error=True)
SYSTEM.GetTickCount64.restype = ctypes.c_uint64
SYSTEM.CreateMutexW.argtypes = (
    wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR
)
SYSTEM.CreateMutexW.restype = wintypes.HANDLE
IDLE_EXIT_SECONDS = 12


def make_detector():
    vision = mp.tasks.vision
    return vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(MODEL)),
        running_mode=vision.RunningMode.VIDEO,
        output_facial_transformation_matrixes=True,
    ))


def measure(result):
    landmarks = result.face_landmarks[0]
    left_eye, right_eye = landmarks[33], landmarks[263]
    eye_x = (left_eye.x + right_eye.x) * 160
    eye_y = (left_eye.y + right_eye.y) * 120
    distance = max(1, hypot((right_eye.x - left_eye.x) * 320, (right_eye.y - left_eye.y) * 240))
    rotation = result.facial_transformation_matrixes[0]
    roll = degrees(atan2(rotation[1, 0], rotation[0, 0]))
    yaw = degrees(atan2(-rotation[2, 0], hypot(rotation[0, 0], rotation[1, 0])))
    pitch = degrees(atan2(rotation[2, 1], rotation[2, 2]))
    return eye_x, eye_y, roll, yaw, pitch, distance


def update_pose(measurement, neutral):
    x, y, roll, yaw, pitch, size = measurement
    base_x, base_y, base_roll, base_yaw, base_pitch, base_size = neutral
    return (
        -(x - base_x) * 0.32 - (yaw - base_yaw) * 0.5,
        (y - base_y) * 0.26 - (pitch - base_pitch) * 0.48,
        (roll - base_roll) * 0.75,
        1 - abs(yaw - base_yaw) * 0.004,
        1 + (size / base_size - 1) * 0.24,
    )


def publish(file, value):
    temp = file.with_suffix(".tmp")
    try:
        temp.write_text(value, encoding="ascii")
        temp.replace(file)
    except PermissionError:
        # OBS may hold the previous pose open for a few milliseconds.
        pass


def request():
    try:
        tick, calibration = REQUEST.read_text(encoding="ascii").split()
        if 0 <= SYSTEM.GetTickCount64() - int(tick) < 1500:
            return calibration
    except (FileNotFoundError, ValueError, PermissionError):
        pass
    return None


def open_camera():
    device = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    if device.isOpened():
        device.set(cv2.CAP_PROP_FRAME_WIDTH, 320)
        device.set(cv2.CAP_PROP_FRAME_HEIGHT, 240)
        device.set(cv2.CAP_PROP_FPS, 15)
    return device


def show_status(message, last_message):
    if message != last_message:
        publish(STATUS, message + "\n")
    return message


def run():
    mutex = SYSTEM.CreateMutexW(None, False, "Local\\WoWForgeHeadTracking")
    if not mutex or ctypes.get_last_error() == 183:
        return
    cv2.setNumThreads(1)
    camera = detector = neutral = None
    last_active = monotonic()
    previous_calibration = last_message = None
    publish(POSE, "")
    try:
        while True:
            started = monotonic()
            calibration = request()
            if calibration is None:
                if camera is not None:
                    camera.release()
                    camera = neutral = None
                last_message = show_status("Camera idle", last_message)
                if monotonic() - last_active > IDLE_EXIT_SECONDS:
                    break
                sleep(0.08)
                continue

            last_active = started
            if calibration != previous_calibration:
                neutral = None
                previous_calibration = calibration
            if camera is None:
                camera = open_camera()
            ok, frame = camera.read()
            if not ok:
                last_message = show_status("Camera unavailable", last_message)
                camera.release()
                camera = neutral = None
                sleep(0.6)
                continue

            if detector is None:
                detector = make_detector()
            frame = cv2.cvtColor(cv2.resize(frame, (320, 240)), cv2.COLOR_BGR2RGB)
            timestamp = SYSTEM.GetTickCount64()
            result = detector.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=frame), timestamp)
            if not result.face_landmarks:
                last_message = show_status("Camera active. No face detected.", last_message)
            else:
                current = measure(result)
                neutral = neutral or current
                numbers = " ".join(f"{n:.4f}" for n in update_pose(current, neutral))
                publish(POSE, f"{timestamp} {numbers}\n")
                last_message = show_status("Camera active. Tracking a face.", last_message)
            sleep(max(0, 1 / 18 - (monotonic() - started)))
    finally:
        if camera is not None:
            camera.release()
        if detector is not None:
            detector.close()
        publish(POSE, "")


if __name__ == "__main__":
    try:
        run()
    except (OSError, RuntimeError, ValueError, cv2.error) as error:
        publish(STATUS, f"Tracker error: {type(error).__name__}\n")
        sys.exit(1)

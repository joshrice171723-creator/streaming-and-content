"""Preview the V06 Seated face and track the eyes, brows and expressions."""
import json
import math
from queue import Empty, SimpleQueue
from threading import Event, Thread
from time import monotonic
from urllib.request import ProxyHandler, build_opener

import bpy

ORIGIN = "http://127.0.0.1:17849/status"
AVATAR = "cad60648e18563c4f3699840860a92ebbd6ad1546ef2ca5960441c01c8187279"
CONTROL = "V06 Expression Controls"
SESSION_KEY = "V06_Seated_Expression_Tracking"
PANEL_KEY = "V06_Seated_Expression_Panel"
LABELS = {
    "Shock": "Shock",
    "Glare": "Angry Glare", "Smirk": "Skeptical Smirk", "Tongue": "Tongue Out",
}
POSES = ("Shock", "Glare", "Smirk")
TONGUE = "Tongue Out"
HEAD = ("Head Turn", "Head Pitch", "Head Tilt")
BROWS = ("Brow Left Height", "Brow Left Angle", "Brow Right Height", "Brow Right Angle")
EYES = ("Gaze Horizontal", "Gaze Vertical")
ZERO = (0.0,) * 4
NO_POSE = (0.0,) * len(POSES)
CENTER_GAZE = (0.0, 0.0)


def ramp(x, low, high):
    t = max(0.0, min(1.0, (x - low) / (high - low)))
    return t * t * (3.0 - 2.0 * t)


def normalized(pose, name, default=0.0):
    value = pose.get(name, default)
    if not isinstance(value, (float, int)) or not math.isfinite(value):
        return default
    return max(-1.0, min(1.0, value))


def tracked_pose(packet):
    if (packet.get("avatarHash") != AVATAR or packet.get("state") != "ready"
            or not packet.get("calibrated") or not packet.get("face")
            or (packet.get("frames") or {}).get("stalled")):
        return None
    pose = packet.get("pose")
    return pose if isinstance(pose, dict) else None


def normalized_angle(pose):
    value = pose.get("ParamAngleX", 0.0)
    if isinstance(value, (int, float)) and math.isfinite(value):
        return value
    return 0.0


def pose_weights(packet):
    p = tracked_pose(packet)
    if p is None:
        return NO_POSE
    opening = normalized(p, "ParamMouthOpenY")
    smile_l = normalized(p, "ParamMouthSmileL")
    smile_r = normalized(p, "ParamMouthSmileR")
    brow_l = normalized(p, "ParamBrowLY")
    brow_r = normalized(p, "ParamBrowRY")
    forward = 1.0 - ramp(abs(normalized_angle(p)), 30, 57)
    average_smile = (smile_l + smile_r) * .5
    raised_brows = .8 * min(brow_l, brow_r) + .2 * max(brow_l, brow_r)
    shock = ramp(raised_brows, .08, .42) * ramp(opening, .22, .63) * (1 - ramp(average_smile, .16, .47))
    both_down = ramp(-max(brow_l, brow_r), .10, .44)
    one_down = ramp(-min(brow_l, brow_r), .24, .57) * (1 - ramp(max(brow_l, brow_r), .55, .89))
    glare = (max(both_down, .96 * one_down) * (1 - ramp(average_smile, .11, .33))
             * (1 - ramp(opening, .19, .45)))
    lifted_corner = max(smile_l, smile_r)
    asymmetry = ramp(abs(smile_l - smile_r), .07, .42) * ramp(lifted_corner, .10, .38)
    raised_one_brow = ramp(abs(brow_l - brow_r), .09, .37)
    small_smile = ramp(lifted_corner, .10, .34)
    smirk = (max(asymmetry * (.68 + .32 * raised_one_brow), .92 * raised_one_brow * small_smile)
             * (1 - ramp(opening, .08, .32)) * (1 - ramp(-min(brow_l, brow_r), .38, .65)))
    weights = (shock, glare, smirk)
    peak = max(weights)
    # A small or mixed cue should not pull opposite poses at the same time.
    usable = [value * ramp(value, max(.11, peak - .25), max(.27, peak)) for value in weights]
    return tuple(forward * value / max(1.0, sum(usable)) for value in usable)


def eye_weights(packet):
    pose = tracked_pose(packet)
    if pose is None:
        return CENTER_GAZE

    def gaze(axis):
        value = normalized(pose, "ParamEyeBall" + axis)
        distance = min(1.0, max(0.0, (abs(value) - .075) / .725))
        return math.copysign(distance, value)

    x, y = gaze("X"), gaze("Y")
    profile = 1.0 - .65 * ramp(abs(normalized_angle(pose)), 24, 55)
    limit = profile / max(1.0, math.hypot(x, y))
    return x * limit, y * limit


def brow_weights(packet):
    pose = tracked_pose(packet)
    if pose is None:
        return ZERO
    profile = 1.0 - .70 * ramp(abs(normalized_angle(pose)), 27, 57)
    result = []
    for side in ("L", "R"):
        for motion in ("Y", "Angle"):
            value = normalized(pose, "ParamBrow" + side + motion)
            amount = ramp(abs(value), .075, .60) * profile
            result.append(math.copysign(amount, value))
    return tuple(result)


def head_targets(packet):
    pose = tracked_pose(packet)
    if pose is None:
        return (0.0,)*3
    def axis(name, deadband, gain, limit):
        value = pose.get("ParamAngle" + name, 0.0)
        if not isinstance(value,(int,float)) or not math.isfinite(value):
            return 0.0
        return math.copysign(min(limit,max(0.0,abs(value)-deadband)*gain),value)
    return axis("X",1.65,.68,34.0), axis("Y",1.45,.59,16.0), axis("Z",1.25,.55,12.0)


class Tracker:
    def __init__(self, control):
        self.control = control
        self.status = "Connecting to the private tracker"
        self.stop_event = Event()
        self.packets = SimpleQueue()
        self.targets = NO_POSE
        self.eye_targets = CENTER_GAZE
        self.brow_targets = ZERO
        self.head_targets = (0.0,)*3
        self.weights = [control[name] for name in POSES]
        self.eyes = [control[name] for name in EYES]
        self.brows = [control[name] for name in BROWS]
        self.head = [control[name] for name in HEAD]
        self.tongue = control[TONGUE]
        self.tongue_target = 0.0
        self.preview = None
        self.last_update = monotonic()
        self.last_fresh = None
        self.last_sequence = None
        self.samples_applied = 0
        self.worker = Thread(target=self.poll, daemon=True)
        self.worker.start()
        bpy.app.timers.register(self.tick, first_interval=.01)

    def poll(self):
        opener = build_opener(ProxyHandler({}))
        while not self.stop_event.is_set():
            try:
                with opener.open(ORIGIN, timeout=.20) as reply:
                    packet = json.load(reply)
                if tracked_pose(packet) is not None:
                    try:
                        with opener.open("http://127.0.0.1:17871/tongue", timeout=.095) as reply:
                            motion = json.load(reply)
                        packet["pose"]["ParamTongueOut"] = motion.get("amount", 0.0)
                    except (OSError, ValueError):
                        pass
                self.packets.put(packet)
            except (OSError, ValueError):
                self.packets.put(None)
            self.stop_event.wait(.031)

    def tick(self):
        if self.stop_event.is_set():
            return None
        now = monotonic()
        packet = ...
        while True:
            try:
                packet = self.packets.get_nowait()
            except Empty:
                break
        if packet is None:
            self.status = "Waiting for the private tracker"
            self.last_fresh = None
        elif isinstance(packet, dict):
            fresh_pose = tracked_pose(packet)
            if fresh_pose is None:
                self.last_fresh = None
                if packet.get("avatarHash") != AVATAR:
                    self.status = "The V06 Seated tracker is unavailable"
                elif packet.get("state") == "ready" and packet.get("calibrated"):
                    self.status = "Waiting for a face or a fresh frame"
                else:
                    self.status = "Start and calibrate the private tracker"
            else:
                sequence = packet.get("faceSequence")
                if sequence is None or sequence != self.last_sequence:
                    self.last_fresh = now
                    self.last_sequence = sequence
                    self.samples_applied += 1
                    self.tongue_target = max(0.0, normalized(fresh_pose, "ParamTongueOut"))
                    self.targets = NO_POSE if self.tongue_target >= .5 else pose_weights(packet)
                    self.eye_targets = eye_weights(packet)
                    self.brow_targets = brow_weights(packet)
                    self.head_targets = head_targets(packet)

        if self.last_fresh is None or now - self.last_fresh > .32:
            self.targets = NO_POSE
            self.eye_targets = CENTER_GAZE
            self.brow_targets = ZERO
            self.head_targets = (0.0,)*3
            self.tongue_target = 0.0
            if self.status == "Tracking":
                self.status = "Waiting for a fresh face sample"
        else:
            self.status = "Tracking"

        dt = max(0.0, now - self.last_update)
        self.last_update = now
        mouth_targets = self.targets if self.preview is None else tuple(
            float(name == self.preview) for name in POSES
        )
        damp = 1.0 - math.exp(-dt / .10)
        for i, name in enumerate(POSES):
            self.weights[i] += (mouth_targets[i] - self.weights[i]) * damp
            self.control[name] = self.weights[i]
        gaze_blend = 1.0 - math.exp(-dt / .065)
        for i, name in enumerate(EYES):
            self.eyes[i] += (self.eye_targets[i] - self.eyes[i]) * gaze_blend
            self.control[name] = self.eyes[i]
        blend = 1.0 - math.exp(-dt / .080)
        for i, name in enumerate(BROWS):
            self.brows[i] += (self.brow_targets[i] - self.brows[i]) * blend
            self.control[name] = self.brows[i]
        for i, name in enumerate(HEAD):
            delta = self.head_targets[i] - self.head[i]
            duration = .090 - .053 * ramp(abs(delta), .5, 5.5)
            self.head[i] += delta * (1.0 - math.exp(-dt / duration))
            self.control[name] = self.head[i]
        tongue_goal = self.tongue_target if self.preview is None else float(self.preview == "Tongue")
        self.tongue += (tongue_goal - self.tongue) * (1.0 - math.exp(-dt / .07))
        self.control[TONGUE] = self.tongue
        self.control.update_tag()
        return .02

    def stop(self):
        self.stop_event.set()
        for name in POSES + EYES + BROWS + HEAD + (TONGUE,):
            self.control[name] = 0.0
        self.control.update_tag()


class V06_OT_toggle_tracking(bpy.types.Operator):
    bl_idname = "v06.toggle_expression_tracking"
    bl_label = "Start or Stop Webcam Tracking"
    bl_description = "Connect the face and eyes to the private V06 tracker"

    def execute(self, context):
        namespace = bpy.app.driver_namespace
        session = namespace.pop(SESSION_KEY, None)
        if session:
            session.stop()
        else:
            control = context.scene.objects.get(CONTROL)
            if control is None or any(name not in control for name in EYES + BROWS + HEAD + (TONGUE,)):
                self.report({"ERROR"}, "Open the V06 Seated rig with eye tracking")
                return {"CANCELLED"}
            namespace[SESSION_KEY] = Tracker(control)
        return {"FINISHED"}


class V06_OT_preview_face(bpy.types.Operator):
    bl_idname = "v06.preview_face"
    bl_label = "Preview Expression"
    bl_description = "Show this expression on the V06 raccoon"

    face: bpy.props.EnumProperty(
        items=[(name, label, "") for name, label in LABELS.items()]
        + [("AUTO", "Auto", "Use face cues or clear the manual expression")]
    )

    def execute(self, context):
        control = context.scene.objects.get(CONTROL)
        if control is None:
            return {"CANCELLED"}
        session = bpy.app.driver_namespace.get(SESSION_KEY)
        if session:
            session.preview = None if self.face == "AUTO" else self.face
        else:
            for name in POSES:
                control[name] = float(name == self.face)
            control[TONGUE] = float(self.face == "Tongue")
            control.update_tag()
        return {"FINISHED"}


class V06_PT_expression_tracking(bpy.types.Panel):
    bl_idname = "V06_PT_expression_tracking"
    bl_label = "V06 Face and Eye Tracking"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "V06 Face"

    def draw(self, context):
        session = bpy.app.driver_namespace.get(SESSION_KEY)
        control = context.scene.objects.get(CONTROL)
        if control is None:
            return
        self.layout.operator(V06_OT_toggle_tracking.bl_idname,
                             text="Stop Webcam Tracking" if session else "Start Webcam Tracking")
        if session:
            self.layout.label(text=session.status)
        buttons = self.layout.grid_flow(row_major=True, columns=2, even_columns=True)
        for name, label in LABELS.items():
            prop_name = TONGUE if name == "Tongue" else name
            active = session.preview == name if session else control[prop_name] > .99
            buttons.operator(V06_OT_preview_face.bl_idname, text=label, depress=active).face = name
        self.layout.operator(V06_OT_preview_face.bl_idname,
                             text="Auto Expressions" if session else "Neutral").face = "AUTO"
        sliders = self.layout.column(align=True)
        sliders.enabled = not session
        for name in EYES + BROWS:
            sliders.prop(control, '["' + name + '"]', slider=True)


def stop_before_file_load(_):
    session = bpy.app.driver_namespace.pop(SESSION_KEY, None)
    if session:
        session.stop()


def register():
    namespace = bpy.app.driver_namespace
    previous = namespace.pop(SESSION_KEY, None)
    if previous:
        previous.stop()
    for cls in reversed(namespace.pop(PANEL_KEY, ())):
        bpy.utils.unregister_class(cls)
    old_handler = namespace.pop("V06_Expression_Load_Handler", None)
    if old_handler in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(old_handler)
    bpy.app.handlers.load_pre.append(stop_before_file_load)
    namespace["V06_Expression_Load_Handler"] = stop_before_file_load
    classes = (V06_OT_toggle_tracking, V06_OT_preview_face, V06_PT_expression_tracking)
    for cls in classes:
        bpy.utils.register_class(cls)
    namespace[PANEL_KEY] = classes


if __name__ == "__main__":
    register()


"""Measure real alpha frames, then encode a local overlay and a static wide playback proof."""
import json
from hashlib import sha256
from math import dist
from pathlib import Path
import re
import subprocess
import sys

ffmpeg, ffprobe = sys.argv[1:3]
frames, plate, out, blend = map(Path, sys.argv[3:7])
facts = json.loads((frames / "Motion Samples.json").read_text(encoding="utf-8"))
pattern = str(frames / "frame-%03d.png")
rate, count = facts["fps"], facts["samples"]
width, height = facts["width"], facts["height"]
blend_hash = sha256(blend.read_bytes()).hexdigest()

def probe(file):
    return json.loads(subprocess.check_output([
        ffprobe, "-v", "error", "-count_frames", "-show_streams", "-show_format", "-of", "json", str(file)
    ], timeout=22))

def run(*args):
    subprocess.run([ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", *map(str, args)], check=True, timeout=35)

def read_alpha(inputs, w, h):
    command = [
        ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-threads", "1", *map(str, inputs),
        "-vf", "alphaextract", "-pix_fmt", "gray", "-f", "rawvideo", "pipe:1",
    ]
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    bounds = []
    endpoints = []
    try:
        for index in range(count):
            alpha = process.stdout.read(w * h)
            if len(alpha) != w * h:
                raise RuntimeError("Alpha decoder returned a partial frame: " + process.stderr.read().decode(errors="replace"))
            assert min(alpha) == 0 and max(alpha) >= 250
            x_lo, y_lo, x_hi, y_hi = w, h, 0, 0
            for y in range(h):
                row = alpha[y*w:(y+1)*w]
                trimmed = row.strip(b"\0")
                if trimmed:
                    x = w - len(row.lstrip(b"\0"))
                    x_lo = min(x_lo, x)
                    y_lo = min(y_lo, y)
                    x_hi = max(x_hi, x + len(trimmed))
                    y_hi = max(y_hi, y + 1)
            assert x_lo < x_hi and y_lo < y_hi
            bounds.append((x_lo, y_lo, x_hi, y_hi))
            if index in (0, count - 1):
                endpoints.append(alpha)
        assert not process.stdout.read(1), "More frames decoded than expected."
        errors = process.stderr.read()
        assert process.wait(timeout=6) == 0, errors.decode(errors="replace")
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
    return bounds, endpoints

source_bounds, source_endpoints = read_alpha(
    ["-framerate", rate, "-start_number", 0, "-i", pattern], width, height,
)
x0 = max(0, (min(b[0] for b in source_bounds) - 6) // 2 * 2)
y0 = max(0, (min(b[1] for b in source_bounds) - 6) // 2 * 2)
x1 = min(width, (max(b[2] for b in source_bounds) + 7) // 2 * 2)
y1 = min(height, (max(b[3] for b in source_bounds) + 7) // 2 * 2)
crop_w, crop_h = x1 - x0, y1 - y0
assert crop_w < width and crop_h < height
alpha_video = out / "Byte - Hover and Gesture - Alpha.webm"
wide_video = out / "Byte - Wide Playback Proof.mp4"
run(
    "-framerate", rate, "-start_number", 0, "-threads", 1, "-i", pattern,
    "-vf", f"crop={crop_w}:{crop_h}:{x0}:{y0}:exact=1,format=yuva420p",
    "-frames:v", count, "-an", "-c:v", "libvpx-vp9", "-threads", 2,
    "-deadline", "realtime", "-cpu-used", 7, "-row-mt", 1, "-auto-alt-ref", 0,
    "-b:v", "0", "-crf", 28, "-metadata:s:v:0", "title=Authored Byte gesture", alpha_video,
)
a_stream, = probe(alpha_video)["streams"]
assert a_stream["codec_name"] == "vp9" and a_stream["tags"]["alpha_mode"] == "1"
assert int(a_stream["nb_read_frames"]) == count
alpha_bounds, alpha_endpoints = read_alpha(
    ["-c:v", "libvpx-vp9", "-i", alpha_video], crop_w, crop_h,
)

x, y, width_ref = 462, 272, 246
height_ref = 2 * round(width_ref * crop_h / crop_w / 2)
plate_video, = probe(plate)["streams"]
assert (plate_video["width"], plate_video["height"]) == (1672, 941)
# The foreground monitor frame starts to the right of x715 within this Y
# range. Test conservatively against a vertical line left of the dark bevel.
bezel_left_limit = 715
assert x + width_ref <= bezel_left_limit - 7 and y + height_ref < 570
real_right = x + max(b[2] for b in alpha_bounds) * width_ref / crop_w

run(
    "-loop", 1, "-framerate", rate, "-i", plate,
    "-threads", 1, "-c:v", "libvpx-vp9", "-i", alpha_video,
    "-filter_complex_threads", 1,
    "-filter_complex", (
        f"[0:v]format=rgba[background];[1:v]scale={width_ref}:{height_ref}:flags=bicubic,format=rgba[byte];"
        f"[background][byte]overlay=x={x}:y={y}:shortest=1:format=rgb:alpha=straight,"
        "scale=1280:720:flags=bicubic,format=yuv420p[out]"
    ), "-map", "[out]", "-frames:v", count, "-c:v", "libx264", "-threads", 2,
    "-preset", "veryfast", "-crf", 20, "-movflags", "+faststart", "-an",
    "-metadata", "title=Byte Wide Playback - Silent Offline Proof", wide_video,
)
w_probe = probe(wide_video)
w_stream, = w_probe["streams"]
assert w_stream["codec_name"] == "h264" and int(w_stream["nb_read_frames"]) == count
assert (w_stream["width"], w_stream["height"]) == (1280, 720)
run("-threads", 1, "-xerror", "-i", wide_video, "-an", "-f", "null", "-")
run(
    "-threads", 1, "-i", wide_video,
    "-vf", "select='eq(n,39)'",
    "-frames:v", 1, "-update", 1, out / "Byte - Wide Peak Gesture.png",
)
track = [sample["wrist_camera_px"] for sample in facts["frames"]]
assert dist(track[0], track[-1]) < 0.001
max_step = max(dist(a, b) for a, b in zip(track, track[1:]))
assert max_step < 6 and dist(track[0], track[39]) > 8
assert sha256(blend.read_bytes()).hexdigest() == blend_hash
qa = {
    "camera": facts["camera"],
    "source_file": blend.name,
    "source_sha256_unchanged": blend_hash,
    "reference_plate": plate.name,
    "layer_crop_px_left_top_width_height": [x0, y0, crop_w, crop_h],
    "wide_reference_canvas": [1672, 941],
    "wide_placement_px_left_top_width_height": [x, y, width_ref, height_ref],
    "conservative_left_bezel_limit_px": bezel_left_limit,
    "layer_rect_clearance_to_limit_px": bezel_left_limit - (x + width_ref),
    "rightmost_decoded_visible_robot_px_before_wide_scale": round(real_right, 2),
    "decoded_frames_per_export": count,
    "audio_streams": 0,
    "duration_seconds": float(w_probe["format"]["duration"]),
    "fps": rate,
    "no_clipping_in_sprite_camera": all(b[0] > 0 and b[1] > 0 and b[2] < width and b[3] < height for b in source_bounds),
    "vp9_alpha_decoded_each_frame": True,
    "raw_alpha_endpoints_byte_identical": source_endpoints[0] == source_endpoints[-1],
    "decoded_webm_alpha_endpoints_byte_identical": alpha_endpoints[0] == alpha_endpoints[-1],
    "wrist_endpoint_delta_px": round(dist(track[0], track[-1]), 3),
    "max_wrist_step_px": round(max_step, 3),
    "wrist_peak_travel_px": round(dist(track[0], track[39]), 3),
}
assert qa["no_clipping_in_sprite_camera"]
(out / "Byte - Wide Playback QA.json").write_text(json.dumps(qa, indent=2) + "\n", encoding="utf-8")
print(json.dumps(qa, indent=2), flush=True)


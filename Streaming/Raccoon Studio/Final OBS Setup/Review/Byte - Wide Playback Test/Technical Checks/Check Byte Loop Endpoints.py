import json
from pathlib import Path
import subprocess
import sys

exe= sys.argv[1]
directory = Path(sys.argv[2])
qa_path = directory / "Byte - Wide Playback QA.json"
qa = json.loads(qa_path.read_text(encoding="utf-8"))
count = qa["decoded_frames_per_export"]
_, _, alpha_width, alpha_height = qa["layer_crop_px_left_top_width_height"]

def compare(relative, decoder, video_filter, size, format_name):
    input_file = directory / relative
    raw = subprocess.check_output(
        [exe, "-nostdin", "-v", "error", "-threads", "1", *decoder, "-i", str(input_file),
         "-vf", f"select='eq(n,0)+eq(n,{count-1})',{video_filter}",
         "-fps_mode", "passthrough", "-pix_fmt", format_name, "-f", "rawvideo", "pipe:1"],
        timeout=24,
    )
    assert len(raw) == 2 * size, (relative, len(raw), 2 * size)
    before, after = raw[:size], raw[size:]
    difference = [abs(a-b) for a,b in zip(before,after)]
    return {
        "mean_absolute_delta_out_of_255": round(sum(difference)/size, 4),
        "max_pixel_delta_out_of_255": max(difference),
        "percent_values_differing_more_than_8": round(sum(d > 8 for d in difference) * 100 / size, 4),
    }

qa["decoded_alpha_endpoints_quantization"] = compare(
    "Byte - Hover and Gesture - Alpha.webm", ["-c:v", "libvpx-vp9"], "alphaextract",
    alpha_width * alpha_height, "gray",
)
qa["decoded_wide_byte_area_endpoints_quantization"] = compare(
    "Byte - Wide Playback Proof.mp4", [], "crop=224:222:341:190",
    224 * 222 * 3, "rgb24",
)
assert qa["decoded_wide_byte_area_endpoints_quantization"]["mean_absolute_delta_out_of_255"] < 2.0
qa_path.write_text(json.dumps(qa, indent=2)+"\n", encoding="utf-8")
print(json.dumps({
    "alpha":qa["decoded_alpha_endpoints_quantization"],
    "wide":qa["decoded_wide_byte_area_endpoints_quantization"],
}, indent=2))


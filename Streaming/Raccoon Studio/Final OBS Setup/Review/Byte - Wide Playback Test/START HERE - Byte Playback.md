# Byte: local wide playback check

Start with Byte - Wide Playback Proof.mp4. It is a 6.06-second, 1280×720, silent test, not a stream or an OBS demonstration. The monitor is intentionally blank on the exact clean reference plate, so the only Byte you see is this animation.

Byte - Hover and Gesture - Alpha.webm is the same animation as a cropped, transparent 268×276 layer. The player must handle VP9 alpha. For this placement test, fit its 246×254 layer at x462, y272 on the 1672×941 reference canvas. Nothing in OBS was imported, opened, or changed during this test.

Byte hovers, raises a hand, changes the display, and settles back to its original pose. Blender rendered 97 real frames from the original Sprite Camera; the hands and halo fit in every frame. The entire layer stays left of the monitor bezel. Both files decoded cleanly with no audio tracks, and the transparent layer's alpha was read back from the compressed file. The wide and alpha videos are authored playback only.

# Byte, the CRT co-host

## Use the reference-matched layers

These source images share one 1254 × 1254 transparent canvas. In the 1672 × 941 wide layout, place all three as a **354 × 354** square at **x452, y243**. Do not trim the alpha margins.

Place the layers behind-to-front:
1. **Byte - Halo - Idle** (or **Reactive Sample**).
2. **Byte - CRT and Arms - Clean Glass**.
3. **Byte - Face - Idle** (or **Listening**, **Speaking**, **Blink**).

The halo is transparent at and beyond the left bezel, x734. The outstretched hand is intended to overlap the game image. The halo and face have editable SVG sources and matching PNGs. **Byte - Ringless CRT and Arms** is a fallback with the original smile baked in. Do not stack it with a face overlay.

## Pose the real 3D variant

**Byte - Articulated 3D.blend** is a separate editable 3D re-creation, not a mesh reconstructed from the source PNG. Select **BYTE • pose controls**. In Pose Mode, use the shoulder, elbow and wrist controls for each arm. The parts use rigid joints. The 3D display expressions are controlled with the rig's **Face** property: 0 is smirk, 1 listening, 2 speaking, and 3 blink. **Halo** adjusts the composited halo from 0 to 1.

The 3D model has its own portrait camera and lighting. The reference-matched PNG layers preserve closer fidelity to the reviewed wide shot than the 3D model. No microphone input, lip sync, game detection, or OBS automation is included or tested.

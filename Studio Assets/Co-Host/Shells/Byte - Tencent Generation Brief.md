# Byte: Tencent asset handoff

Create a new asset in HY 3D Studio, separate from the raccoon. Use **Byte - HY 3D Reference.png** as the single image. Preserve the orange CRT case, dark curved screen, black and copper mechanical arms, open hand, and floating base. Keep the visible face as a visual guide, not a rigid mesh. Do not add a body, legs, text, or a ring.

## Quality gates

1. Generate geometry in a new job. Leave humanoid A-pose off. Confirm the front, sides, and back. Do not replace the local articulated starter.
2. Inspect the case, screen, arms, and base as separate pieces. Check for welded joints and missing surfaces. Use only the parts that improve on the current Blender master.
3. Retopologize the chosen pieces. Unwrap UVs after the topology is settled. Paint the case and metal textures. Keep the screen, eyes, mouth, and waveform as independently animated parts.
4. Export to this folder with a new Tencent-specific name. In Blender, fit it to the existing armature and test a wave, idle hover, and face changes. Check a private OBS preview before swapping the display asset.

The current sprite overlay does not depend on Tencent. No paid credit or subscription is required to run it.

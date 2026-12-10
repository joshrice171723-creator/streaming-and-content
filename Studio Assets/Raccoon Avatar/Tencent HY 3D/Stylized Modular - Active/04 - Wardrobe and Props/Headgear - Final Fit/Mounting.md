# Headgear mounting

Append these three objects from `Headgear - Paired Final Fit.blend`.

- `Goggles`
- `Headset_Teal`
- `Headset_B`

The mesh vertices use the world coordinates of `raccoon-slim-uv.fbx`.
Each object has zero location, zero rotation, and unit scale.
Keep that placement when appending.
Show one headset at a time.

Parent each gear object to the character's head bone.
Preserve the object's world matrix during parenting.
The rest offset must come from that head bone's actual rest transform.
The three gear objects require rigid bone parenting.

The source file also includes `REFERENCE_Slim_UV_Body` for fit inspection.
Append only the three gear objects into the character rig.

The lens material uses portrait green `#70AC7D`.
The teal shell material uses portrait green `#357864`.
The mesh uses local materials without image textures.
The hidden mounting surfaces have contact cavities fitted to the UV body.
Small internal contact faces were trimmed from those cavities.
These meshes have open edges on hidden inner surfaces.

See `headgear-fit-report.json` for the actual collision and pose checks.
The jaw test samples the lower muzzle through 0, 10, and 20 degrees.
The finished face rig must repeat that clearance check during integration.

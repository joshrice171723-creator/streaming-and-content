# Hoodie and vest prototype

Use `hoodie-vest-removable-prototype.blend` for the current fitted layers.
The matching GLB contains only the two garment meshes.

## Verified

- Both Tencent exports imported successfully.
- Both garments remain separate meshes in world alignment with the 8,581-vertex body.
- The hoodie has visible neck, cuff, and hem openings.
- The vest has visible neck, armhole, and hem openings.
- Front, side, rear, and three-quarter previews rendered successfully.
- The side prototype fills the vest armhole with hoodie cloth.
- A reversible body mask hides 2,502 covered body vertices during outfit use.

## Integration

Append the `HOODIE` and `TACTICAL_VEST` collections from the prototype Blender file.
Their coordinates match the current slim quad body.
Transfer weights from the final shared body rig.
Use `prototype-integration.json` for the body mask indices.
Apply these indices only to the unchanged 8,581-vertex body.
Disable the body mask whenever the hoodie is hidden.

## Remaining checks

- Transfer and inspect shoulder, elbow, and torso weights.
- Check raised arms, elbow bends, torso twists, and head turns.
- Inspect cuff alignment and garment contact during these poses.
- Build garment UVs and final cloth materials.
- Inspect final body textures through the collar and cuffs.

## Rejected trial

The `hoodie-vest-fit-refined` files record a rejected nearest-surface projection trial.
That trial distorted cloth folds and should not be integrated.
The current prototype uses smooth fitting changes instead.

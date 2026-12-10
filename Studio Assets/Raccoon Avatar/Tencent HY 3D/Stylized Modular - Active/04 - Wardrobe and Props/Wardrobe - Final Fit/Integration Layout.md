# Wardrobe integration layout

The current source file is `raccoon-wardrobe-final-fit.blend` in this folder.
Append its named collections into the body scene.

| Collection | Main mesh | Clothing slot |
| --- | --- | --- |
| Hoodie | Hoodie | Upper garment |
| Vest | Vest | Vest |
| Crewneck | Crewneck | Alternate upper garment |
| CargoPants | CargoPants | Lower garment |
| Gloves | Gloves | Fingerless hand layer |

All meshes use the slim UV body's world frame.
Each object carries its garment slot as a custom property.
The source has no armature. Root owns the shared rig and weight transfer.

The imported hoodie and vest retain their fitted Tencent shapes.
The alternate crewneck, pants, and gloves follow the slim UV body's measurements.
The crewneck uses a smooth cloth surface around those measurements.
The coverage report lists covered vertex indices and matching body coordinates.

## Body masks

Use `garment-body-coverage.json` with `raccoon-slim-uv.fbx`.
The older retopology mask indices changed during UV export.
This file remaps the hoodie mask by vertex position.
The maximum measured remapping error is below 0.000001 world units.
Hide the union of indices for visible garments.
Restore the indices when their garments are removed.
The gloves keep the body visible beneath their fabric.

## Materials

All five garments have UVs and packed 1024-pixel woven base textures.
The hoodie uses the requested sRGB color `#1C2227`.
Each material also specifies roughness and subtle procedural cloth bump.
The procedural bump requires baking for formats that cannot export that node setup.
The packed base textures and scalar roughness can export directly.

## Checks

Eight review renders show both outfits from front, side, rear, and three-quarter angles.
The render names begin with `wardrobe-hoodie-vest` or `wardrobe-crewneck`.
These renders use Workbench to inspect geometry and body coverage.
Root owns final material rendering, weight transfer, pose tests, and runtime acceptance.

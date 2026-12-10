---
name: blender-review-grid
description: Review Blender renders and VTuber assets with numbered visual grids, matched A/B views, and precise cell feedback. Use for face, expression, wardrobe, co-host, and stage comparison; do not use to change live OBS.
---

# Blender Review Grid

Use the grid to make a specific review decision. A request to review does not authorize editing a master .blend or starting a render farm. Use Josh's requested Sol Max for actual art or 3D work. Reuse existing renders first, especially while another session owns the Blender scene.

## Choose a grid

- **Numbered options:** For expressions, variants, outfits, silhouettes, or set layouts, use a small contact sheet with stable IDs (A1, A2, B1). Repeat the same camera, lighting, pose/frame and crop unless one is the deliberate variable. Put the current approved look first. Show only the changed options again after feedback.
- **Exact location:** For face shape, fur edges, muzzle, eyes, garment seams, or collisions, use the established 100 x 100 grid, with columns 0–99 left to right and rows 0–99 top to bottom. Report coordinates as `(column, row)`. Agree on a single crop and store its pixel bounds; never silently rebase the grid. Give each view a distinct ID so a front-grid cell is never mistaken for the same surface in a profile.
- **Pose clearance:** For desk, mic, chair, hands, and props, compare neutral plus relevant left/right extremes under the same production camera. Inspect the worst pose at full resolution, then verify it in a short local render or approved tracking test; a still alone does not prove motion or clearance throughout. Label each panel with frame/pose and version.

## Compare and improve

1. Record reference, previous build and candidate filenames/versions, view/frame, crop, camera, lights, and the one change under test. Render or align matching panels; when reference art cannot be registered to the model, label it visual only rather than present pixel deltas as measurements.
2. Make a phone-readable overview and keep full-size panels. Reuse the existing interactive HTML/CSV approach when a user needs exact cells; spot-check coordinate corners and a known landmark. Mark cells outside the subject or behind another object rather than guessing their appearance. Pair screen-space notes with the view; do not call them mesh distances.
3. Return a short punch list: `view | cell or range | observed problem | requested change | pass criterion`. Inspect the exported image, not just the scene file. A blank plate, unexpected large polygon, missing asset, obvious overlap, or mismatched framing invalidates a comparison; fix that blocker first on an authorized copy rather than scoring it.
4. Re-render the affected views only and put old/new side by side with the same IDs. Check one neighboring region for regression. Report proven, unresolved, and not tested separately. Keep images and grids in the asset's existing Review or numbered Review Previews folder. Keep the original art and any accepted baselines unchanged.

## Existing studio example

From the Streaming & Content root, use `Studio Assets/Raccoon Avatar/Tencent HY 3D/Stylized Modular - Active/05 - Review Previews/V06 - Face Grid` as an example. It has `Face grid.html`, `Face grid.png`, `Grid cells.csv` and a `Source` directory. Reuse its approach where appropriate; don't run its version-specific scripts blindly. `Content/Avatar` is a compatibility path, not a second asset tree. Do not alter Sol's active Blender files, OBS, or capture permissions to make a grid.

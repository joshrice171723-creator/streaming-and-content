# Goggles fit candidate

Use `Goggles - Fitted Candidate.glb` for integration.
The export contains the goggles mesh and `GogglesAnchor`.
The Blender file also contains a clay body fit reference and review lights.

## Attach to the shared rig

1. Import the GLB in the same coordinate frame as `raccoon-slim-retopo-quads.fbx`.
2. Parent `GogglesAnchor` to the character head bone.
3. Preserve the anchor world transform during parenting.
4. Keep the goggles mesh rigid.
5. Check forehead and ear-root clearance with the fitted headset.
6. Check four visible green lenses during head turns.

The raw Tencent shape has 50,000 triangles.
The candidate uses two procedural materials for the graphite housing and green lenses.
The final renderer must verify material brightness and rendering load.
`goggles-fit-report.json` records the transform and rigid rotation check.
`goggles-export-verification.json` records the GLB import check.

# Wide desk foreground: use at 1672 × 941

## Inputs and construction
- Source: verified `Raccoon Studio - Reference Match - Wide.png`.
- Source SHA-256: `67c2efc130e8c945d7bc473f17e0895d3770721e7e3717d9b00494647c9a73ba`.
- `Desk Seam - Editable.svg` traces the measured desk seam near the host.
- Approximate seam: y = 830.7 − 0.0755 × x. Origin is top left.
- The seam feathers across 2.2 pixels. The right end fades from x625 to x667.
- `build-holdout.sh` renders the gate and copies the approved plate's RGB.
- Guard the older mouse, its shadow, the nearby plant, and the figurine platform.
- The source plate and all existing layers remain unchanged.

## Two independent outputs
1. **Desk Front - Torso Gate Alpha.png:** Subtract its alpha from the host torso pass only. Do not put the white image on top of the whole scene. Keep the textured desk from the stage plate.
2. **Desk Front - Exact Plate Holdout.png:** Use as an optional textured foreground overlay before the paw. It is a local exact-color overlay, not an independent full desktop. Its mouse and decor exclusion areas are intentional.

Place both at x0 / y0 without scaling. Keep the reaching forearm and paw in a separate pass on top of the desk and the movable mouse. Keep near decor and the studio boom separate. Do not crop the entire avatar to the desk line.

## Verification
- Reopened both output PNGs: 1672×941, straight RGBA.
- Visible textured pixels: 46,024. No visible RGB differences from the source.
- No RGB hidden under zero alpha in the textured holdout.
- No color alpha overlaps the old mouse repair or plant/figurine matte.
- The 50% gate crossing is within one pixel of the selected seam at x230, x300, x400, x500, and x600.
- The older contact test trims 2,890 torso alpha pixels. All 647 opaque paw pixels are unchanged versus its previous contact proof.
- Reviewed `QA Older Rig - Desk and Paw Contact.png` and `QA Older Replay - Neutral.png` / `QA Older Replay - Closest-Lean.png`. The latter two are older replay still tests using the existing localized wrist reveal.
- The new rig, new pose range, tracking, and live OBS were not tested. Repeat the same three checks after replacing the stand-in.

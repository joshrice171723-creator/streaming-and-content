# Approved raccoon avatar direction

Approved December 8, 2026. The visual target is ../References/01_raccoon_crop.png. This supersedes the earlier photorealistic strand-fur target.

## Visual target

Use the reference's polished, stylized 3D look: sculpted cheek and ear tufts that show in silhouette, expressive readable eyes, and four distinct green goggle lenses. Keep the headset. Preserve the black eye mask, pale muzzle and whiskers. Keep the chair, room, microphone, can, and co-host out of the avatar mesh.

## Parts and movement

- Keep the verified Tencent repaint as a backup. It is one mesh, and component splitting was not performed on that export.
- Test Tencent Component Splitting on a copy. Prioritize goggles and headset as separate rigid head pieces. Keep their alignment and texture, and verify they follow a head turn without bending.
- Use separately controllable eyes and eyelids where needed for tracking. Keep the skin of the muzzle and cheeks connected where it needs to bend; a split is not a replacement for a jaw or facial rig.
- Check both front and three-quarter views before rigging. Confirm blink, jaw, and head-turn behavior before the private OBS test.
- Keep working in Tencent Studio first. Use Blender for targeted cleanup if Tencent does not separate the correct parts. Do not spend money, overwrite originals, start a public stream, or change main OBS settings without approval.

## Swappable wardrobe and props

- Base: one character rig shared by all outfits. Keep a complete, neutral raccoon body under the gear so removing a jacket or headset does not expose holes or painted-in straps. Keep the eyes, jaw, and other tracking controls independent of the wardrobe.
- Head slots: headset (including its boom mic), goggles, and hats. Keep these independent of one another and attach them to defined anchor points on the head.
- Clothing slots: upper garment, outer layer, vest or harness, lower garment, gloves, and optional footwear if a full body is added. Fit flexible garments to the same body skeleton so they bend with the shoulders, arms, or hands. Do not bind clothing as one rigid piece.
- Accessory slots: badges or patches, neck items, and separate right- and left-hand props. The can, handheld props, room, chair, and desk microphone remain independent assets.
- Use Tencent Component Splitting on a separate copy to isolate whatever comes away cleanly. If the current model has clothing baked into the body, rebuild the missing base or generate the neutral body and clothes separately; do not ship an open seam as a swap.
- First acceptance test: switch between two headsets and two tops without re-rigging; inspect front and three-quarter angles while turning the head, raising the arm, and moving the jaw. Reject gaps, embedded straps, clipping, or loss of tracking.

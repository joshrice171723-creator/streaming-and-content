# Teal studio: OBS stage plates

These RGB PNGs and Blender masters contain only the room. Game video, the raccoon, and Byte are independent OBS sources.

| Plate | Canvas | Gameplay: x, y, width, height | Robot: x, y, width, height |
|---|---:|---:|---:|
| Teal Studio - Landscape | 1920 × 1080 | 608, 96, 1280, 720 | 354, 286, 245, 245 |
| Teal Studio - Portrait | 1080 × 1920 | 28, 384, 1024, 576 | 652, 1060, 360, 360 |

Set the gameplay source above the room plate. Use a game source, not display capture. Keep 16:9 and check readability of the game HUD. Put the raccoon over the chair with Byte above both layers.

The room geometry, lights, furniture, and mic remain separate in the Blender masters. To rerender, use Render Teal Studio.py. Pass the Desktop Streaming & Content folder after the two dashes. The script reads the chair and mic from the local preview.

# Streaming & Content

Private source and asset snapshot for the Raccoon Studio. The existing Windows Desktop project remains the active workspace. This checkout does not change OBS, start tracking, activate microphone/camera sharing, or publish anything.

## Find the tools

| Tool | Source and entry point |
| --- | --- |
| Stream Controller and Byte (Gemini) | `Streaming/Raccoon Studio/Byte Gemini Live/` has the controller, renderer, server, local launch script, and tests. Read its START HERE first. |
| Raccoon viewer and camera tracking | `Streaming/Raccoon Studio/Raccoon Private Runtime/` has the Node viewer, tracking scripts, and launchers. `Support/Legacy Tracking Preview/` has its camera, tracking and capture helpers, including the npm manifest. `Support/Windows Tracking/` preserves the Python tracker and face models from the installed Windows copy. |
| Studio desktop app | `Streaming/Raccoon Studio/Raccoon Studio Desktop/` has the Electron source and lockfile. The dependencies have to be installed before first run on another machine. |
| OBS face tracking and scenes | `Streaming/Raccoon Studio/Final OBS Setup/` has the face-tracking service, scene collections, launchers, media, and Sol Max OBS handoff. Use a private rehearsal collection before importing to a regular profile. |
| Byte (local inference) | `Streaming/Raccoon Studio/Byte Co-Host/` has the local server, overlay, voice helpers, and model setup instructions. Download optional weights separately only if needed. |
| Clip Producer and Blender review | `Content/.codex/agents/`, `Content/Planning/` and `Studio Assets/.agents/skills/` have the editor role, pilot, scorecard, and grid-review workflow. |
| Art and references | `Studio Assets/` has selected editable rigs and GLBs, the preserved photoreal Blender master, wardrobe, co-host animation, stage assets, and review examples. Raccoon files live once under Studio Assets in this checkout. |

## Restore and test

- Compare the file hashes in `Snapshot Inventory.csv` before replacing files in an active workspace. The snapshot is curated, not a disk image. Older iterations, duplicate experiments, footage and recordings, caches, application installations, inference weights and saved credentials stay on Windows.
- Use the Sol Max OBS handoff with the latest Windows session state. Historical scene collections may contain absolute paths to Desktop assets, private OBS, or working media. Relink under OBS's missing-files prompt in a private copy. A saved collection does not prove the current shot or tracking is ready.
- The original private runtime resolves the old camera helper path under `Documents/Codex/.../live2d-work/preview` and its Python interpreter under `%LOCALAPPDATA%/WoW Broadcast/Tracking/.venv`. Restore the helper source from Support or update those locations in a copy. The snapshot deliberately leaves out installed Node/Python environments. Do not hardcode credentials or add private runtime settings to this repo.
- Controller and tracking tests can be run offline. Start with `node --test offline.test.mjs` from Streaming/Raccoon Studio/Byte Gemini Live. A pass is not a live test; don't start network capture, account integration, camera/mic, or platform streaming without Josh's approval.
`Face grid.png` and `Grid cells.csv` are included. Two interactive review HTML files are kept local pending a check for sensitive embedded data.

Verification at snapshot: core source and launcher syntax passed. The Controller offline test reached its local UI and playback checks but did not pass the Heart Eyes expression assertion. Treat the copy as a source backup, not a validated clean installation.

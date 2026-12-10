# Modular Byte

Open **Byte - Tencent Modular.blend** to edit the rig. Select **BYTE • pose controls**.
Open Object Properties and expand Custom Properties. Set **Face**, **Halo**, **Wearable**, or **Held prop**.
Press Space to preview the hover and arm motion.

The cabinet comes from Tencent HY 3D Global V3.1. The Source folder holds its textured GLB.
The rig uses the existing V2 arms. The face, ring, wearables, and hand props have separate objects.
The attachments use the cabinet and wrist bones. The halo uses the root bone.

Open the V06 Byte preview in OBS. Open **Appearance** in the Byte Controller.
Choose a face, halo, wearable, or held prop. Choose **Auto** for the speaking face.
Enable **Voice commands** with the microphone if you want to request a change by voice.

The local OBS overlay loads **Byte - Modular Overlay.glb**. It animates the glow, hover, and arm joints.
The Blender project keeps the editable model. Export from that file with **Export Byte for OBS.py** after making model changes.

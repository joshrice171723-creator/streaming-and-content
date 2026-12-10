# Byte co-host

The private OBS collection uses Byte as a separate browser source. This lets you mute Byte without muting your game or microphone.

## Test Byte now

1. If Byte is offline, run `Start Byte.ps1` from this folder in PowerShell. Leave the window open. Use Ctrl+C to stop it.
2. Open either private OBS collection. Do not go live.
3. Open http://127.0.0.1:4573/control in your regular browser.
4. Click **Test voice (scripted)** while the gameplay scene is active. The controls do not play audio. Byte's browser source in OBS plays the sound.
5. Enable monitoring for Byte alone if you want to hear it in your headphones. Do not capture that same monitor device into the mix again. Make a private recording to confirm voice, game and mic sound.
6. Click **Mute / stop** if you want silence. Unmute does not restart automatic commentary.

The overlay URL is http://127.0.0.1:4573/overlay. Use one 640 × 640 Browser Source with **Control audio via OBS**. Use the same source in other scenes instead of creating another copy. Camera and desktop are not inputs.

## Turn on private AI conversation and gameplay commentary

Start the local Byte inference server with the alias byte-vision on 127.0.0.1:4581. Byte uses that loopback service only. It does not send data to OpenAI or require an API key.

1. Select a specific game window in the isolated OBS **Game Capture** source. Byte does not accept desktop or program capture.
2. Open **02 - Studio Desk** or **03 - Gameplay Focus** in private OBS.
3. Start Byte in PowerShell from this folder with: 
   $env:BYTE_BACKEND = 'llama'; $env:BYTE_MODEL = 'byte-vision'; & '.\Start Byte.ps1'
4. Open http://127.0.0.1:4573/control. Type a message first. Use **Listen once** to let Byte hear one short request on the Windows default microphone. Use **Listen + look at game** for a voice request that needs a frame.
5. Click **Comment on game once** and make a short private recording. Compare OBS with Byte on and off before you enable automatic comments.

Ollama is optional. Set BYTE_BACKEND to ollama and BYTE_MODEL to your installed local model name. Cloud models are refused.

### Automatic comments

The control starts off. Click **Start automatic comments** to let Byte check one local screenshot at least 25 seconds after the last check or reply. **Stop automatic comments** cancels any comment in progress without muting replies you ask for. **Mute / stop** also cuts the current line and closes active listening. A request you type or speak takes priority over an automatic comment.

Byte skips blank or nearly unchanged frames. The model must return a short comment with visible evidence. This is a filter, not proof that each claim is accurate. Switching away from the studio or gameplay scene pauses commentary. A missing model, bad game source, or inference timeout stops automatic checks. Byte does not watch continuous video or infer what happened off-screen.

The test harness does not analyze gameplay while OBS is publishing. It does not start a stream. Byte itself does not store captured mic input or game frames on disk. Measure latency, groundedness, and game/OBS performance on this PC before using automatic commentary.
### Alternate audio in private OBS

If the OBS Browser Source is silent, use the isolated OBS media source named **Byte Voice (Native)**. Enable that media source on both gameplay scenes. Turn looping and restart on activate off. Start Byte with BYTE_OUTPUT set to obs-native. Byte disables browser audio in this mode. It plays a temporary local WAV through the dedicated OBS source, then stops and removes the WAV. Keep Byte Voice monitor audio out of Desktop Audio to avoid an echo. Use the offset and level controls on Byte Voice only.

Check playback by watching the OBS meter, listening to the private recording, and trying **Mute / stop**. Leave the original browser configuration and normal OBS collection unchanged.

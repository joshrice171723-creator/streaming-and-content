# Stream Controller

Double-click **Stream Controller** on your Windows desktop. It opens in your default browser and uses your saved Gemini key.

To set up or replace the key, run **Start Private Gemini.ps1** from PowerShell with `-ReplaceSavedKey`. Enter your key at the hidden prompt. Windows encrypts the saved key for your account. Byte connects to Gemini 4 Live when you select **Start Byte**.

1. In regular OBS, select **Raccoon Studio - V06 Byte Preview (Private)** from **Scene Collection**. Select **Private V06 Seated Arms** from **Profile** for 720p at 30 FPS.
2. Open **02 - Studio Desk**. Set **Game Capture** to the specific game window. **V06 seated viewer** shows your raccoon. **Byte - articulated body** shows Byte and **Byte Gemini Voice** plays his audio.
3. For an OBS recording, right-click **Byte Gemini Voice** and select **Interact**. Click **Arm this Byte sound output**. In Advanced Audio Properties, use **Monitor and Output** with headphones. For a headphone-only test, arm http://127.0.0.1:4574/playback in Chrome instead. Arm one output per test.
4. In the controller, choose a voice, a preset, and an activity. Select your mic and OBS capture. Select **Speaker mode** if you use speakers.
5. Click **Start Byte**. Ask Byte about what you can see in the game.
6. Click **Stop all sharing** when you finish playing. If the controller, audio output, or game scene is unavailable, Byte pauses and resumes when it returns.

For a Chrome video rehearsal, use the **Byte Chrome Rehearsal** Window Capture source. Keep the selected video tab open in that window. Set **Window Match Priority** to **Window title must match** and turn off **Capture Audio**. Select **Chrome rehearsal source** and **Watching a video** in Byte.

With **Auto** activity, Byte infers playing from Game Capture and watching from the approved Chrome source. **Auto** capture follows those sources as you show and hide them in OBS. Game Capture wins when both are ready.

Use **Storytelling** to move from play-by-play to lore or epic narration. Byte adapts it to the game he recognizes. WoW gets relevant lore during lulls. Fortnite gets fast fight calls and dramatic finishes.

Use **Vocal expression** for changes in pace, pitch, and emphasis. Turn on **Game reactions** for opening rallies, warnings, clutch calls, and celebrations based on the OBS game feed.

Choose **Full attitude** for dry jokes, quick comebacks, and more quiet between comments.

Use **Roast me** to limit how often Byte can tease you during invited banter. Select **0%** to keep yourself out of the jokes. **Trash talk** controls the bite of jokes about the game and other plays.

Enable **Web lookup** for research and current facts. For an Auction House price, give Byte the item and version of WoW. Give the region and realm when the price depends on them. Check **Last web lookup** for sources Google returns.

Connect Twitch, YouTube, or Kick in [Streamer.bot](https://streamer.bot/). Start its [local WebSocket server](https://docs.streamer.bot/api/websocket/guide/configuration) on 127.0.0.1 port 8080. In **Viewer chat**, click **Connect chat**. Review a recent message and click **Preview reply** while Byte is ready and OBS is off-air. If your local WebSocket requires authentication, set `STREAMERBOT_WS_PASSWORD` in the controller launcher’s environment.

In **Viewer chat**, select one or two automatic reactions per minute. Turn on **Thank gifts and tips** to give paid support priority. Select **Start automatic chat** before or during your stream. Keep the controller open. Byte uses the local Windows voice to speak approved lines through **Byte Gemini Voice**. Try **Preview chat voice** in OBS before going live. Select **Stop automatic chat** at any time to mute this mode.

Turn on **Original comebacks** before starting automatic chat. Byte samples one recent message at the selected pace. Gemini writes a fresh line and checks it against the on-air rules. Byte skips unsafe or unclear replies. Gifts and tips take priority. This setting uses your Gemini text quota. **Preview chat voice** tests the local OBS output.

Say “Bite” followed by an instruction to switch from banter to a direct response. For example, say “Bite, answer seriously.” Enable **Voice commands** before starting to let Byte select **Studio Desk** or **Gameplay Focus**. Say “Bite, switch to Gameplay Focus.”

Use **Max sentences** to set the longest reply you want. Byte can use fewer sentences. Enter **0** to use Gemini’s full reply limit.

Use **Apply live** to change the sliders, activity, or direction. Byte finishes his reply and starts a new conversation with the changes. Pick a different voice before the next session. Use **On request** on the Chimes in slider to turn off automatic comments.

The controller estimates media cost at [Google’s paid rates](https://aistudio.google.com/docs/models/gemini-4-live#pricing). Session history records times, activity, and media totals in the Windows local app data folder.

Keep the controller open while you play. Byte reconnects when Gemini rotates the connection. Google applies its own quotas and data terms.

Troubleshooting: if you get connection code 1008, verify key/project/model access. If OBS cannot arm its browser output, close that page and use the Chrome headphone-only option for dialogue testing. If the model returns no audible voice, record the session status and timings without logging media or secrets. Native Google output and load on this PC still need the approved live test. No paid requests were sent by the mock tests.

- [Google's browser-safe raw WebSocket guide](https://ai.google.dev/gemini-api/docs/live-api/get-started-websocket)
- [Google Live WebSocket reference](https://ai.google.dev/api/live)
- [Gemini Developer pricing](https://ai.google.dev/gemini-api/docs/pricing)


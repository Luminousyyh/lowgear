# Lowgear for your desktop

[Windows ZIP](https://github.com/Luminousyyh/lowgear/releases/download/v0.6.0/Lowgear-Windows-x64.zip) · [Install and verify](download.md) · [中文](../README.zh-CN.md)

![The portable task panel in Windows, captured with global shortcuts disabled](../site/pocket.png)

[Choose private windows, use the agent cursor and install local speech](private-voice.md)

## Your first minute

1. Extract everything and open **Lowgear.exe**. Drag the dark header to move the panel. The language button switches between English and Chinese. **−** shrinks the panel and **+** expands it.
2. Try **Offline demo**. It writes a note on a simulated desktop. **Report** opens the four steps locally. This demo has a fixed task.
3. Open **Model**. Connect a vision model with a compatible Chat Completions endpoint. Local presets require a running server and a loaded model. **Test sample** sends a generated image, possibly twice if the reply is malformed. Choose **Use for session**.
4. Close private windows. Select **Preview** and type “Where do I export this document?” Press Enter. Switch to your app during the three-second countdown. **Stop** cancels before the first screenshot if you press it during the countdown.
5. Try **Guide** for marks you follow yourself. **Drive** sends input after approval. **Agent cursor** uses accessible Windows controls. Entire display includes unrelated windows. Choose one or two windows for a private task.

## While working

- Enter a change such as “Save a copy instead” in the same box. Ordinary live tasks discard pending proposals and plan again on a fresh frame. The original goal, preferences and corrections stay in context for the run. Each attempt counts toward 15 steps.
- **Pause** invalidates the pending step. **Resume** takes a new observation. An approved action that has already started cannot be undone. Use **Stop** or double Esc to stop further actions. A request already sent may still complete.
- A pointer proposal shows a crop around its target when a frame is available. Read the proposed text before approving keyboard input. Move the panel if it covers the target. Windows Drive blocks clicks landing on Lowgear and withholds keyboard input if the target window has changed. Always check for changed content inside the same window.
- **Options** sets session preferences and action pacing. Slow, Balanced and Fast add approximately 1.5, 0.55 and 0.05 seconds before dispatch. These delays do not change model speed.
- The small window requests confirmation for every Drive and Agent cursor step. **Control desk** opens detailed settings and logs. **Mini** returns to the small window. The tray can reopen either view or quit the process.

## Cloud speech

For Vosk and on-device planning see [local voice](private-voice.md).

**Hold to talk** transcribes a short request. Release, check the text and press Enter. The recording ends after at most 60 seconds. **Live voice** opens an ongoing conversation with audio and screen sharing for up to ten minutes. Starting from Preview selects Guide for live voice. Check the mode in the consent prompt. Type corrections during the conversation or mute the mic. Muting drops new audio chunks locally. The audio device remains open and screen sharing continues. Stop to end both.

Enter an OpenAI API key in Options to use OpenAI speech services for this session. The planner setting is separate. [Environment settings](live.md) support other endpoints. Provider fees and data handling apply. Closing to the tray keeps the process and keys alive. Choose **Quit Lowgear** to exit. Goals, summaries and events can appear in local reports. Avoid entering secrets.

| Default shortcut | Action |
| --- | --- |
| Ctrl + Shift + Space | Open the task panel |
| Ctrl + Alt + Space | Hold to dictate a goal |
| Ctrl + D in the panel | Toggle microphone during live voice |
| Esc twice within one second | Cancel countdown or request a stop |

Set `LOWGEAR_PANEL_HOTKEY` and `LOWGEAR_PTT_HOTKEY` before launching to choose other combinations or `off`. Global shortcuts need OS permissions and may conflict with an input method. Set `LOWGEAR_START=desk` to open the larger desk first.

## Scope and testing

The portable app targets Windows x64. The Python package has an offline demo for other systems. Windows UI Automation and click-through Guide overlays are platform specific. The release checks exercise the packaged panel, a synthetic desktop, injected approval decisions, and a loopback WebSocket. They do not certify every provider, microphone, application or hardware configuration.

The workflow takes inspiration from [Freefall](https://freefall.sh/) and [Skydive](https://help.openai.com/en/articles/20001745-using-skydive-on-your-mac). Lowgear has its own UI and action loop. It has no access to Skydive's native ChatGPT session, usage meter, internal model or service-specific safeguards. It uses the system pointer in Drive. Selected windows and the independent target pointer are available in the Windows panel. See [input takeover](private-voice.md#taking-control).

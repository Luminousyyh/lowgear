# Agent cursor and private voice tasks

Lowgear 0.6 for Windows x64 · [Download ZIP](https://github.com/Luminousyyh/lowgear/releases/download/v0.6.0/Lowgear-Windows-x64.zip) · [中文](../README.zh-CN.md)

## Try a local task

1. Extract everything, run **Lowgear.exe** and open **Model**. Choose **Use local Qwen2.5**. This downloads the [Qwen2.5 1.5B Instruct Q4_K_M model](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF) from Hugging Face on request. Allow 1.12 GB for the file and additional RAM for inference. A subsequent session can reuse the verified file. **Local GGUF** also accepts a trusted model you already have.
2. In **Options**, choose **Local EN** or **本地中文** and download the matching [Vosk pack](https://alphacephei.com/vosk/models) of about 42 MB. The pack and model downloads check SHA-256 before installation. The Windows ZIP contains both engines, with the weights downloaded separately. The app stores them under the current user's LocalAppData/Lowgear folder.
3. Open **Entire display**. Pick a single window or explicitly select two windows. Both selected windows are shared in a paired task. Verify the order in the panel. The control planner uses the accessible tree and field values. It does not send a screenshot. Local GGUF and local speech together keep inference on this PC.
4. Choose **Agent cursor**, then **Live voice**. A useful first task is copying a short, non-sensitive value from a form into an empty field in another app. Both controls need Windows UI Automation support. Speak the request, review the target and text, and choose **Approve once**. A screen reader or accessibility inspector can help check whether the controls are available.
5. **Stop** ends listening. To use a single voice request, hold **Ctrl+Alt+Space**, release to transcribe, review the text and press Enter. You can also type the task.

## What each setting permits

| Scope | Content available to the planner | Input |
| --- | --- | --- |
| Entire display | Primary screen, plus foreground controls in Background mode | Drive uses the physical pointer and keyboard. Background uses Windows control patterns. |
| One window, vision | The selected top-level window rendered by PrintWindow. Controls are available for Preview and Agent cursor. | Preview, Guide or targeted control actions |
| Two windows, vision | Both selected windows and their controls | Preview or targeted control actions |
| Controls only | Selected accessible controls, labels and values. No window pixels are captured. | Preview or targeted control actions |

**Entire display** is the initial scope. Select windows before starting a private task. The scope is fixed during the run. Closing or minimizing a selected window, changing its identity or failing a private capture stops the observation. No desktop crop is substituted. GPU-rendered or protected windows can return incomplete or black images. A selected browser window can change tabs. Window selection does not restrict what the app itself can access or what a button might do.

**Agent cursor** is the panel name for Background mode. It draws a non-activating, click-through pointer over a target control with known bounds. UI Automation sends the operation to the control. Drive remains the compatibility path for real pointer actions such as drag. A control can move or change after observation. Check every proposal.

## Taking control

On Windows, deliberate mouse movement outside Lowgear (18 pixels in 350 ms), clicks, scrolling or keyboard input outside the panel pause regular live and live voice tasks in Drive and Agent cursor. While approval is pending, you can move to the approval card without dismissal. Clicking or typing in another app still pauses. Events marked as injected by Windows are ignored. The takeover detector uses input events and keeps no typed text. You can disable motion detection alone in Options.

Pausing invalidates the pending proposal. **Resume** asks the agent to observe again. Guide leaves the user in control throughout. Double Esc or **Stop** requests termination. Already dispatched actions and network requests cannot be recalled. Input from remote desktop software can be marked as synthetic. Use Stop explicitly if necessary.

## Speech and privacy

- Local speech reads 16 kHz mono chunks, displays interim transcription and applies the final text to the planner. A new utterance during an active turn can interrupt the response and revise the goal. Use headphones to avoid feedback. Answers use Windows speech synthesis. Local speech does not make a hosted planning endpoint local.
- Cloud speech is separate. ChatGPT subscriptions do not include an API key. Cloud Realtime uses a compatible voice endpoint and the selected view. It is disabled for the controls-only planner. Mute drops microphone chunks, while Stop closes the session.
- The independent cursor, separate window capture and automatic handoff described here are Windows desktop features. The standard Python CLI has different defaults. Model keys stay in memory until you quit. Local reports can include goals, summaries and action metadata. Do not enter secrets in goals or share confidential windows.

## Reproduce the acceptance test

The opt-in Windows test launches a temporary WinForms code viewer and a separate WPF destination. It synthesizes an English request with Microsoft Zira, feeds it at real-time speed in 40 ms chunks, runs Vosk and a real local model, and permits only the exact expected write to the newly created destination. It checks the source, destination and generated speech response. It does not require the user's microphone or real keyboard input.

Use a Windows x64 Python 3.12 environment with Microsoft Zira. Install the same pinned llama-cpp-python wheel as the [Windows build](../.github/workflows/ci.yml), then run the following from the repository root after installing the English pack and model in the desktop app.

```powershell
python -m pip install -e ".[full,local-voice]"
python tools/voice_acceptance.py --gguf "$env:LOCALAPPDATA\Lowgear\models\qwen2.5-1.5b-instruct-q4_k_m.gguf"
```

For Mandarin, install the Chinese pack and Microsoft Huihui Desktop and add `--language zh` to the acceptance command.

Three consecutive English runs on the development Windows machine produced correct random six-digit transfers. Speech endpoint times were 4.86, 4.89 and 4.87 seconds from start of playback. Verified turn times were 14.81, 12.97 and 12.97 seconds, excluding reply synthesis. A separate test also drove the same task through the panel with automated approval and synthetic audio. These results cover one controlled task. Natural voices, microphones, paid cloud voice service, remote desktop input, and arbitrary third-party apps need separate evaluation.

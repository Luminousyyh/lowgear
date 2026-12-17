# Live voice and realtime sessions

[Windows private sharing, local models and voice setup](private-voice.md)

`lowgear live` keeps a conversation open instead of running one goal per command. There are two
engines behind the same mode/policy/backend core.

## OpenAI Realtime engine (`--engine realtime`)

Continuous audio input/output plus screen frames over the OpenAI Realtime WebSocket protocol. The desktop [task panel](panel.md) also accepts typed updates and can mute outgoing microphone chunks. Only LOWGEAR_REALTIME_API_KEY is sent to a custom Realtime host.

```bash
python -m pip install "lowgear[realtime] @ https://github.com/Luminousyyh/lowgear/archive/refs/tags/v0.6.0.zip"
export LOWGEAR_API_KEY="sk-..."                 # or OPENAI_API_KEY
export LOWGEAR_REALTIME_MODEL="gpt-realtime"    # default
lowgear live --engine realtime --mode drive --confirm risky
```

- **Endpoint:** `wss://api.openai.com/v1/realtime?model=<model>`; override with
  `LOWGEAR_REALTIME_URL`. Auth uses a Bearer token from the environment.
- **Session:** `session.update` enables audio+text, PCM16 in/out, server VAD, short spoken
  instructions, and two tools: `computer_action` (the Lowgear action grammar) and `look` (fresh
  screenshot).
- **Audio:** microphone PCM16 mono 24 kHz chunks are appended with `input_audio_buffer.append`;
  `response.output_audio.delta` chunks play through `sounddevice`. Earphones are recommended (no echo
  cancellation).
- **Screen:** a change-gated frame pump sends `input_image` items roughly once per second (and on
  `look`, after tool calls, and at session start) using the same annotated JPEG as the step loop.
- **Tools:** `response.function_call_arguments.done` is parsed as one action, checked by `Policy`
  for the selected mode, optionally confirmed, executed by the selected backend, and returned as a
  `function_call_output` followed by `response.create`.
- **Interruptions:** speech start (`input_audio_buffer.speech_started`) flushes playback and cancels
  an active response; STOP / double-Esc / Ctrl+C stop the session cooperatively.
- **Confirmations:** the terminal prompt (or control desk buttons) is used; in `all` mode every
  action asks, in `risky` mode only typing/modified shortcuts/right-click/drag ask, and `none` must
  be explicit. No response or a timeout declines.
- **Traces:** events are printed and the session keeps no audio files.

Testing: the protocol is covered by a fake transport/microphone/player test (session update, audio
chunks, image frames, tool call, policy confirmation/decline, response.cancel, error handling). An additional loopback test exercises real WebSocket messages and accepted updates during approval. Paid Realtime service and microphone hardware are outside these tests.

## Fallback engine (`--engine fallback`)

Works with any STT endpoint and any planning provider:

```bash
export LOWGEAR_STT_MODEL="whisper-1"
lowgear live --engine fallback --provider chatgpt: --mode drive --confirm all
```

Loop: VAD detects an utterance → WAV → `/audio/transcriptions` → the existing `run_task` loop with
the chosen mode/backend → summary spoken by TTS (system speech by default) → listen again. No
Realtime or audio streaming model is needed. DeepSeek text models can be used for planning only if
the task does not require visual grounding.

## TTS (spoken replies)

- `Speaker` backends: `system` (Windows SAPI via PowerShell, macOS `say`, Linux `spd-say`/`espeak`)
  and `openai` (`POST {base_url}/audio/speech`, WAV/PCM, `LOWGEAR_TTS_MODEL`,
  `LOWGEAR_TTS_VOICE`).
- `lowgear run --speak` speaks the final summary; the control desk uses TTS for live voice;
  `stop()` cuts playback for barge-in.
- Verified with a fake runner/transport in tests and a real SAPI invocation locally where a voice
  is installed.

## Push-to-talk and stop

Hold `ctrl+alt+space` (configurable with `LOWGEAR_PTT_HOTKEY`, `off` disables) anywhere while the
control desk is open: recording starts on press and transcribes on release into the goal field.
Double-tap Esc stops a live run; Esc in the guide overlay stops the guide.

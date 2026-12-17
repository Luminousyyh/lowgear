# Model providers

Lowgear talks to one kind of endpoint: an **OpenAI-compatible chat completions API that accepts
image input**. There is no provider SDK and no vendor-specific code. One request is sent per step
to `{LOWGEAR_BASE_URL}/chat/completions`.

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `LOWGEAR_MODEL` | none (required for `run`) | Model name passed in the request body. |
| `LOWGEAR_BASE_URL` | `https://api.openai.com/v1` | Base URL; the code appends `/chat/completions`. |
| `LOWGEAR_API_KEY` | none | Sent as `Authorization: Bearer ...` when set. Never accepted as a CLI flag. |
| `LOWGEAR_STT_MODEL` | `whisper-1` | Speech-to-text model for `--voice` / Speak goal; `--stt-model` overrides it. |

`--model` and `--base-url` override the first two for a single run. The API key is read only from
the environment.

```bash
# bash / zsh
export LOWGEAR_BASE_URL="http://localhost:11434/v1"
export LOWGEAR_MODEL="your-local-vision-model"
```

```powershell
# PowerShell
$env:LOWGEAR_BASE_URL = "http://localhost:11434/v1"
$env:LOWGEAR_MODEL = "your-local-vision-model"
```

## Request contract

Each request body has this shape:

```json
{
  "model": "<LOWGEAR_MODEL>",
  "messages": [
    { "role": "system", "content": "<system prompt from prompt.py>" },
    {
      "role": "user",
      "content": [
        { "type": "text", "text": "GOAL ... STEP 1 of 15 ..." },
        {
          "type": "image_url",
          "image_url": { "url": "data:image/jpeg;base64,..." }
        }
      ]
    }
  ]
}
```

The reply is read from `choices[0].message.content`, which may be a string or a list of content
parts with `text` fields. Lowgear strips code fences, finds the first balanced JSON object, and
validates it as one action. If the reply is not a valid action, Lowgear sends one correction turn
(the invalid assistant message plus a short user correction) and tries once more. A second failure
ends the run with an error.

No `temperature`, `max_tokens`, or provider-specific fields are sent. That keeps the request
portable across OpenAI, gateways, and local servers, including reasoning models that reject
unsupported sampling parameters.

## Examples

### OpenAI

```bash
export LOWGEAR_API_KEY="sk-..."
export LOWGEAR_MODEL="your-vision-model"
lowgear run "Open Notepad and type hello."        # dry run
lowgear run "Open Notepad and type hello." --live
```

Use a model that accepts image input. `lowgear doctor` reports whether the model and key variables
are set without printing the key.

### Ollama

```bash
# Pull a local vision-capable model first, for example:
ollama pull <vision-model>

export LOWGEAR_BASE_URL="http://localhost:11434/v1"
export LOWGEAR_MODEL="<vision-model>"
lowgear run "Open Notepad and type hello."
```

Ollama exposes an OpenAI-compatible layer under `/v1`. Lowgear sends no key to a localhost endpoint.
Model names and vision support vary; if the model returns text instead of a JSON action, Lowgear
will retry once and then report the invalid reply.

### LM Studio

Start the local server in LM Studio with a vision model loaded, then:

```bash
export LOWGEAR_BASE_URL="http://localhost:1234/v1"
export LOWGEAR_MODEL="<the loaded model identifier>"
```

No key is needed for the local server. Use the exact model identifier shown by LM Studio.

### OpenRouter or another gateway

```bash
export LOWGEAR_BASE_URL="https://openrouter.ai/api/v1"
export LOWGEAR_API_KEY="..."
export LOWGEAR_MODEL="<provider/model with image support>"
```

Gateways can also reach Anthropic or Gemini models that accept images; Lowgear only needs the
gateway to expose OpenAI-style chat completions with `image_url` content.

### vLLM or a custom server

```bash
export LOWGEAR_BASE_URL="http://localhost:8000/v1"
export LOWGEAR_MODEL="<served model>"
```

The server must accept a `messages` array containing text and `image_url` parts and return
`choices[0].message.content`.

## Model requirements

- **Image input.** The model must accept a JPEG data URL in an `image_url` content part.
- **Structured output.** It should follow a one-object JSON instruction. Lowgear validates and
  retries once, but a model that often adds prose or invents fields will be unreliable.
- **Grounding.** Better spatial reasoning means fewer wrong clicks. Models trained for computer
  use or GUI grounding tend to do better than general chat models.
- **No tools or function calling are required.** Lowgear does not send tool definitions.

Lowgear does not currently detect whether a model supports vision. If the endpoint rejects image
content, the error message will point at the HTTP status; choose a vision model or gateway.

## Troubleshooting

| Symptom | Likely cause | What to try |
| --- | --- | --- |
| `No model configured` | `LOWGEAR_MODEL` unset and no `--model`. | Set the variable or pass `--model`. |
| `LOWGEAR_API_KEY is not set` | Base URL is an `openai.com` host and no key is present. | Export the key. Local endpoints do not need this. |
| HTTP 401/403 | Bad or missing key, or the model is not enabled for the key. | Check `LOWGEAR_API_KEY`; the key is redacted from the message. |
| HTTP 404 | Wrong base URL or model name. | Base URLs usually end in `/v1`; confirm the model identifier. |
| `Could not reach the model endpoint` | Server is down, wrong port, or proxy/network issue. | Confirm the URL in a browser or with `curl`; check the local server is running. |
| Timeout | Model is slow or the endpoint is overloaded. | Try a smaller/faster model, or check the server logs. The timeout is 120 seconds per request. |
| `did not return a valid action after one correction` | Reply was prose, invalid JSON, unknown fields, or out-of-bounds coordinates. | Use a more instruction-following vision model; the dry run prints the raw proposals it did accept. |
| `Could not capture the primary display` | No display, remote session, or missing screen-recording permission. | Run on an interactive desktop; on macOS grant Screen Recording; on Linux use X11. |

Provider errors are printed without a traceback and never include the API key. A run that fails
still writes its trace and report so you can see how far it got.

## Voice goals

Voice input is optional and separate from vision planning. Install the extra and make sure a
microphone is available:

```bash
python -m pip install "lowgear[voice] @ https://github.com/Luminousyyh/lowgear/archive/refs/tags/v0.5.0.zip"
lowgear run --voice --voice-seconds 5 --live
```

The control desk's **Speak goal** button uses the same path. Lowgear records mono 16-bit PCM at
16 kHz with `sounddevice`, wraps it in a WAV container, and sends a multipart POST to:

```text
{LOWGEAR_BASE_URL}/audio/transcriptions
  model = LOWGEAR_STT_MODEL or --stt-model or "whisper-1"
  file  = goal.wav (audio/wav)
```

The same `LOWGEAR_API_KEY` is sent as a Bearer token when set. The response must be JSON with a
non-empty `text` field, for example `{"text": "Open Notepad and type hello"}`. The transcript is
trimmed and used as the goal; it is printed in the terminal (`Goal from voice: ...`) or placed in
the control desk's goal field. Audio is not saved in the trace or report.

- Local speech servers work if they expose an OpenAI-compatible `/audio/transcriptions` route
  (some local servers require a specific model name; set `LOWGEAR_STT_MODEL`).
- If a server only implements `/chat/completions` (no transcription route), voice returns HTTP 404
  with a hint. Type the goal or switch to a transcription-capable endpoint.
- The recording length is 5 seconds by default (`--voice-seconds 1-15` in the CLI; the control
  desk records 5 seconds). This is a spoken **goal**, not a continuous conversation, and Lowgear
  does not speak replies.

## Privacy reminder

The endpoint receives the annotated screenshot on every step. That screenshot can include anything
visible on your primary display. Use a local endpoint for private material, and remember that the
model's `reason` and the goal are stored in the local trace. See [safety.md](safety.md) for the full
data table.

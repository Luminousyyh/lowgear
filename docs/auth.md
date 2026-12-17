# Providers, keys, and account login

## Provider strings

Use `vendor:model` with `--provider` (or `primary_provider` in config):

| Provider | Example | Base URL | Credential |
| --- | --- | --- | --- |
| DeepSeek | `deepseek:deepseek-flash` | `https://api.deepseek.com/v1` | `DEEPSEEK_API_KEY` or `LOWGEAR_API_KEY` |
| OpenAI | `openai:<vision-model>` | `https://api.openai.com/v1` | `OPENAI_API_KEY` or `LOWGEAR_API_KEY` |
| OpenRouter | `openrouter:<vendor/model>` | `https://openrouter.ai/api/v1` | `OPENROUTER_API_KEY` |
| Ollama / LM Studio / vLLM | `ollama:<vision-model>` | localhost defaults | none |
| Generic | `openai-compatible:<model>` + `--base-url` | `LOWGEAR_BASE_URL` | optional |
| ChatGPT account | `chatgpt:` | signed-in Codex CLI | none (Codex login) |
| Realtime voice | `lowgear live --engine realtime` | `wss://api.openai.com/v1/realtime` | `LOWGEAR_API_KEY` / `OPENAI_API_KEY` |

Legacy `LOWGEAR_MODEL` / `LOWGEAR_BASE_URL` / `LOWGEAR_API_KEY` still work when `--provider` is
omitted. `lowgear models` prints providers, default models, credential status, and capability hints.
`lowgear doctor` checks local dependencies and environment.

## API keys

- **Environment variables (preferred):** `DEEPSEEK_API_KEY`, `OPENAI_API_KEY`, `OPENROUTER_API_KEY`,
  `LOWGEAR_API_KEY`. Keys are read at call time and scrubbed from provider, STT, and TTS errors.
- **OS credential store:** `python -m pip install "lowgear[auth] @ https://github.com/Luminousyyh/lowgear/archive/refs/tags/v0.6.0.zip"`, then `lowgear auth set-key deepseek`
  (hidden prompt). `lowgear auth status` shows only source (`env:NAME` / `keyring` / `none`);
  `lowgear auth clear deepseek` removes it.
- **Never in config.toml, traces, reports, or repository files.** Optional non-secret config lives at
  `%APPDATA%\lowgear\config.toml` (Windows) or `~/.config/lowgear/config.toml` and supports
  `provider`, `model`, and `[base_urls]`.

## Codex / ChatGPT account (Freefall-style)

Lowgear delegates account login to the official Codex CLI and never copies tokens out of it:

```bash
codex --version                       # install Codex CLI first if missing
lowgear auth login codex              # runs the official browser login
lowgear auth login codex --device     # device-code flow for headless machines
lowgear auth status                   # shows installed / logged in
lowgear run "Open Notepad and type hello" --provider chatgpt: --live
```

`lowgear models` shows `chatgpt` as `logged in` when `codex login status` succeeds. Codex refreshes
its own tokens. The `CodexCliProvider` runs a read-only, non-interactive `codex exec --json --sandbox
read-only --skip-git-repo-check --image <frame>` with the prompt on stdin and parses the final agent
message as one Lowgear action. It does not use the shell or MCP servers.

Notes:
- Without `--model`, the signed-in Codex account chooses its own model; do not pass unsupported
  model names.
- `codex exec` can be slow on a cold start (tens of seconds); the default timeout is 180 s.
- Account quotas and terms are governed by your Codex/ChatGPT plan.

## DeepSeek notes

DeepSeek's public API is text-first. The provided test key exposed `deepseek-flash` and
`deepseek-v4-pro`; `deepseek-flash` passed a live text chat check. Vision, speech-to-text, TTS, and
Realtime audio/video were not exposed by that key, so those paths are verified with local protocol
fixtures (see [live.md](live.md)) rather than claimed against DeepSeek.

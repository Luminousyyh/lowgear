# Download and run Lowgear

[Windows private sharing, local models and voice setup](private-voice.md)

## Windows 10 / 11 on x64

1. Get **Lowgear-Windows-x64.zip** from [Releases](https://github.com/Luminousyyh/lowgear/releases/latest). GitHub's automatic “Source code” archives contain Python source only.
2. Select **Extract All**. Keep both executables and the `_internal` folder together. Double-click **Lowgear.exe**.
3. Click **Offline demo**. Watch the simulated desktop open a note, type, save and finish. Click **Report**. This path needs no API key, internet connection or installed Python.
4. To try another task, choose **Model**. Use the exact ID of a vision model available to your server. Ollama and LM Studio presets fill in the URL only. Start the server and load a model first. Use the server's base URL, usually ending in `/v1`.
5. **Test sample** sends a generated screenshot to your chosen server. It checks the response format without executing a proposed action. A retry on malformed output can mean two billable requests. Click **Use for session** to apply. Voice and CLI credentials are configured separately.
6. Close private windows. Type a goal and click **Preview**. This shares a screenshot with the model without acting. **Drive** can operate your computer. [Read about the four modes](panel.md), review each proposal and use **STOP** or double Esc to stop before another step.

Settings entered here last until the process exits. If the window disappears, use the system tray to reopen it or choose **Quit Lowgear**. Desktop reports are under `%LOCALAPPDATA%\Lowgear\runs` on Windows and `~/Lowgear/runs` elsewhere. The CLI defaults to `runs` under the current directory.

### Check your download

The Windows build is unsigned. Download `SHA256SUMS.txt` from the same release and compare its ZIP entry with the hash printed by PowerShell.

```powershell
Get-FileHash -Algorithm SHA256 .\Lowgear-Windows-x64.zip
```

If the hashes differ, discard the download. An unsigned application may trigger a reputation warning. Follow your organization's policies. You can also use the Python installation below.

### Troubleshooting

| Symptom | What to check |
| --- | --- |
| No executable | Select the Windows ZIP in the release assets. |
| Missing DLL or Python runtime | Extract the complete ZIP to a short, writable path. Keep `_internal` next to both executables. |
| No window | Check the tray. From the extracted folder run `.\lowgear-cli.exe app` in PowerShell to see startup errors. |
| Cannot connect | Check the base URL and port, whether the server is running, and the exact model ID. |
| Error 401 or 403 | Check the key and model access at the selected service. Never include your key in a bug report. |
| Server rejects images | Select an image-capable model with OpenAI-compatible chat completions. A text-only endpoint cannot plan from a screenshot. |
| Voice does not work | See [voice setup](live.md). A planner accepting images does not establish speech or realtime support. |
| Stop requested during a request | The current request may need to finish. The task checks for STOP before executing the next step. |

## Python on Windows, Linux or macOS

Download the release wheel and run these commands from its folder using Python 3.11–3.13 in a virtual environment. The package installer needs network access to fetch dependencies. The installed demo runs offline.

```sh
python -m pip install ./lowgear-0.6.0-py3-none-any.whl
python -m lowgear demo
python -m lowgear app
```

Use `python3` if that is your interpreter. The desktop requires Tk and a graphical display. On Debian or Ubuntu the corresponding packages are usually `python3-venv` and `python3-tk`. The simulated demo also works without opening a window. Native control is Windows-first. Desktop permissions, window managers and display servers affect other systems.

## Rebuild the portable ZIP

From a checkout on Windows x64, use a fresh 64-bit Python 3.12 environment with Tk installed.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[full]" "pyinstaller>=6.16,<7"
.\.venv\Scripts\python.exe packaging\windows\build_portable.py
```

The script tests the extracted programs in a temporary folder, without any personal model settings. The result is `dist/Lowgear-Windows-x64.zip`. See [CI](../.github/workflows/ci.yml) for the release build steps.

<p align="center">
  <img src="assets/logo.svg" width="76" alt="Lowgear logo">
</p>

<h1 align="center">Lowgear</h1>

<p align="center">
  <strong>让桌面慢下来，一步一步来。</strong><br>
  一个开源桌面智能体：先看、再提议、经你同意、然后动手。
</p>

<p align="center">
  <a href="https://github.com/Luminousyyh/lowgear/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/Luminousyyh/lowgear/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-2f6b4f"></a>
  <img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-1f211d">
</p>

<p align="center">
  <a href="https://luminousyyh.github.io/lowgear/">项目主页</a> ·
  <a href="docs/architecture.md">架构</a> ·
  <a href="docs/safety.md">安全</a> ·
  <a href="README.md">English</a>
</p>

## [下载 Windows x64 免安装版 ↓](https://github.com/Luminousyyh/lowgear/releases/download/v0.6.0/Lowgear-Windows-x64.zip)

**Windows 10 / 11 · 内置 Python 运行环境 · 无需安装 Git**

[全部下载与 SHA-256 校验值](https://github.com/Luminousyyh/lowgear/releases/tag/v0.6.0) · [排查常见问题](docs/download.md) · [Python 安装包](https://github.com/Luminousyyh/lowgear/releases/download/v0.6.0/lowgear-0.6.0-py3-none-any.whl)

1. 完整解压 ZIP，保留旁边的 `_internal` 目录，双击 **Lowgear.exe**。
2. 点 **离线体验**，再点 **报告**。离线演示会在模拟桌面上新建、填写和保存便签，无需联网或 API Key。
3. 要执行自己的任务，点 **模型**，填写视觉模型 ID、服务地址和需要的密钥。**测试示例** 只发送内置示例图，服务商可能收费。点 **本次使用** 应用配置，退出进程后失效。
4. 先关闭隐私窗口。**预览**会将主屏截图发给模型，只给出建议。**引导**会标记操作位置。**操作**和**独立光标**需要逐步确认。点击**停止**或连按两次 Esc 可请求停止。

### 本地语音与独立光标

1. 打开 **模型 → 使用本机 Qwen2.5**，确认后下载约 1.12 GB 权重。也可以选一个已有的可信 GGUF 文件。
2. 打开 **偏好 → 本地中文**，下载约 42 MB 语音包。选择 Local EN 可以使用英语。语音和任务模型都选本机后，推理无需云端密钥。
3. 点击 **整个主屏**，选择一个窗口保护其他应用的隐私。跨应用任务可明确选择两个窗口，核对浮窗中的顺序。两个窗口中的内容都会参与任务。纯控件模式只读取控件文字，不截取屏幕。
4. 选择 **独立光标 → 实时语音**。试着说“把第一个窗口里的数字复制到第二个窗口”。检查待写入内容，单次确认后再执行。两个窗口都需要提供 Windows 可访问控件。
5. 主动移动鼠标、点击或在其他窗口敲键可以暂停接管。等待确认时允许移动到确认按钮。点**继续**会重新观察。已经发出的动作无法撤回。

[完整说明与可复现实测](docs/private-voice.md) · [语音跨应用验收脚本](tools/voice_acceptance.py)

### 随时唤出的小浮窗

<img src="assets/pocket-zh.png" width="390" alt="Windows 中文浮窗，可选择窗口与输入模式">

按 **Ctrl+Shift+Space** 唤出浮窗，输入任务或按住 **Ctrl+Alt+Space** 说话。核对文字后按回车，在 3 秒倒计时内切到目标应用。运行中可以在原输入框补充要求，尚未执行的旧方案会失效。完整控制台仍可查看详细记录。

**偏好**里可填写会话指令、切换操作节奏和单独配置 OpenAI 语音密钥。云端实时语音会共享麦克风和所选视图。本地语音会把转写文本交给所选任务模型。静音只会停止发送新的音频，点停止结束整场会话。模型与语音服务可能收费。[操作指南与功能边界](docs/panel.md)

当前免安装版未签名，Windows 可能提示未知发布者。请核对发布页的 SHA-256 校验值。若关闭后窗口隐藏，可在系统托盘菜单中重新打开或退出。桌面报告位于 `%LOCALAPPDATA%\Lowgear\runs`，压缩包里的命令行程序为 `lowgear-cli.exe`。

Lowgear 是一个面向 Windows 的小型、可读的桌面智能体。告诉它目标，接入任意支持图像输入的
OpenAI 兼容模型，它会**一次只做一步**：看一张新截图，提出一个点击或按键，等你确认，执行，
然后把发生的事记下来。

它不追求速度：没有后台常驻进程，也没有遥测。使用默认参数时只做干跑；实时模式默认每一步都要
你确认；每一步都会写入本地 trace 和可分享的 HTML 报告。在 Windows 上，你可以从终端运行，也可以
打开原生**控制台**：实时预览模型看到的画面、在窗口内批准/拒绝、一键 STOP、可选语音目标，以及
任意位置**双击 Esc** 紧急停止。

> Lowgear 可以操作主显示器上的应用。执行真实任务前请先读 [安全说明](docs/safety.md)。
> [后台与引导模式](docs/modes.md)、[语音](docs/live.md) 和 [MCP 服务](docs/mcp.md) 有各自的使用条件。

## 使用 Python 安装

适用于已安装 Python 3.11–3.13 和 pipx 的 Windows、macOS 或 Linux 用户。Windows 免安装版可直接跳过这一步。

```bash
pipx install "https://github.com/Luminousyyh/lowgear/releases/download/v0.6.0/lowgear-0.6.0-py3-none-any.whl"
lowgear demo
lowgear doctor
```

`lowgear demo` 在**模拟桌面**里运行确定性的记事本场景：不联网，不移动真实鼠标，也不在键盘上
输入。它会在 `runs/` 下生成 trace、标注截图和自包含的 HTML 报告。用浏览器打开打印出的
`report.html` 即可查看。

打开桌面控制台（需要 Tkinter）：

```bash
lowgear app
```

不想用 pipx 时：

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install "https://github.com/Luminousyyh/lowgear/archive/refs/tags/v0.6.0.zip"
lowgear demo
```

## 操作真实桌面

配置一个支持图像输入的模型，然后直接说目标：

```bash
export LOWGEAR_MODEL="your-vision-model"
export LOWGEAR_API_KEY="..."          # 本地模型服务不需要
lowgear run "打开记事本，输入一条提醒我活动的短句。"
```

这是**干跑（dry run）**：Lowgear 截取屏幕，让模型给出第一步，打印提议，然后停止；不会点击或
输入任何内容。确认提议合理后，加上 `--live`：

```bash
lowgear run "打开记事本，输入一条提醒我活动的短句。" --live
```

实时模式默认 `--confirm all`：每个动作执行前都会显示动作和模型给出的一句话理由，等待你输入
`y`。直接回车、输入 `n`，或在非交互终端中运行，都视为拒绝，并结束本次任务。实时运行中，
在任意位置**双击 Esc**（或在控制台按红色 STOP）会在下一个动作前停止。

<p align="center">
  <img src="assets/control-desk.png" alt="Lowgear 控制台：目标输入、屏幕预览、动作提议与批准/拒绝按钮、STOP 和运行日志。" width="860">
</p>

控制台运行同一套循环，写出同样的 trace 和报告，并增加模型视角预览、窗口内批准、一键 STOP 和
**Speak goal** 语音目标按钮。

**语音目标（可选）** 需要麦克风和可选依赖：

```bash
python -m pip install "lowgear[voice] @ https://github.com/Luminousyyh/lowgear/archive/refs/tags/v0.6.0.zip"
export LOWGEAR_STT_MODEL="whisper-1"     # 或你端点上的本地语音模型
lowgear run --voice --live
```

Lowgear 录制 5 秒（`--voice-seconds`），把 WAV 发到 `{LOWGEAR_BASE_URL}/audio/transcriptions`，
用转写文本作为目标。音频只用于这一次请求，不写入 trace。详见
[docs/providers.md](docs/providers.md#voice-goals)。

<details>
<summary>一次运行大致是这样</summary>

```text
lowgear 0.6.0 · live · model your-vision-model · backend desktop

Step 1: observed 1280x800 screenshot
  propose  click at (42, 18)
           why: Open the Start menu to find Notepad.
  gate     Every live action is confirmed in 'all' mode.
           click(42, 18)
  Execute this step? [y/N] y
  result   [ok] Clicked at (84, 36).

Step 2: observed 1280x800 screenshot
...
```

模型看到的是带 100 像素网格的截图，每次只返回一个 JSON 动作。坐标是这张截图里的像素，
Lowgear 会把它映射回真实屏幕。

</details>

## 安全边界

Lowgear 故意很慢，因为它动的是真实桌面：

- **默认干跑。** 默认的 `lowgear run` 只提议一步。显式指定实时模式后可以执行操作。
- **先确认再动手。** 实时模式默认 `--confirm all`。`--confirm risky` 自动放行普通左键、滚动和
  等待，但输入文字、拖动、右键、带修饰键的快捷键仍需确认；`--confirm none` 必须显式指定。
- **硬拒绝始终生效。** `ctrl+alt+delete` 在任何模式下都会被拒绝；动作坐标不能超出观察截图。
- **有界运行与紧急停止。** 默认最多 15 步（上限 50），单次等待不超过 5 秒，单次输入不超过
  2000 字符；`Ctrl+C` 可中断。实时运行中双击 Esc 或在控制台按 STOP 会在下一动作前停止；这是
  协作式停止，正在进行的模型请求返回后才会退出。
- **记录留在本地且需显式开启。** trace 写在 `runs/`；不加 `--save-screenshots` 不保存截图，
  不加 `--record-text` 会对输入文本脱敏；没有遥测。
- **模型密钥。** 图形窗口使用本次会话输入的密钥。命令行支持环境变量和系统凭据存储，详见[配置说明](docs/auth.md)。

这些措施降低风险，但**不能**让它在存放重要数据的机器上无人值守地运行：点击“删除”按钮和
普通点击看起来一样；屏幕上的文字会发给你配置的模型；Lowgear 不是沙箱。处理敏感内容时请使用
本地模型，并阅读 [docs/safety.md](docs/safety.md)。

## 主要特性

- **一次一步。** 每个决策都基于新截图，每次只返回一个 JSON 动作，不传视频流，不并行执行。
- **任意视觉模型。** 支持 OpenAI、OpenRouter、Ollama、LM Studio、vLLM 等 OpenAI 兼容接口，
  不依赖厂商 SDK。
- **两种观察方式。** 先干跑看提议，再实时运行，每一步都能看到理由并决定是否放行。
- **可读的运行记录。** JSONL trace 加自包含 HTML 报告，包含标注截图、策略判断、审批和结果。
- **核心很小。** 标准库完成 CLI 与 HTTP，Pillow 处理图像，PyAutoGUI 负责输入，pyperclip 负责
  Unicode 文本；每个模块都适合一口气读完。

## 安装

```bash
# 推荐：pipx 安装命令行工具
pipx install "https://github.com/Luminousyyh/lowgear/archive/refs/tags/v0.6.0.zip"

# 或虚拟环境
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install "https://github.com/Luminousyyh/lowgear/archive/refs/tags/v0.6.0.zip"

# 从源码开发
git clone https://github.com/Luminousyyh/lowgear.git
cd lowgear
pip install -e ".[dev]"
pytest
lowgear demo
```

Lowgear 尚未发布到 PyPI；GitHub Releases 会附带构建好的 wheel 和源码包。

## 模型配置

每一步 Lowgear 都会向 `{LOWGEAR_BASE_URL}/chat/completions` 发一次请求，截图以 `image_url`
data URL 的形式放入消息。模型必须支持 OpenAI 的图文混合 content 格式。

| 服务 | `LOWGEAR_BASE_URL` | 说明 |
| --- | --- | --- |
| OpenAI | `https://api.openai.com/v1`（默认） | 设置 `LOWGEAR_API_KEY`，选择支持图像的模型 |
| OpenRouter | `https://openrouter.ai/api/v1` | 设置 `LOWGEAR_API_KEY`，选择支持图像的模型 |
| Ollama | `http://localhost:11434/v1` | 无需 Key；先拉取一个本地视觉模型 |
| LM Studio | `http://localhost:1234/v1` | 无需 Key；启动本地服务并加载视觉模型 |
| vLLM / 其他 | `http://localhost:8000/v1` | 任何实现 OpenAI 风格图文对话的服务 |

```bash
# 本地 Ollama：不联网，屏幕数据不离开本机
export LOWGEAR_BASE_URL="http://localhost:11434/v1"
export LOWGEAR_MODEL="your-local-vision-model"
```

PowerShell 用 `$env:LOWGEAR_MODEL = "..."`。`--model`、`--base-url` 可以覆盖单次运行的环境变量。
更多示例和排错见 [docs/providers.md](docs/providers.md)。

> 你选择的模型会收到截图、目标和最近几步的结果。提示词把屏幕内容当作不可信数据，但提示注入
> 仍是模型风险。屏幕可能包含隐私内容时，优先使用本地模型。

## 命令

```text
lowgear run [GOAL] [--live] [--confirm all|risky|none] [--model NAME] [--base-url URL]
                 [--max-steps N] [--max-width PX] [--out DIR] [--no-hotkey]
                 [--voice] [--voice-seconds S] [--stt-model NAME]
                 [--save-screenshots] [--record-text]
lowgear app [--goal GOAL]
lowgear demo [--out DIR]
lowgear report RUN_DIR [--open]
lowgear doctor
```

| 命令 | 作用 |
| --- | --- |
| `lowgear app` | 打开原生控制台：预览、窗口内批准/拒绝、STOP、语音目标、打开报告 |
| `lowgear demo` | 离线模拟桌面演示：不联网、不需要 API Key、不产生真实输入 |
| `lowgear run GOAL` | 干跑：观察屏幕，请求第一步，打印提议 |
| `lowgear run GOAL --live` | 按 `--confirm` 规则确认后执行；双击 Esc 在下一动作前停止 |
| `lowgear run --voice --live` | 录制简短语音目标并转写后运行，需要 `voice` extra |
| `lowgear report RUN_DIR` | 从 `trace.jsonl` 重建 `report.html` |
| `lowgear doctor` | 检查 Python、GUI/输入依赖、Tkinter、截屏、模型环境变量和输出目录；不会发送输入 |

```bash
# 只看提议，不执行
lowgear run "总结当前浏览器标签页" --model your-vision-model

# 普通点击自动放行，输入和快捷键仍需确认
lowgear run "把 report.txt 重命名为 notes.txt" --live --confirm risky

# 明确关闭确认，并限制步数
lowgear run "关闭计算器" --live --confirm none --max-steps 6

# 调试时保留截图和输入文本
lowgear run "..." --live --save-screenshots --record-text
```

退出码：`0` 完成或仅提议，`1` 错误，`2` 在审批处拒绝，`3` 达到步数上限，`130` 被中断。

## 工作原理

1. **观察**：`ImageGrab` 截取主屏，缩放到 1280 像素宽，画上 100 像素坐标网格，编码成 JPEG。
2. **规划**：把截图、目标、最近几步结果发给模型；回复必须是一个 JSON 动作，可选
   `click`、`double_click`、`right_click`、`drag`、`scroll`、`type`、`key`、`wait`、`finish`。
3. **把关**：对照截图尺寸校验动作，再交给策略判断；需要时进入确认，非交互终端按拒绝处理。
4. **执行**：把截图坐标映射为屏幕坐标，调用 PyAutoGUI；输入文本通过剪贴板粘贴，随后恢复原剪贴板。
5. **记录**：把观察、提议、策略、确认、结果写入 `trace.jsonl`；结束时生成自包含的 `report.html`。

`loop.py` 负责有界状态机，`policy.py` 负责审批规则，`providers/` 与 `backends/` 是可替换的
接口。详见 [docs/architecture.md](docs/architecture.md) 和 [docs/extending.md](docs/extending.md)。

## 数据与隐私

离线演示只使用生成的画面。Test sample 会把示例图发给所选模型。真实任务的 Dry run 和 Go live 都会发送当前屏幕、目标和最近的操作结果。语音功能可能向服务商发送麦克风音频、文字和画面，详见[语音说明](docs/live.md)。

运行报告和记录保存在本机。分享前检查目标、回复、截图和文字中是否有敏感信息。

## 平台支持

| 平台 | v0.4 状态 | 说明 |
| --- | --- | --- |
| Windows 10/11 | 已验证 | 主要目标；仅主显示器 |
| macOS | Python 离线演示纳入 CI | 需要辅助功能与屏幕录制权限 |
| Linux | Python 离线演示纳入 CI | 预期 X11；Wayland 下输入和截屏可能受限 |

支持 Python 3.11、3.12、3.13。测试套件使用模拟后端和假截屏，从不移动真实鼠标或键盘。

## 已知限制

- 只支持主显示器。真实任务可能将屏幕中的敏感内容发给模型。
- Windows 后台模式依赖目标应用提供 UI Automation 接口。语音服务需要单独配置。
- 图形窗口内输入的模型配置只用于当前进程的视觉规划，不会改动环境变量或命令行配置。
- STOP 是协作式停止。已经发出的模型请求可能需要等到返回后才能退出。
- 可以用报告检查过程。尚不支持确定性重放。

## 贡献与许可

欢迎 issue 和 pull request。优先考虑小而可测试的改动：provider 适配、策略规则、带脱敏 trace 的
bug 报告或更清楚的错误信息。请先读 [CONTRIBUTING.md](CONTRIBUTING.md)；测试不得产生真实鼠标
键盘输入。安全问题请按 [SECURITY.md](SECURITY.md) 私下报告。

[MIT](LICENSE) © 2026 Yao Yuhao。Lowgear 为独立实现，不包含 OpenAI Skydive、Freefall 或其他
桌面智能体的代码。

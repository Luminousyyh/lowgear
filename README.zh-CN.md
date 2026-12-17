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

Lowgear 是一个面向 Windows 的小型、可读的桌面智能体。告诉它目标，接入任意支持图像输入的
OpenAI 兼容模型，它会**一次只做一步**：看一张新截图，提出一个点击或按键，等你确认，执行，
然后把发生的事记下来。

它不追求速度：没有实时视频流，没有后台常驻进程，也没有遥测。不加 `--live` 就只做干跑；
实时模式默认每一步都要你确认；每一步都会写入本地 trace 和可分享的 HTML 报告。

> **v0.1 范围。** Lowgear 是命令行工具，不是沙箱；在 Windows 10/11 上验证，只控制主显示器，
> 通过 OpenAI 兼容的 `/chat/completions` 接口调用模型。让它执行真实任务前，请先读
> [安全说明](docs/safety.md)（英文）。

## 30 秒上手

需要 Python 3.11+ 和 Windows 10/11。演示不需要 API Key：

```bash
pipx install "git+https://github.com/Luminousyyh/lowgear.git"
lowgear demo
lowgear doctor
```

`lowgear demo` 在**模拟桌面**里运行确定性的记事本场景：不联网，不移动真实鼠标，也不在键盘上
输入。它会在 `runs/` 下生成 trace、标注截图和自包含的 HTML 报告。用浏览器打开打印出的
`report.html` 即可查看。

不想用 pipx 时：

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install "git+https://github.com/Luminousyyh/lowgear.git"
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
`y`。直接回车、输入 `n`，或在非交互终端中运行，都视为拒绝，并结束本次任务。

<details>
<summary>一次运行大致是这样</summary>

```text
lowgear 0.1.0 · live · model your-vision-model · backend desktop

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

- **默认干跑。** 不加 `--live` 的 `lowgear run` 只提议一步，不执行。
- **先确认再动手。** 实时模式默认 `--confirm all`。`--confirm risky` 自动放行普通左键、滚动和
  等待，但输入文字、拖动、右键、带修饰键的快捷键仍需确认；`--confirm none` 必须显式指定。
- **硬拒绝始终生效。** `ctrl+alt+delete` 在任何模式下都会被拒绝；动作坐标不能超出观察截图。
- **有界运行。** 默认最多 15 步（上限 50），单次等待不超过 5 秒，单次输入不超过 2000 字符；
  `Ctrl+C` 会中止后续步骤。
- **记录留在本地且需显式开启。** trace 写在 `runs/`；不加 `--save-screenshots` 不保存截图，
  不加 `--record-text` 会对输入文本脱敏；没有遥测。
- **密钥不进入参数。** API Key 只从 `LOWGEAR_API_KEY` 读取，不提供命令行参数，并会从模型错误
  信息中移除。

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
pipx install "git+https://github.com/Luminousyyh/lowgear.git"

# 或虚拟环境
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install "git+https://github.com/Luminousyyh/lowgear.git"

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
lowgear run GOAL [--live] [--confirm all|risky|none] [--model NAME] [--base-url URL]
                 [--max-steps N] [--max-width PX] [--out DIR]
                 [--save-screenshots] [--record-text]
lowgear demo [--out DIR]
lowgear report RUN_DIR [--open]
lowgear doctor
```

| 命令 | 作用 |
| --- | --- |
| `lowgear demo` | 离线模拟桌面演示：不联网、不需要 API Key、不产生真实输入 |
| `lowgear run GOAL` | 干跑：观察屏幕，请求第一步，打印提议 |
| `lowgear run GOAL --live` | 按 `--confirm` 规则确认后执行 |
| `lowgear report RUN_DIR` | 从 `trace.jsonl` 重建 `report.html` |
| `lowgear doctor` | 检查 Python、依赖、截屏、模型环境变量和输出目录；不会发送输入 |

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

## 哪些数据会离开电脑

- **每一步发给模型端点**：带网格的截图、目标、步数、光标位置、最近最多四步的结果摘要。
- **不会发送**：剪贴板内容、文件、环境变量、API Key（只作为 `Authorization` 头发给你配置的端点）、
  遥测。
- **只存在本地 `runs/`**：trace 事件；截图和输入文本必须用参数显式开启保存。报告是单文件 HTML，
  不加载外部网络资源。

Lowgear 不会识别密码框。密码管理器、网银页面或私密文档出现在屏幕上时，下一张截图就可能包含
它们。请先用干跑、本地模型，或避免让这些窗口出现在任务里。

## 与 Skydive、Freefall 的定位差异

| | OpenAI Skydive | Freefall | Lowgear |
| --- | --- | --- | --- |
| 形态 | ChatGPT 中的托管桌面智能体 | 开源 macOS 语音 + 屏幕应用 | 开源、Windows 优先的 CLI |
| 交互 | 连续屏幕与语音 | 流式屏幕、语音、菜单栏应用 | 一张截图、一个动作、一次确认 |
| 模型 | OpenAI | 多家模型与本地模型 | 任意 OpenAI 兼容视觉端点 |
| 适合 | macOS 上的免手操作与速度 | 完整的 macOS 桌面助手体验 | 可审计的单步自动化与实验 |

如果你今天就需要成熟的 macOS 语音桌面助手，Freefall 很合适；Lowgear 探索同一方向的另一端：
一个能读懂、能测试、每一步都能由你放行的小循环。其他项目情况会变化，请以各自仓库为准。

## 平台支持

| 平台 | v0.1 状态 | 说明 |
| --- | --- | --- |
| Windows 10/11 | 已验证 | 主要目标；仅主显示器 |
| macOS | 代码路径存在，未验证 | 需要辅助功能与屏幕录制权限 |
| Linux | 代码路径存在，未验证 | 预期 X11；Wayland 下输入和截屏可能受限 |

支持 Python 3.11、3.12、3.13。测试套件使用模拟后端和假截屏，从不移动真实鼠标或键盘。

## 已知限制与路线图

- 仅主显示器，不支持多显示器
- 没有语音、连续流、后台模式或托盘应用
- 没有密码框识别或安全输入排除
- 只有 OpenAI 兼容视觉对话这一种规划接口，没有原生 Anthropic/Gemini 适配
- 没有重放引擎；报告用于查看，不是确定性重执行
- 确认需要终端；拒绝后直接结束，不会自动请求替代动作

路线图：全局紧急热键与暂停控件、策略文件、确定性回放与步骤对比、多显示器、macOS/Linux 验证、
可选的辅助功能树观察、更多 provider/backend 示例。欢迎在 issue 里说明你的使用场景和优先级。

## 贡献与许可

欢迎 issue 和 pull request。优先考虑小而可测试的改动：provider 适配、策略规则、带脱敏 trace 的
bug 报告或更清楚的错误信息。请先读 [CONTRIBUTING.md](CONTRIBUTING.md)；测试不得产生真实鼠标
键盘输入。安全问题请按 [SECURITY.md](SECURITY.md) 私下报告。

[MIT](LICENSE) © 2026 Yao Yuhao。Lowgear 为独立实现，不包含 OpenAI Skydive、Freefall 或其他
桌面智能体的代码。

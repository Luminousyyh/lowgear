"""Build a self-contained HTML report from a run directory."""

from __future__ import annotations

import base64
import html
import json
from pathlib import Path
from typing import Any

from . import __version__
from .errors import TraceError
from .trace import read_trace

_STATUS_LABELS = {
    "finished": "goal finished",
    "planned": "dry run",
    "declined": "awaiting your call",
    "max_steps": "step limit reached",
    "error": "error",
    "interrupted": "interrupted",
}


def _screenshot_data_uri(run_dir: Path, relative: str) -> str | None:
    candidate = (run_dir / relative).resolve()
    try:
        candidate.relative_to(run_dir.resolve())
    except ValueError:
        return None
    if not candidate.is_file():
        return None
    try:
        raw = candidate.read_bytes()
    except OSError:
        return None
    return "data:image/jpeg;base64," + base64.b64encode(raw).decode("ascii")


def build_report_data(events: list[dict[str, Any]], run_dir: Path) -> dict[str, Any]:
    meta: dict[str, Any] = {}
    end: dict[str, Any] = {}
    steps: dict[int, dict[str, Any]] = {}

    def step_bucket(number: int) -> dict[str, Any]:
        return steps.setdefault(number, {"step": number})

    for event in events:
        kind = event.get("type")
        if kind == "run_start":
            meta = {key: value for key, value in event.items() if key not in {"type", "at"}}
        elif kind == "run_end":
            end = {key: value for key, value in event.items() if key not in {"type", "at"}}
        elif kind == "error" and "step" not in event:
            end["error"] = event.get("message")
        elif "step" in event:
            number = event["step"]
            if not isinstance(number, int):
                continue
            bucket = step_bucket(number)
            if kind == "observation":
                shot = event.get("screenshot")
                bucket["observation"] = {
                    "image_width": event.get("image_width"),
                    "image_height": event.get("image_height"),
                    "screen_width": event.get("screen_width"),
                    "screen_height": event.get("screen_height"),
                    "cursor": event.get("cursor"),
                    "has_screenshot": bool(shot),
                }
                if isinstance(shot, str):
                    uri = _screenshot_data_uri(run_dir, shot)
                    if uri:
                        bucket["screenshot"] = uri
            elif kind == "action":
                bucket["action"] = event.get("action")
                bucket["policy"] = event.get("policy")
            elif kind == "confirmation":
                bucket["confirmation"] = {"approved": bool(event.get("approved"))}
            elif kind == "result":
                bucket["result"] = {"ok": bool(event.get("ok")), "output": event.get("output", "")}
            elif kind == "error":
                bucket["error"] = event.get("message", "Unknown error")

    ordered = [steps[key] for key in sorted(steps)]
    return {"meta": meta, "steps": ordered, "end": end, "version": __version__}


_REPORT_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<title>__PAGE_TITLE__</title>
<style>
:root{
  --paper:#f3eee3; --card:#fbf8f1; --ink:#1f211d; --muted:#6e675b; --line:#d8cebc;
  --amber:#b96b1c; --amber-soft:#f3e2c9; --green:#2f6b4f; --green-soft:#dfecdf;
  --red:#9e4034; --red-soft:#f2dcd7; --blue:#3d5a70; --blue-soft:#dde7ee;
  --display:"Iowan Old Style","Palatino Linotype",Palatino,Georgia,serif;
  --sans:ui-sans-serif,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
  --mono:ui-monospace,"SFMono-Regular","Cascadia Mono",Consolas,"Liberation Mono",monospace;
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--paper);color:var(--ink);font-family:var(--sans);font-size:15px;line-height:1.55;-webkit-font-smoothing:antialiased}
a{color:inherit}
.top{background:var(--ink);color:#f4eee1;padding:16px 0}
.wrap{width:min(1180px,calc(100% - 40px));margin:0 auto}
.top .wrap{display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap}
.brand{display:flex;align-items:center;gap:10px;text-decoration:none;font-weight:700;letter-spacing:-.01em}
.brand svg{width:26px;height:26px;flex:none}
.brand small{font-weight:500;letter-spacing:.1em;text-transform:uppercase;font-size:10px;color:#bfb6a5;border-left:1px solid #4a4a40;padding-left:10px;margin-left:2px}
.top-link{color:#d8cfbd;text-decoration:none;font-size:13px;border-bottom:1px solid transparent}
.top-link:hover{color:#fff;border-color:currentColor}
.summary{padding:34px 0 10px}
.eyebrow{font-family:var(--mono);font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);margin:0 0 10px}
h1{font-family:var(--display);font-weight:600;font-size:clamp(28px,4.2vw,44px);line-height:1.1;letter-spacing:-.02em;margin:0 0 18px;overflow-wrap:anywhere}
.meta-row{display:flex;flex-wrap:wrap;gap:8px 10px;align-items:center}
.badge{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--line);background:var(--card);border-radius:999px;padding:4px 11px;font-size:12px;color:var(--muted);white-space:nowrap}
.badge b{color:var(--ink);font-weight:600}
.badge.status{font-weight:650;border-color:transparent}
.status.s-finished{background:var(--green-soft);color:var(--green)}
.status.s-planned{background:var(--blue-soft);color:var(--blue)}
.status.s-error,.status.s-interrupted{background:var(--red-soft);color:var(--red)}
.status.s-declined,.status.s-max_steps{background:var(--amber-soft);color:#8a4d10}
.layout{display:grid;grid-template-columns:286px minmax(0,1fr);gap:22px;align-items:start;padding:20px 0 56px}
.timeline,.detail{background:var(--card);border:1px solid var(--line);border-radius:16px}
.timeline{padding:12px;position:sticky;top:16px}
.timeline-head{font-family:var(--mono);font-size:10px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);padding:6px 10px 8px}
.steps{display:flex;flex-direction:column;gap:4px}
.step-btn{display:flex;align-items:center;gap:10px;width:100%;border:0;background:transparent;border-radius:10px;padding:9px 10px;text-align:left;color:var(--ink);font:inherit;cursor:pointer}
.step-btn:hover{background:#f1eadc}
.step-btn[aria-current="true"]{background:var(--ink);color:#f8f2e6}
.step-btn .num{font-family:var(--mono);font-size:11px;color:var(--muted);min-width:22px}
.step-btn[aria-current="true"] .num{color:#c9bfae}
.step-btn .name{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:550}
.step-btn .dot{width:8px;height:8px;border-radius:50%;flex:none;background:var(--line)}
.dot.allow{background:var(--green)}
.dot.confirm{background:var(--amber)}
.dot.deny{background:var(--red)}
.dot.neutral{background:#9b9487}
.step-btn.summary-btn{margin-top:6px;border-top:1px solid var(--line);border-radius:0 0 10px 10px;padding-top:12px}
.detail{min-height:520px;overflow:hidden}
.detail-pad{padding:24px 26px 28px}
.detail-head{display:flex;align-items:flex-start;justify-content:space-between;gap:14px;flex-wrap:wrap;margin-bottom:16px}
.detail-head h2{font-family:var(--display);font-size:clamp(24px,3vw,32px);font-weight:600;letter-spacing:-.015em;line-height:1.15;margin:0}
.chip{display:inline-flex;align-items:center;gap:6px;padding:4px 10px;border-radius:999px;font-size:12px;font-weight:600;white-space:nowrap}
.chip.allow{background:var(--green-soft);color:var(--green)}
.chip.confirm{background:var(--amber-soft);color:#8a4d10}
.chip.deny{background:var(--red-soft);color:var(--red)}
.chip.neutral{background:#eae4d8;color:var(--muted)}
.chip.warn{background:var(--amber-soft);color:#8a4d10}
.shot{margin:0 0 20px;border:1px solid var(--line);border-radius:12px;overflow:hidden;background:#ece5d8}
.shot img{display:block;width:100%;height:auto}
.shot figcaption{padding:8px 12px;font-size:12px;color:var(--muted);border-top:1px solid var(--line);background:var(--card)}
.shot-empty{border:1px dashed var(--line);border-radius:12px;padding:22px;color:var(--muted);font-size:13px;margin-bottom:20px;background:#f8f3e9}
.grid-two{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:18px}
.panel{border-top:1px solid var(--line);padding-top:14px;min-width:0}
.panel h3{font-family:var(--mono);font-size:10px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);margin:0 0 8px;font-weight:650}
.panel p{margin:0 0 8px;overflow-wrap:anywhere}
pre{margin:0;background:#f0e9db;border:1px solid #e2d8c6;border-radius:10px;padding:12px 14px;font-family:var(--mono);font-size:12.5px;line-height:1.55;overflow-x:auto;white-space:pre-wrap;overflow-wrap:anywhere}
.result-ok{color:var(--green)}
.result-bad{color:var(--red)}
.note{font-size:12.5px;color:var(--muted);margin-top:10px}
.end-card{padding:8px 0 4px}
.end-summary{font-family:var(--display);font-size:23px;line-height:1.3;margin:0 0 18px;overflow-wrap:anywhere}
.stats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:18px 0}
.stat{border:1px solid var(--line);border-radius:12px;padding:12px 14px;background:#f8f3e9;min-width:0}
.stat span{display:block;font-family:var(--mono);font-size:10px;letter-spacing:.1em;text-transform:uppercase;color:var(--muted);margin-bottom:3px}
.stat b{font-size:15px;font-weight:600;overflow-wrap:anywhere}
.end-error{background:var(--red-soft);color:var(--red);border-radius:12px;padding:12px 14px;margin:0 0 16px;overflow-wrap:anywhere}
footer{border-top:1px solid var(--line);padding:18px 0 34px;color:var(--muted);font-size:12px}
footer .wrap{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap}
footer code{font-family:var(--mono);font-size:11px}
noscript{display:block;padding:20px;background:#fff3d8;border-bottom:1px solid var(--line)}
@media (max-width:860px){
  .layout{grid-template-columns:1fr}
  .timeline{position:static;overflow-x:auto}
  .steps{flex-direction:row;flex-wrap:nowrap}
  .step-btn{width:auto;flex:none}
  .step-btn.summary-btn{margin-top:0;border-top:0;border-left:1px solid var(--line);border-radius:0 10px 10px 0;padding-top:9px}
  .grid-two{grid-template-columns:1fr}
  .stats{grid-template-columns:1fr}
}
@media (max-width:560px){
  .wrap{width:calc(100% - 28px)}
  .detail-pad{padding:18px 16px 22px}
}
@media print{
  body{background:#fff}
  .top-link,.timeline{display:none}
  .layout{display:block}
  .detail{border:0}
  .detail-pad{padding:0}
}
</style>
</head>
<body>
<header class="top">
  <div class="wrap">
    <a class="brand" href="https://luminousyyh.github.io/lowgear/">
      <svg viewBox="0 0 32 32" aria-hidden="true"><rect x="2" y="2" width="28" height="28" rx="7" fill="#f4eee1"/><path d="M9 22V10h2.4v9.9H17V22H9zm10.5-12H22v2.2h-2.5V10zm0 4.9H22v2.2h-2.5v-2.2zm0 4.9H22V22h-2.5v-2.2z" fill="#1f211d"/><circle cx="21.8" cy="11.2" r="1.5" fill="#b96b1c"/></svg>
      lowgear <small>run report</small>
    </a>
    <a class="top-link" href="https://github.com/Luminousyyh/lowgear">source ↗</a>
  </div>
</header>
<noscript>This report is interactive with JavaScript enabled. The raw record is the <code>trace.jsonl</code> file next to this page.</noscript>
<main class="wrap">
  <section class="summary" aria-labelledby="report-title">
    <p class="eyebrow" id="report-kicker">Run report</p>
    <h1 id="report-title">Loading run…</h1>
    <div class="meta-row" id="meta-row"></div>
  </section>
  <div class="layout">
    <nav class="timeline" aria-label="Run steps">
      <div class="timeline-head">Timeline</div>
      <div class="steps" id="steps"></div>
    </nav>
    <section class="detail" id="detail" aria-live="polite"></section>
  </div>
</main>
<footer>
  <div class="wrap">
    <span>Generated locally by Lowgear __VERSION__ · no network requests</span>
    <code>trace.jsonl</code>
  </div>
</footer>
<script id="report-data" type="application/json">__REPORT_DATA__</script>
<script>
(function(){
  "use strict";
  var data = JSON.parse(document.getElementById("report-data").textContent);
  var meta = data.meta || {};
  var end = data.end || {};
  var steps = data.steps || [];
  var STATUS = {finished:"goal finished", planned:"dry run", declined:"awaiting your call", max_steps:"step limit reached", error:"error", interrupted:"interrupted"};
  var VERBS = {click:"Click", double_click:"Double-click", right_click:"Right-click", drag:"Drag", scroll:"Scroll", type:"Type", key:"Press", wait:"Wait", finish:"Finish"};

  function $(id){ return document.getElementById(id); }
  function el(tag, cls, text){
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }
  function actionTitle(action){
    if (!action) return "Observation";
    var verb = VERBS[action.action] || action.action || "Action";
    if (action.x !== undefined && action.y !== undefined) return verb + " at " + action.x + ", " + action.y;
    if (action.keys) return verb + " " + action.keys;
    if (action.action === "type") return "Type " + (action.text_redacted ? "text (redacted)" : "text");
    if (action.action === "finish") return "Finish run";
    return verb;
  }
  function gateInfo(step){
    if (!step.action) return {cls:"neutral", label:"no action"};
    var d = step.policy && step.policy.decision;
    if (d === "deny") return {cls:"deny", label:"blocked by policy"};
    if (meta.mode === "dry-run") return {cls:"neutral", label:"not executed · dry run"};
    if (step.confirmation) return step.confirmation.approved ? {cls:"confirm", label:"approved by you"} : {cls:"deny", label:"declined by you"};
    if (d === "confirm") return {cls:"deny", label:"not approved"};
    if (step.result && step.result.ok === false) return {cls:"warn", label:"ran · failed"};
    return {cls:"allow", label:"auto-approved"};
  }
  function addMeta(label, value){
    if (value === undefined || value === null || value === "") return;
    var badge = el("span", "badge");
    badge.appendChild(el("b", "", label));
    badge.appendChild(document.createTextNode(" " + value));
    $("meta-row").appendChild(badge);
  }

  // Header
  var title = meta.goal || "Untitled run";
  $("report-title").textContent = title;
  document.title = "Lowgear report · " + title;
  var status = end.status || "error";
  var statusEl = el("span", "badge status s-" + status, STATUS[status] || status);
  $("meta-row").appendChild(statusEl);
  addMeta("mode", meta.mode === "live" ? "live" : "dry run");
  if (meta.confirm) addMeta("confirmation", meta.confirm);
  if (end.steps !== undefined) addMeta("steps", end.steps);
  if (meta.model) addMeta("model", meta.model);
  if (meta.provider) addMeta("provider", meta.provider);
  if (meta.backend) addMeta("backend", meta.backend);
  if (meta.platform) addMeta("platform", meta.platform);

  // Timeline
  var nav = $("steps");
  var current = 0;
  function makeNavButton(label, name, dotClass, index, extraClass){
    var btn = el("button", "step-btn" + (extraClass ? " " + extraClass : ""));
    btn.type = "button";
    btn.appendChild(el("span", "num", label));
    btn.appendChild(el("span", "name", name));
    btn.appendChild(el("span", "dot " + dotClass));
    btn.addEventListener("click", function(){ select(index); });
    nav.appendChild(btn);
    return btn;
  }
  var stepButtons = steps.map(function(step, index){
    var gate = gateInfo(step);
    return makeNavButton(String(step.step).padStart(2, "0"), actionTitle(step.action), gate.cls, index, "");
  });
  var endButton = makeNavButton("■", "Summary", status === "finished" ? "allow" : (status === "planned" ? "neutral" : "deny"), steps.length, "summary-btn");

  function clearNode(node){ while (node.firstChild) node.removeChild(node.firstChild); }
  function section(titleText, text, cls){
    var panel = el("div", "panel");
    panel.appendChild(el("h3", "", titleText));
    panel.appendChild(el("p", cls || "", text));
    return panel;
  }

  function renderStep(index){
    var step = steps[index];
    var detail = $("detail");
    clearNode(detail);
    var pad = el("div", "detail-pad");
    var head = el("div", "detail-head");
    head.appendChild(el("h2", "", "Step " + step.step + " · " + actionTitle(step.action)));
    var gate = gateInfo(step);
    head.appendChild(el("span", "chip " + gate.cls, gate.label));
    pad.appendChild(head);

    if (step.screenshot) {
      var fig = el("figure", "shot");
      var img = el("img");
      img.src = step.screenshot;
      img.alt = "Annotated screenshot before step " + step.step;
      fig.appendChild(img);
      var cap = "The model's view before step " + step.step;
      if (step.observation) cap += " · " + step.observation.image_width + " × " + step.observation.image_height + " px";
      fig.appendChild(el("figcaption", "", cap));
      pad.appendChild(fig);
    } else if (step.observation) {
      var note = "Screenshots are not stored for this run. Re-run with --save-screenshots to keep them.";
      if (step.observation.screen_width) note += " Observed screen: " + step.observation.screen_width + " × " + step.observation.screen_height + " px.";
      pad.appendChild(el("div", "shot-empty", note));
    }

    if (step.error) {
      pad.appendChild(el("div", "end-error", step.error));
    }

    if (step.action) {
      var grid = el("div", "grid-two");
      var proposed = el("div", "panel");
      proposed.appendChild(el("h3", "", "Proposed"));
      proposed.appendChild(el("pre", "", JSON.stringify(step.action, null, 2)));
      grid.appendChild(proposed);

      var gateCol = el("div", "panel");
      gateCol.appendChild(el("h3", "", "Gate"));
      if (step.action.reason) gateCol.appendChild(el("p", "", "Why: " + step.action.reason));
      if (step.policy) gateCol.appendChild(el("p", "", "Policy: " + step.policy.reason));
      if (step.confirmation) gateCol.appendChild(el("p", "", step.confirmation.approved ? "You approved this action." : "You declined this action."));
      if (meta.mode === "dry-run") gateCol.appendChild(el("p", "note", "Dry run: this action was proposed, not executed."));
      grid.appendChild(gateCol);
      pad.appendChild(grid);
    }

    if (step.result) {
      var result = el("div", "panel");
      result.appendChild(el("h3", "", step.result.ok ? "Result" : "Result · failed"));
      result.appendChild(el("p", step.result.ok ? "result-ok" : "result-bad", step.result.output));
      pad.appendChild(result);
    } else if (step.action && meta.mode !== "dry-run" && !(step.confirmation && step.confirmation.approved === false)) {
      pad.appendChild(el("p", "note", "No result was recorded for this step."));
    }

    detail.appendChild(pad);
  }

  function renderEnd(){
    var detail = $("detail");
    clearNode(detail);
    var pad = el("div", "detail-pad end-card");
    var head = el("div", "detail-head");
    head.appendChild(el("h2", "", "Summary"));
    head.appendChild(el("span", "badge status s-" + status, STATUS[status] || status));
    pad.appendChild(head);
    if (end.error) pad.appendChild(el("div", "end-error", end.error));
    pad.appendChild(el("p", "end-summary", end.summary || "No summary was recorded."));
    var stats = el("div", "stats");
    function stat(label, value){
      var box = el("div", "stat");
      box.appendChild(el("span", "", label));
      box.appendChild(el("b", "", value === undefined || value === null ? "—" : value));
      stats.appendChild(box);
    }
    stat("steps", end.steps);
    stat("mode", meta.mode === "live" ? "live" : "dry run");
    stat("confirmation", meta.confirm || "—");
    stat("model", meta.model || "—");
    stat("provider", meta.provider || "—");
    stat("backend", meta.backend || "—");
    pad.appendChild(stats);
    if (meta.record_text === false) pad.appendChild(el("p", "note", "Typed text was redacted in this trace. Screenshots are stored only when --save-screenshots is set."));
    detail.appendChild(pad);
  }

  function select(index){
    current = Math.max(0, Math.min(steps.length, index));
    stepButtons.forEach(function(btn, i){ btn.setAttribute("aria-current", i === current ? "true" : "false"); });
    endButton.setAttribute("aria-current", current === steps.length ? "true" : "false");
    if (current === steps.length) renderEnd(); else renderStep(current);
  }

  document.addEventListener("keydown", function(event){
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp" && event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    var tag = (event.target && event.target.tagName) || "";
    if (tag === "INPUT" || tag === "TEXTAREA") return;
    if (event.key === "ArrowDown" || event.key === "ArrowRight") { select(current + 1); event.preventDefault(); }
    if (event.key === "ArrowUp" || event.key === "ArrowLeft") { select(current - 1); event.preventDefault(); }
  });

  select(steps.length ? 0 : steps.length);
})();
</script>
</body>
</html>
"""


def render_report(events: list[dict[str, Any]], run_dir: Path, page_title: str | None = None) -> str:
    data = build_report_data(events, run_dir)
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    goal = str(data["meta"].get("goal") or "Run report")
    title = page_title or f"Lowgear report · {goal[:80]}"
    return (
        _REPORT_TEMPLATE.replace("__PAGE_TITLE__", html.escape(title))
        .replace("__REPORT_DATA__", payload)
        .replace("__VERSION__", html.escape(__version__))
    )


def write_report(run_dir: str | Path) -> Path:
    directory = Path(run_dir)
    events = read_trace(directory)
    if not directory.is_dir():
        directory = directory.parent
    output = directory / "report.html"
    try:
        output.write_text(render_report(events, directory), encoding="utf-8", newline="\n")
    except OSError as exc:
        raise TraceError(f"Could not write report to {output}: {exc}") from exc
    return output

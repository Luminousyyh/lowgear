"""A tiny simulated desktop used by ``lowgear demo`` and the test suite.

It is a real backend implementation over a drawn note-taking window. Clicks
land on real hitboxes and typing changes real state, but nothing leaves this
process and no operating-system input is generated.
"""

from __future__ import annotations

import time

from PIL import Image, ImageDraw

from ..actions import Action
from ..fonts import load_font
from .base import Backend, Capture, Geometry

WIDTH, HEIGHT = 1280, 800

NEW_NOTE = (136, 188, 328, 236)
SAVE_NOTE = (1012, 664, 1136, 712)

INK = (31, 33, 29)
PAPER = (251, 248, 242)
SIDEBAR = (243, 237, 226)
DESK = (232, 224, 210)
MUTED = (117, 111, 99)
AMBER = (196, 120, 34)
GREEN = (52, 112, 80)
LINE = (213, 203, 185)


def _inside(box: tuple[int, int, int, int], x: int, y: int) -> bool:
    return box[0] <= x <= box[2] and box[1] <= y <= box[3]


def _wrap(text: str, font, max_width: int) -> list[str]:
    lines: list[str] = []
    for paragraph in text.splitlines() or [""]:
        current = ""
        for word in paragraph.split(" "):
            candidate = f"{current} {word}".strip()
            if font.getlength(candidate) <= max_width or not current:
                current = candidate
            else:
                lines.append(current)
                current = word
        lines.append(current)
    return lines or [""]


def render(state: dict, size: tuple[int, int] = (WIDTH, HEIGHT)) -> Image.Image:
    """Draw the simulated desktop for the current state."""
    image = Image.new("RGB", size, DESK)
    draw = ImageDraw.Draw(image)
    dot = (222, 213, 198)
    for yy in range(18, size[1], 36):
        for xx in range(18, size[0], 36):
            draw.ellipse((xx, yy, xx + 2, yy + 2), fill=dot)

    # Top system bar
    draw.rectangle((0, 0, size[0], 44), fill=INK)
    draw.rounded_rectangle((24, 16, 36, 28), radius=3, fill=AMBER)
    draw.text((48, 14), "LOWGEAR  /  DEMO DESKTOP", font=load_font(13, True), fill=(244, 237, 224))
    label = "primary display  ·  1280 × 800"
    font = load_font(13)
    draw.text((size[0] - 28 - font.getlength(label), 14), label, font=font, fill=(190, 184, 170))

    # Window shadow and frame
    draw.rounded_rectangle((120, 82, 1176, 752), radius=18, fill=(204, 194, 177))
    draw.rounded_rectangle((112, 70, 1168, 740), radius=18, fill=PAPER, outline=LINE, width=2)

    # Title bar
    draw.rounded_rectangle((113, 71, 1167, 122), radius=16, fill=(243, 237, 226))
    draw.rectangle((113, 108, 1167, 122), fill=(243, 237, 226))
    draw.line((113, 122, 1167, 122), fill=LINE, width=1)
    for i, color in enumerate(((200, 104, 88), (212, 163, 82), (104, 150, 111))):
        cx = 138 + i * 22
        draw.ellipse((cx - 6, 90, cx + 6, 102), fill=color)
    title = "Notes"
    title_font = load_font(17, True)
    draw.text(((size[0] - title_font.getlength(title)) / 2, 86), title, font=title_font, fill=INK)

    # Sidebar
    draw.rectangle((113, 123, 360, 739), fill=SIDEBAR)
    draw.line((360, 123, 360, 739), fill=LINE, width=1)
    draw.text((142, 148), "Notes", font=load_font(27, True), fill=INK)

    new_note_hover = state.get("open") and not state.get("text") and not state.get("saved")
    draw.rounded_rectangle(NEW_NOTE, radius=10, fill=INK if not new_note_hover else (52, 55, 48))
    plus = "+" if not new_note_hover else "•"
    draw.text((NEW_NOTE[0] + 20, NEW_NOTE[1] + 11), f"{plus}  New note", font=load_font(17, True), fill=PAPER)

    for index, name in enumerate(("All notes", "Drafts", "Saved")):
        y = 274 + index * 42
        selected = state.get("open") and index == 0
        if selected:
            draw.rounded_rectangle((128, y - 8, 344, y + 26), radius=8, fill=(231, 220, 202))
        draw.ellipse((142, y + 6, 148, y + 12), fill=AMBER if selected else MUTED)
        draw.text((160, y), name, font=load_font(16, selected), fill=INK if selected else (83, 80, 72))

    draw.line((136, 664, 336, 664), fill=LINE, width=1)
    draw.text((140, 684), "Nothing here leaves the demo.", font=load_font(12), fill=MUTED)

    # Main pane
    if not state.get("open"):
        cx, cy = 764, 330
        draw.ellipse((cx - 70, cy - 70, cx + 70, cy + 70), fill=(240, 232, 218))
        draw.rounded_rectangle((cx - 34, cy - 42, cx + 34, cy + 42), radius=8, fill=PAPER, outline=LINE, width=2)
        for offset in (-18, 0, 18):
            draw.line((cx - 18, cy + offset, cx + 18, cy + offset), fill=(205, 194, 176), width=3)
        heading = "Nothing open"
        heading_font = load_font(28, True)
        draw.text(((992 - heading_font.getlength(heading)) / 2, 438), heading, font=heading_font, fill=INK)
        sub = "Press New note to begin the demo."
        sub_font = load_font(16)
        draw.text(((992 - sub_font.getlength(sub)) / 2, 480), sub, font=sub_font, fill=MUTED)
    else:
        draw.text((398, 148), "Untitled note", font=load_font(27, True), fill=INK)
        status = "Saved" if state.get("saved") else "Draft"
        status_color = GREEN if state.get("saved") else AMBER
        status_font = load_font(14, True)
        chip_w = status_font.getlength(status) + 36
        draw.rounded_rectangle((1138 - chip_w, 148, 1138, 176), radius=14, fill=(235, 231, 221))
        draw.ellipse((1138 - chip_w + 12, 158, 1146 - chip_w + 12, 166), fill=status_color)
        draw.text((1138 - chip_w + 21, 151), status, font=status_font, fill=INK)
        draw.line((398, 198, 1138, 198), fill=LINE, width=1)

        text = state.get("text", "")
        body_font = load_font(23)
        if text:
            lines = _wrap(text, body_font, 680)
            for index, line in enumerate(lines[:10]):
                draw.text((398, 228 + index * 38), line, font=body_font, fill=INK)
            if not state.get("saved"):
                last = lines[min(len(lines) - 1, 9)]
                cursor_x = 398 + body_font.getlength(last) + 3
                cursor_y = 228 + min(len(lines) - 1, 9) * 38
                draw.line((cursor_x, cursor_y + 2, cursor_x, cursor_y + 30), fill=AMBER, width=2)
        else:
            draw.text((398, 228), "Start typing…", font=body_font, fill=(157, 149, 134))
            draw.line((400, 258, 400, 286), fill=AMBER, width=2)

        can_save = bool(text) and not state.get("saved")
        box = SAVE_NOTE
        if state.get("saved"):
            fill, outline, label = (232, 226, 214), LINE, "Saved"
        elif can_save:
            fill, outline, label = GREEN, GREEN, "Save note"
        else:
            fill, outline, label = (236, 231, 222), LINE, "Save note"
        draw.rounded_rectangle(box, radius=10, fill=fill, outline=outline, width=1)
        label_font = load_font(16, True)
        label_color = PAPER if can_save else (150, 142, 128)
        draw.text(
            ((box[0] + box[2] - label_font.getlength(label)) / 2, box[1] + 12),
            label,
            font=label_font,
            fill=label_color if not state.get("saved") else MUTED,
        )
        foot = "Lowgear demo · simulated screen" if not state.get("saved") else "Saved locally in the simulated desktop"
        draw.text((398, 690), foot, font=load_font(13), fill=MUTED)

    return image


class SimulatedBackend(Backend):
    name = "simulated"

    def __init__(self) -> None:
        self.state: dict = {"open": False, "text": "", "saved": False}
        self.cursor: tuple[int, int] | None = None
        self.executed: list[Action] = []

    def capture(self) -> Capture:
        return Capture(
            image=render(self.state, (WIDTH, HEIGHT)),
            screen_size=(WIDTH, HEIGHT),
            cursor=self.cursor,
        )

    def execute(self, action: Action, geometry: Geometry) -> str:
        self.executed.append(action)
        kind = action.kind
        args = action.args
        if kind == "click":
            x, y = geometry.to_screen(args["x"], args["y"])
            self.cursor = (x, y)
            if _inside(NEW_NOTE, x, y):
                self.state.update({"open": True, "text": "", "saved": False})
                return "Opened a new note."
            if _inside(SAVE_NOTE, x, y):
                if not self.state.get("open"):
                    return "Clicked Save, but no note is open."
                if not self.state.get("text"):
                    return "Clicked Save, but the note is empty."
                self.state["saved"] = True
                return "Saved the note."
            return f"Clicked at ({x}, {y}); nothing changed."
        if kind == "type":
            if not self.state.get("open"):
                return "No note is open, so there is nowhere to type."
            self.state["text"] = (self.state.get("text", "") + args["text"])[:500]
            self.state["saved"] = False
            return f"Typed {len(args['text'])} character(s) into the note."
        if kind == "key":
            keys = args["keys"]
            if keys in {"ctrl+s", "cmd+s"}:
                if self.state.get("open") and self.state.get("text"):
                    self.state["saved"] = True
                    return "Saved the note with the keyboard shortcut."
                return "Nothing to save."
            if keys in {"ctrl+a", "cmd+a"}:
                return "Selected the note text."
            return f"Pressed {keys}."
        if kind in {"double_click", "right_click"}:
            return f"Performed {kind.replace('_', ' ')} in the simulated desktop."
        if kind == "drag":
            return "Dragged in the simulated desktop."
        if kind == "scroll":
            return f"Scrolled {args['direction']} in the simulated desktop."
        if kind == "wait":
            time.sleep(args.get("seconds", 0.5))
            return f"Waited {args.get('seconds', 0.5):g}s."
        return f"No simulated handler for {kind!r}."

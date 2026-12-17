"""Share one chosen window or an explicitly paired source and destination."""

from __future__ import annotations

import time
from dataclasses import replace

from PIL import Image

from ..errors import BackendError
from ..windows import Windows
from .accessibility import AccessibilityBackend, annotate_image, format_tree, walk_tree
from .base import Capture


class Workspace(AccessibilityBackend):
    name = "selected-windows"

    def __init__(self, windows, mode, *, api=None, root_for=None, guide=None, text_only=False):
        super().__init__()
        self.windows = tuple(windows)
        if len(self.windows) not in (1, 2) or len({w.hwnd for w in self.windows}) != len(self.windows):
            raise BackendError("Select one or two distinct app windows.")
        if mode not in {"dry-run","background","guide"}:
            raise BackendError("Use Background for private actions. Drive requires full display access.")
        if mode == "guide" and (len(self.windows) != 1 or guide is None or text_only):
            raise BackendError("Guide needs one visible window and a vision model.")
        self.mode, self.guide = mode, guide
        self.api = api or Windows()
        self.root_for = root_for or (lambda hwnd: self._load().ControlFromHandle(hwnd))
        self.text_only = text_only
        self._boxes, self._windows = {}, {}
        self._ids = {}

    def _check_control(self, control, window):
        try:
            return control.ProcessId == window.pid
        except Exception:
            return False

    def capture(self):
        self._elements, self._windows, self._boxes = {}, {}, {}
        frames, groups, elements, boxes, owners = [], [], {}, {}, {}
        for index, window in enumerate(self.windows):
            if self.text_only:
                box = self.api.check(window)
                frame = Image.new("RGB",(128,64),"#f6f3eb")
            else:
                frame, box = self.api.frame(window)
            boxes[window] = box
            if self.mode == "guide":
                frames.append(frame)
                continue
            try:
                root = self.root_for(window.hwnd)
                if not self._check_control(root,window) or int(root.NativeWindowHandle) != window.hwnd:
                    raise BackendError("Window identity changed. Sharing stopped.")
                nodes = walk_tree(root, include=lambda item: self._check_control(item,window))
            except Exception as exc:
                raise BackendError("Could not read the chosen window safely. Select it again.") from exc
            if self.api.check(window) != box:
                raise BackendError("Window moved. Please retry.")
            if not nodes and self.text_only:
                raise BackendError("No accessible controls found. Try a vision model.")
            for node in nodes:
                if not node.actionable:
                    continue
                key = (window.identity, node.element_id, node.role, node.name, node.rect)
                if key not in self._ids:
                    self._ids[key] = "e" + str(len(self._ids)+1)
                node.element_id = self._ids[key]
                if node.enabled and not node.password:
                    elements[node.element_id] = node.control, node
                    owners[node.element_id] = window
            groups.append(f"Window {index+1}\n{format_tree(nodes)}")
            if self.text_only:
                frames.append(frame)
            else:
                relative = [replace(n,rect=(n.rect[0]-box[0], n.rect[1]-box[1], *n.rect[2:]))
                            for n in nodes if n.rect]
                frames.append(annotate_image(frame,relative))
        image = frames[0]
        if len(frames) == 2:
            width, height = max(i.width for i in frames), sum(i.height for i in frames)+8
            if width*height > 32_000_000:
                raise BackendError("Reduce the sizes of both selected windows.")
            image = Image.new("RGB",(width,height),"#242824")
            image.paste(frames[0],(0,0))
            image.paste(frames[1],(0,frames[0].height+8))
        self._elements, self._windows, self._boxes = elements, owners, boxes
        values = []
        for eid, (control,node) in elements.items():
            if node.value and node.role == "Edit":
                try:
                    if control.GetValuePattern().Value == node.value:
                        values.append((eid,node.value))
                except Exception:
                    pass
        return Capture(image=image,screen_size=image.size,view="\n".join(groups),values=tuple(values))

    def target_label(self, action):
        owner = self._windows.get(action.args.get("element_id"))
        if not owner:
            return ""
        idx = self.windows.index(owner)+1
        return f"{idx}  /  {owner.title[:25]}   →   " + super().target_label(action)

    def execute(self, action, geometry):
        # A private workspace has no path to desktop mouse/keyboard injection.
        if self.mode == "dry-run":
            raise BackendError("Preview cannot act.")
        for window in self.windows:
            if self.api.check(window) != self._boxes.get(window):
                raise BackendError("Shared window changed since approval. Observe again.")
        if self.mode == "guide":
            return self.guide.execute(action,replace(geometry,offset=self._boxes[self.windows[0]][:2]))
        if action.kind == "wait":
            time.sleep(action.args.get("seconds",.5))
            return "Waited."
        if action.kind not in {"invoke", "toggle", "select", "set_value"}:
            raise BackendError("Only targeted control operations are available in a private task.")
        eid = action.args.get("element_id")
        control, node = self._resolve(eid)
        window = self._windows[eid]
        if not self._check_control(control,window):
            raise BackendError("Control owner changed. No action sent.")
        try:
            if not control.IsEnabled or control.IsPassword:
                raise BackendError("Cannot act on a disabled or password control.")
            root = self.root_for(window.hwnd)
            if not self._check_control(root,window) or int(root.NativeWindowHandle) != window.hwnd:
                raise BackendError("Selected window is unavailable.")
            # Revalidate actual UIA membership. The PID alone can own several windows.
            for _ in range(12):
                if int(control.NativeWindowHandle or 0) == window.hwnd:
                    break
                control = control.GetParentControl()
                if not self._check_control(control, window):
                    raise BackendError("Control left the shared window.")
            else:
                raise BackendError("Cannot verify control membership.")
        except BackendError:
            raise
        except Exception as exc:
            raise BackendError("Unable to revalidate the selected control.") from exc
        result = super().execute(action,geometry)
        if action.kind == "set_value":
            field = self._elements[eid][0]
            for _ in range(5):
                try:
                    if self._check_control(field,window) and field.GetValuePattern().Value == action.args["text"]:
                        return f"Verified {eid} by reading back {len(action.args['text'])} characters."
                except Exception:
                    break
                time.sleep(.05)
            raise BackendError("Write sent but readback did not match. Check the destination before retrying.")
        return result

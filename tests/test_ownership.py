"""Privacy, independent cursor, confirmed copy and user handoff."""

import io
import os
import queue
from types import SimpleNamespace

import pytest
from PIL import Image

from lowgear.actions import parse_action
from lowgear.backends.base import Geometry
from lowgear.backends.workspace import Workspace
from lowgear.errors import BackendError, VoiceError
from lowgear.handoff import Handoff
from lowgear.live.local import download_pack
from lowgear.loop import run_task
from lowgear.providers.controls import ControlPlanner
from lowgear.session import SessionControls
from lowgear.windows import Window

A = Window(21, 1234, 7, "form", "Source")
B = Window(22, 4321, 8, "form", "Destination")
GEO = Geometry((360,200), (180,100))


class WindowAPI:
    def __init__(self):
        self.closed = False
        self.images = []
        self.offset = 0

    def check(self,w):
        if self.closed:
            raise BackendError("Window closed")
        return (w.hwnd*30+self.offset, 50, 360, 200)

    def frame(self,w):
        self.images.append(w)
        return Image.new("RGB",(360,200),"white"),self.check(w)


class Edit:
    IsPassword = False
    IsEnabled = True
    ControlTypeName = "EditControl"
    Name = "Field"
    BoundingRectangle = SimpleNamespace(left=670,top=90,right=710,bottom=120)
    def __init__(self,w):
        self.NativeWindowHandle = w.hwnd
        self.ProcessId = w.pid
        self.Value = "306218" if w == A else ""
        self.calls = 0
        self.children = []
    def GetChildren(self):
        return self.children
    def GetValuePattern(self):
        return self
    def SetValue(self, text):
        self.calls += 1
        self.Value = text


def fixture(*windows, text_only=False, mode="background"):
    api = WindowAPI()
    controls = {w.hwnd:Edit(w) for w in windows}
    scope = Workspace(windows, mode, api=api, root_for=controls.__getitem__,text_only=text_only)
    return api,controls,scope


def test_single_window_rejects_unrelated_content_and_passwords():
    api,controls,scope = fixture(A)
    other,hidden = Edit(B),Edit(A)
    other.Name = "Other private app"
    hidden.Name,hidden.Value,hidden.IsPassword = "hidden name","private text",True
    controls[A.hwnd].children = [other,hidden]
    data = scope.capture()
    assert api.images==[A] and "306218" in data.view
    assert "Other private app" not in data.view and "hidden" not in data.view and "private text" not in data.view
    assert data.values == (("e1","306218"),)
    assert scope.target_for(parse_action({"action":"invoke","element_id":"e1"}))==(690,105)
    api.closed=True
    with pytest.raises(BackendError):
        scope.capture()
    assert scope._elements == {}


def test_private_mode_cannot_send_unscoped_input():
    with pytest.raises(BackendError):
        fixture(A,mode="drive")
    with pytest.raises(BackendError):
        fixture(A,A)
    api,controls,scope=fixture(A)
    scope.capture()
    for obj in ({"action":"click","x":1,"y":2},{"action":"key","keys":"ctrl+a"},
                {"action":"focus","element_id":"e1"},{"action":"type","text":"wrong"}):
        with pytest.raises(BackendError):
            scope.execute(parse_action(obj),GEO)
    api.offset=40
    with pytest.raises(BackendError,match="changed"):
        scope.execute(parse_action({"action":"set_value","element_id":"e1","text":"bad"}),GEO)
    assert not controls[A.hwnd].calls


def test_controls_only_real_readback_and_no_bitmap(tmp_path):
    api,controls,scope=fixture(A,B,text_only=True)
    messages = []
    answers = iter(['{"action":"copy_value","source":"e1","element_id":"e2"}',
                    '{"action":"finish","summary":"unreliable model guess"}'])
    def complete(msg):
        messages.append(msg)
        return next(answers)
    client=SimpleNamespace(_complete=complete,model="unit",base_url="local")
    planner=ControlPlanner(client)
    result=run_task(goal="copy",model="unit",provider=planner,backend=scope,out_dir=tmp_path,
                    live=True,run_mode="background",confirm=lambda a,r: a.args["text"]=="306218")
    assert result.status=="finished" and "verified" in result.summary
    assert not api.images and controls[B.hwnd].Value=="306218"
    assert controls[B.hwnd].calls==1 and not controls[A.hwnd].calls
    assert all(isinstance(m["content"],str) for batch in messages for m in batch)


def test_no_false_readback():
    _,controls,scope=fixture(A,B,text_only=True)
    scope.capture()
    controls[B.hwnd].SetValue=lambda text:None
    with pytest.raises(BackendError,match="readback"):
        scope.execute(parse_action({"action":"set_value","element_id":"e2","text":"306218"}),GEO)


@pytest.mark.parametrize("change",["pid","root","password","disabled","closed"])
def test_owner_revalidated_after_approval(change):
    api,controls,scope=fixture(A)
    scope.capture()
    node=controls[A.hwnd]
    if change=="pid": node.ProcessId=B.pid
    if change=="root": node.NativeWindowHandle=B.hwnd
    if change=="password": node.IsPassword=True
    if change=="disabled": node.IsEnabled=False
    if change=="closed": api.closed=True
    with pytest.raises(BackendError):
        scope.execute(parse_action({"action":"set_value","element_id":"e1","text":"blocked"}),GEO)
    assert not node.calls


def test_motion_keyboard_and_approval_handoff():
    controls = SessionControls()
    q = queue.Queue()
    focus=SimpleNamespace(active=lambda:3,under=lambda x,y: x,owner=lambda hwnd: os.getpid() if hwnd==1 else -1)
    waiting = [True]
    h=Handoff(controls,q,focus,lambda:waiting[0])
    h.pointer(1,10)
    h.keyboard(injected=True)
    h.pointer(3,10,injected=True)
    h.pointer(3,12,move=True)
    h.pointer(42,12,move=True)
    assert not controls.paused.is_set()
    h.pointer(3,10)
    assert controls.paused.is_set() and not controls.current(0)
    assert q.get()==("takeover",controls)
    controls.resume()
    waiting[0]=False
    h.pointer(30,12,move=True)
    h.pointer(32,13,move=True)
    assert not controls.paused.is_set()
    h.pointer(64,13,move=True)
    assert controls.paused.is_set()
    controls.resume()
    h.keyboard()
    assert controls.paused.is_set()
    h.close()
    controls.resume()
    h.keyboard()
    assert not controls.paused.is_set()


def test_invalid_speech_pack_rejected(monkeypatch,tmp_path):
    monkeypatch.setenv("LOWGEAR_SPEECH_DIR",str(tmp_path))
    monkeypatch.setattr("urllib.request.urlopen",lambda *a,**k:io.BytesIO(b"corrupt"))
    with pytest.raises(VoiceError, match="checksum"):
        download_pack("zh")
    assert not list(tmp_path.iterdir())

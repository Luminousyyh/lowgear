"""Opt-in Windows acceptance test using a real loopback planner and synthesized voice.

Run python tools/voice_acceptance.py --base http://127.0.0.1:18086/v1 --model local
with Vosk English installed, a loopback chat model and Microsoft Zira Desktop.
No global input, personal windows, paid API or microphone are used.
"""
import argparse
import json
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
import time
import wave
from contextlib import ExitStack, contextmanager
from urllib.parse import urlsplit

from lowgear.backends.workspace import Workspace
from lowgear.desk_settings import session_provider
from lowgear.live.local import LocalVoiceSession
from lowgear.providers.controls import ControlPlanner, LocalGGUF
from lowgear.session import SessionControls
from lowgear.windows import Windows


@contextmanager
def launch(source):
    command = ["powershell.exe","-NoProfile","-NonInteractive","-STA","-WindowStyle","Hidden","-Command",source]
    proc = subprocess.Popen(command,stdout=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        ref = Windows().describe(int(proc.stdout.readline()))
        if ref.pid != proc.pid:
            raise RuntimeError("Unexpected test window identity")
        yield ref
    finally:
        proc.terminate()
        proc.wait(timeout=5)


def synthesize(path, text):
    command = r"""
Add-Type -AssemblyName System.Speech
$cfg = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000,[System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,[System.Speech.AudioFormat.AudioChannel]::Mono)
$s=[System.Speech.Synthesis.SpeechSynthesizer]::new()
[Console]::InputEncoding=[Text.Encoding]::UTF8
$s.SelectVoice($env:LOWGEAR_TEST_VOICE)
$s.Rate=-1
$s.SetOutputToWaveFile($env:LOWGEAR_WAV,$cfg)
$s.Speak($env:LOWGEAR_PHRASE)
$s.Dispose()
"""
    subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-WindowStyle","Hidden","-Command",command],
                   env=dict(os.environ,LOWGEAR_WAV=str(path),LOWGEAR_PHRASE=text,
                            LOWGEAR_TEST_VOICE="Microsoft Zira Desktop" if text.isascii() else "Microsoft Huihui Desktop"),
                   check=True,timeout=20)


class Stream:
    def __init__(self, path):
        self.wav = wave.open(str(path),"rb")

    def read(self):
        time.sleep(.04)
        return self.wav.readframes(640).ljust(1280,b"\0")


class Reply:
    def __init__(self,path):
        self.path = path

    def say(self,text):
        synthesize(self.path,text)

    def stop(self):
        pass


def main():
    import uiautomation as auto
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:18086/v1")
    parser.add_argument("--model",default="local")
    parser.add_argument("--gguf")
    parser.add_argument("--language",choices=("en","zh"),default="en")
    args = parser.parse_args()
    if urlsplit(args.base).hostname != "127.0.0.1":
        raise ValueError("This test uses loopback only.")
    code = str(100000 + secrets.randbelow(900000))
    start = time.perf_counter()
    events = []
    def event(e):
        if e["type"] in {"partial","user_text","result","action","error","turn_done"}:
            row = {"seconds":round(time.perf_counter()-start,2),**e}
            print(json.dumps(row,ensure_ascii=False), flush=True)
            events.append(row)

    with ExitStack() as stack:
        tmp = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        phrase = ("把第一个窗口里的数字复制到第二个窗口。" if args.language=="zh" else
                  "Copy the code from the first window to the second window.")
        synthesize(tmp/"request.wav",phrase)
        first = stack.enter_context(launch(r"""
Add-Type -AssemblyName System.Windows.Forms
$f=New-Object System.Windows.Forms.Form
$f.Text="Code viewer"
$f.ShowInTaskbar=$false
$f.StartPosition='Manual'
$f.Location=New-Object System.Drawing.Point(-8000,-7000)
$f.Size=New-Object System.Drawing.Size(460,200)
$f.BackColor=[System.Drawing.Color]::DarkSeaGreen
$b=New-Object System.Windows.Forms.TextBox
$b.Text='SAMPLE'
$b.Width=200
$f.Controls.Add($b)
$f.Add_Shown({ [Console]::WriteLine($f.Handle.ToInt64()); [Console]::Out.Flush() })
[System.Windows.Forms.Application]::Run($f)
""".replace("SAMPLE",code)))
        second = stack.enter_context(launch(r"""
Add-Type -AssemblyName PresentationFramework
$win = [System.Windows.Window]::new()
$win.Title = "Destination"
$win.ShowInTaskbar=$false
$win.ShowActivated=$false
$win.Width=400
$win.Height=170
$win.Top=-7000
$win.Left=-7350
$box=[System.Windows.Controls.TextBox]::new()
$box.Text=""
$win.Content=$box
$win.Add_ContentRendered({ [Console]::WriteLine(([System.Windows.Interop.WindowInteropHelper]::new($win)).Handle.ToInt64()); [Console]::Out.Flush() })
$null=$win.ShowDialog()
"""))
        time.sleep(.4)
        assert first.pid != second.pid
        one = Workspace([first],"background").capture()
        assert code in one.view and "Destination" not in one.view and one.image.width < 800
        print("Selected capture",one.image.size,"two independent PIDs",first.pid,second.pid,flush=True)
        workspace = Workspace([first,second],"background",text_only=True)
        print(workspace.capture().view,flush=True)
        source, target = [auto.ControlFromHandle(win.hwnd).EditControl(searchDepth=4) for win in (first,second)]
        assert source.GetValuePattern().Value == code and not target.GetValuePattern().Value
        approvals = []
        def confirm(action, reason):
            print("Proposed in test windows:", action.brief(),flush=True)
            owner = workspace._windows.get(action.args.get("element_id"))
            ok = (not approvals and action.kind=="set_value" and action.args.get("text")==code
                  and owner == second and workspace._elements[action.args["element_id"]][1].role=="Edit")
            approvals.append(ok)
            return ok

        planner = ControlPlanner(LocalGGUF(args.gguf) if args.gguf else session_provider(args.model,args.base,""))
        stream = Stream(tmp/"request.wav")
        stack.callback(stream.wav.close)
        reply = Reply(tmp/"response.wav")
        task = LocalVoiceSession(backend=workspace,provider=planner,mode="background",controls=SessionControls(),
            mic=stream,speaker=reply,lang=args.language,stop_requested=lambda:False,confirm=confirm,
            on_event=event,on_observation=lambda obs:None,out_dir=tmp/"reports")
        start = time.perf_counter()
        status = task.run(max_seconds=65,max_turns=1)
        assert status == "completed" and task.last_result.status=="finished"
        marker = "核对一致" if args.language=="zh" else "verified"
        assert marker in task.last_result.summary.lower(), task.last_result.summary
        assert any(e["type"]=="partial" for e in events)
        assert approvals==[True] and source.GetValuePattern().Value==target.GetValuePattern().Value==code
        with wave.open(str(reply.path),"rb") as output:
            assert output.getnframes()>0
            print("PASS. Verified voice, model action, readback, spoken response (frames)",output.getnframes())


if __name__ == "__main__":
    main()

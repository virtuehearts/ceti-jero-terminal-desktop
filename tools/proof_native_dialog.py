"""Capture only this process's windows. Never approve a skill."""
import os
from pathlib import Path
import tempfile
import threading
import time

if __package__:
    from .proof_common import ROOT, Refused, digest, run
else:
    from proof_common import ROOT, Refused, digest, run


def checked(image, path):
    from PIL import ImageStat
    if ImageStat.Stat(image.convert("L")).stddev[0] < 4:
        raise ValueError("Blank capture")
    image.save(path)
    return digest(path.read_bytes())


def capture(title, path):
    import ctypes as c
    from PIL import ImageGrab
    user = c.windll.user32
    user.GetForegroundWindow.restype = c.c_void_p
    for _ in range(120):
        hwnd = c.c_void_p(user.GetForegroundWindow())
        pid, caption = c.c_ulong(), c.create_unicode_buffer(256)
        user.GetWindowThreadProcessId(hwnd, c.byref(pid))
        user.GetWindowTextW(hwnd, caption, 256)
        if pid.value == os.getpid() and caption.value == title:
            time.sleep(.5)
            if user.GetForegroundWindow() == hwnd.value:
                return checked(ImageGrab.grab(window=hwnd.value), path)
        time.sleep(.1)
    raise Refused("window-not-focused")


def native(root, out, metrics):
    import app
    import webview
    from types import SimpleNamespace
    from node import skills, skill_review
    from node.identity import Identity
    from node.loop import Notifier
    from node.autonomy_stop import DesktopChannel

    identity = Identity.load_or_create(root / "scratch.dat")
    skills.create_skill(root, "read-notes", "Proof only", body="Read public project notes.",
                        permissions=["read"], identity=identity)
    database = root / "notices.sqlite"
    app.LOOP = SimpleNamespace(notifier=Notifier(history_path=database))
    ready = threading.Event()
    shots = metrics["captures"]
    title = "CETI · real capture · temporary proof state"

    class Signals:
        def notice_switch(self, stop=None):
            return app.Bridge.notice_switch(None, stop)

        def seen(self, version):
            import re
            if re.fullmatch(r"[0-9.]{3,32}", version):
                metrics["webview2"] = version
                metrics["version_source"] = "WebView2 user agent"
                ready.set()

    window = webview.create_window(title, url=app.desktop_url(root), js_api=Signals(),
                                   width=1366, height=768, frameless=True)

    def snap(name, caption):
        filename = "real-" + name + ".png"
        shots[filename] = capture(caption, out / filename)

    def confirm(caption, prompt):
        thread = threading.Thread(target=snap, args=("skill-review", caption))
        thread.start()
        window.create_confirmation_dialog(caption, prompt)
        thread.join()
        return False

    def inspect():
        try:
            window.run_js(r"""(async function check(){
              const b=document.getElementById('noticeSwitch');
              if (!window.pywebview?.api?.seen || !document.getElementById('ccPortrait')?.naturalWidth)
                return setTimeout(check,200);
              await refreshNotices();
              if (b.textContent==='Stop loop notices') b.click();
              b.scrollIntoView({block:'nearest'});
              if (!b.offsetWidth || !b.textContent.includes('Resume')) return setTimeout(check,300);
              if (window.chrome?.webview) window.pywebview.api.seen(
                navigator.userAgent.match(/Edg\/([\d.]+)/)?.[1] || '');
            })()""")
            if not ready.wait(25) or not Notifier(history_path=database).stopped():
                return
            snap("notice-stop", title)
            try:
                skill_review.approve(root, "read-notes", identity, DesktopChannel(), confirm)
            except ValueError as exc:
                if str(exc) == "Approval cancelled":
                    metrics["cancelled"] = True
        finally:
            window.destroy()

    webview.start(inspect, gui="edgechromium", private_mode=True)
    if len(shots) != 2 or not metrics.get("cancelled"):
        raise Refused("capture-incomplete")


def probe(args, metrics):
    metrics.update(webview2=None, captures={})
    if args.real:
        if os.name != "nt":
            raise Refused("windows-required")
        with tempfile.TemporaryDirectory() as folder:
            native(Path(folder), args.out, metrics)
    else:
        from PIL import Image
        for name in ("skill-review.png", "notice-stop.png"):
            path = args.out / ("fixture-" + name)
            with Image.open(ROOT / "docs/screenshots" / name) as image:
                metrics["captures"][path.name] = checked(image, path)


def main(argv=None):
    run("native", probe, argv)


if __name__ == "__main__":
    main()

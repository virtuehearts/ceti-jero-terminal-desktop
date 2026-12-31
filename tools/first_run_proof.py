"""Run on a disposable Windows checkout only. Never start station or load credentials."""
import json
import os
from pathlib import Path
import sys


def check_dom(status):
    if (not isinstance(status, dict) or status.get("edge") is not True
            or status.get("home") is not True or status.get("portrait") is not True):
        raise RuntimeError("WebView2 desktop DOM not ready")
    return {"engine": "WebView2", "home": True, "portrait_loaded": True}


def probe():
    import webview
    import app
    from tempfile import TemporaryDirectory
    from threading import Event

    received = Event()
    result = {}

    class Signals:
        def report(self, status):
            result.update(check_dom(status))
            received.set()

    with TemporaryDirectory() as folder:
        window = webview.create_window("CETI · CI rendering probe",
                                       url=app.desktop_url(folder), js_api=Signals(),
                                       width=1366, height=768)

        def inspect():
            try:
                # run_js has no return value. Send observations through the bridge
                # without using eval or weakening the desktop content policy.
                window.run_js("""(function probe() {
                    const face = document.getElementById("ccPortrait");
                    if (!window.pywebview?.api?.report || !face?.naturalWidth) {
                        setTimeout(probe, 200);
                        return;
                    }
                    window.pywebview.api.report({
                        edge: !!window.chrome?.webview,
                        home: !!document.getElementById("myaHome"),
                        portrait: face.naturalWidth > 0
                    });
                })()""")
                received.wait(20)
            finally:
                window.destroy()

        webview.start(inspect, gui="edgechromium", private_mode=True)
    if not result:
        raise RuntimeError("WebView2 probe failed")
    return result


if __name__ == "__main__":
    if os.name != "nt":
        sys.exit("Windows desktop required")
    root = Path(__file__).resolve().parents[1]
    if sys.prefix.casefold() != str(root / "runtime/env").casefold():
        sys.exit("Private desktop environment required")
    sys.path.insert(0, str(root))
    import runtime_check
    runtime_check.check("desktop")
    result = probe()
    result.update(python=sys.version.split()[0], commit=os.getenv("GITHUB_SHA"),
                  scope="DOM smoke only, no identity or model")
    Path("proof").mkdir(exist_ok=True)
    Path("proof/windows.json").write_text(json.dumps(result), encoding="utf8")

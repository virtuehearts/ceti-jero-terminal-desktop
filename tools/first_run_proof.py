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
    import time
    result = {}
    window = webview.create_window("CETI · CI rendering probe", html=app.html(),
                                   width=1366, height=768)

    def inspect():
        try:
            for _ in range(60):
                state = window.evaluate_js("""(function(){
                  const face = document.getElementById("ccPortrait");
                  return {edge: !!window.chrome?.webview,
                          home: !!document.getElementById("myaHome"),
                          portrait: !!face?.naturalWidth};
                })()""")
                if isinstance(state, dict) and state.get("portrait"):
                    result.update(check_dom(state))
                    return
                time.sleep(.25)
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

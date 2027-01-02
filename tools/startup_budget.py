"""Fresh interpreter import and desktop HTML generation only. No model or WebView."""
import time
import json
import re

BASELINE = 3_138_356
LIMIT = 3_400_000


def check(page):
    size = len(page.encode("utf8"))
    if size >= LIMIT or size > BASELINE:
        raise ValueError(f"Desktop page headroom reduced to {LIMIT-size} bytes")
    assets = re.findall(r"data:[^;\s]+;base64,([A-Za-z0-9+/=]+)", page)
    if len(set(assets)) != len(assets):
        raise ValueError("duplicate embedded asset")
    return dict(page_bytes=size, guard=LIMIT, headroom=LIMIT-size, assets=len(assets))


if __name__ == "__main__":
    start = time.perf_counter()
    import app
    page = app.html()
    elapsed = time.perf_counter()-start
    report = check(page)
    if report["assets"] < 16 or 'id="ccPortrait"' not in page:
        raise ValueError("Incomplete desktop HTML")
    print(json.dumps(dict(report, cold_ms=round(elapsed*1000, 2))))

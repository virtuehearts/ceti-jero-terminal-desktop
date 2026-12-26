"""WhatsApp QR pairing (linked-device style) — state machine + page.

States: unpaired -> qr_shown -> scanned -> linked; revoke returns to
unpaired; re-pair issues a fresh payload. The session itself is
created by the bridge on the laptop after Jero scans with his phone
and is persisted locally, untracked, never in this repo. Nothing here
fakes a linked session: the page shows the state it is given, and
fixture payloads are labelled fixture.

QR rendering: uses segno or qrcode if installed on the laptop
(`pip install segno` — small, pure Python, noted in README). Without
one, the page shows the payload text and says what to install; it
never draws a fake QR.
"""

import html
import secrets
import time
from pathlib import Path
import json

from . import console

STATES = ("unpaired", "qr_shown", "scanned", "linked")


class Pairing:
    def __init__(self, path=None):
        self.path = Path(path) if path else None
        self.state = "unpaired"
        self.payload = ""
        self.linked_at = None
        if self.path and self.path.exists():
            data = json.loads(self.path.read_text("utf-8"))
            self.state = data.get("state", "unpaired")
            self.linked_at = data.get("linked_at")

    def _save(self):
        # Persist state only — never the QR payload or session keys.
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(
                {"state": self.state, "linked_at": self.linked_at},
                indent=2) + "\n", "utf-8")

    def show_qr(self, payload=None):
        if self.state == "linked":
            raise ValueError("already linked; revoke before re-pairing")
        self.payload = payload or ("ceti-whatsapp-pair:"
                                   + secrets.token_hex(16))
        self.state = "qr_shown"
        self._save()
        return self.payload

    def scanned(self):
        if self.state != "qr_shown":
            raise ValueError(f"cannot scan from state {self.state}")
        self.state = "scanned"
        self._save()

    def linked(self, now=None):
        if self.state != "scanned":
            raise ValueError(f"cannot link from state {self.state}")
        self.state = "linked"
        self.linked_at = int(time.time() if now is None else now)
        self.payload = ""
        self._save()

    def revoke(self):
        self.state = "unpaired"
        self.payload = ""
        self.linked_at = None
        self._save()


def qr_data_uri(payload):
    """Real QR as a data URI, or None if no QR library is installed."""
    try:
        import segno
        import io
        buf = io.BytesIO()
        segno.make(payload).save(buf, kind="png", scale=8)
        import base64
        return "data:image/png;base64," + base64.b64encode(
            buf.getvalue()).decode()
    except ImportError:
        pass
    try:
        import qrcode
        import io
        import base64
        img = qrcode.make(payload)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return "data:image/png;base64," + base64.b64encode(
            buf.getvalue()).decode()
    except ImportError:
        return None


def render_pairing_page(pairing, qr_uri=None, fixture=False,
                        masked="", last_message_label=""):
    esc = lambda v: html.escape(str(v), quote=True)
    if pairing.state == "linked":
        inner = ("<p>WhatsApp linked"
                 + (f" as {esc(masked)}" if masked else "")
                 + ". Session persists locally on the "
                 "laptop, untracked, never in the repo.</p>"
                 + (f"<p>Last message: {esc(last_message_label)}</p>"
                    if last_message_label else "")
                 + "<p>Message yourself on WhatsApp to command Mya: "
                 "status · pending · queue render &lt;prompt&gt; · "
                 "help.</p>"
                 "<p>Unpair from the app Links panel to unlink.</p>")
    elif pairing.state in ("qr_shown", "scanned"):
        uri = qr_uri if qr_uri is not None else qr_data_uri(pairing.payload)
        label = "FIXTURE payload — demo only, not a live session" \
            if fixture else "Scan with WhatsApp on your phone"
        if uri:
            inner = (f'<p>{esc(label)}</p>'
                     f'<img alt="WhatsApp pairing QR" src="{uri}" '
                     'style="width:280px;height:280px;background:#fff;'
                     'padding:12px">')
        else:
            inner = (f"<p>{esc(label)}</p><p>No QR library installed on "
                     "this machine. Install one on the laptop: "
                     "<code>pip install segno</code></p>"
                     f"<p>Pairing payload: <code>{esc(pairing.payload)}"
                     "</code></p>")
        inner += f"<p>state: {esc(pairing.state)}</p>"
    else:
        inner = ("<p>WhatsApp not paired. Start pairing on the laptop "
                 "to show a QR code here.</p>")
    body = f'<div class="panel"><h2>WHATSAPP // PAIRING</h2>{inner}</div>'
    state = {"node_id": "whatsapp", "display_name": "WhatsApp",
             "role": "control channel"}
    return console.page("WhatsApp pairing — node console",
                        "WHATSAPP // LINK DEVICE", state, body_html=body)

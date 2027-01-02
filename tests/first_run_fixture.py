"""Subprocess for a disposable checkout only."""
import hashlib
import io
from pathlib import Path
import sys
from unittest.mock import patch

if __name__ == "__main__":
    root = Path(sys.argv[1]).resolve()
    assert root.samefile(Path.cwd())
    assert not (root/".git").exists()
    assert not (root/"runtime").exists() and not (root/"node-state").exists()
    assert not list(root.rglob("identity.dat"))
    sys.path.insert(0, str(root))
    with patch("socket.socket.connect", side_effect=AssertionError("unexpected network")):
        import app, core
        from node import policy, cli
        app.RUN.mkdir(exist_ok=True)
        app.station = core.Station(app, root/"profile")
        actor = app.load_identity()
        home = app.start_mya_home(actor, app.signed_dispatch(), None)
        assert not home.status()["enabled"]
        bridge = app.Bridge()
        state = bridge.dashboard()["command_center"]
        assert state["sysop"]["needs_name"] and not state["mya_home"]["enabled"]
        assert bridge._conversation.status()["state"] == "off"
        page = app.html()
        assert 'id="myaHome"' in page and 'id="sysopPrompt"' in page
        assert app.handle(dict(action="sysopSet",name="Jero"))["ok"]
        assert not bridge.dashboard()["command_center"]["sysop"]["needs_name"]
        cli.main(["--root",str(root),"approver","--role","jero","--node-id",actor.node_id,
                  "--public-key",actor.public_key.hex()])
        assert actor.node_id in policy.trusted_approvers(policy.load_policy(root/"node/policy.json"),"jero")
        blob = b"fixture pinned asset"
        stream = io.BytesIO(blob)
        stream.status = 200
        pin = ["https://fixture.invalid/test",hashlib.sha256(blob).hexdigest(),len(blob)]
        with patch.dict(app.ASSETS, fixture=pin), patch.object(app.request,"urlopen",return_value=stream):
            assert app.fetch("fixture").read_bytes() == blob
        (app.RUN/"chat").mkdir()
        (app.RUN/"chat/.complete").touch()
        for call, word in ((lambda:app.binary("chat"),"repair"),
                           (lambda:app._start_inner(True,"auto","missing","full-vram"),"model")):
            try:
                call()
            except ValueError as exc:
                assert word in str(exc).lower() and "Traceback" not in str(exc)
            else:
                raise AssertionError("missing input accepted")
        with patch.object(app,"binary",return_value="fixture"), patch.object(app,"fetch",side_effect=OSError):
            try:
                app._start_inner(True,"auto","heretic-9b","full-vram")
            except ValueError as exc:
                assert "retry the download" in str(exc)
            else:
                raise AssertionError("missing model accepted")
        print("offline fixture passed")

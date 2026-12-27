import io, json, tempfile, unittest
from pathlib import Path
from node import capabilities as cap, create, envelope, identity, planner, policy, tools
from node.executor import DEFAULT_HANDLERS

class Caps(unittest.TestCase):
    def test_audit_honest(self):
        a = cap.audit(); names = {c["name"]: c["status"] for c in a["capabilities"]}
        self.assertEqual(names["background_tasks"], "exists")
        self.assertEqual(names["image_generation"], "exists")
        self.assertIn("owed", names["web_search_vm"])
    def test_youtube_and_ssrf(self):
        self.assertEqual(cap.youtube_id("https://youtu.be/abcDEF123_-"), "abcDEF123_-")
        self.assertTrue(cap.validate_web_research({"mode":"page","url":"https://127.0.0.1/x"}))
        self.assertTrue(cap.validate_web_research({"mode":"search","query":"x","needs_login":True}))
        plan = cap.web_research_plan({"mode":"youtube","url":"https://www.youtube.com/watch?v=abcDEF123_-","vm":True})
        self.assertTrue(plan["guest_proof_owed"])
    def test_vm_fails_loud_no_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError, "not proven"):
                cap.run_web_research({"mode":"search","query":"x","vm":True}, d)
    def test_youtube_metadata_brief(self):
        class R(io.BytesIO):
            def geturl(self): return "https://www.youtube.com/oembed"
            def __enter__(self): return self
            def __exit__(self,*a): pass
        payload = json.dumps({"title":"T","author_name":"C"}).encode()
        with tempfile.TemporaryDirectory() as d:
            out = cap.run_web_research(
                {"mode":"youtube","url":"https://youtu.be/abcDEF123_-"}, d,
                opener=lambda req, timeout=30: R(payload), which=lambda x: None)
            self.assertEqual(out["sources"], 1)
            self.assertIn("yt-dlp not installed", (Path(d)/out["brief"]).read_text())
    def test_ffmpeg_allowlist(self):
        with tempfile.TemporaryDirectory() as d:
            argv,src,dst = cap.ffmpeg_argv({"op":"trim","input":f"{d}/a.mp4","output":f"{d}/b.mp4","start":1,"duration":2}, [d])
            self.assertIn("-c", argv)
            with self.assertRaises(ValueError):
                cap.ffmpeg_argv({"op":"convert","input":f"{d}/a.mp4","output":f"{d}/b.mp4","filter":"x"}, [d])
            with self.assertRaises(ValueError):
                cap.run_media_edit({"op":"convert","input":f"{d}/a.mp4","output":f"{d}/b.mp4"}, [d], which=lambda x: None)
    def test_html_edit_preview(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"index.html"; p.write_text("<body><h1>Old</h1></body>")
            out = cap.run_html_edit({"path":str(p),"find":"Old","replace":"New"}, [d])
            self.assertIn("New", p.read_text()); self.assertTrue(out["screenshot_owed"])
            self.assertTrue((Path(d)/"index.preview.html").exists())
    def test_policy_tiers(self):
        ident = identity.Identity(12345)
        for jt,payload,want in [
            ("web_research",{"mode":"search","query":"x","minutes":30},"mya"),
            ("web_research",{"mode":"youtube","url":"https://youtu.be/abcDEF123_-","download_media":True},"jero"),
            ("media_edit",{"op":"convert","overwrite":True},"jero"),
            ("html_edit",{"path":"x.html"},"mya")]:
            env = envelope.make_envelope(ident, jt, payload, cost={"minutes":30})
            self.assertEqual(policy.classify(env)[0], want, jt)
            self.assertIn(jt, DEFAULT_HANDLERS)
    def test_create_planner_tools(self):
        ident = identity.Identity(12345)
        env = create.compose(ident, "youtube_research", "https://youtu.be/abcDEF123_-")
        self.assertEqual(env["job_type"], "web_research")
        specs, problems = planner.validate_draft([{"step":"w","job_type":"web_research","payload":{"query":"x"},"cost":{"minutes":30}}])
        self.assertFalse(problems); self.assertEqual(planner.tool_for_step(specs[0])["tool"], "web_research")
        self.assertGreaterEqual(tools.audit()["count"], 19)
if __name__ == "__main__": unittest.main()

class Editor(unittest.TestCase):
    def test_markdown_and_sanitize(self):
        from node import editor
        html = editor.markdown_to_html("# Hi\n\n**bold** [x](https://example.com)\n\n<script>alert(1)</script>")
        self.assertIn("<h1>Hi</h1>", html); self.assertNotIn("<script>", html)
        clean = editor.sanitize_preview('<p onclick="x()">a</p><script>b</script><a href="javascript:x">y</a>')
        self.assertNotIn("onclick", clean); self.assertNotIn("script", clean); self.assertNotIn("javascript:", clean)
    def test_save_backup_and_modes(self):
        from node import editor
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"README.md"; p.write_text("# Old")
            out = editor.save_document(p, "# New", [d], backup_dir=Path(d)/"History")
            self.assertEqual(out["mode"], "markdown"); self.assertTrue(out["backup"])
            self.assertEqual(p.read_text(), "# New")
            with self.assertRaises(ValueError):
                editor.save_document(Path(d)/"x.exe", "x", [d])
    def test_ui_wysiwyg_present(self):
        html = Path("index.html").read_text()
        for needle in ("wysiwygFrame","wysiwygSource","data-fmt","Signed save","lineNums"):
            self.assertIn(needle, html)

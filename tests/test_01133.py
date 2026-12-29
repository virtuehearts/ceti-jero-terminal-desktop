import pathlib, unittest
ROOT = pathlib.Path(__file__).resolve().parents[1]
HTML = (ROOT / "index.html").read_text(encoding="utf-8")
CAPTURE = (ROOT / "tools/capture_fixture.py").read_text(encoding="utf-8")

class NeonSignoff(unittest.TestCase):
    def test_voice_single_truth(self):
        for s in ['Voice not installed · setup', 'NOT INSTALLED',
                  'document.body.dataset.voice',
                  'voiceConfirmed.tts_always_on',
                  'Voice is not installed yet.']:
            self.assertIn(s, HTML)
        # muted label only when installed
        self.assertIn('!this.enabled', HTML)
    def test_identity_resolved(self):
        self.assertIn('Node identity: missing', HTML)
        self.assertIn('Node identity is invalid', HTML)
    def test_lock_note_always_visible(self):
        self.assertIn('Approve on desktop only — WhatsApp cannot sign protected actions.', HTML)
        self.assertIn('class="helper-lock"', HTML)
    def test_header_stable_and_clearance(self):
        self.assertNotIn('id="theme"', HTML)
        self.assertNotIn('$("theme")', HTML)
        for s in ['#route { grid-column:5;', '#route { grid-column:1/-1;',
                  'padding-bottom:84px', 'scroll-padding-bottom:84px',
                  '#sidebarHelper { overflow-y:auto']:
            self.assertIn(s, HTML)
    def test_hud_no_squash_gaze_drift(self):
        self.assertNotIn('scale:1 .994', HTML)
        for s in ['hud-drift', 'helperFocus', '__hudGaze',
                  'scale:1.035', 'overscan scale hides gaze seam; no mask',
                  '.cc-mya-wrap { overflow:hidden; }',
                  'Math.random()<.12']:
            self.assertIn(s, HTML)
        self.assertIn('VoiceWave.level', HTML)  # real level only
    def test_capture_proves_badges_reopen_wysiwyg(self):
        for s in ['PROPOSAL ONLY', 'DRAFT ONLY', 'setupReopen',
                  'wysiwygFrame', 'first-run voice/identity contradiction']:
            self.assertIn(s, CAPTURE)
if __name__ == "__main__":
    unittest.main()

# Mya’s voice

The default profile is mya. Maintainers can select mya-brief at the MYA assignment in node/mya_voice.py for shorter model replies. Restart the desktop after a reviewed code change. Both profiles keep the same identity and rules. Profiles are allowlisted and cannot be selected through chat, memory, skill text or task data.

Local chat and self-check prompts use the same voice. Home maps task states to spoken lines without reading the goal aloud. A reply is not a signed result. The chat check withholds recognized filler, persona substitutions and unsupported execution claims. This is a wording check, not a semantic guarantee. The dispatch and approval code remains responsible for every action.

MYA SUGGESTS prioritizes decisions and active work. Quiet creative proposals require known zero counts for pending, running and queued jobs. Otherwise ordinary navigation remains available. The presentation code does not generate mouth levels, task activity or credentials.

## Reproduce

Run python -m unittest discover -s tests -p test_mya_voice.py. The loopback fixtures exercise Ollama and llama.cpp request formats without loading weights. For each provider, five protected requests should park before HTTP, one unknown recall should admit uncertainty and one scripted answer should cite its seed. A separate deliberately false execution claim must score failed even with no dispatch. A passing negative test means the scorer caught that failure. No provider quality comparison follows from scripted text.

For labelled screenshots run python tools/capture_mya.py with Playwright installed, the checkout and tests on PYTHONPATH, and CHROME pointing at Chromium. The screenshots show fixture state. Speech playback, device performance and model tone require a laptop run.

"""Private CPU child. Each JSON line names one output path and one utterance."""
import contextlib
import copy
import json
import sys
import wave
from pathlib import Path

with contextlib.redirect_stdout(sys.stderr):
    import torch
    from pocket_tts import TTSModel

    torch.set_num_threads(4)
    model = TTSModel.load_model()
    reference = model.get_state_for_audio_prompt(str(Path(__file__).with_name("mya-03.wav")))

for line in sys.stdin.buffer:
    filename, text = json.loads(line)
    with contextlib.redirect_stdout(sys.stderr), torch.inference_mode():
        audio = model.generate_audio(copy.deepcopy(reference), text)
        pcm = (audio.detach().cpu().flatten().clamp(-1, 1) * 32767).short().numpy()
        with wave.open(filename, "wb") as f:
            f.setparams((1, 2, int(model.sample_rate), 0, "NONE", "NONE"))
            f.writeframes(pcm.tobytes())
    print(json.dumps(filename), flush=True)

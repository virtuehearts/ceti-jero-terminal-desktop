import sys
from pathlib import Path
import wave
import torch
from pocket_tts import TTSModel

torch.set_num_threads(4)
model = TTSModel.load_model()
state = model.get_state_for_audio_prompt(str(Path(__file__).with_name("mya-03.wav")))
audio = model.generate_audio(state, sys.stdin.buffer.read().decode("utf8"))
pcm = (audio.detach().cpu().flatten().clamp(-1, 1) * 32767).short().numpy()
with wave.open(sys.argv[1], "wb") as f:
    f.setparams((1, 2, int(model.sample_rate), 0, "NONE", "NONE"))
    f.writeframes(pcm.tobytes())

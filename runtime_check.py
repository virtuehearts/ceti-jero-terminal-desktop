"""Offline readiness check. Never start Mya, sign, pair or download."""
import sys
from importlib import import_module, metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def check(mode):
    if sys.version_info[:2] != (3, 12):
        raise RuntimeError("Python 3.12 required")
    if mode in ("desktop", "worker"):
        for row in (ROOT / "requirements.txt").read_text("utf8").splitlines():
            pin = row.split(";")[0].strip()
            if not pin or pin.startswith("#"):
                continue
            name, version = pin.split("==")
            if name == "pywebview" and mode == "worker":
                continue
            if metadata.version(name) != version:
                raise RuntimeError(f"Repair required for {name}")
            import_module("webview" if name == "pywebview" else name)
        from cryptography.hazmat.primitives.asymmetric import ec
        ec.SECP256K1()
    elif mode == "voice":
        if metadata.version("pocket-tts") != "4.0.1":
            raise RuntimeError("Voice version mismatch")
        if metadata.version("torch") != "2.16.0+cpu":
            raise RuntimeError("Torch version mismatch")
        if metadata.version("numpy") != "2.5.5":
            raise RuntimeError("NumPy version mismatch")
        import torch
        from pocket_tts import TTSModel
        torch.empty(1, device="cpu").numpy()
    elif mode == "kaggle":
        # Importing the client may initiate authentication.
        launcher = Path(sys.executable).with_name("kaggle.exe")
        try:
            with launcher.open("rb") as stream:
                header = stream.read(2)
        except OSError as exc:
            raise RuntimeError("Kaggle command unavailable") from exc
        if metadata.version("kaggle") != "2.2.6" or header != b"MZ":
            raise RuntimeError("Kaggle command unavailable")
    else:
        raise ValueError("Unknown component")


if __name__ == "__main__":
    try:
        check(sys.argv[1])
    except Exception as exc:
        sys.exit(f"Runtime check failed: {exc}")

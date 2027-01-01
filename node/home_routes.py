"""Desktop-selected loopback routes. Signed snapshots supersede legacy config."""
import json
import os
import tempfile
import time
from pathlib import Path

from .identity import verify
from .local_chat import sensitive
from .model_caller import InvalidConfig, LocalCaller, load_caller


def path(root):
    return Path(root) / "node-state" / "desktop-routes.json"


def message(body):
    return b"ceti/home-routes/v1\0" + json.dumps(body, sort_keys=True).encode()


def build(root, config):
    slot = None
    if type(config) is dict and "shadow" in config:
        config = dict(config)
        slot = config.pop("shadow")
    keys = {"planner", "chat", "thinking", "provider", "model"}
    if type(config) is not dict or set(config) not in (keys, keys | {"planner_lora"}):
        raise ValueError("Expected local switches and model")
    if any(type(config[k]) is not bool for k in ("planner", "chat", "thinking")):
        raise ValueError("Invalid switch")
    planner_lora = config.get("planner_lora", False)
    if type(planner_lora) is not bool:
        raise ValueError("Invalid switch")
    if config["thinking"] and not config["planner"]:
        raise ValueError("Enable the planner before self-check")
    if planner_lora and not config["planner"]:
        raise ValueError("Enable the planner before the planner LoRA")
    if planner_lora and config["provider"] != "llama.cpp":
        raise ValueError("Planner LoRA needs llama.cpp on the Qwen3.5-9B heretic base")
    if not isinstance(config["model"], str) or sensitive(config["model"]):
        raise ValueError("Use a local model identifier")
    if config["provider"] not in ("ollama", "llama.cpp"):
        raise ValueError("Choose a local provider")
    candidate = None
    if slot is not None:
        if not config["thinking"]:
            # Thinking off budgets one call, consumed by the primary draft,
            # so the shadow comparison could never run.
            raise ValueError("Shadow comparison needs thinking on")
        if (not config["planner"] or type(slot) is not dict or set(slot) != {"provider","port","model"}
                or type(slot["port"]) is not int or slot["port"] < 1024
                or not isinstance(slot["model"], str) or sensitive(slot["model"])):
            raise ValueError("Shadow needs a local route and enabled planner")
        candidate = LocalCaller(path(root).parent, slot["provider"], slot["model"], slot["port"], timeout=10)
    if config["model"] or config["planner"] or config["chat"]:
        def caller():
            return LocalCaller(path(root).parent, config["provider"], config["model"])
        planner, chat = caller(), caller()
        if planner_lora:
            from . import loras
            # Hash-verified at enable; unsigned/mismatched never enables.
            args = loras.planner_launch_args(root)
            status = loras.planner_lora_status(root)
            planner.planner_lora = {"name": loras.PLANNER_LORA,
                                    "sha256": status["sha256"],
                                    "launch_args": args,
                                    "base": "Qwen3.5-9B-heretic-Q4_K_M.gguf"}
            planner.status["planner_lora"] = (
                "planner-9b-heretic ready · sha256 "
                + status["sha256"][:12] + "… · launch llama-server "
                "with --lora on the 9B heretic base")
        planner.shadow = candidate
        planner.self_check = config["thinking"]
        planner.status["self_check"] = planner.self_check
        return planner if config["planner"] else None, chat if config["chat"] else None
    return None, None


def history(root, identity):
    target = path(root)
    if target.is_symlink() or target.parent.is_symlink():
        raise ValueError("Linked configuration refused")
    if not target.exists():
        return []
    if target.stat().st_size > 65536:
        raise ValueError("Invalid settings history")
    rows = json.loads(target.read_bytes())
    if not isinstance(rows, list) or not 1 <= len(rows) <= 24:
        raise ValueError("Invalid settings history")
    for row in rows:
        if not verify(identity.public_key.hex(), message(row["body"]), row["signature"]):
            raise ValueError("Settings signature refused")
    return rows


def resolve(root, identity_loader, *, chat=False):
    target = path(root)
    try:
        if not target.is_symlink() and not target.exists():
            legacy = load_caller(root, chat=chat)
            return InvalidConfig() if chat and legacy is not None else legacy
        config = history(root, identity_loader())[-1]["body"]["settings"]
        return build(root, config)[int(chat)]
    except Exception:
        return InvalidConfig()


def apply(home, chat, settings, confirm):
    settings = dict(settings)
    planner, conversation = build(home.root, settings)
    # Never hold the execution lock over a native modal dialog.
    if confirm("Local model settings", "127.0.0.1 only · shadow is comparison only\n" +
               "\n".join(f"{k}: {v}" for k, v in sorted(settings.items())) +
               "\nReplaces both local routes and clears local conversation context.") is not True:
        raise ValueError("Cancelled")
    if not home._tick_lock.acquire(blocking=False):
        raise ValueError("Wait for this tick to finish")
    try:
        with chat.lock:
            if chat.current and not chat.current.snapshot()["done"]:
                raise ValueError("Stop the active reply first")
            rows = history(home.root, home.identity)
            body = dict(settings=settings, at=time.time_ns())
            rows.append(dict(body=body, signature=home.identity.sign(message(body))))
            target = path(home.root)
            target.parent.mkdir(exist_ok=True, parents=True)
            with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as f:
                f.write(json.dumps(rows[-24:]).encode())
                f.flush()
                os.fsync(f.fileno())
            try:
                os.replace(f.name, target)
            finally:
                Path(f.name).unlink(missing_ok=True)
            chat.clear()
            home.model_caller, chat.caller = planner, conversation
    finally:
        home._tick_lock.release()
    return settings

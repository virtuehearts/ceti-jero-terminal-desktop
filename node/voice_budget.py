"""CPU-only speech admission. Never evict a chat model or cancel a render."""
import os

from .hardware import RAM_HEADROOM_MB, WORKLOADS


def available_mb():
    try:
        if os.name == "nt":
            import ctypes
            status = (ctypes.c_uint64 * 8)()
            status[0] = ctypes.sizeof(status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return status[2] // 1048576
        else:
            import psutil
            return psutil.virtual_memory().available // 1048576
    except (ImportError, OSError, AttributeError):
        pass
    return None


def decide(free, *, cold, rendering, model_loaded):
    floor = RAM_HEADROOM_MB + (WORKLOADS["pockettts"]["ram_mb"] if cold else 0)
    busy = rendering or model_loaded
    allowed = free >= floor if free is not None else not busy
    return dict(allowed=allowed, available_mb=free, estimated_floor_mb=floor,
                load="render" if rendering else "chat" if model_loaded else "idle",
                device="cpu", cold=cold)

"""Thermal/power governor for the RTX 6GB / 16GB bubble.

Probes are honest: unknown stays unknown (None), never invented.
Render batches pause above temperature/power thresholds or on
battery; presets auto-switch day/night/battery. Laptop proof owed:
nvidia-smi fields and battery reading verified on Windows.
"""
import logging
import shutil
import subprocess
import time

TEMP_PAUSE_C = 85
TEMP_RESUME_C = 78
POWER_PAUSE_W = 115
SPILL_HEADROOM_MB = 192  # WDDM spills silently near full VRAM


def parse_nvidia_smi_full(text):
    """memory.used,total,util,temperature.gpu,power.draw csv nounits."""
    try:
        parts = [p.strip() for p in text.strip().split(",")]
        used, total, util = (int(float(parts[0])), int(float(parts[1])),
                             int(float(parts[2])))
        temp = float(parts[3]) if len(parts) > 3 and parts[3] not in ("", "[N/A]") else None
        power = float(parts[4]) if len(parts) > 4 and parts[4] not in ("", "[N/A]") else None
    except (ValueError, AttributeError, IndexError):
        return None
    return {"vram_used_mb": used, "vram_total_mb": total,
            "gpu_util_pct": util, "temp_c": temp, "power_w": power}


def probe(runner=None, battery_reader=None):
    """Real readings where available; unknown shown unknown."""
    reading = {"gpu": None, "battery_pct": None, "on_battery": None,
               "source": "unknown"}
    exe = shutil.which("nvidia-smi")
    if exe or runner:
        try:
            if runner:
                out = runner()
            else:
                out = subprocess.run(
                    [exe, "--query-gpu=memory.used,memory.total,"
                          "utilization.gpu,temperature.gpu,power.draw",
                     "--format=csv,noheader,nounits"],
                    capture_output=True, text=True, timeout=10).stdout
            reading["gpu"] = parse_nvidia_smi_full(out)
            if reading["gpu"]:
                reading["source"] = "nvidia-smi"
        except (OSError, subprocess.TimeoutExpired):
            logging.getLogger(__name__).warning("GPU readings unavailable")
    try:
        if battery_reader:
            batt = battery_reader()
        else:
            import psutil
            b = psutil.sensors_battery()
            batt = None if b is None else {
                "percent": b.percent, "plugged": bool(b.power_plugged)}
        if batt:
            reading["battery_pct"] = batt.get("percent")
            plugged = batt.get("plugged")
            reading["on_battery"] = None if plugged is None else not plugged
    except Exception:
        logging.getLogger(__name__).warning("Battery readings unavailable")
    return reading


def decide(reading, *, hour=None, was_paused=False,
           temp_pause=TEMP_PAUSE_C, temp_resume=TEMP_RESUME_C,
           power_pause=POWER_PAUSE_W):
    """Governor decision: preset + whether render batches pause."""
    reading = reading or {}
    gpu = reading.get("gpu") or {}
    temp, power = gpu.get("temp_c"), gpu.get("power_w")
    on_battery = reading.get("on_battery")
    hour = time.localtime().tm_hour if hour is None else hour
    reasons = []
    pause = False
    if on_battery:
        pause = True
        reasons.append("on battery — render batches paused, chat-max")
    limit = temp_resume if was_paused else temp_pause
    if temp is not None and temp >= limit:
        pause = True
        reasons.append(f"GPU {temp:.0f}C >= {limit}C — render pause")
    used, total = gpu.get("vram_used_mb"), gpu.get("vram_total_mb")
    spill = bool(used is not None and total
                 and used >= total - SPILL_HEADROOM_MB)
    if spill:
        pause = True
        reasons.append(
            f"VRAM {used}/{total} MB — spill tripwire, render pause "
            "(Windows shared-memory spill stalls chat)")
    if power is not None and power >= power_pause:
        pause = True
        reasons.append(f"GPU power {power:.0f}W >= {power_pause}W — render pause")
    if on_battery:
        preset = "chat-max"
    elif pause:
        preset = "balanced"
    elif hour >= 23 or hour < 7:
        preset = "render-max"
        reasons.append("night — render-max")
    else:
        preset = "balanced"
        reasons.append("day — balanced")
    if temp is None and power is None and on_battery is None:
        reasons.append("thermal/power unknown — no probe reading, "
                       "not pausing on invented data")
    return {"preset": preset, "pause_renders": pause,
            "reasons": reasons, "temp_c": temp, "power_w": power,
            "on_battery": on_battery,
            "battery_pct": reading.get("battery_pct"),
            "spill_risk": spill}


def status_lines(reading=None, decision=None):
    reading = reading if reading is not None else probe()
    decision = decision or decide(reading)
    gpu = reading.get("gpu") or {}
    lines = []
    if gpu:
        lines.append(
            f"GPU {gpu.get('vram_used_mb')}/{gpu.get('vram_total_mb')} MB"
            f" · util {gpu.get('gpu_util_pct')}%"
            + (f" · {gpu['temp_c']:.0f}C" if gpu.get("temp_c") is not None
               else " · temp unknown")
            + (f" · {gpu['power_w']:.0f}W" if gpu.get("power_w") is not None
               else " · power unknown"))
    else:
        lines.append("GPU probe unknown — no nvidia-smi reading")
    if reading.get("battery_pct") is not None:
        lines.append(f"Battery {reading['battery_pct']:.0f}%"
                     + (" (on battery)" if reading.get("on_battery")
                        else " (plugged)"))
    else:
        lines.append("Battery unknown")
    lines.append(f"Governor preset {decision['preset']}"
                 + (" · RENDERS PAUSED" if decision["pause_renders"] else "")
                 + " · " + "; ".join(decision["reasons"]))
    return lines

def simulate(readings, *, start_hour=12):
    """Thermal simulation over a reading sequence (0.11.7): pause
    state carries across readings so hysteresis (pause >=85C,
    resume <78C) is exercised exactly as the live loop sees it."""
    paused, out = False, []
    for i, reading in enumerate(readings or []):
        decision = decide(reading, hour=(start_hour + i) % 24,
                          was_paused=paused)
        paused = decision["pause_renders"]
        out.append(decision)
    return out

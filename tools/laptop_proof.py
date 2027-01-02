"""Run each probe in a fresh process and assemble the public summaries."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import signal
import subprocess
import sys

import time

if __package__:
    from .proof_common import ROOT, read, summary, checksum
else:
    from proof_common import ROOT, read, summary, checksum

STEPS = (("native", "proof_native_dialog"), ("tts", "proof_tts_residency"),
         ("quality", "proof_live_quality"), ("soak", "proof_soak"), ("parking", "audit_parking"))


def dependencies():
    import importlib.util
    return [f"Install {package} in the desktop runtime with python -m pip install {package}."
            for module, package in (("PIL","Pillow"), ("psutil","psutil"))
            if importlib.util.find_spec(module) is None]


def preflight(stamp):
    import http.client
    issues = dependencies()
    if issues:
        return issues
    try:
        if __package__:
            from .proof_live_quality import routes
        else:
            from proof_live_quality import routes
        caller = routes(True, {})
        connection = http.client.HTTPConnection("127.0.0.1", caller.port, timeout=5)
        try:
            connection.request("GET", "/api/tags" if caller.provider == "ollama" else "/v1/models")
            response = connection.getresponse()
            if response.status != 200:
                raise ValueError()
            models = json.loads(response.read(1024*1024))
            if caller.model not in [m.get("name", m.get("id")) for m in
                                    models.get("models", models.get("data", []))]:
                raise ValueError()
            stamp.update(model=caller.model, loopback=True, port=caller.port)
        finally:
            connection.close()
    except Exception:
        issues.append("Enable matching signed local routes in Home and start the selected model on loopback.")
    if issues:
        return issues
    try:
        from app import _voice_command
        subprocess.run(_voice_command(), input=b"", capture_output=True, check=True, timeout=120,
                       env=dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1"))
    except Exception:
        issues.append("Run Install Voice.cmd and cache PocketTTS and Mya-03 before offline proof.")
    return issues


def _gpu_name():
    if os.name != "nt":
        return None
    return subprocess.check_output(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
         "(Get-CimInstance Win32_VideoController).Name -join ', '"],
        timeout=8, text=True, stderr=subprocess.DEVNULL).strip() or None


def environment(folder):
    import platform
    import shutil
    import psutil
    try:
        gpu = _gpu_name()
        gpu_error = None if gpu else ("empty" if os.name == "nt" else "unsupported")
    except (OSError, subprocess.SubprocessError, UnicodeError) as exc:
        gpu, gpu_error = None, type(exc).__name__
    return dict(gpu_error=gpu_error, os=platform.platform(), python=platform.python_version(), gpu=gpu,
                disk_free=shutil.disk_usage(folder).free, ram_free=psutil.virtual_memory().available,
                webview2=None, model=None, loopback=None)


class CleanupFailed(OSError):
    """The supervisor could not confirm that the probe exited."""


@contextmanager
def _probe_process(command):
    env = dict(os.environ, PYTHONUTF8="1", PYTHONPATH="")
    if os.name != "nt":
        child = subprocess.Popen(command, cwd=ROOT, env=env, start_new_session=True)
        yield child
        return

    # The isolated launcher cannot spawn the probe until it is inside our
    # non-inheritable, kill-on-close Job. EOF (including parent death) aborts.
    import ctypes as ct
    from ctypes import wintypes as wt

    class Limits(ct.Structure):
        _fields_ = [("process_time", ct.c_int64), ("job_time", ct.c_int64),
                    ("flags", wt.DWORD), ("min_working", ct.c_size_t),
                    ("max_working", ct.c_size_t), ("active", wt.DWORD),
                    ("affinity", ct.c_size_t), ("priority", wt.DWORD),
                    ("scheduling", wt.DWORD)]

    class Extended(ct.Structure):
        _fields_ = [("limits", Limits), ("io", ct.c_uint64 * 6),
                    ("memory", ct.c_size_t * 4)]

    kernel = ct.WinDLL("kernel32", use_last_error=True)
    def bind(name, result, *args):
        fn = getattr(kernel, name)
        fn.argtypes, fn.restype = args, result
        return fn

    handle = wt.HANDLE
    create = bind("CreateJobObjectW", handle, ct.c_void_p, wt.LPCWSTR)
    configure = bind("SetInformationJobObject", wt.BOOL, handle, ct.c_int,
                     ct.c_void_p, wt.DWORD)
    assign = bind("AssignProcessToJobObject", wt.BOOL, handle, handle)
    close = bind("CloseHandle", wt.BOOL, handle)
    job = create(None, None)
    if not job:
        raise ct.WinError(ct.get_last_error())
    try:
        info = Extended()
        info.limits.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not configure(job, 9, ct.byref(info), ct.sizeof(info)):
            raise ct.WinError(ct.get_last_error())
        launcher = ("import sys,subprocess; "
                    "sys.exit(subprocess.call(sys.argv[1:], stdin=subprocess.DEVNULL) "
                    "if sys.stdin.buffer.read(1)==b'1' else 125)")
        child = subprocess.Popen([sys.executable, "-I", "-S", "-c", launcher, *command],
                                 cwd=ROOT, env=env, stdin=subprocess.PIPE,
                                 creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        try:
            if not assign(job, int(child._handle)):
                raise ct.WinError(ct.get_last_error())
            child.stdin.write(b"1")
            child.stdin.close()
            yield child
        finally:
            # Close before waiting, including when the root has already exited.
            if not close(job):
                raise CleanupFailed("Windows job close failed")
            job = None
            child.stdin.close()
            try:
                child.wait(timeout=10)
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise CleanupFailed("Windows launcher still running") from exc
    finally:
        if job and not close(job):
            raise CleanupFailed("Windows job cleanup failed")


def _kill_tree(child, grace=5.0):
    """Reap the private POSIX group even if its leader has exited."""
    pgid = child.pid  # start_new_session makes the child a group leader

    def group_alive():
        try:
            os.killpg(pgid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return True

    def signal_group(sig):
        try:
            os.killpg(pgid, sig)
        except ProcessLookupError:
            pass

    if not group_alive():
        return
    signal_group(signal.SIGTERM)
    # Poll rather than sleep the full grace: a cooperative tree dies at
    # once. child.poll() reaps the child so its zombie cannot keep the
    # group looking alive; a grandchild ignoring SIGTERM keeps the group
    # alive until the grace expires and SIGKILL finishes it.
    for sig in (None, signal.SIGKILL):
        if sig is not None:
            if not group_alive():
                return
            signal_group(sig)
        deadline = time.monotonic()+grace
        while time.monotonic() < deadline:
            child.poll()
            if not group_alive():
                return
            time.sleep(.05)
    if child.poll() is None:
        try:
            child.kill()
        except ProcessLookupError:
            pass
        child.wait(timeout=3)
    if group_alive():
        import psutil
        for process in psutil.process_iter():
            try:
                if os.getpgid(process.pid) == pgid and process.status() != psutil.STATUS_ZOMBIE:
                    raise CleanupFailed("Proof descendant still running")
            except (ProcessLookupError, psutil.NoSuchProcess):
                continue
            except psutil.Error as exc:
                raise CleanupFailed("Cannot verify proof group") from exc


def execute(command, directory, timeout, grace=5.0):
    if (directory/"STOP").exists():
        return "stopped"
    with _probe_process(command) as child:
        until = time.monotonic()+timeout
        outcome = None
        try:
            while child.poll() is None:
                if (directory/"STOP").exists():
                    outcome = "stopped"
                    break
                if time.monotonic() >= until:
                    outcome = "timeout"
                    break
                time.sleep(.2)
            if outcome is None:
                outcome = "crash" if child.returncode else "pass"
            return outcome
        except KeyboardInterrupt:
            outcome = "stopped"
            raise
        finally:
            if os.name != "nt":
                try:
                    _kill_tree(child, grace)
                except (OSError, subprocess.SubprocessError) as exc:
                    raise CleanupFailed("Proof process cleanup uncertain") from exc


def checkpoint(folder, record):
    data = dict(record, sha256=checksum(record))
    path = folder/"suite.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf8")
    tmp.replace(path)
    regenerate(folder)


def regenerate(folder):
    row = json.loads((folder/"suite.json").read_bytes())
    if row.pop("sha256") != checksum(row) or row["schema"] != 2:
        raise ValueError("Invalid suite")
    if row["status"] == "pass" and row["completed"] != [name for name, _ in STEPS]:
        raise ValueError("Incomplete suite")
    lines = [f'# Laptop proof · {row["mode"]} · {row["status"]}', str(row["active"])]
    lines.extend(row.get("fixes", []))
    lines.append(json.dumps(row["environment"], ensure_ascii=False))
    for name in row["completed"]:
        probe = read(folder, name, row["mode"])
        if probe["sha256"] != row["receipts"][name] or probe["result"] != "pass":
            raise ValueError("Receipt changed")
        lines.append(summary(probe))
    (folder/"REPORT.md").write_text("\n\n".join(lines).replace(str(Path.home()), "~").replace(json.dumps(str(Path.home()))[1:-1], "~")+"\n", encoding="utf8")


def suite(folder, mode, seconds):
    if any(p.name != "STOP" for p in folder.iterdir()):
        raise FileExistsError("Use a fresh proof directory")
    record = dict(schema=2, mode=mode, status="running", active=None, completed=[], receipts={})
    if (folder/"STOP").exists():
        record.update(status="stopped", environment={})
        checkpoint(folder, record)
        return record
    record["environment"] = {} if dependencies() else environment(folder)
    issues = preflight(record["environment"]) if mode == "real" else dependencies()
    if (folder/"STOP").exists():
        record.update(status="stopped")
        checkpoint(folder, record)
        return record
    if issues:
        print(*issues, sep="\n")
        record.update(status="preflight-failed", fixes=issues)
        checkpoint(folder, record)
        return record
    for name, script in STEPS:
        record["active"] = name
        checkpoint(folder, record)
        command = [sys.executable, "-s", str(ROOT/"tools"/(script+".py")), "--out", str(folder)]
        if mode == "real":
            command.append("--real")
        if name == "soak":
            command.extend(["--seconds", str(seconds)])
        try:
            outcome = execute(command, folder, seconds+300 if name == "soak" else 1800)
            if outcome != "pass":
                record["status"] = outcome
                break
            row = read(folder, name, mode)
            if row["result"] != "pass":
                raise ValueError()
            if name == "native":
                record["environment"]["webview2"] = row["metrics"]["webview2"]
            record["receipts"][name] = row["sha256"]
            record["completed"].append(name)
        except KeyboardInterrupt:
            record["status"] = "stopped"
            break
        except CleanupFailed:
            record.update(status="cleanup-failed", fixes=[
                "Proof process may still be running. Check the active probe before retrying."])
            break
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, AttributeError):
            record["status"] = "invalid-or-missing-proof"
            break
    else:
        record.update(status="pass", active=None)
    checkpoint(folder, record)
    return record


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--real", action="store_true")
    parser.add_argument("--seconds", type=int, default=7200)
    parser.add_argument("--out", type=Path, default=Path.home()/"CETI-Proof")
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    if args.verify:
        try:
            regenerate(args.verify)
            return int(json.loads((args.verify/"suite.json").read_bytes())["status"] != "pass")
        except (OSError, ValueError, KeyError, TypeError) as error:
            print(f"Invalid proof suite: {error}", file=sys.stderr)
            return 1
    mode = "real" if args.real else "fixture"
    try:
        return start_suite(args, mode)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"Cannot complete proof ({type(exc).__name__}). Check the proof folder, free space and permissions.",
              file=sys.stderr)
        return 1


def start_suite(args, mode):
    directory = args.out.resolve()/(mode+"-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    directory.mkdir(parents=True)
    print(directory, flush=True)
    return int(suite(directory, mode, args.seconds)["status"] != "pass")


if __name__ == "__main__":
    sys.exit(main())

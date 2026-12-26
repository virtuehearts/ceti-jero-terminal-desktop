"""One-shot diskless QEMU tool. No host interpreter fallback."""

import hashlib, os, secrets, shutil, stat, subprocess, tarfile, tempfile, threading, time
from pathlib import Path


def qemu():
    for p in [
        Path(os.environ.get("ProgramFiles", "C:/Program Files"))
        / "qemu/qemu-system-x86_64.exe",
        Path(shutil.which("qemu-system-x86_64") or "."),
    ]:
        if p.is_file():
            return p.resolve()
    raise ValueError("QEMU is missing. Use Install QEMU, then restart the desktop.")


def record(name, mode, data=b"", dev=(0, 0), ino=1):
    b = name.encode() + b"\0"
    fields = [ino, mode, 0, 0, 1, 0, len(data), 0, 0, *dev, len(b), 0]
    head = b"070701" + "".join("%08x" % i for i in fields).encode() + b
    return head + b"\0" * (-len(head) % 4) + data + b"\0" * (-len(data) % 4)


def base(packages, dest):
    entries = {
        "dev": (0o40755, b""),
        "tmp": (0o41777, b""),
        "work": (0o40755, b""),
        "proc": (0o40555, b""),
        "etc": (0o40755, b""),
    }
    for pkg in packages:
        with tarfile.open(pkg, mode="r:gz", ignore_zeros=True) as t:
            for m in t:
                n = m.name.rstrip("/")
                if (
                    not n.startswith(("usr/", "lib/", "bin/"))
                    or ".." in n.split("/")
                    or "__pycache__" in n
                    or n.startswith(("usr/share", "usr/include"))
                ):
                    continue
                parent = n.rpartition("/")[0]
                while parent:
                    entries.setdefault(parent, (0o40755, b""))
                    parent = parent.rpartition("/")[0]
                if m.isfile():
                    entries[n] = (
                        stat.S_IFREG | (m.mode & 0o755),
                        t.extractfile(m).read(),
                    )
                if m.issym():
                    entries[n] = (0o120777, m.linkname.encode())
    for app in (
        "sh",
        "echo",
        "ls",
        "grep",
        "cat",
        "wc",
        "sed",
        "awk",
        "head",
        "tail",
        "sort",
        "cut",
        "date",
        "uname",
        "id",
        "find",
        "printf",
        "mkdir",
        "rm",
        "mv",
        "cp",
        "sleep",
        "env",
        "true",
        "false",
    ):
        entries["bin/" + app] = (0o120777, b"busybox")
    entries["etc/passwd"] = (
        0o100644,
        b"root:x:0:0::/:/bin/sh\nrunner:x:1000:1000::/tmp:/bin/sh\n",
    )
    entries["etc/group"] = (0o100644, b"root:x:0:\nrunner:x:1000:\n")
    with dest.open("wb") as f:
        for i, (name, (mode, data)) in enumerate(sorted(entries.items()), 1):
            f.write(record(name, mode, data, ino=i))
        f.write(record("dev/console", 0o20600, dev=(5, 1)))
        f.write(record("dev/null", 0o20666, dev=(1, 3)))
        f.write(record("dev/urandom", 0o20444, dev=(1, 9)))


def execute(d, run, assets, fetch, cancel, progress, extra=()):
    exe = qemu()
    lang = d["lang"]
    seconds = int(d.get("seconds", 300))
    if seconds not in (60, 300, 600, 900):
        raise ValueError("Unsupported time limit")
    code = d["code"].encode()
    if not code or len(code) > 64000:
        raise ValueError("Enter up to 64 KB of Python or shell code.")
    cmd = {
        "python": "/usr/bin/python3.12 -I -B /work/task",
        "shell": "/bin/sh /work/task",
    }[lang]
    accel = "whpx" if d.get("whpx", True) else "tcg"
    guest = run / "guest"
    guest.mkdir(exist_ok=True, parents=True)
    kernel = fetch("guest/kernel")
    key = hashlib.sha256(str(assets).encode()).hexdigest()[:12]
    image = guest / ("root-" + key + ".cpio")
    if not image.exists():
        pkgs = [fetch(k) for k in assets if k.endswith(".apk")]
        progress("Building a diskless Alpine guest")
        part = image.with_suffix(".part")
        base(pkgs, part)
        part.replace(image)
    mark = secrets.token_hex(10)
    init = f"""#!/bin/sh
export PATH=/bin:/usr/bin
/bin/busybox mount -t proc proc /proc
cd /tmp
ulimit -c 0
echo START{mark}
/bin/busybox su -s /bin/sh runner -c '{cmd}' </dev/null
result=$?
echo
echo END{mark}$result
/bin/busybox reboot -f
""".encode()
    with tempfile.TemporaryDirectory(dir=guest) as tmp:
        disk = Path(tmp) / "run.cpio"
        shutil.copyfile(image, disk)
        with disk.open("ab") as f:
            f.write(record("work/task", 0o100444, code))
            f.write(record("init", 0o100755, init))
            f.write(record("TRAILER!!!", 0))
        args = [
            exe,
            *extra,
            "-no-user-config",
            "-nodefaults",
            "-machine",
            "pc",
            "-accel",
            accel,
            "-m",
            "512",
            "-smp",
            "1",
            "-display",
            "none",
            "-monitor",
            "none",
            "-serial",
            "stdio",
            "-nic",
            "none",
            "-no-reboot",
            "-kernel",
            kernel,
            "-initrd",
            disk,
            "-append",
            "console=ttyS0 rdinit=/init quiet panic=1 random.trust_cpu=on",
        ]
        progress("QEMU · " + accel.upper() + " · running without network")
        p = subprocess.Popen(
            args,
            cwd=tmp,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        buf = bytearray()

        def drain():
            while data := p.stdout.read(4096):
                buf.extend(data)
                if len(buf) > 131072:
                    p.kill()
                    break

        t = threading.Thread(target=drain, daemon=True)
        t.start()
        limit = time.monotonic() + seconds
        try:
            while p.poll() is None:
                if cancel.is_set() or time.monotonic() > limit:
                    raise ValueError("Guest stopped or time limit reached.")
                time.sleep(0.1)
        finally:
            if p.poll() is None:
                p.kill()
            p.wait()
            t.join(3)
            p.stdout.close()
        if len(buf) > 131072:
            raise ValueError("Guest output limit reached.")
        raw = buf.decode("utf8", "replace").replace("\r", "")
        _, start, body = raw.partition("START" + mark + "\n")
        output, end, rc = body.rpartition("END" + mark)
        if not start or not end:
            raise ValueError(
                "Guest did not finish. Check virtualization and QEMU. " + raw[-450:]
            )
        return {
            "text": output.rstrip(),
            "rc": int(rc.splitlines()[0]),
            "backend": accel,
        }

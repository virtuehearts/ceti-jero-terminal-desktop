"""Print a draft from existing package evidence only. No build, tag or upload."""
import argparse
import re
from pathlib import Path
from tools.package_release import package_check, _digest


def draft(changelog, archive, *, fixture=True):
    match = re.fullmatch(r"CETI-Jero-Terminal-(\d+\.\d+\.\d+)\.zip",archive.name)
    if not match:
        raise ValueError("Expected a versioned CETI-Jero-Terminal archive")
    version = match[1]
    sections = re.split(r"(?m)^## ", changelog.read_text("utf8"))[1:]
    matches = [part.strip() for part in sections if part.startswith(version+" (")]
    if len(matches) != 1:
        raise ValueError("Missing or ambiguous changelog version")
    files = package_check(archive)
    manifest = archive.with_suffix(".manifest.json")
    label = "Fixture draft" if fixture else "Release draft"
    return (f"# {label} · CETI Jero Terminal v{version}\n\n## {matches[0]}\n\n"
            f"## Verified files\n\n{len(files)} entries, {archive.stat().st_size:,} archive bytes.\n\n"
            f"```text\n{_digest(archive)}  {archive.name}\n{_digest(manifest)}  {manifest.name}\n```\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("--changelog", type=Path, default=Path("CHANGELOG.md"))
    parser.add_argument("--fixture",action="store_true")
    args = parser.parse_args()
    try:
        print(draft(args.changelog,args.archive,fixture=args.fixture))
    except (ValueError, OSError, KeyError):
        parser.exit(1,"Draft blocked. Check version, changelog, manifest and SHA256SUMS.\n")

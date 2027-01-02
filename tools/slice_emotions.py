"""Rebuild Mya sprites from the original 1152x1536 sheet using ImageMagick 7."""
from pathlib import Path
import subprocess
import sys

NAMES = ("neutral joy sadness anger surprise fear disgust smug confused "
         "excited worried shy tired determined mischievous love").split()


def slice_sheet(source):
    size = subprocess.check_output(["magick", "identify", "-format", "%wx%h", source])
    if size != b"1152x1536":
        raise ValueError("Expected original 1152x1536 sheet")
    folder = Path(__file__).resolve().parents[1] / "assets/emotions"
    folder.mkdir(exist_ok=True)
    for index, name in enumerate(NAMES):
        row, col = divmod(index, 4)
        x, y = (61, 329, 597, 865)[col], (232, 539, 846, 1153)[row]
        subprocess.run(["magick", source, "-crop", f"224x224+{x}+{y}", "+repage",
                        "-strip", "-quality", "94", str(folder / (name + ".webp"))],
                       check=True)


if __name__ == "__main__":
    slice_sheet(sys.argv[1])

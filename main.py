"""Entrypoint for the Astral Age Sprint bounty (program/v1).

The video was made before entry by make_video.py (see SCENES.md) and is
shipped in this repository as video.mp4; its sheet of 8 stills is
keyframes.jpg. This program only hands the sheet to make.fun: it copies
keyframes.jpg to /output/entry.png and prints that path.
Standard library only.
"""

import os
import shutil

out = os.path.join(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"), "entry.png")
shutil.copyfile(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "keyframes.jpg"),
    out,
)
print(out)

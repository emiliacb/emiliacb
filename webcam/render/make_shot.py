#!/usr/bin/env python3
"""make_shot.py SHOT MODEL ENGINE RES SPP > shot.jolt  (inlines lookdev.jolt.in)."""
import sys, pathlib
here = pathlib.Path(__file__).parent
shot, model, engine, res, spp = sys.argv[1:6]
look = (here / "lookdev.jolt.in").read_text().replace("@MODEL@", model)
src = (here / f"shot_{shot}.jolt.in").read_text()
print(src.replace("@LOOKDEV@", look).replace("@ENGINE@", engine).replace("@RES@", res).replace("@SPP@", spp))

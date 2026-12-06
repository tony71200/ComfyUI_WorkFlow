"""Create srcs/src_20261206_moss_edit: the first 6 images of src_20261201 + one .txt edit instruction each.

usage: make_edit_set.py  (idempotent; refuses to touch a folder holding files it did not write)"""
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import moss_text as M  # noqa: E402

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    dst = M.SRC_EDIT
    dst.mkdir(parents=True, exist_ok=True)
    mine = {n for n, _ in M.EDIT_SET} | {Path(n).stem + ".txt" for n, _ in M.EDIT_SET}
    extra = [p.name for p in dst.iterdir() if p.name not in mine]
    assert not extra, ("unexpected files in", dst, extra)
    for name, instruction in M.EDIT_SET:
        shutil.copy2(M.SRC_I2I / name, dst / name)
        (dst / (Path(name).stem + ".txt")).write_text(instruction + "\n", encoding="utf-8")
    print(sorted(p.name for p in dst.iterdir()))

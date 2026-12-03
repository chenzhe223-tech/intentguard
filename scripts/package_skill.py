#!/usr/bin/env python3
"""Build a deterministic portable skill zip; no account-side installation."""
import argparse
import pathlib
import zipfile

ROOT=pathlib.Path(__file__).resolve().parents[1]
FILES=("SKILL.md","README.md","GLOBAL-INSTRUCTIONS.txt","LICENSE","requirements-vision.txt",
       "ROADMAP.md","CHANGELOG.md")
FOLDERS=("scripts","references","examples","regressions")
def build(output):
    output=pathlib.Path(output)
    output.parent.mkdir(parents=True,exist_ok=True)
    paths=[ROOT/name for name in FILES]
    for folder in FOLDERS:
        paths.extend(p for p in (ROOT/folder).rglob("*") if p.is_file()
            and p.suffix in (".py",".md",".json",".txt") and "__pycache__" not in p.parts)
    with zipfile.ZipFile(output,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for p in sorted(paths):
            if p.is_symlink():
                raise ValueError("unexpected symlink in package")
            info=zipfile.ZipInfo("intentguard/"+p.relative_to(ROOT).as_posix(),date_time=(2026,12,3,0,0,0))
            info.compress_type=zipfile.ZIP_DEFLATED
            info.external_attr=0o100644<<16
            z.writestr(info,p.read_bytes())
    return output
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--output",required=True)
    print(build(p.parse_args().output))

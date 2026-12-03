#!/usr/bin/env python3
"""Reproducible labeled raster benchmark for pixel-triage checks only."""
import json
import pathlib
import tempfile
import sys
from pixel_review import assess
from series_integrity import Image

def evaluate():
    if Image is None:
        raise RuntimeError("Install requirements-vision.txt to run actual pixel benchmark")
    with tempfile.TemporaryDirectory() as d:
        root=pathlib.Path(d)
        def make(name,colors):
            im=Image.new("RGB",(96,128),colors[0])
            if len(colors)>1:
                im.paste(colors[1],(0,0,48,128))
            p=root/(name+".png")
            im.save(p)
            return p
        a=make("uniform",[(255,255,255)])
        b=make("split",[(0,0,0),(255,255,255)])
        c=make("split_variant",[(2,2,2),(253,253,253)])
        e=make("different",[(255,0,0),(0,0,255)])
        cases=[("blank-positive","nearly_uniform",True,[("a",a)]),
               ("blank-negative","nearly_uniform",False,[("a",b)]),
               ("duplicate-positive","near_duplicate_candidate",True,[("a",b),("b",c)]),
               ("duplicate-negative","near_duplicate_candidate",False,[("a",b),("b",e)])]
        rows=[]
        for name,kind,label,paths in cases:
            report=assess(paths)
            predicted=any(f["kind"]==kind for f in report["findings"])
            rows.append({"case":name,"expected":label,"observed":predicted,"correct":label==predicted})
        return {"scope":"Four designed synthetic raster cases; not a general visual accuracy estimate",
                "cases":rows,"false_positives":sum(not r["expected"] and r["observed"] for r in rows),
                "false_negatives":sum(r["expected"] and not r["observed"] for r in rows)}
if __name__=="__main__":
    r=evaluate()
    print(json.dumps(r,indent=2))
    sys.exit(0 if all(x["correct"] for x in r["cases"]) else 1)

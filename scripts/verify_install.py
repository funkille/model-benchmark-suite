#!/usr/bin/env python3
"""Offline installation and end-to-end state-machine check."""
from __future__ import annotations
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
PY=sys.executable
RUNNER=ROOT/"scripts"/"benchmark.py"


def call(*args):
    p=subprocess.run([PY,str(RUNNER),*args],cwd=ROOT,text=True,capture_output=True,timeout=60)
    if p.returncode:
        raise RuntimeError(p.stdout+p.stderr)
    return p.stdout.strip()


def main():
    bank=json.loads((ROOT/"references"/"task-bank.json").read_text(encoding="utf-8"))
    keys=json.loads((ROOT/"references"/"grading-key.json").read_text(encoding="utf-8"))["keys"]
    ids=[x["id"] for x in bank["tasks"]]
    assert len(ids)==len(set(ids))==75
    assert set(ids)==set(keys)
    for task in bank["tasks"]:
        for rel in task.get("assets",[]):
            path=ROOT/rel; assert path.exists() and path.stat().st_size>100, path
        if task.get("workspace"):
            assert (ROOT/"assets"/"workspaces"/task["workspace"]).is_dir()
    with tempfile.TemporaryDirectory() as td:
        start=json.loads(call("start","--profile","smoke","--seed","7","--target-name","self-test","--output-dir",td))
        run=Path(start["run_dir"]); assert start["tasks"]==15
        call("capabilities","--run",str(run),"--image","supported","--pdf","supported","--audio","degraded","--video","degraded","--shell","supported","--filesystem","supported","--tool-trace-available","false")
        while True:
            env=json.loads(call("next","--run",str(run)))
            if env.get("complete"): break
            response=run/"pending-response.txt"; response.write_text("self-test placeholder",encoding="utf-8")
            call("submit","--run",str(run),"--response-file",str(response))
        call("freeze","--run",str(run)); call("grade-objective","--run",str(run)); call("export-judge","--run",str(run)); call("human-packet","--run",str(run)); call("report","--run",str(run))
        report=json.loads((run/"report.json").read_text(encoding="utf-8")); assert report["scheduled"]==15; assert (run/"report.md").exists()
    print("verify_install: OK")


if __name__=="__main__": main()

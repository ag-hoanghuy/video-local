"""Draw the first/last frames a rea-video remake plan asks for, with the local FLUX.2 klein engine.

rea-video writes the image tasks into breakdown.json (production_plan.image_tasks): a prompt, the
reference files and a target such as remake/redrawn/shot003.png. This script runs them in order
through ComfyUI on this PC, so `rea-video remake-plan` then finds the redrawn frames.

    python tools/make_first_frames.py <rea-video package dir> [--ref nhanvat.png --ref sanpham.png]
                                      [--only 3,5] [--skip-source] [--overwrite] [--dry-run]

--ref          extra reference images sent with every task (character, product...): keeps faces and outfits.
--skip-source  never send frames taken from the original video (only your own references and anchors).
--source-for-t2i  also send the original frame to tasks the plan marks text-to-image (off by default:
               rea-video lists it there only for comparison, and sending it tends to copy the original's people).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "capsule-cinema" / "lib"))
sys.path.insert(0, str(ROOT / "capsule-cinema" / "scripts"))

BACKTICK = re.compile(r"`([^`]+)`")
SHOT_NO = re.compile(r"#\s*(\d+)")


def task_refs(task: dict, bdir: Path, skip_source: bool, source_for_t2i: bool = False) -> tuple[list[Path], list[str]]:
    """Reference files for one task, in plan order; notes for anything that could not be found or was left out."""
    refs: list[Path] = []
    notes: list[str] = []
    idx = int(task["shot"])
    if task.get("method") == "t2i" and not source_for_t2i:
        skip_source = True
    for text in task.get("refs") or []:
        paths = BACKTICK.findall(text)
        if paths:
            for rel in paths:
                p = (bdir / rel) if not Path(rel).is_absolute() else Path(rel)
                from_source = rel.startswith(("remake/refs/", "frames/", "keyframes/")) or "source" in text.lower() or "原片" in text
                if skip_source and from_source:
                    notes.append(f"left out original-video frame {rel}")
                    continue
                if p.is_file():
                    refs.append(p)
                else:
                    notes.append(f"missing reference {rel}")
            continue
        if task.get("role") == "last_frame":  # "this shot's generated first frame"
            p = bdir / "remake" / "redrawn" / f"shot{idx:03d}.png"
        else:  # "anchor frame from shot #a"
            m = SHOT_NO.search(text)
            if not m:
                continue
            p = bdir / "remake" / "redrawn" / f"shot{int(m.group(1)):03d}.png"
        if p.is_file():
            refs.append(p)
        else:
            notes.append(f"anchor not drawn yet: {p.relative_to(bdir)}")
    return refs, notes


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("package", help="rea-video package directory (has breakdown.json)")
    ap.add_argument("--ref", action="append", default=[], help="extra reference image for every task (repeatable)")
    ap.add_argument("--only", default="", help="comma-separated shot numbers")
    ap.add_argument("--skip-source", action="store_true", help="never send frames of the original video")
    ap.add_argument("--source-for-t2i", action="store_true", help="send the original frame to text-to-image tasks too")
    ap.add_argument("--overwrite", action="store_true", help="redraw targets that already exist")
    ap.add_argument("--aspect-ratio", default=None, help="override the plan's aspect ratio")
    ap.add_argument("--dry-run", action="store_true", help="print the tasks, generate nothing")
    args = ap.parse_args()

    bdir = Path(args.package).expanduser().resolve()
    bfile = bdir / "breakdown.json"
    if not bfile.is_file():
        print(f"no breakdown.json in {bdir}", file=sys.stderr)
        return 2
    b = json.loads(bfile.read_text(encoding="utf-8"))
    tasks = (b.get("production_plan") or {}).get("image_tasks") or []
    if not tasks:
        print("the plan has no image tasks (run `rea-video plan <dir> --model local-wan-2.2` first)")
        return 0
    only = {int(x) for x in args.only.split(",") if x.strip()}
    extra = [Path(p).expanduser().resolve() for p in args.ref]
    for p in extra:
        if not p.is_file():
            print(f"--ref not found: {p}", file=sys.stderr)
            return 2
    ar = args.aspect_ratio or str((b.get("source") or {}).get("aspect_ratio") or "9:16")

    tool = None
    if not args.dry_run:
        from env_loader import load_video_agent_env

        load_video_agent_env(ROOT / "capsule-cinema")
        from custom_tools.comfyui_local.image_tool import LocalFlux2ImageGeneratorTool

        tool = LocalFlux2ImageGeneratorTool()

    failed = 0
    # first frames before last frames, in shot order, so anchors exist before the shots that use them
    for task in sorted(tasks, key=lambda t: (t.get("role") != "first_frame", int(t["shot"]))):
        if only and int(task["shot"]) not in only:
            continue
        target = bdir / task["target"]
        if target.is_file() and not args.overwrite:
            print(f"shot {task['shot']} {task['role']}: exists, skipped ({task['target']})")
            continue
        refs, notes = task_refs(task, bdir, args.skip_source, args.source_for_t2i)
        refs = list(dict.fromkeys(extra + refs))
        line = f"shot {task['shot']} {task['role']} ({task.get('method', '?')}): {len(refs)} ref(s) -> {task['target']}"
        if args.dry_run:
            print(line)
            print(f"   prompt: {task['prompt'][:160]}{'…' if len(task['prompt']) > 160 else ''}")
            for r in refs:
                print(f"   ref: {r}")
            for n in notes:
                print(f"   ! {n}")
            continue
        print(line + " ...", flush=True)
        res = tool._run(prompt=task["prompt"], output_path=str(target), aspect_ratio=ar,
                        reference_image_paths=[str(r) for r in refs])
        if res.get("success"):
            print(f"   done in {res.get('seconds')} s" + (f" ({res['warning']})" if res.get("warning") else ""))
        else:
            failed += 1
            print(f"   FAILED: {res.get('error')}")
        for n in notes:
            print(f"   ! {n}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

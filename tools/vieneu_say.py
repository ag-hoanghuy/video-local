"""Read lines aloud with VieNeu-TTS (local Vietnamese voices). Runs in VieNeu's own venv (vieneu\\.venv), so its
libraries never mix with ComfyUI's or capsule-cinema's. tools/make_voice.py calls it; you do not need to.

  vieneu\\.venv\\Scripts\\python.exe tools\\vieneu_say.py --list        the voices you can use with --giong
  vieneu\\.venv\\Scripts\\python.exe tools\\vieneu_say.py jobs.json     {"voice": "...", "items": [{"text", "dest"}]}

The model (about 0.5 GB) is downloaded on first use. VieNeu-TTS v3 Turbo is Apache-2.0.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import unicodedata
import warnings
from pathlib import Path


def key(name: str) -> str:
    return unicodedata.normalize("NFC", name).strip().casefold()


def plain(name: str) -> str:
    """Without accents, so "Hai Dang" typed in a console finds "Hải Đăng"."""
    s = unicodedata.normalize("NFD", key(name).replace("đ", "d"))
    return "".join(c for c in s if not unicodedata.combining(c))


MODEL_DIR = "models--pnnbao-ump--VieNeu-TTS-v3-Turbo"


def model_cached() -> bool:
    home = os.environ.get("HF_HOME") or os.path.join(os.path.expanduser("~"), ".cache", "huggingface")
    return (Path(os.environ.get("HF_HUB_CACHE") or os.path.join(home, "hub")) / MODEL_DIR).is_dir()


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    warnings.filterwarnings("ignore")
    if not argv:
        print(__doc__)
        return 2
    # model already downloaded: load it without asking the internet, so it works offline
    went_offline = "HF_HUB_OFFLINE" not in os.environ and model_cached()
    if went_offline:
        os.environ["HF_HUB_OFFLINE"] = "1"
    try:
        from vieneu import Vieneu

        tts = Vieneu()
    except Exception:
        if not went_offline:
            raise
        # something is missing from the downloaded copy (e.g. a newer vieneu needs another file): fetch it once
        return subprocess.run([sys.executable, "-X", "utf8", __file__, *argv], env={**os.environ, "HF_HUB_OFFLINE": "0"}).returncode
    presets = tts.list_preset_voices()  # [(label, name)]
    if argv[0] == "--list":
        for label, _ in presets:
            print(label)
        return 0

    job = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    names = {key(name): name for _, name in presets}
    no_accents = {plain(name): name for _, name in presets}
    voice = names.get(key(job["voice"])) or no_accents.get(plain(job["voice"]))
    if not voice:
        print(f"LỖI: VieNeu không có giọng '{job['voice']}'. Các giọng có:", file=sys.stderr)
        for label, _ in presets:
            print("  " + label, file=sys.stderr)
        return 3
    for i, it in enumerate(job["items"], 1):
        t = time.time()
        audio = tts.infer(it["text"], voice=voice)
        tts.save(audio, it["dest"])
        print(f"    VieNeu {i}/{len(job['items'])}: {time.time() - t:.1f} s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

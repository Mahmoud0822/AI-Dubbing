from pathlib import Path
from huggingface_hub import HfApi, hf_hub_download
import argparse
import shutil

REPO_ID = "rhasspy/piper-voices"
REPO_TYPE = "model"
BASE_PREFIX = "en/en_US"

# Candidate male-ish names to try automatically
CANDIDATES = ["kyle", "norman", "joe", "ryan"]


def list_us_voices():
    api = HfApi()
    files = api.list_repo_files(REPO_ID, repo_type=REPO_TYPE, revision="main")
    # Collect voice dirs under en/en_US/<voice>/medium/
    voices = {}
    for f in files:
        if not f.startswith(f"{BASE_PREFIX}/"):
            continue
        parts = f.split("/")
        if len(parts) < 5:
            continue
        _, _, voice_dir, quality, fname = parts[-5:]
        if quality != "medium":
            continue
        if not fname.endswith(".onnx") and not fname.endswith(".onnx.json"):
            continue
        voices.setdefault(voice_dir, set()).add(fname)
    return {v: sorted(list(names)) for v, names in voices.items()}


def ensure_voice(voice_name: str) -> Path:
    dest_dir = Path("piper/voices") / f"en_US-{voice_name}"
    dest_dir.mkdir(parents=True, exist_ok=True)

    # Try to download standard names first
    base = f"{BASE_PREFIX}/{voice_name}/medium/en_US-{voice_name}-medium.onnx"
    base_json = base + ".json"

    try:
        src = hf_hub_download(REPO_ID, filename=base, repo_type=REPO_TYPE)
        shutil.copy(src, dest_dir / Path(base).name)
    except Exception:
        # If exact name not found, list directory and pick first .onnx
        api = HfApi()
        files = api.list_repo_files(REPO_ID, repo_type=REPO_TYPE, revision="main")
        candidates = [f for f in files if f.startswith(f"{BASE_PREFIX}/{voice_name}/medium/") and f.endswith(".onnx")]
        if not candidates:
            raise FileNotFoundError(f"No ONNX found under {BASE_PREFIX}/{voice_name}/medium/")
        src = hf_hub_download(REPO_ID, filename=candidates[0], repo_type=REPO_TYPE)
        shutil.copy(src, dest_dir / Path(candidates[0]).name)

    try:
        srcj = hf_hub_download(REPO_ID, filename=base_json, repo_type=REPO_TYPE)
        shutil.copy(srcj, dest_dir / Path(base_json).name)
    except Exception:
        # Try to find any .onnx.json in the directory
        api = HfApi()
        files = api.list_repo_files(REPO_ID, repo_type=REPO_TYPE, revision="main")
        candidates = [f for f in files if f.startswith(f"{BASE_PREFIX}/{voice_name}/medium/") and f.endswith(".onnx.json")]
        if not candidates:
            print(f"Warning: no .onnx.json found for {voice_name}. The model may still load.")
        else:
            srcj = hf_hub_download(REPO_ID, filename=candidates[0], repo_type=REPO_TYPE)
            shutil.copy(srcj, dest_dir / Path(candidates[0]).name)

    return dest_dir


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--voice", help="Voice name under en/en_US (e.g., kyle)")
    args = parser.parse_args()

    if args.voice:
        dest = ensure_voice(args.voice)
        print("Downloaded into:", dest)
        return

    voices = list_us_voices()
    print("Available en_US voices (medium):", ", ".join(sorted(voices.keys())))

    for v in CANDIDATES:
        if v in voices:
            print(f"Attempting to download: {v}")
            dest = ensure_voice(v)
            print("Downloaded into:", dest)
            return

    raise SystemExit("No candidate male voices found automatically. Re-run with: python scripts/fetch_piper_voice.py --voice <name>")


if __name__ == "__main__":
    main()

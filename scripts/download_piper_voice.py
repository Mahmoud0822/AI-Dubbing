from huggingface_hub import hf_hub_download
from pathlib import Path
import shutil
import sys

VOICE_ID = sys.argv[1] if len(sys.argv) > 1 else "en_US-ryan"
BASE_PATH = Path("piper/voices") / VOICE_ID
BASE_PATH.mkdir(parents=True, exist_ok=True)

# Map voice_id -> file paths inside the HF dataset
voice_map = {
    # Correct HF layout is: en/<locale>/<voice>/medium/<file>
    "en_US-ryan": [
        "en/en_US/ryan/medium/en_US-ryan-medium.onnx",
        "en/en_US/ryan/medium/en_US-ryan-medium.onnx.json",
    ],
    "en_US-kyle": [
        "en/en_US/kyle/medium/en_US-kyle-medium.onnx",
        "en/en_US/kyle/medium/en_US-kyle-medium.onnx.json",
    ],
    "en_US-amy": [
        "en/en_US/amy/medium/en_US-amy-medium.onnx",
        "en/en_US/amy/medium/en_US-amy-medium.onnx.json",
    ],
}

files = voice_map.get(VOICE_ID)
if not files:
    print(f"Unsupported voice_id: {VOICE_ID}. Supported: {', '.join(voice_map.keys())}")
    sys.exit(1)

repo_id = "rhasspy/piper-voices"
repo_type = "dataset"

downloaded = []
for rel_path in files:
    print(f"Downloading {rel_path} ...")
    try:
        src = hf_hub_download(repo_id, filename=rel_path, repo_type=repo_type)
    except Exception as e:
        # Fallback: try quantized q8_0 for the .onnx file if it failed and looks like .onnx
        if rel_path.endswith(".onnx"):
            q8_rel = rel_path + ".q8_0"
            print(f"Primary not found, trying quantized: {q8_rel}")
            src = hf_hub_download(repo_id, filename=q8_rel, repo_type=repo_type)
        else:
            raise
    dst = BASE_PATH / Path(rel_path).name
    # If we downloaded quantized, rename destination accordingly
    if not Path(src).name.endswith(Path(rel_path).name):
        dst = BASE_PATH / Path(src).name
    shutil.copy(src, dst)
    downloaded.append(dst)

print("\nDownloaded files:")
for p in downloaded:
    print(" -", p)

print("\nDone. Set environment variables and restart the server:")
print(f"  PREFER_PIPER=1\n  DEFAULT_MALE_VOICE={VOICE_ID}\n  DEFAULT_FEMALE_VOICE=en_US-amy")
print("If /info doesn't show the voice, ensure files exist under:", BASE_PATH)

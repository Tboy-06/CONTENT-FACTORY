"""Download the local Llama 3.2 3B GGUF model into backend/models/ (path relative to this repo)."""
import os

from huggingface_hub import hf_hub_download

MODEL_REPO = "bartowski/Llama-3.2-3B-Instruct-GGUF"
FILENAME = "Llama-3.2-3B-Instruct-Q4_K_M.gguf"

REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
TARGET_DIR = os.path.join(REPO_ROOT, "backend", "models")

os.makedirs(TARGET_DIR, exist_ok=True)

print(f"Downloading {FILENAME} to {TARGET_DIR} ...")
local_path = hf_hub_download(repo_id=MODEL_REPO, filename=FILENAME, local_dir=TARGET_DIR)
# The old version also copied the ~2 GB file to the root of D:, which wasted the
# limited space on that drive; one copy in backend/models is enough.
print(f"Downloaded to {local_path}")

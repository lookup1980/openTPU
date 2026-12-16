"""Fetch only the data files used by the study's pytest runs, from the repository root."""
from pathlib import Path

from huggingface_hub import snapshot_download

FULL = ("*.json", "*.txt", "*.jinja", "*.safetensors")
CHAT = ("config.json", "tokenizer*.json", "chat_template.jinja")
CONFIG = ("config.json",)
SOURCES = [
    ("LiquidAI/LFM2.5-230M", "40cb2ad3b3044d5a41eee083a6103c8b523afa45", FULL),
    ("Qwen/Qwen3-0.6B", "c1899de289a04d12100db370d81485cdf75e47ca", FULL),
    ("Qwen/Qwen3.5-0.8B", "2fc06364715b967f1860aea9cf38778875588b17", FULL),
    ("Qwen/Qwen3.5-35B-A3B", "2508b2437e382c605eb0fc52b83f5545960f6b4a", CONFIG),
    ("google/gemma-4-E2B-it", "4adf15748de9e1a0097b6274cee9c15836c41c37", CHAT),
    ("google/gemma-4-E4B-it", "4ecc2ba63bcac23ba4a767fc87025b1450f84c9c", CONFIG),
    ("google/gemma-4-26B-A4B-it", "4d7ae4984b7db7de8f8457170b3f1a419ee76d52", CHAT),
]

if __name__ == "__main__":
    for repo, revision, patterns in SOURCES:
        target = Path("models") / repo.split("/")[1]
        print(repo, revision, flush=True)
        snapshot_download(repo, revision=revision, local_dir=target,
                          allow_patterns=list(patterns), ignore_patterns=["*/*"])
        assert (target / "config.json").is_file()
        if patterns == FULL:
            assert any(target.glob("*.safetensors"))

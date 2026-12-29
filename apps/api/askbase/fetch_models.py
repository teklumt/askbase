"""Downloads the two small ONNX models that retrieval uses. They run on CPU, for free.

- bge-small-en-v1.5: turns text into 384-dimension vectors (MIT license)
- ms-marco-MiniLM-L-6-v2: scores how well a passage answers a question (Apache 2.0)
"""

import httpx

from askbase.config import get_settings

BASE = "https://huggingface.co"
FILES = {
    "embed/model.onnx": "Xenova/bge-small-en-v1.5/resolve/main/onnx/model_quantized.onnx",
    "embed/tokenizer.json": "Xenova/bge-small-en-v1.5/resolve/main/tokenizer.json",
    "rerank/model.onnx": "Xenova/ms-marco-MiniLM-L-6-v2/resolve/main/onnx/model_quantized.onnx",
    "rerank/tokenizer.json": "Xenova/ms-marco-MiniLM-L-6-v2/resolve/main/tokenizer.json",
}


def main() -> None:
    root = get_settings().models_dir
    for name, source in FILES.items():
        target = root / name
        if target.exists():
            print(f"{name}: already here")
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_suffix(target.suffix + ".part")
        with httpx.stream("GET", f"{BASE}/{source}", follow_redirects=True, timeout=120) as reply:
            reply.raise_for_status()
            with partial.open("wb") as file:
                for block in reply.iter_bytes():
                    file.write(block)
        partial.rename(target)
        print(f"{name}: {target.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()

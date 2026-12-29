"""The embedding model and the cross-encoder, both run locally with ONNX Runtime."""

import asyncio
from functools import lru_cache
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import CompiledTokenizer, Padding, Tokenizer, Truncation

from askbase.config import get_settings

MAX_TOKENS = 512
BATCH = 16
# The bge models were trained with this prefix on queries, and none on passages.
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "

# Newer ONNX Runtime builds have usage telemetry. This turns it off.
ort.disable_telemetry_events()


class OnnxModel:
    def __init__(self, folder: Path) -> None:
        if not (folder / "model.onnx").exists():
            raise RuntimeError(f"No model in {folder}. Run `make models` first.")
        spec = Tokenizer.from_file(str(folder / "tokenizer.json"))
        spec.truncation = Truncation(max_length=MAX_TOKENS)
        spec.padding = Padding()
        self.tokenizer = spec.compile()
        self.session = ort.InferenceSession(
            str(folder / "model.onnx"), providers=["CPUExecutionProvider"]
        )

    def run(self, inputs: list[str] | list[tuple[str, str]]) -> np.ndarray:
        """First output of the model for each input, in the original order."""
        # Similar lengths are batched together so short texts aren't padded to the longest.
        order = sorted(range(len(inputs)), key=lambda i: len(str(inputs[i])))
        results: list[np.ndarray] = [np.empty(0)] * len(inputs)
        for start in range(0, len(order), BATCH):
            picked = order[start : start + BATCH]
            encoded = self.tokenizer.encode_batch([inputs[i] for i in picked])
            output = self.session.run(
                None,
                {
                    "input_ids": np.array([e.ids for e in encoded], dtype=np.int64),
                    "attention_mask": np.array([e.attention_mask for e in encoded], dtype=np.int64),
                    "token_type_ids": np.array([e.type_ids for e in encoded], dtype=np.int64),
                },
            )[0]
            for row, index in enumerate(picked):
                # [batch, tokens, dims] -> the first ([CLS]) token; [batch, 1] -> the score.
                results[index] = output[row][0]
        return np.stack(results)


@lru_cache
def _embedder() -> OnnxModel:
    return OnnxModel(get_settings().models_dir / "embed")


@lru_cache
def _cross_encoder() -> OnnxModel:
    return OnnxModel(get_settings().models_dir / "rerank")


@lru_cache
def _counter() -> CompiledTokenizer:
    spec = Tokenizer.from_file(str(get_settings().models_dir / "embed" / "tokenizer.json"))
    spec.truncation = None
    spec.padding = None
    return spec.compile()


def count_tokens(text: str) -> int:
    return len(_counter().encode(text, add_special_tokens=False).ids)


def embed_sync(texts: list[str]) -> np.ndarray:
    vectors = _embedder().run(texts)
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


async def embed_passages(texts: list[str]) -> np.ndarray:
    return await asyncio.to_thread(embed_sync, texts)


async def embed_query(text: str) -> np.ndarray:
    return (await asyncio.to_thread(embed_sync, [QUERY_PREFIX + text]))[0]


async def cross_encode(query: str, passages: list[str]) -> list[float]:
    pairs = [(query, passage) for passage in passages]
    scores = await asyncio.to_thread(_cross_encoder().run, pairs)
    return [float(score) for score in scores]

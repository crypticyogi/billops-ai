"""Turn text into vectors, so that texts with a similar meaning can be found.

The model runs on this computer. It is downloaded once by "python -m app.ingest".
"""

import hashlib
from functools import lru_cache
from pathlib import Path
from typing import Protocol

import httpx
import numpy as np
import onnxruntime
from tokenizers import Padding, Tokenizer, Truncation

DIMENSIONS = 384
MODEL_FOLDER = Path(__file__).parents[1] / ".models" / "bge-small-en-v1.5"
# A fixed version with checksums, so the files cannot change unnoticed.
MODEL_URL = (
    "https://huggingface.co/qdrant/bge-small-en-v1.5-onnx-q/resolve/"
    "aa8f8b060edb00e03bfdd08813a2949946c8ba55"
)
MODEL_FILES = {
    "model_optimized.onnx": "51f1bd0addd6e859e42c2c8021a5e5461385bb676a649f4b269aa445449f2431",
    "tokenizer.json": "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
}
# The model was trained with this prefix for questions, but not for documents.
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


class SearchNotReadyError(Exception):
    """The search model or the policies are missing. The message is safe to show."""


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class LocalEmbedder:
    def __init__(self, folder: Path = MODEL_FOLDER) -> None:
        if not all((folder / name).exists() for name in MODEL_FILES):
            raise SearchNotReadyError(
                "Policy search is not set up. Run: uv run python -m app.ingest"
            )
        tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        tokenizer.truncation = Truncation(512)  # the longest text this model can read
        tokenizer.padding = Padding()
        self._tokenizer = tokenizer.compile()
        self._session = onnxruntime.InferenceSession(
            str(folder / "model_optimized.onnx"), providers=["CPUExecutionProvider"]
        )

    def embed(self, texts: list[str]) -> list[list[float]]:
        encoded = self._tokenizer.encode_batch(texts)
        ids = np.array([item.ids for item in encoded], dtype=np.int64)
        mask = np.array([item.attention_mask for item in encoded], dtype=np.int64)
        output = self._session.run(
            None,
            {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)},
        )[0]
        vectors = np.asarray(output)[:, 0]  # this model puts the meaning in the first token
        vectors = vectors / np.linalg.norm(vectors, axis=1, keepdims=True)
        result: list[list[float]] = vectors.tolist()
        return result


@lru_cache(maxsize=1)
def get_embedder() -> Embedder:
    """Load the model on first use and keep it in memory."""
    return LocalEmbedder()


def download_model(folder: Path = MODEL_FOLDER) -> None:
    """Download missing files and check that they are exactly the expected ones."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, checksum in MODEL_FILES.items():
        path = folder / name
        if path.exists():
            continue
        response = httpx.get(f"{MODEL_URL}/{name}", follow_redirects=True, timeout=300)
        response.raise_for_status()
        if hashlib.sha256(response.content).hexdigest() != checksum:
            raise RuntimeError(f"Checksum of {name} is wrong. Nothing was saved.")
        path.write_bytes(response.content)

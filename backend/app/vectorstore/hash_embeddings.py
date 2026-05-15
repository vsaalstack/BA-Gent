"""Deterministic lightweight embeddings for Chroma when ONNX runtime is unavailable (common on some Windows setups).

Uses hashed bag-of-tokens — weaker than MiniLM but stable across process restarts and good enough
to rank domain-specific BA chunks for RAG.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any, Dict, List

import numpy as np
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings


def _bucket(token: str, dim: int) -> int:
    h = hashlib.md5(token.encode("utf-8")).hexdigest()
    return int(h[:12], 16) % dim


class BagHashEmbeddingFunction(EmbeddingFunction[Documents]):
    def __init__(self, dim: int = 384) -> None:
        self.dim = dim

    @staticmethod
    def name() -> str:
        return "ba_bag_hash_v1"

    def get_config(self) -> Dict[str, Any]:
        return {"dim": self.dim}

    @staticmethod
    def build_from_config(config: Dict[str, Any]) -> BagHashEmbeddingFunction:
        BagHashEmbeddingFunction.validate_config(config)
        return BagHashEmbeddingFunction(dim=int(config.get("dim", 384)))

    @staticmethod
    def validate_config(config: Dict[str, Any]) -> None:
        if "dim" in config and int(config["dim"]) < 32:
            raise ValueError("dim must be >= 32")

    def __call__(self, input: Documents) -> Embeddings:
        out: List[List[float]] = []
        for text in input:
            v = np.zeros(self.dim, dtype=np.float64)
            for tok in re.findall(r"[a-z0-9_]+", text.lower()):
                v[_bucket(tok, self.dim)] += 1.0
            n = float(np.linalg.norm(v))
            if n > 1e-12:
                v /= n
            out.append(v.astype(np.float32).tolist())
        return out

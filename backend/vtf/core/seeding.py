"""Deterministic seed derivation and RNG construction."""

from __future__ import annotations

import hashlib
import json

import numpy as np


def derive_seed(base_seed: int, *labels: object) -> int:
    """Derive a deterministic non-negative 63-bit integer seed via SHA-256."""
    payload = json.dumps(
        [int(base_seed), *(str(label) for label in labels)],
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")
    digest = hashlib.sha256(payload).digest()
    return int.from_bytes(digest[:8], "big") & 0x7FFF_FFFF_FFFF_FFFF


def make_rng(seed: int) -> np.random.Generator:
    """Create an isolated NumPy random Generator from an integer seed."""
    return np.random.default_rng(seed)

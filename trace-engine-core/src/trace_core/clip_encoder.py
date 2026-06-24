"""CLIP ViT-B/32 image + text encoder for visual episodic memory.

Uses split vision/text models for clean API compatibility with transformers 5.x:
  - CLIPVisionModelWithProjection  → image_embeds float32[512]
  - CLIPTextModelWithProjection    → text_embeds  float32[512]

Both share CLIP's 512-dim joint embedding space, so text and image queries
are directly comparable — "falling object" retrieves visually similar frames.
"""
from __future__ import annotations

import logging
from functools import lru_cache

import numpy as np

logger = logging.getLogger(__name__)

CLIP_MODEL_NAME = "openai/clip-vit-base-patch32"
CLIP_DIM        = 512    # projection_dim for ViT-B/32
CLIP_SIG_BYTES  = 64     # 512 bits packed into 64 bytes
CLIP_VERSION    = "clip_vitb32_v1"

@lru_cache(maxsize=1)
def _load_vision():
    from transformers import CLIPVisionModelWithProjection, CLIPImageProcessor
    logger.info("Loading CLIP vision encoder (%s)...", CLIP_MODEL_NAME)
    proc  = CLIPImageProcessor.from_pretrained(CLIP_MODEL_NAME)
    model = CLIPVisionModelWithProjection.from_pretrained(CLIP_MODEL_NAME)
    model.eval()
    logger.info("CLIP vision encoder ready.")
    return model, proc


@lru_cache(maxsize=1)
def _load_text():
    from transformers import CLIPTextModelWithProjection, CLIPTokenizer
    logger.info("Loading CLIP text encoder (%s)...", CLIP_MODEL_NAME)
    tok   = CLIPTokenizer.from_pretrained(CLIP_MODEL_NAME)
    model = CLIPTextModelWithProjection.from_pretrained(CLIP_MODEL_NAME)
    model.eval()
    logger.info("CLIP text encoder ready.")
    return model, tok


def encode_image(image) -> np.ndarray:
    """PIL Image → float32[512], L2-normalised."""
    import torch
    model, proc = _load_vision()
    inputs = proc(images=image, return_tensors="pt")
    with torch.no_grad():
        feat = model(**inputs).image_embeds
        feat = feat / feat.norm(dim=-1, keepdim=True)
    return feat.squeeze(0).cpu().numpy().astype(np.float32)


def encode_text(text: str) -> np.ndarray:
    """Text string → float32[512] in CLIP's joint space, L2-normalised."""
    import torch
    model, tok = _load_text()
    inputs = tok([text], return_tensors="pt", padding=True, truncation=True, max_length=77)
    with torch.no_grad():
        feat = model(**inputs).text_embeds
        feat = feat / feat.norm(dim=-1, keepdim=True)
    return feat.squeeze(0).cpu().numpy().astype(np.float32)


def warmup() -> None:
    """Force both model loads and run one forward pass each to prime caches."""
    try:
        from PIL import Image
        dummy = Image.new("RGB", (224, 224), color=(128, 128, 128))
        encode_image(dummy)
        encode_text("warmup")
        logger.info("CLIP warmup complete.")
    except Exception as exc:
        logger.warning("CLIP warmup failed (will load on first request): %s", exc)


def visual_quantize(vec: np.ndarray) -> np.ndarray:
    """float32[512] → uint8[64]  (sign-bit packing)."""
    if vec.dtype != np.float32:
        vec = vec.astype(np.float32)
    if vec.shape != (CLIP_DIM,):
        raise ValueError(f"Expected shape ({CLIP_DIM},), got {vec.shape}")
    bits   = (vec > 0).astype(np.uint8)
    packed = np.packbits(bits, bitorder="little")
    assert packed.shape == (CLIP_SIG_BYTES,)
    return packed


def visual_hamming_batch(index: np.ndarray, query: np.ndarray) -> np.ndarray:
    """XOR + popcount Hamming search over uint8[N, 64] index."""
    xor = np.bitwise_xor(index, query[None, :])
    return np.unpackbits(xor, axis=1, bitorder="little").sum(axis=1).astype(np.int32)


# Availability flag — other modules check this before calling encode_*
try:
    import transformers  # noqa: F401
    import torch         # noqa: F401
    CLIP_AVAILABLE = True
except ImportError:
    CLIP_AVAILABLE = False
    logger.warning("transformers / torch not installed — visual memory disabled.")

#!/usr/bin/env python3
"""Measure all-mpnet-base-v2 INT8 ONNX text-encode latency on the Pi Zero 2 W.

INT8 only: the fp32 model (~416 MB) does not fit in the Pi's 416 MB RAM — which is
precisely why the design mandates INT8 dynamic quantization (§3/§4). The INT8 model
is quantized off-device and shipped here as ~/mpnet/model_int8.onnx.
"""
import os, time
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

HERE = os.path.expanduser("~/mpnet")
INT8 = os.path.join(HERE, "model_int8.onnx")
TOK = Tokenizer.from_file(os.path.join(HERE, "tokenizer.json"))

SHORT = "a cat on a windowsill"
LONG = ("a photo of a cat sitting on a windowsill in the warm morning light while it "
        "rains outside and the city slowly wakes up around them")


def session(path):
    so = ort.SessionOptions()
    so.intra_op_num_threads = int(os.environ.get("ORT_THREADS", "4"))
    # Lean memory config — the Zero 2 W has little free RAM; the default arena
    # over-allocates and OOM-kills. Disable arena + mem-pattern, use BASIC opts.
    so.enable_cpu_mem_arena = False
    so.enable_mem_pattern = False
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
    return ort.InferenceSession(path, so, providers=["CPUExecutionProvider"])


def feed_for(names, text):
    enc = TOK.encode(text)
    ids = np.array([enc.ids], dtype=np.int64)
    mask = np.array([enc.attention_mask], dtype=np.int64)
    f = {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
    return {k: v for k, v in f.items() if k in names}, mask


def embed(out, mask):
    a = out[0]
    if a.ndim == 3:                                  # token embeddings -> mean pool
        m = mask[..., None].astype(np.float32)
        return (a * m).sum(1) / np.clip(m.sum(1), 1e-9, None)
    return a


sess = session(INT8)
names = {i.name for i in sess.get_inputs()}
print("inputs :", [(i.name, i.shape) for i in sess.get_inputs()])
print("outputs:", [(o.name, o.shape) for o in sess.get_outputs()])
print(f"\nINT8 mpnet text-encode latency (best of 12, warm), {os.path.getsize(INT8)/1e6:.0f} MB model:")
for text, tag in ((SHORT, "short"), (LONG, "long")):
    feed, mask = feed_for(names, text)
    out = sess.run(None, feed); emb = embed(out, mask)
    best, first = float("inf"), None
    for r in range(12):
        t = time.perf_counter(); sess.run(None, feed); dt = time.perf_counter() - t
        if first is None:
            first = dt
        best = min(best, dt)
    print(f"  {tag:5} | {int(mask.sum()):3d} tok | best {best*1e3:8.1f} ms | first(cold) {first*1e3:8.1f} ms"
          f" | dim {emb.shape[-1]} |emb|={float(np.linalg.norm(emb)):.2f}")

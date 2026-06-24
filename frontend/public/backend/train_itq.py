"""Train PCA-ITQ rotation on the existing corpus and rebuild the binary index.

The TRACE SDK quantizer supports PCA-ITQ rotation (pca_itq_mean.npy + pca_itq_R.npy)
which significantly improves binary quantization recall. This script:
1. Reads all metadata previews from the index
2. Batch encodes them through mpnet to get float32[N, 768] embeddings
3. Trains PCA-ITQ rotation on those embeddings
4. Saves rotation files to DATA_DIR so the quantizer auto-uses them
5. Re-quantizes ALL records using the learned rotation
6. Writes the new binary index (preserving metadata and IDs)
7. Verifies search quality improvement
"""
import sys, os, json, time
sys.path.insert(0, '/app/trace-engine-core')
sys.path.insert(0, '/app/backend')

import numpy as np
import trace
from trace_core import sricp, config as core_config
from trace_core.pca_itq import fit_pca_itq, clear_rotation_cache
from trace_core.quantizer import quantize, reload_rotation, rotation_is_active

INDEX_DIR = '/app/trace_idx'

print("=" * 80)
print("TRACE PCA-ITQ Training & Index Rebuild")
print("=" * 80)

# Step 0: Load existing metadata
print("\n[Step 0] Loading metadata...")
idx = trace.TraceIndex(INDEX_DIR, families=['text_semantic'], require_license=False)
fam = idx.families['text_semantic']
meta = sricp.load_metadata(fam.meta_path)
print(f"  Records: {len(meta)}")
print(f"  DATA_DIR: {core_config.DATA_DIR}")
print(f"  ITQ rotation active: {rotation_is_active()}")

# Step 1: Extract all preview texts
print("\n[Step 1] Extracting preview texts...")
previews = []
for m in meta:
    preview = m.get('preview', '')
    if preview and len(preview.strip()) > 10:  # Skip empty/trivial previews
        previews.append(preview)
    else:
        # Use label as fallback
        previews.append(m.get('label', 'unknown'))
print(f"  Extracted {len(previews)} texts for encoding")

# Step 2: Batch encode to float32[N, 768]
print("\n[Step 2] Batch encoding texts through mpnet...")
from trace import encoder_text
t0 = time.time()
# Process in batches of 128 to avoid OOM
batch_size = 128
all_vecs = []
for i in range(0, len(previews), batch_size):
    batch = previews[i:i+batch_size]
    vecs = encoder_text.encode_batch(batch, batch_size=batch_size)
    all_vecs.append(vecs)
    if (i // batch_size) % 10 == 0:
        print(f"  Encoded {min(i+batch_size, len(previews))}/{len(previews)}...")

X = np.vstack(all_vecs).astype(np.float32)
t1 = time.time()
print(f"  Embeddings shape: {X.shape}, dtype: {X.dtype}")
print(f"  Encoding took {t1-t0:.1f}s")

# Step 3: Train PCA-ITQ
print("\n[Step 3] Training PCA-ITQ rotation...")
data_dir = str(core_config.DATA_DIR)
os.makedirs(data_dir, exist_ok=True)
t2 = time.time()
mean, R = fit_pca_itq(X, n_itq_iters=50, data_dir=data_dir)
t3 = time.time()
print(f"  ITQ training took {t3-t2:.1f}s")
print(f"  Mean shape: {mean.shape}")
print(f"  Rotation matrix shape: {R.shape}")
print(f"  Saved to: {data_dir}")

# Step 4: Reload rotation into quantizer
print("\n[Step 4] Reloading rotation into quantizer...")
clear_rotation_cache()
reload_rotation()
active = rotation_is_active()
print(f"  Rotation active: {active}")
if not active:
    print("  ERROR: Rotation not loaded! Check DATA_DIR paths.")
    sys.exit(1)

# Step 5: Re-quantize all embeddings with the new rotation
print("\n[Step 5] Re-quantizing all embeddings with ITQ rotation...")
t4 = time.time()
new_sigs = []
for i in range(X.shape[0]):
    sig = quantize(X[i])
    new_sigs.append(sig)

new_index = np.array(new_sigs, dtype=np.uint8)
t5 = time.time()
print(f"  Re-quantized {new_index.shape[0]} signatures, shape: {new_index.shape}")
print(f"  Re-quantization took {t5-t4:.1f}s")

# Step 6: Write new binary index (preserving metadata and IDs)
print("\n[Step 6] Writing new binary index...")
# Backup old index
import shutil
backup_path = str(fam.index_path) + '.pre_itq_backup'
shutil.copy2(str(fam.index_path), backup_path)
print(f"  Backed up old index to {backup_path}")

# Write new index
fam.index_path.write_bytes(new_index.tobytes())
print(f"  Written {new_index.shape[0] * 96} bytes to {fam.index_path}")

# Step 7: Verify alignment
print("\n[Step 7] Verifying alignment...")
idx2 = trace.TraceIndex(INDEX_DIR, families=['text_semantic'], require_license=False)
diag = idx2.diagnose()
for fam_name, d in diag.items():
    print(f"  {fam_name}: aligned={d['aligned']}, issues={d['issues']}")

# Step 8: Test search quality
print("\n[Step 8] Testing search quality...")
test_queries = [
    "data engineer Apache Spark Kafka San Francisco",
    "University of California Berkeley",
    "Jiarui Li data engineer",
    "Senior software engineer Java Spring Boot microservices",
    "machine learning Python TensorFlow",
]

for q in test_queries:
    r = idx2.search(q, family='text_semantic', k=500, min_confidence=0.0)
    kenli = [(i+1, x.confidence) for i, x in enumerate(r) if 'kenli' in x.label.lower()]
    top3 = [(x.label, round(x.confidence, 3)) for x in r[:3]]
    print(f"\n  Query: '{q}'")
    print(f"    Top 3: {top3}")
    print(f"    kenli raw rank: {kenli if kenli else 'not in top 500'}")

idx2.close()
print("\n" + "=" * 80)
print("PCA-ITQ training and index rebuild complete!")
print("=" * 80)

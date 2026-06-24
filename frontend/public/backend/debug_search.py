"""Re-ingest kenli_resume as FULL text (no chunking) for stronger semantic signal."""
import sys, os, json
sys.path.insert(0, '/app/trace-engine-core')
sys.path.insert(0, '/app/backend')
import trace
from trace_core import sricp
import numpy as np

INDEX_DIR = '/app/trace_idx'
idx = trace.TraceIndex(INDEX_DIR, families=['text_semantic'], require_license=False)
fam = idx.families['text_semantic']

# Remove existing kenli rows
meta = sricp.load_metadata(fam.meta_path)
index = fam._load_index()
ids = sricp.load_metadata(fam.ids_path)

kenli_positions = [i for i, m in enumerate(meta) if 'kenli' in m.get('label', '').lower()]
print(f"Removing kenli rows at positions: {kenli_positions}")

keep_mask = np.ones(len(meta), dtype=bool)
for pos in kenli_positions:
    if pos < len(keep_mask):
        keep_mask[pos] = False

new_index = index[keep_mask[:index.shape[0]]]
new_meta = [m for i, m in enumerate(meta) if keep_mask[i]]
new_ids = [d for i, d in enumerate(ids) if keep_mask[i] and i < len(ids)]

fam.index_path.write_bytes(new_index.tobytes())
with open(fam.meta_path, 'w') as f:
    for m in new_meta:
        f.write(json.dumps(m) + '\n')
with open(fam.ids_path, 'w') as f:
    for d in new_ids:
        f.write(json.dumps(d) + '\n')

print(f"After removal: {new_index.shape[0]} rows")

# Re-ingest as FULL text (no chunking) + individual sections
from document_parser import extract_text_from_file

resume_path = os.path.join(INDEX_DIR, 'documents', 'kenli_resume.pdf')
with open(resume_path, 'rb') as f:
    file_bytes = f.read()

text = extract_text_from_file(resume_path, file_bytes)
print(f"\nFull resume text: {len(text)} chars, {len(text.split())} words")

# Re-open for clean ingestion
idx2 = trace.TraceIndex(INDEX_DIR, families=['text_semantic'], require_license=False)

# Ingest 1: Full text as single chunk for maximum context
memory_id1 = idx2.ingest(
    text=text,
    family="text_semantic",
    label="kenli_resume",
    metadata={"filename": "kenli_resume.pdf", "chunk_index": 0, "chunk_type": "full"}
)
print(f"Ingested full text as {memory_id1}")

# Ingest 2: Also ingest in smaller chunks for partial-match recall
from document_parser import chunk_text
chunks = chunk_text(text, chunk_size=300, overlap=50)
for i, chunk in enumerate(chunks):
    mid = idx2.ingest(
        text=chunk,
        family="text_semantic",
        label="kenli_resume",
        metadata={"filename": "kenli_resume.pdf", "chunk_index": i+1, "chunk_type": "section"}
    )
    print(f"Ingested chunk {i+1}: {mid} ({len(chunk.split())} words)")

# Verify alignment
print(f"\nAlignment: {idx2.diagnose()}")
print(f"Total records: {idx2.status().total_records}")

# Test search
print("\n=== VERIFICATION ===")
for q in [
    "data engineer Apache Spark Kafka San Francisco",
    "University of California Berkeley",
    "Jiarui Li"
]:
    r = idx2.search(q, family='text_semantic', k=500, min_confidence=0.0)
    kenli = [(i+1, x.confidence) for i, x in enumerate(r) if 'kenli' in x.label.lower()]
    print(f"  '{q}': kenli at raw ranks {kenli}")

idx2.close()

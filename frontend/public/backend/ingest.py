import os
import sys
import argparse
import zipfile
import tempfile
import shutil
from pathlib import Path

# Add trace-engine-core path to sys.path to avoid shadowing by standard library 'trace' module
sdk_path = Path(__file__).resolve().parent.parent / "trace-engine-core"
if sdk_path.exists():
    sys.path.insert(0, str(sdk_path))
else:
    sys.path.insert(0, "/app/trace-engine-core")

import trace

from document_parser import extract_text_from_file, chunk_text
from security import safe_filename, safe_join, safe_extract_zip, is_allowed_document, neutralize_untrusted_text
from dotenv import load_dotenv

load_dotenv()

INDEX_DIR = os.getenv("TRACE_INDEX_DIR", os.path.expanduser("~/.trace/idx"))
DOCUMENTS_DIR = os.path.join(INDEX_DIR, "documents")

def process_and_ingest(file_path: str, idx, candidate_id: str):
    """Reads a single file, chunks it, and ingests to TRACE."""
    os.makedirs(DOCUMENTS_DIR, exist_ok=True)
    
    with open(file_path, "rb") as f:
        file_bytes = f.read()
    
    text = extract_text_from_file(file_path, file_bytes)
    if not text.strip():
        print(f"Warning: No text extracted from {file_path}")
        return 0

    # Persist file using safe filename and safe path joining
    filename = safe_filename(os.path.basename(file_path))
    try:
        dest_path = safe_join(DOCUMENTS_DIR, filename)
        shutil.copy2(file_path, dest_path)
        print(f"Persisted document to {dest_path}")
    except Exception as e:
        print(f"Failed to persist document {filename}: {e}")


    chunks = chunk_text(text, chunk_size=500, overlap=50)
    count = 0
    for i, chunk in enumerate(chunks):
        try:
            neutral_chunk = neutralize_untrusted_text(chunk)
            memory_id = idx.ingest(
                text=neutral_chunk,
                family="text_semantic",
                label=candidate_id,
                metadata={"filename": filename, "chunk_index": i}
            )
            count += 1
        except Exception as e:
            print(f"Error ingesting chunk from {file_path}: {e}")
    
    return count

def process_file_or_zip(file_path: str, idx) -> int:
    """Processes a file. If it's a zip file, extracts it and processes all resumes recursively.
    Returns the count of ingested chunks."""
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".zip":
        print(f"Detecting ZIP archive: {file_path}. Extracting...")
        total_chunks = 0
        temp_dir = tempfile.mkdtemp()
        try:
            # Defend against zip-slip and decompression bombs
            safe_extract_zip(file_path, temp_dir)
            # Recursively process the extracted directory
            total_chunks = process_directory_recursive(temp_dir, idx)
        except Exception as e:
            print(f"Error extracting ZIP file {file_path}: {e}")
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)
        return total_chunks
    else:
        # Standard single file ingestion
        candidate_id = Path(file_path).stem
        return process_and_ingest(file_path, idx, candidate_id)

def process_directory_recursive(directory_path: str, idx, max_files: int = 10000) -> int:
    """Recursively processes a directory and ingests all valid resumes up to max_files."""
    path = Path(directory_path)
    total_chunks = 0
    
    # Pre-collect valid files to count them and enforce limit
    valid_files = [
        f for f in path.rglob("*")
        if f.is_file() and f.suffix.lower() in [".pdf", ".docx", ".txt"]
    ]
    
    if len(valid_files) > max_files:
        raise ValueError(f"Ingestion rejected: {len(valid_files)} files detected, which exceeds the limit of {max_files} files.")
        
    for f in valid_files:
        print(f"Processing: {f.relative_to(path)}...")
        candidate_id = f.stem
        chunks_ingested = process_and_ingest(str(f), idx, candidate_id)
        total_chunks += chunks_ingested
        print(f" -> Ingested {chunks_ingested} chunks for {f.name}")
        
    return total_chunks

def batch_ingest(directory_path: str):
    print(f"Opening TraceIndex at {INDEX_DIR}...")
    with trace.TraceIndex(INDEX_DIR, families=["text_semantic"], require_license=False) as idx:
        path = Path(directory_path)
        if not path.exists():
            print(f"Error: {directory_path} does not exist.")
            sys.exit(1)
        
        if path.is_file():
            total_chunks = process_file_or_zip(str(path), idx)
        else:
            total_chunks = process_directory_recursive(str(path), idx)
        
        print(f"\nBatch ingestion complete. Total chunks ingested: {total_chunks}")
        status = idx.status()
        print(f"Index Status: {status}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Batch ingest resumes into TRACE index.")
    parser.add_argument("directory", help="Path to directory containing resume files or a ZIP file")
    args = parser.parse_args()
    batch_ingest(args.directory)

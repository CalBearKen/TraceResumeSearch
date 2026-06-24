"""Phase 7: blob encryption, split-key derivation, and anti-tamper."""
import os
import sys
from pathlib import Path

import pytest

import trace as tr
from trace._engine import antitamper, crypto, keyprovider, loader

ROOT = Path(__file__).resolve().parent.parent


def test_aesgcm_roundtrip():
    key = keyprovider.derive_key()
    assert len(key) == 32
    data = os.urandom(5000)
    blob = crypto.encrypt_bytes(data, key)
    assert blob != data and len(blob) > len(data)
    assert crypto.decrypt_bytes(blob, key) == data


def test_wrong_key_fails():
    blob = crypto.encrypt_bytes(b"engine-bytes" * 100, keyprovider.derive_key())
    with pytest.raises(Exception):
        crypto.decrypt_bytes(blob, bytes(32))


def test_key_split_changes_and_is_deterministic():
    k0 = keyprovider.derive_key()
    k1 = keyprovider.derive_key(server_half=b"\x11" * 32)
    assert k0 != k1 and len(k1) == 32
    assert keyprovider.derive_key(server_half=b"\x11" * 32) == k1


def test_machine_half_deterministic():
    assert keyprovider.machine_half() == keyprovider.machine_half()
    assert len(keyprovider.machine_half()) == 32


def test_encrypt_real_binary_roundtrip(tmp_path):
    src = ROOT / "native" / "_sricp_hamming.so"
    if not src.exists():
        pytest.skip("no prebuilt native lib")
    key = keyprovider.derive_key()
    out = tmp_path / "_engine_blob.bin"
    crypto.encrypt_file(src, out, key)
    assert crypto.decrypt_bytes(out.read_bytes(), key) == src.read_bytes()


def test_antitamper_disabled_is_noop(monkeypatch):
    monkeypatch.delenv("TRACE_ANTITAMPER", raising=False)
    assert antitamper.check() is None


def test_antitamper_trips_and_wipes(monkeypatch):
    monkeypatch.setenv("TRACE_ANTITAMPER", "1")
    monkeypatch.setattr(antitamper, "_debugger_present", lambda: False)
    monkeypatch.setattr(antitamper, "_timing_ok", lambda: False)
    released = {"v": False}
    monkeypatch.setattr(loader, "release", lambda: released.__setitem__("v", True))
    with pytest.raises(tr.TamperError):
        antitamper.check()
    assert released["v"]


@pytest.mark.skipif(
    not (os.environ.get("TRACE_PROTECTED") and loader.blob_path().exists()),
    reason="no encrypted engine blob (build it via docker/build_engine.sh)",
)
def test_protected_native_kernel_from_blob():
    """Decrypt _engine_blob.bin -> load the native kernel in memory -> verify it computes."""
    import numpy as np
    from trace import _engine

    lib = loader.load_engine_lib()
    assert lib is not None and hasattr(lib, "hamming_batch")  # came from the decrypted blob
    rng = np.random.default_rng(7)
    index = rng.integers(0, 256, (200, 96), dtype=np.uint8)
    q = rng.integers(0, 256, (96,), dtype=np.uint8)
    got = _engine.hamming_batch(index, q)
    want = np.unpackbits(np.bitwise_xor(index, q[None, :]), axis=1,
                         bitorder="little").sum(1).astype(np.int32)
    assert np.array_equal(got, want)

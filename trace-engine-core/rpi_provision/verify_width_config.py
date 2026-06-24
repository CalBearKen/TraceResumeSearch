import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
import trace_core.config as c
import trace_core.sricp as s
print(f"  config: SIG_BITS={c.SIG_BITS}  SIG_BYTES={c.SIG_BYTES}  SIG_WORDS={c.SIG_WORDS}  profile={c.SIG_PROFILE}")
print(f"  sricp : SIG_BYTES={s.SIG_BYTES}  SIG_BITS={s.SIG_BITS}")
sys.path.insert(0, os.path.join(HERE, "..", "hdl", "ref"))
import trace_ref
print(f"  golden: trace_ref.SIG_BYTES={trace_ref.SIG_BYTES} (frozen FPGA width, must stay 96)")

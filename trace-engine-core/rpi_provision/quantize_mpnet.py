import os, sys, time
from onnxruntime.quantization import quantize_dynamic, QuantType
src, dst = sys.argv[1], sys.argv[2]
t = time.time()
quantize_dynamic(src, dst, weight_type=QuantType.QInt8)
print(f"INT8 done in {time.time()-t:.1f}s  ->  {os.path.getsize(dst)/1e6:.0f} MB "
      f"(from fp32 {os.path.getsize(src)/1e6:.0f} MB)")

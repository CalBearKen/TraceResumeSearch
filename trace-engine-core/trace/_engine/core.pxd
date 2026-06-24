# cython: language_level=3
# Declarations for the compiled engine wrapper (Phase 7).
# The native kernel is reached via ctypes at runtime (loader.load_engine_lib),
# so no C symbols are linked/declared here — keeping the C source out of the wheel.

cpdef object hamming_batch(object index, object query)

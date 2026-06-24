/* SRICP Hamming-distance kernel — hardware POPCNT.
 *
 * Computes the Hamming distance from each of `n` index rows to a single query.
 * Each row is `words` x uint64.
 *
 * Supported fast-path widths (fully unrolled):
 *   words = 8  → 512-bit  (8 x uint64)
 *   words = 12 → 768-bit  (12 x uint64) — FPGA TRACE target / Pi Zero 2 W
 *
 * On ARMv8 / AArch64 the compiler lowers __builtin_popcountll to the NEON CNT
 * instruction (cnt v.8b).  -mcpu=cortex-a53 enables the NEON pipeline without
 * any special source-level NEON intrinsics.
 *
 * Build (native x86):
 *   gcc  -O3 -funroll-loops -shared -fPIC -o _sricp_hamming.so hamming_popcnt.c
 *
 * Cross-compile for aarch64 (Cortex-A53 / Pi Zero 2 W):
 *   aarch64-linux-gnu-gcc -O3 -funroll-loops -mcpu=cortex-a53 -shared -fPIC \
 *     -nostdlib -fno-stack-protector \
 *     -o _sricp_hamming.aarch64.so hamming_popcnt.c
 *
 * Verify NEON CNT:
 *   aarch64-linux-gnu-objdump -d _sricp_hamming.aarch64.so | grep -i cnt
 */
#include <stdint.h>
#include <stddef.h>

void hamming_batch(const uint64_t *index, const uint64_t *query,
                   int32_t *out, int n, int words)
{
    if (words == 12) {              /* 768-bit fast path — fully unrolled */
        const uint64_t q0  = query[0],  q1  = query[1],  q2  = query[2];
        const uint64_t q3  = query[3],  q4  = query[4],  q5  = query[5];
        const uint64_t q6  = query[6],  q7  = query[7],  q8  = query[8];
        const uint64_t q9  = query[9],  q10 = query[10], q11 = query[11];
        for (int i = 0; i < n; i++) {
            const uint64_t *r = index + (size_t)i * 12;
            int d  = __builtin_popcountll(r[0]  ^ q0);
            d += __builtin_popcountll(r[1]  ^ q1);
            d += __builtin_popcountll(r[2]  ^ q2);
            d += __builtin_popcountll(r[3]  ^ q3);
            d += __builtin_popcountll(r[4]  ^ q4);
            d += __builtin_popcountll(r[5]  ^ q5);
            d += __builtin_popcountll(r[6]  ^ q6);
            d += __builtin_popcountll(r[7]  ^ q7);
            d += __builtin_popcountll(r[8]  ^ q8);
            d += __builtin_popcountll(r[9]  ^ q9);
            d += __builtin_popcountll(r[10] ^ q10);
            d += __builtin_popcountll(r[11] ^ q11);
            out[i] = d;
        }
    } else if (words == 8) {        /* 512-bit fast path — fully unrolled */
        const uint64_t q0 = query[0], q1 = query[1], q2 = query[2], q3 = query[3];
        const uint64_t q4 = query[4], q5 = query[5], q6 = query[6], q7 = query[7];
        for (int i = 0; i < n; i++) {
            const uint64_t *r = index + (size_t)i * 8;
            int d  = __builtin_popcountll(r[0] ^ q0);
            d += __builtin_popcountll(r[1] ^ q1);
            d += __builtin_popcountll(r[2] ^ q2);
            d += __builtin_popcountll(r[3] ^ q3);
            d += __builtin_popcountll(r[4] ^ q4);
            d += __builtin_popcountll(r[5] ^ q5);
            d += __builtin_popcountll(r[6] ^ q6);
            d += __builtin_popcountll(r[7] ^ q7);
            out[i] = d;
        }
    } else {                        /* generic width */
        for (int i = 0; i < n; i++) {
            const uint64_t *r = index + (size_t)i * words;
            int d = 0;
            for (int w = 0; w < words; w++)
                d += __builtin_popcountll(r[w] ^ query[w]);
            out[i] = d;
        }
    }
}

/*
 * simd_kernels.h - Portable C11, AArch64 NEON, and x86-64 AVX2+FMA math kernels + --selftest
 */

#ifndef XLM_SIMD_KERNELS_H
#define XLM_SIMD_KERNELS_H

#include <inttypes.h>
#include <math.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#if !defined(XLM_NO_SIMD) && defined(__aarch64__) && defined(__ARM_NEON)
#include <arm_neon.h>
#define XLM_USE_NEON 1
#else
#define XLM_USE_NEON 0
#endif

#if !defined(XLM_NO_SIMD) && defined(__AVX2__) && defined(__FMA__)
#include <immintrin.h>
#define XLM_USE_AVX2 1
#else
#define XLM_USE_AVX2 0
#endif

typedef struct {
    const float *f32;
    const float *scales;
    const int8_t *q8;
    const uint8_t *q4;
    uint32_t rows;
    uint32_t cols;
} Matrix;

static inline const char *xlm_simd_backend_name(void) {
#if XLM_USE_NEON
    return "neon";
#elif XLM_USE_AVX2
    return "avx2+fma";
#else
    return "portable";
#endif
}

static inline float silu_f32(float x) {
    if (x >= 0.0f) {
        return x / (1.0f + expf(-x));
    }
    float ex = expf(x);
    return x * (ex / (1.0f + ex));
}

static void rms_norm(float *restrict out, const float *restrict x, const float *restrict w,
                     uint32_t dim, float eps) {
    float s0 = 0.0f, s1 = 0.0f, s2 = 0.0f, s3 = 0.0f;
    uint32_t i = 0U;
    for (; i + 4U <= dim; i += 4U) {
        s0 += x[i + 0U] * x[i + 0U];
        s1 += x[i + 1U] * x[i + 1U];
        s2 += x[i + 2U] * x[i + 2U];
        s3 += x[i + 3U] * x[i + 3U];
    }
    float sum_sq = (s0 + s1) + (s2 + s3);
    for (; i < dim; i++) {
        sum_sq += x[i] * x[i];
    }
    float inv_rms = 1.0f / sqrtf(sum_sq / (float)dim + eps);
    for (uint32_t j = 0U; j < dim; j++) {
        out[j] = (x[j] * inv_rms) * w[j];
    }
}

/* -------------------------------------------------------------------------
 * Portable C11 reference kernels (always compiled; used by fallback & --selftest)
 * ------------------------------------------------------------------------- */

static inline float dot_f32_portable(const float *restrict a, const float *restrict b, uint32_t n) {
    float s0 = 0.0f, s1 = 0.0f, s2 = 0.0f, s3 = 0.0f;
    uint32_t k = 0U;
    for (; k + 4U <= n; k += 4U) {
        s0 += a[k + 0U] * b[k + 0U];
        s1 += a[k + 1U] * b[k + 1U];
        s2 += a[k + 2U] * b[k + 2U];
        s3 += a[k + 3U] * b[k + 3U];
    }
    float sum = (s0 + s1) + (s2 + s3);
    for (; k < n; k++) {
        sum += a[k] * b[k];
    }
    return sum;
}

static inline float dot_q8_row_portable(
    const float *restrict srow,
    const int8_t *restrict qrow,
    const float *restrict x,
    uint32_t cols,
    uint32_t gs
) {
    const uint32_t n_groups = cols / gs;
    float acc = 0.0f;
    if (gs == 64U) {
        for (uint32_t g = 0U; g < n_groups; g++) {
            const int8_t *restrict qw = qrow + (size_t)g * 64U;
            const float *restrict xg = x + (size_t)g * 64U;
            float s0 = 0.0f, s1 = 0.0f, s2 = 0.0f, s3 = 0.0f;
            for (uint32_t k = 0U; k < 64U; k += 4U) {
                s0 += (float)qw[k + 0U] * xg[k + 0U];
                s1 += (float)qw[k + 1U] * xg[k + 1U];
                s2 += (float)qw[k + 2U] * xg[k + 2U];
                s3 += (float)qw[k + 3U] * xg[k + 3U];
            }
            acc += srow[g] * ((s0 + s1) + (s2 + s3));
        }
    } else {
        for (uint32_t g = 0U; g < n_groups; g++) {
            const int8_t *restrict qw = qrow + (size_t)g * (size_t)gs;
            const float *restrict xg = x + (size_t)g * (size_t)gs;
            float s0 = 0.0f, s1 = 0.0f, s2 = 0.0f, s3 = 0.0f;
            uint32_t k = 0U;
            for (; k + 4U <= gs; k += 4U) {
                s0 += (float)qw[k + 0U] * xg[k + 0U];
                s1 += (float)qw[k + 1U] * xg[k + 1U];
                s2 += (float)qw[k + 2U] * xg[k + 2U];
                s3 += (float)qw[k + 3U] * xg[k + 3U];
            }
            float sum = (s0 + s1) + (s2 + s3);
            for (; k < gs; k++) {
                sum += (float)qw[k] * xg[k];
            }
            acc += srow[g] * sum;
        }
    }
    return acc;
}

static inline float dot_q4_row_portable(
    const float *restrict srow,
    const uint8_t *restrict qrow,
    const float *restrict x,
    uint32_t cols,
    uint32_t gs
) {
    const uint32_t n_groups = cols / gs;
    const uint32_t gs_bytes = gs / 2U;
    float acc = 0.0f;
    for (uint32_t g = 0U; g < n_groups; g++) {
        const uint8_t *restrict qw = qrow + (size_t)g * (size_t)gs_bytes;
        const float *restrict xg = x + (size_t)g * (size_t)gs;
        float s0 = 0.0f, s1 = 0.0f, s2 = 0.0f, s3 = 0.0f;
        uint32_t j = 0U;
        for (; j + 2U <= gs_bytes; j += 2U) {
            uint8_t b0 = qw[j];
            uint8_t b1 = qw[j + 1U];
            s0 += (float)((int)(b0 & 0x0FU) - 8) * xg[2U * j + 0U];
            s1 += (float)((int)(b0 >> 4) - 8) * xg[2U * j + 1U];
            s2 += (float)((int)(b1 & 0x0FU) - 8) * xg[2U * j + 2U];
            s3 += (float)((int)(b1 >> 4) - 8) * xg[2U * j + 3U];
        }
        float sum = (s0 + s1) + (s2 + s3);
        for (; j < gs_bytes; j++) {
            uint8_t b = qw[j];
            sum += (float)((int)(b & 0x0FU) - 8) * xg[2U * j + 0U];
            sum += (float)((int)(b >> 4) - 8) * xg[2U * j + 1U];
        }
        acc += srow[g] * sum;
    }
    return acc;
}

static void matvec_range_portable(
    float *restrict out,
    const Matrix *m,
    const float *restrict x,
    uint32_t weight_type,
    uint32_t group_size,
    uint32_t r_start,
    uint32_t r_end
) {
    const uint32_t cols = m->cols;
    if (weight_type == 0U) { /* XLM_WTYPE_F32 */
        const float *w = m->f32;
        uint32_t r = r_start;
        for (; r + 2U <= r_end; r += 2U) {
            const float *restrict w0 = w + (size_t)r * (size_t)cols;
            const float *restrict w1 = w0 + (size_t)cols;
            float a0 = 0.0f, a1 = 0.0f, a2 = 0.0f, a3 = 0.0f;
            float b0 = 0.0f, b1 = 0.0f, b2 = 0.0f, b3 = 0.0f;
            uint32_t k = 0U;
            for (; k + 4U <= cols; k += 4U) {
                float x0 = x[k + 0U];
                float x1 = x[k + 1U];
                float x2 = x[k + 2U];
                float x3 = x[k + 3U];
                a0 += w0[k + 0U] * x0;
                a1 += w0[k + 1U] * x1;
                a2 += w0[k + 2U] * x2;
                a3 += w0[k + 3U] * x3;
                b0 += w1[k + 0U] * x0;
                b1 += w1[k + 1U] * x1;
                b2 += w1[k + 2U] * x2;
                b3 += w1[k + 3U] * x3;
            }
            float sum0 = (a0 + a1) + (a2 + a3);
            float sum1 = (b0 + b1) + (b2 + b3);
            for (; k < cols; k++) {
                float xv = x[k];
                sum0 += w0[k] * xv;
                sum1 += w1[k] * xv;
            }
            out[r] = sum0;
            out[r + 1U] = sum1;
        }
        for (; r < r_end; r++) {
            out[r] = dot_f32_portable(w + (size_t)r * (size_t)cols, x, cols);
        }
    } else if (weight_type == 1U) {
        const uint32_t n_groups = cols / group_size;
        for (uint32_t r = r_start; r < r_end; r++) {
            const float *srow = m->scales + (size_t)r * (size_t)n_groups;
            const int8_t *qrow = m->q8 + (size_t)r * (size_t)cols;
            out[r] = dot_q8_row_portable(srow, qrow, x, cols, group_size);
        }
    } else {
        const uint32_t n_groups = cols / group_size;
        const size_t row_bytes = (size_t)(cols / 2U);
        for (uint32_t r = r_start; r < r_end; r++) {
            const float *srow = m->scales + (size_t)r * (size_t)n_groups;
            const uint8_t *qrow = m->q4 + (size_t)r * row_bytes;
            out[r] = dot_q4_row_portable(srow, qrow, x, cols, group_size);
        }
    }
}

/* -------------------------------------------------------------------------
 * Active SIMD / Portable dispatched kernels
 * ------------------------------------------------------------------------- */

#if XLM_USE_AVX2
static inline float hsum256_ps(__m256 v) {
    __m128 lo = _mm256_castps256_ps128(v);
    __m128 hi = _mm256_extractf128_ps(v, 1);
    __m128 s = _mm_add_ps(lo, hi);
    __m128 shuf = _mm_movehdup_ps(s);
    s = _mm_add_ps(s, shuf);
    shuf = _mm_movehl_ps(shuf, s);
    s = _mm_add_ss(s, shuf);
    return _mm_cvtss_f32(s);
}
#endif

static inline float dot_f32(const float *restrict a, const float *restrict b, uint32_t n) {
#if XLM_USE_NEON
    float32x4_t v0 = vdupq_n_f32(0.0f);
    float32x4_t v1 = vdupq_n_f32(0.0f);
    float32x4_t v2 = vdupq_n_f32(0.0f);
    float32x4_t v3 = vdupq_n_f32(0.0f);
    uint32_t k = 0U;
    for (; k + 16U <= n; k += 16U) {
        v0 = vfmaq_f32(v0, vld1q_f32(a + k + 0U), vld1q_f32(b + k + 0U));
        v1 = vfmaq_f32(v1, vld1q_f32(a + k + 4U), vld1q_f32(b + k + 4U));
        v2 = vfmaq_f32(v2, vld1q_f32(a + k + 8U), vld1q_f32(b + k + 8U));
        v3 = vfmaq_f32(v3, vld1q_f32(a + k + 12U), vld1q_f32(b + k + 12U));
    }
    float32x4_t vs = vaddq_f32(vaddq_f32(v0, v1), vaddq_f32(v2, v3));
    for (; k + 4U <= n; k += 4U) {
        vs = vfmaq_f32(vs, vld1q_f32(a + k), vld1q_f32(b + k));
    }
    float sum = vaddvq_f32(vs);
    for (; k < n; k++) {
        sum += a[k] * b[k];
    }
    return sum;
#elif XLM_USE_AVX2
    __m256 v0 = _mm256_setzero_ps();
    __m256 v1 = _mm256_setzero_ps();
    uint32_t k = 0U;
    for (; k + 16U <= n; k += 16U) {
        v0 = _mm256_fmadd_ps(_mm256_loadu_ps(a + k + 0U), _mm256_loadu_ps(b + k + 0U), v0);
        v1 = _mm256_fmadd_ps(_mm256_loadu_ps(a + k + 8U), _mm256_loadu_ps(b + k + 8U), v1);
    }
    __m256 vs = _mm256_add_ps(v0, v1);
    for (; k + 8U <= n; k += 8U) {
        vs = _mm256_fmadd_ps(_mm256_loadu_ps(a + k), _mm256_loadu_ps(b + k), vs);
    }
    float sum = hsum256_ps(vs);
    for (; k < n; k++) {
        sum += a[k] * b[k];
    }
    return sum;
#else
    return dot_f32_portable(a, b, n);
#endif
}

static inline float dot_q8_row(
    const float *restrict srow,
    const int8_t *restrict qrow,
    const float *restrict x,
    uint32_t cols,
    uint32_t gs
) {
#if XLM_USE_NEON
    const uint32_t n_groups = cols / gs;
    float acc = 0.0f;
    for (uint32_t g = 0U; g < n_groups; g++) {
        const int8_t *restrict qw = qrow + (size_t)g * (size_t)gs;
        const float *restrict xg = x + (size_t)g * (size_t)gs;
        float32x4_t v0 = vdupq_n_f32(0.0f);
        float32x4_t v1 = vdupq_n_f32(0.0f);
        float32x4_t v2 = vdupq_n_f32(0.0f);
        float32x4_t v3 = vdupq_n_f32(0.0f);
        uint32_t k = 0U;
        for (; k + 16U <= gs; k += 16U) {
            int8x16_t q16 = vld1q_s8(qw + k);
            int16x8_t qlo = vmovl_s8(vget_low_s8(q16));
            int16x8_t qhi = vmovl_s8(vget_high_s8(q16));
            float32x4_t f0 = vcvtq_f32_s32(vmovl_s16(vget_low_s16(qlo)));
            float32x4_t f1 = vcvtq_f32_s32(vmovl_s16(vget_high_s16(qlo)));
            float32x4_t f2 = vcvtq_f32_s32(vmovl_s16(vget_low_s16(qhi)));
            float32x4_t f3 = vcvtq_f32_s32(vmovl_s16(vget_high_s16(qhi)));
            v0 = vfmaq_f32(v0, f0, vld1q_f32(xg + k + 0U));
            v1 = vfmaq_f32(v1, f1, vld1q_f32(xg + k + 4U));
            v2 = vfmaq_f32(v2, f2, vld1q_f32(xg + k + 8U));
            v3 = vfmaq_f32(v3, f3, vld1q_f32(xg + k + 12U));
        }
        float sum = vaddvq_f32(vaddq_f32(vaddq_f32(v0, v1), vaddq_f32(v2, v3)));
        for (; k < gs; k++) {
            sum += (float)qw[k] * xg[k];
        }
        acc += srow[g] * sum;
    }
    return acc;
#elif XLM_USE_AVX2
    const uint32_t n_groups = cols / gs;
    float acc = 0.0f;
    for (uint32_t g = 0U; g < n_groups; g++) {
        const int8_t *restrict qw = qrow + (size_t)g * (size_t)gs;
        const float *restrict xg = x + (size_t)g * (size_t)gs;
        __m256 v0 = _mm256_setzero_ps();
        __m256 v1 = _mm256_setzero_ps();
        uint32_t k = 0U;
        for (; k + 16U <= gs; k += 16U) {
            __m128i q16 = _mm_loadu_si128((const __m128i *)(const void *)(qw + k));
            __m256 f0 = _mm256_cvtepi32_ps(_mm256_cvtepi8_epi32(q16));
            __m256 f1 = _mm256_cvtepi32_ps(_mm256_cvtepi8_epi32(_mm_srli_si128(q16, 8)));
            v0 = _mm256_fmadd_ps(f0, _mm256_loadu_ps(xg + k + 0U), v0);
            v1 = _mm256_fmadd_ps(f1, _mm256_loadu_ps(xg + k + 8U), v1);
        }
        __m256 vs = _mm256_add_ps(v0, v1);
        for (; k + 8U <= gs; k += 8U) {
            int64_t q8_raw = 0;
            memcpy(&q8_raw, qw + k, sizeof(q8_raw));
            __m128i q8_lo = _mm_cvtsi64_si128(q8_raw);
            __m256 f0 = _mm256_cvtepi32_ps(_mm256_cvtepi8_epi32(q8_lo));
            vs = _mm256_fmadd_ps(f0, _mm256_loadu_ps(xg + k), vs);
        }
        float sum = hsum256_ps(vs);
        for (; k < gs; k++) {
            sum += (float)qw[k] * xg[k];
        }
        acc += srow[g] * sum;
    }
    return acc;
#else
    return dot_q8_row_portable(srow, qrow, x, cols, gs);
#endif
}

static inline float dot_q4_row(
    const float *restrict srow,
    const uint8_t *restrict qrow,
    const float *restrict x,
    uint32_t cols,
    uint32_t gs
) {
#if XLM_USE_NEON
    const uint32_t n_groups = cols / gs;
    const uint32_t gs_bytes = gs / 2U;
    const uint8x8_t mask0f = vdup_n_u8(0x0FU);
    const int8x8_t bias8 = vdup_n_s8(8);
    float acc = 0.0f;
    for (uint32_t g = 0U; g < n_groups; g++) {
        const uint8_t *restrict qw = qrow + (size_t)g * (size_t)gs_bytes;
        const float *restrict xg = x + (size_t)g * (size_t)gs;
        float32x4_t v0 = vdupq_n_f32(0.0f);
        float32x4_t v1 = vdupq_n_f32(0.0f);
        float32x4_t v2 = vdupq_n_f32(0.0f);
        float32x4_t v3 = vdupq_n_f32(0.0f);
        uint32_t k = 0U;
        for (; k + 16U <= gs; k += 16U) {
            uint8x8_t p8 = vld1_u8(qw + (k >> 1));
            int8x8_t lo8 = vsub_s8(vreinterpret_s8_u8(vand_u8(p8, mask0f)), bias8);
            int8x8_t hi8 = vsub_s8(vreinterpret_s8_u8(vshr_n_u8(p8, 4)), bias8);
            int16x8_t lo16 = vmovl_s8(lo8);
            int16x8_t hi16 = vmovl_s8(hi8);
            float32x4x2_t x01 = vld2q_f32(xg + k + 0U);
            float32x4x2_t x23 = vld2q_f32(xg + k + 8U);
            v0 = vfmaq_f32(v0, vcvtq_f32_s32(vmovl_s16(vget_low_s16(lo16))), x01.val[0]);
            v1 = vfmaq_f32(v1, vcvtq_f32_s32(vmovl_s16(vget_low_s16(hi16))), x01.val[1]);
            v2 = vfmaq_f32(v2, vcvtq_f32_s32(vmovl_s16(vget_high_s16(lo16))), x23.val[0]);
            v3 = vfmaq_f32(v3, vcvtq_f32_s32(vmovl_s16(vget_high_s16(hi16))), x23.val[1]);
        }
        float sum = vaddvq_f32(vaddq_f32(vaddq_f32(v0, v1), vaddq_f32(v2, v3)));
        for (uint32_t j = k >> 1; j < gs_bytes; j++) {
            uint8_t b = qw[j];
            sum += (float)((int)(b & 0x0FU) - 8) * xg[2U * j + 0U];
            sum += (float)((int)(b >> 4) - 8) * xg[2U * j + 1U];
        }
        acc += srow[g] * sum;
    }
    return acc;
#elif XLM_USE_AVX2
    const uint32_t n_groups = cols / gs;
    const uint32_t gs_bytes = gs / 2U;
    const __m128i mask0f = _mm_set1_epi8(0x0F);
    const __m128i bias8 = _mm_set1_epi8(8);
    float acc = 0.0f;
    for (uint32_t g = 0U; g < n_groups; g++) {
        const uint8_t *restrict qw = qrow + (size_t)g * (size_t)gs_bytes;
        const float *restrict xg = x + (size_t)g * (size_t)gs;
        __m256 v0 = _mm256_setzero_ps();
        __m256 v1 = _mm256_setzero_ps();
        uint32_t k = 0U;
        for (; k + 16U <= gs; k += 16U) {
            int64_t raw8 = 0;
            memcpy(&raw8, qw + (k >> 1), sizeof(raw8));
            __m128i p8 = _mm_cvtsi64_si128(raw8);
            __m128i lo = _mm_and_si128(p8, mask0f);
            __m128i hi = _mm_and_si128(_mm_srli_epi16(p8, 4), mask0f);
            __m128i q16 = _mm_sub_epi8(_mm_unpacklo_epi8(lo, hi), bias8);
            __m256 f0 = _mm256_cvtepi32_ps(_mm256_cvtepi8_epi32(q16));
            __m256 f1 = _mm256_cvtepi32_ps(_mm256_cvtepi8_epi32(_mm_srli_si128(q16, 8)));
            v0 = _mm256_fmadd_ps(f0, _mm256_loadu_ps(xg + k + 0U), v0);
            v1 = _mm256_fmadd_ps(f1, _mm256_loadu_ps(xg + k + 8U), v1);
        }
        __m256 vs = _mm256_add_ps(v0, v1);
        for (; k + 8U <= gs; k += 8U) {
            int32_t u4 = 0;
            memcpy(&u4, qw + (k >> 1), sizeof(u4));
            __m128i p4 = _mm_cvtsi32_si128(u4);
            __m128i lo = _mm_and_si128(p4, mask0f);
            __m128i hi = _mm_and_si128(_mm_srli_epi16(p4, 4), mask0f);
            __m128i q8_lo = _mm_sub_epi8(_mm_unpacklo_epi8(lo, hi), bias8);
            __m256 f0 = _mm256_cvtepi32_ps(_mm256_cvtepi8_epi32(q8_lo));
            vs = _mm256_fmadd_ps(f0, _mm256_loadu_ps(xg + k), vs);
        }
        float sum = hsum256_ps(vs);
        for (uint32_t j = k >> 1; j < gs_bytes; j++) {
            uint8_t b = qw[j];
            sum += (float)((int)(b & 0x0FU) - 8) * xg[2U * j + 0U];
            sum += (float)((int)(b >> 4) - 8) * xg[2U * j + 1U];
        }
        acc += srow[g] * sum;
    }
    return acc;
#else
    return dot_q4_row_portable(srow, qrow, x, cols, gs);
#endif
}

#if XLM_USE_NEON
#define XLM_Q4_PREP_MAX_COLS 4096U

static inline void q4_prep_x_neon(
    const float *restrict x,
    uint32_t cols,
    float *restrict xe,
    float *restrict xo
) {
    uint32_t k = 0U;
    for (; k + 8U <= cols; k += 8U) {
        float32x4x2_t xv = vld2q_f32(x + k);
        vst1q_f32(xe + (k >> 1), xv.val[0]);
        vst1q_f32(xo + (k >> 1), xv.val[1]);
    }
    for (; k < cols; k += 2U) {
        xe[k >> 1] = x[k];
        xo[k >> 1] = x[k + 1U];
    }
}

static inline float q4_dot_single_prepped_neon(
    const float *restrict s0,
    const uint8_t *restrict q0,
    const float *restrict xe,
    const float *restrict xo,
    uint32_t n_groups,
    uint32_t group_size
) {
    const size_t gs_half = (size_t)(group_size / 2U);
    const uint8x16_t mask0f = vdupq_n_u8(0x0FU);
    const int8x16_t bias8 = vdupq_n_s8(8);
    float acc0 = 0.0f;
    for (uint32_t g = 0U; g < n_groups; g++) {
        const uint8_t *restrict qw0 = q0 + (size_t)g * gs_half;
        const float *restrict eg = xe + (size_t)g * gs_half;
        const float *restrict og = xo + (size_t)g * gs_half;
        float32x4_t a0 = vdupq_n_f32(0.0f), a1 = vdupq_n_f32(0.0f);
        float32x4_t a2 = vdupq_n_f32(0.0f), a3 = vdupq_n_f32(0.0f);
        for (size_t hb = 0U; hb < gs_half; hb += 16U) {
            float32x4_t xe0 = vld1q_f32(eg + hb + 0U);
            float32x4_t xe1 = vld1q_f32(eg + hb + 4U);
            float32x4_t xe2 = vld1q_f32(eg + hb + 8U);
            float32x4_t xe3 = vld1q_f32(eg + hb + 12U);
            float32x4_t xo0 = vld1q_f32(og + hb + 0U);
            float32x4_t xo1 = vld1q_f32(og + hb + 4U);
            float32x4_t xo2 = vld1q_f32(og + hb + 8U);
            float32x4_t xo3 = vld1q_f32(og + hb + 12U);

            uint8x16_t p0 = vld1q_u8(qw0 + hb);
            int8x16_t p0lo = vsubq_s8(vreinterpretq_s8_u8(vandq_u8(p0, mask0f)), bias8);
            int8x16_t p0hi = vsubq_s8(vreinterpretq_s8_u8(vshrq_n_u8(p0, 4)), bias8);
            int16x8_t p0l_a = vmovl_s8(vget_low_s8(p0lo));
            int16x8_t p0l_b = vmovl_s8(vget_high_s8(p0lo));
            int16x8_t p0h_a = vmovl_s8(vget_low_s8(p0hi));
            int16x8_t p0h_b = vmovl_s8(vget_high_s8(p0hi));
            a0 = vfmaq_f32(a0, vcvtq_f32_s32(vmovl_s16(vget_low_s16(p0l_a))), xe0);
            a1 = vfmaq_f32(a1, vcvtq_f32_s32(vmovl_s16(vget_high_s16(p0l_a))), xe1);
            a2 = vfmaq_f32(a2, vcvtq_f32_s32(vmovl_s16(vget_low_s16(p0l_b))), xe2);
            a3 = vfmaq_f32(a3, vcvtq_f32_s32(vmovl_s16(vget_high_s16(p0l_b))), xe3);
            a0 = vfmaq_f32(a0, vcvtq_f32_s32(vmovl_s16(vget_low_s16(p0h_a))), xo0);
            a1 = vfmaq_f32(a1, vcvtq_f32_s32(vmovl_s16(vget_high_s16(p0h_a))), xo1);
            a2 = vfmaq_f32(a2, vcvtq_f32_s32(vmovl_s16(vget_low_s16(p0h_b))), xo2);
            a3 = vfmaq_f32(a3, vcvtq_f32_s32(vmovl_s16(vget_high_s16(p0h_b))), xo3);
        }
        acc0 += s0[g] * vaddvq_f32(vaddq_f32(vaddq_f32(a0, a1), vaddq_f32(a2, a3)));
    }
    return acc0;
}

static inline void q4_dot_pair_prepped_neon(
    const float *restrict s0,
    const uint8_t *restrict q0,
    const float *restrict s1,
    const uint8_t *restrict q1,
    const float *restrict xe,
    const float *restrict xo,
    uint32_t n_groups,
    uint32_t group_size,
    float *out0,
    float *out1
) {
    const size_t gs_half = (size_t)(group_size / 2U);
    const uint8x16_t mask0f = vdupq_n_u8(0x0FU);
    const int8x16_t bias8 = vdupq_n_s8(8);
    float acc0 = 0.0f;
    float acc1 = 0.0f;
    for (uint32_t g = 0U; g < n_groups; g++) {
        const uint8_t *restrict qw0 = q0 + (size_t)g * gs_half;
        const uint8_t *restrict qw1 = q1 + (size_t)g * gs_half;
        const float *restrict eg = xe + (size_t)g * gs_half;
        const float *restrict og = xo + (size_t)g * gs_half;
        float32x4_t a0 = vdupq_n_f32(0.0f), a1 = vdupq_n_f32(0.0f);
        float32x4_t a2 = vdupq_n_f32(0.0f), a3 = vdupq_n_f32(0.0f);
        float32x4_t b0 = vdupq_n_f32(0.0f), b1 = vdupq_n_f32(0.0f);
        float32x4_t b2 = vdupq_n_f32(0.0f), b3 = vdupq_n_f32(0.0f);
        for (size_t hb = 0U; hb < gs_half; hb += 16U) {
            float32x4_t xe0 = vld1q_f32(eg + hb + 0U);
            float32x4_t xe1 = vld1q_f32(eg + hb + 4U);
            float32x4_t xe2 = vld1q_f32(eg + hb + 8U);
            float32x4_t xe3 = vld1q_f32(eg + hb + 12U);
            float32x4_t xo0 = vld1q_f32(og + hb + 0U);
            float32x4_t xo1 = vld1q_f32(og + hb + 4U);
            float32x4_t xo2 = vld1q_f32(og + hb + 8U);
            float32x4_t xo3 = vld1q_f32(og + hb + 12U);

            uint8x16_t p0 = vld1q_u8(qw0 + hb);
            int8x16_t p0lo = vsubq_s8(vreinterpretq_s8_u8(vandq_u8(p0, mask0f)), bias8);
            int8x16_t p0hi = vsubq_s8(vreinterpretq_s8_u8(vshrq_n_u8(p0, 4)), bias8);
            int16x8_t p0l_a = vmovl_s8(vget_low_s8(p0lo));
            int16x8_t p0l_b = vmovl_s8(vget_high_s8(p0lo));
            int16x8_t p0h_a = vmovl_s8(vget_low_s8(p0hi));
            int16x8_t p0h_b = vmovl_s8(vget_high_s8(p0hi));
            a0 = vfmaq_f32(a0, vcvtq_f32_s32(vmovl_s16(vget_low_s16(p0l_a))), xe0);
            a1 = vfmaq_f32(a1, vcvtq_f32_s32(vmovl_s16(vget_high_s16(p0l_a))), xe1);
            a2 = vfmaq_f32(a2, vcvtq_f32_s32(vmovl_s16(vget_low_s16(p0l_b))), xe2);
            a3 = vfmaq_f32(a3, vcvtq_f32_s32(vmovl_s16(vget_high_s16(p0l_b))), xe3);
            a0 = vfmaq_f32(a0, vcvtq_f32_s32(vmovl_s16(vget_low_s16(p0h_a))), xo0);
            a1 = vfmaq_f32(a1, vcvtq_f32_s32(vmovl_s16(vget_high_s16(p0h_a))), xo1);
            a2 = vfmaq_f32(a2, vcvtq_f32_s32(vmovl_s16(vget_low_s16(p0h_b))), xo2);
            a3 = vfmaq_f32(a3, vcvtq_f32_s32(vmovl_s16(vget_high_s16(p0h_b))), xo3);

            uint8x16_t p1 = vld1q_u8(qw1 + hb);
            int8x16_t p1lo = vsubq_s8(vreinterpretq_s8_u8(vandq_u8(p1, mask0f)), bias8);
            int8x16_t p1hi = vsubq_s8(vreinterpretq_s8_u8(vshrq_n_u8(p1, 4)), bias8);
            int16x8_t p1l_a = vmovl_s8(vget_low_s8(p1lo));
            int16x8_t p1l_b = vmovl_s8(vget_high_s8(p1lo));
            int16x8_t p1h_a = vmovl_s8(vget_low_s8(p1hi));
            int16x8_t p1h_b = vmovl_s8(vget_high_s8(p1hi));
            b0 = vfmaq_f32(b0, vcvtq_f32_s32(vmovl_s16(vget_low_s16(p1l_a))), xe0);
            b1 = vfmaq_f32(b1, vcvtq_f32_s32(vmovl_s16(vget_high_s16(p1l_a))), xe1);
            b2 = vfmaq_f32(b2, vcvtq_f32_s32(vmovl_s16(vget_low_s16(p1l_b))), xe2);
            b3 = vfmaq_f32(b3, vcvtq_f32_s32(vmovl_s16(vget_high_s16(p1l_b))), xe3);
            b0 = vfmaq_f32(b0, vcvtq_f32_s32(vmovl_s16(vget_low_s16(p1h_a))), xo0);
            b1 = vfmaq_f32(b1, vcvtq_f32_s32(vmovl_s16(vget_high_s16(p1h_a))), xo1);
            b2 = vfmaq_f32(b2, vcvtq_f32_s32(vmovl_s16(vget_low_s16(p1h_b))), xo2);
            b3 = vfmaq_f32(b3, vcvtq_f32_s32(vmovl_s16(vget_high_s16(p1h_b))), xo3);
        }
        acc0 += s0[g] * vaddvq_f32(vaddq_f32(vaddq_f32(a0, a1), vaddq_f32(a2, a3)));
        acc1 += s1[g] * vaddvq_f32(vaddq_f32(vaddq_f32(b0, b1), vaddq_f32(b2, b3)));
    }
    *out0 = acc0;
    *out1 = acc1;
}
#endif

static void matvec_range(
    float *restrict out,
    const Matrix *m,
    const float *restrict x,
    uint32_t weight_type,
    uint32_t group_size,
    uint32_t r_start,
    uint32_t r_end
) {
#if XLM_USE_NEON
    const uint32_t cols = m->cols;
    if (weight_type == 0U) {
        const float *w = m->f32;
        uint32_t r = r_start;
        for (; r + 2U <= r_end; r += 2U) {
            const float *restrict w0 = w + (size_t)r * (size_t)cols;
            const float *restrict w1 = w0 + (size_t)cols;
            float32x4_t a0 = vdupq_n_f32(0.0f), a1 = vdupq_n_f32(0.0f);
            float32x4_t a2 = vdupq_n_f32(0.0f), a3 = vdupq_n_f32(0.0f);
            float32x4_t b0 = vdupq_n_f32(0.0f), b1 = vdupq_n_f32(0.0f);
            float32x4_t b2 = vdupq_n_f32(0.0f), b3 = vdupq_n_f32(0.0f);
            uint32_t k = 0U;
            for (; k + 16U <= cols; k += 16U) {
                float32x4_t x0 = vld1q_f32(x + k + 0U);
                float32x4_t x1 = vld1q_f32(x + k + 4U);
                float32x4_t x2 = vld1q_f32(x + k + 8U);
                float32x4_t x3 = vld1q_f32(x + k + 12U);
                a0 = vfmaq_f32(a0, vld1q_f32(w0 + k + 0U), x0);
                a1 = vfmaq_f32(a1, vld1q_f32(w0 + k + 4U), x1);
                a2 = vfmaq_f32(a2, vld1q_f32(w0 + k + 8U), x2);
                a3 = vfmaq_f32(a3, vld1q_f32(w0 + k + 12U), x3);
                b0 = vfmaq_f32(b0, vld1q_f32(w1 + k + 0U), x0);
                b1 = vfmaq_f32(b1, vld1q_f32(w1 + k + 4U), x1);
                b2 = vfmaq_f32(b2, vld1q_f32(w1 + k + 8U), x2);
                b3 = vfmaq_f32(b3, vld1q_f32(w1 + k + 12U), x3);
            }
            float32x4_t as = vaddq_f32(vaddq_f32(a0, a1), vaddq_f32(a2, a3));
            float32x4_t bs = vaddq_f32(vaddq_f32(b0, b1), vaddq_f32(b2, b3));
            for (; k + 4U <= cols; k += 4U) {
                float32x4_t xv = vld1q_f32(x + k);
                as = vfmaq_f32(as, vld1q_f32(w0 + k), xv);
                bs = vfmaq_f32(bs, vld1q_f32(w1 + k), xv);
            }
            float sum0 = vaddvq_f32(as);
            float sum1 = vaddvq_f32(bs);
            for (; k < cols; k++) {
                float xv = x[k];
                sum0 += w0[k] * xv;
                sum1 += w1[k] * xv;
            }
            out[r] = sum0;
            out[r + 1U] = sum1;
        }
        for (; r < r_end; r++) {
            out[r] = dot_f32(w + (size_t)r * (size_t)cols, x, cols);
        }
    } else if (weight_type == 1U) {
        const uint32_t n_groups = cols / group_size;
        uint32_t r = r_start;
        if ((group_size % 16U) == 0U) {
            for (; r + 2U <= r_end; r += 2U) {
                const float *restrict s0 = m->scales + (size_t)r * (size_t)n_groups;
                const float *restrict s1 = s0 + (size_t)n_groups;
                const int8_t *restrict q0 = m->q8 + (size_t)r * (size_t)cols;
                const int8_t *restrict q1 = q0 + (size_t)cols;
                float acc0 = 0.0f;
                float acc1 = 0.0f;
                for (uint32_t g = 0U; g < n_groups; g++) {
                    const int8_t *restrict qw0 = q0 + (size_t)g * (size_t)group_size;
                    const int8_t *restrict qw1 = q1 + (size_t)g * (size_t)group_size;
                    const float *restrict xg = x + (size_t)g * (size_t)group_size;
                    float32x4_t a0 = vdupq_n_f32(0.0f), a1 = vdupq_n_f32(0.0f);
                    float32x4_t a2 = vdupq_n_f32(0.0f), a3 = vdupq_n_f32(0.0f);
                    float32x4_t b0 = vdupq_n_f32(0.0f), b1 = vdupq_n_f32(0.0f);
                    float32x4_t b2 = vdupq_n_f32(0.0f), b3 = vdupq_n_f32(0.0f);
                    for (uint32_t k = 0U; k < group_size; k += 16U) {
                        float32x4_t x0 = vld1q_f32(xg + k + 0U);
                        float32x4_t x1 = vld1q_f32(xg + k + 4U);
                        float32x4_t x2 = vld1q_f32(xg + k + 8U);
                        float32x4_t x3 = vld1q_f32(xg + k + 12U);

                        int8x16_t p0 = vld1q_s8(qw0 + k);
                        int16x8_t p0lo = vmovl_s8(vget_low_s8(p0));
                        int16x8_t p0hi = vmovl_s8(vget_high_s8(p0));
                        a0 = vfmaq_f32(a0, vcvtq_f32_s32(vmovl_s16(vget_low_s16(p0lo))), x0);
                        a1 = vfmaq_f32(a1, vcvtq_f32_s32(vmovl_s16(vget_high_s16(p0lo))), x1);
                        a2 = vfmaq_f32(a2, vcvtq_f32_s32(vmovl_s16(vget_low_s16(p0hi))), x2);
                        a3 = vfmaq_f32(a3, vcvtq_f32_s32(vmovl_s16(vget_high_s16(p0hi))), x3);

                        int8x16_t p1 = vld1q_s8(qw1 + k);
                        int16x8_t p1lo = vmovl_s8(vget_low_s8(p1));
                        int16x8_t p1hi = vmovl_s8(vget_high_s8(p1));
                        b0 = vfmaq_f32(b0, vcvtq_f32_s32(vmovl_s16(vget_low_s16(p1lo))), x0);
                        b1 = vfmaq_f32(b1, vcvtq_f32_s32(vmovl_s16(vget_high_s16(p1lo))), x1);
                        b2 = vfmaq_f32(b2, vcvtq_f32_s32(vmovl_s16(vget_low_s16(p1hi))), x2);
                        b3 = vfmaq_f32(b3, vcvtq_f32_s32(vmovl_s16(vget_high_s16(p1hi))), x3);
                    }
                    acc0 += s0[g] * vaddvq_f32(vaddq_f32(vaddq_f32(a0, a1), vaddq_f32(a2, a3)));
                    acc1 += s1[g] * vaddvq_f32(vaddq_f32(vaddq_f32(b0, b1), vaddq_f32(b2, b3)));
                }
                out[r] = acc0;
                out[r + 1U] = acc1;
            }
        }
        for (; r < r_end; r++) {
            const float *srow = m->scales + (size_t)r * (size_t)n_groups;
            const int8_t *qrow = m->q8 + (size_t)r * (size_t)cols;
            out[r] = dot_q8_row(srow, qrow, x, cols, group_size);
        }
    } else {
        const uint32_t n_groups = cols / group_size;
        const size_t row_bytes = (size_t)(cols / 2U);
        uint32_t r = r_start;
        if ((group_size % 32U) == 0U && cols <= XLM_Q4_PREP_MAX_COLS && r_end > r_start) {
            float xe[XLM_Q4_PREP_MAX_COLS / 2U];
            float xo[XLM_Q4_PREP_MAX_COLS / 2U];
            q4_prep_x_neon(x, cols, xe, xo);
            for (; r + 2U <= r_end; r += 2U) {
                const float *restrict s0 = m->scales + (size_t)r * (size_t)n_groups;
                const float *restrict s1 = s0 + (size_t)n_groups;
                const uint8_t *restrict q0 = m->q4 + (size_t)r * row_bytes;
                const uint8_t *restrict q1 = q0 + row_bytes;
                float acc0 = 0.0f, acc1 = 0.0f;
                q4_dot_pair_prepped_neon(
                    s0, q0, s1, q1, xe, xo, n_groups, group_size, &acc0, &acc1);
                out[r] = acc0;
                out[r + 1U] = acc1;
            }
            for (; r < r_end; r++) {
                const float *restrict srow = m->scales + (size_t)r * (size_t)n_groups;
                const uint8_t *restrict qrow = m->q4 + (size_t)r * row_bytes;
                out[r] = q4_dot_single_prepped_neon(srow, qrow, xe, xo, n_groups, group_size);
            }
        } else if ((group_size % 16U) == 0U) {
            const size_t gs_bytes = (size_t)(group_size / 2U);
            const uint8x8_t mask0f = vdup_n_u8(0x0FU);
            const int8x8_t bias8 = vdup_n_s8(8);
            for (; r + 2U <= r_end; r += 2U) {
                const float *restrict s0 = m->scales + (size_t)r * (size_t)n_groups;
                const float *restrict s1 = s0 + (size_t)n_groups;
                const uint8_t *restrict q0 = m->q4 + (size_t)r * row_bytes;
                const uint8_t *restrict q1 = q0 + row_bytes;
                float acc0 = 0.0f;
                float acc1 = 0.0f;
                for (uint32_t g = 0U; g < n_groups; g++) {
                    const uint8_t *restrict qw0 = q0 + (size_t)g * gs_bytes;
                    const uint8_t *restrict qw1 = q1 + (size_t)g * gs_bytes;
                    const float *restrict xg = x + (size_t)g * (size_t)group_size;
                    float32x4_t a0 = vdupq_n_f32(0.0f), a1 = vdupq_n_f32(0.0f);
                    float32x4_t a2 = vdupq_n_f32(0.0f), a3 = vdupq_n_f32(0.0f);
                    float32x4_t b0 = vdupq_n_f32(0.0f), b1 = vdupq_n_f32(0.0f);
                    float32x4_t b2 = vdupq_n_f32(0.0f), b3 = vdupq_n_f32(0.0f);
                    for (uint32_t k = 0U; k < group_size; k += 16U) {
                        float32x4x2_t x01 = vld2q_f32(xg + k + 0U);
                        float32x4x2_t x23 = vld2q_f32(xg + k + 8U);

                        uint8x8_t p0 = vld1_u8(qw0 + (k >> 1));
                        int16x8_t p0lo = vmovl_s8(vsub_s8(vreinterpret_s8_u8(vand_u8(p0, mask0f)), bias8));
                        int16x8_t p0hi = vmovl_s8(vsub_s8(vreinterpret_s8_u8(vshr_n_u8(p0, 4)), bias8));
                        a0 = vfmaq_f32(a0, vcvtq_f32_s32(vmovl_s16(vget_low_s16(p0lo))), x01.val[0]);
                        a1 = vfmaq_f32(a1, vcvtq_f32_s32(vmovl_s16(vget_low_s16(p0hi))), x01.val[1]);
                        a2 = vfmaq_f32(a2, vcvtq_f32_s32(vmovl_s16(vget_high_s16(p0lo))), x23.val[0]);
                        a3 = vfmaq_f32(a3, vcvtq_f32_s32(vmovl_s16(vget_high_s16(p0hi))), x23.val[1]);

                        uint8x8_t p1 = vld1_u8(qw1 + (k >> 1));
                        int16x8_t p1lo = vmovl_s8(vsub_s8(vreinterpret_s8_u8(vand_u8(p1, mask0f)), bias8));
                        int16x8_t p1hi = vmovl_s8(vsub_s8(vreinterpret_s8_u8(vshr_n_u8(p1, 4)), bias8));
                        b0 = vfmaq_f32(b0, vcvtq_f32_s32(vmovl_s16(vget_low_s16(p1lo))), x01.val[0]);
                        b1 = vfmaq_f32(b1, vcvtq_f32_s32(vmovl_s16(vget_low_s16(p1hi))), x01.val[1]);
                        b2 = vfmaq_f32(b2, vcvtq_f32_s32(vmovl_s16(vget_high_s16(p1lo))), x23.val[0]);
                        b3 = vfmaq_f32(b3, vcvtq_f32_s32(vmovl_s16(vget_high_s16(p1hi))), x23.val[1]);
                    }
                    acc0 += s0[g] * vaddvq_f32(vaddq_f32(vaddq_f32(a0, a1), vaddq_f32(a2, a3)));
                    acc1 += s1[g] * vaddvq_f32(vaddq_f32(vaddq_f32(b0, b1), vaddq_f32(b2, b3)));
                }
                out[r] = acc0;
                out[r + 1U] = acc1;
            }
        }
        for (; r < r_end; r++) {
            const float *srow = m->scales + (size_t)r * (size_t)n_groups;
            const uint8_t *qrow = m->q4 + (size_t)r * row_bytes;
            out[r] = dot_q4_row(srow, qrow, x, cols, group_size);
        }
    }
#elif XLM_USE_AVX2
    const uint32_t cols = m->cols;
    if (weight_type == 0U) {
        const float *w = m->f32;
        uint32_t r = r_start;
        for (; r + 2U <= r_end; r += 2U) {
            const float *restrict w0 = w + (size_t)r * (size_t)cols;
            const float *restrict w1 = w0 + (size_t)cols;
            __m256 a0 = _mm256_setzero_ps(), a1 = _mm256_setzero_ps();
            __m256 b0 = _mm256_setzero_ps(), b1 = _mm256_setzero_ps();
            uint32_t k = 0U;
            for (; k + 16U <= cols; k += 16U) {
                __m256 x0 = _mm256_loadu_ps(x + k + 0U);
                __m256 x1 = _mm256_loadu_ps(x + k + 8U);
                a0 = _mm256_fmadd_ps(_mm256_loadu_ps(w0 + k + 0U), x0, a0);
                a1 = _mm256_fmadd_ps(_mm256_loadu_ps(w0 + k + 8U), x1, a1);
                b0 = _mm256_fmadd_ps(_mm256_loadu_ps(w1 + k + 0U), x0, b0);
                b1 = _mm256_fmadd_ps(_mm256_loadu_ps(w1 + k + 8U), x1, b1);
            }
            __m256 as = _mm256_add_ps(a0, a1);
            __m256 bs = _mm256_add_ps(b0, b1);
            for (; k + 8U <= cols; k += 8U) {
                __m256 xv = _mm256_loadu_ps(x + k);
                as = _mm256_fmadd_ps(_mm256_loadu_ps(w0 + k), xv, as);
                bs = _mm256_fmadd_ps(_mm256_loadu_ps(w1 + k), xv, bs);
            }
            float sum0 = hsum256_ps(as);
            float sum1 = hsum256_ps(bs);
            for (; k < cols; k++) {
                float xv = x[k];
                sum0 += w0[k] * xv;
                sum1 += w1[k] * xv;
            }
            out[r] = sum0;
            out[r + 1U] = sum1;
        }
        for (; r < r_end; r++) {
            out[r] = dot_f32(w + (size_t)r * (size_t)cols, x, cols);
        }
    } else if (weight_type == 1U) {
        const uint32_t n_groups = cols / group_size;
        uint32_t r = r_start;
        if ((group_size % 16U) == 0U) {
            for (; r + 2U <= r_end; r += 2U) {
                const float *restrict s0 = m->scales + (size_t)r * (size_t)n_groups;
                const float *restrict s1 = s0 + (size_t)n_groups;
                const int8_t *restrict q0 = m->q8 + (size_t)r * (size_t)cols;
                const int8_t *restrict q1 = q0 + (size_t)cols;
                float acc0 = 0.0f;
                float acc1 = 0.0f;
                for (uint32_t g = 0U; g < n_groups; g++) {
                    const int8_t *restrict qw0 = q0 + (size_t)g * (size_t)group_size;
                    const int8_t *restrict qw1 = q1 + (size_t)g * (size_t)group_size;
                    const float *restrict xg = x + (size_t)g * (size_t)group_size;
                    __m256 a0 = _mm256_setzero_ps(), a1 = _mm256_setzero_ps();
                    __m256 b0 = _mm256_setzero_ps(), b1 = _mm256_setzero_ps();
                    for (uint32_t k = 0U; k < group_size; k += 16U) {
                        __m256 x0 = _mm256_loadu_ps(xg + k + 0U);
                        __m256 x1 = _mm256_loadu_ps(xg + k + 8U);

                        __m128i p0 = _mm_loadu_si128((const __m128i *)(const void *)(qw0 + k));
                        a0 = _mm256_fmadd_ps(
                            _mm256_cvtepi32_ps(_mm256_cvtepi8_epi32(p0)), x0, a0);
                        a1 = _mm256_fmadd_ps(
                            _mm256_cvtepi32_ps(_mm256_cvtepi8_epi32(_mm_srli_si128(p0, 8))), x1, a1);

                        __m128i p1 = _mm_loadu_si128((const __m128i *)(const void *)(qw1 + k));
                        b0 = _mm256_fmadd_ps(
                            _mm256_cvtepi32_ps(_mm256_cvtepi8_epi32(p1)), x0, b0);
                        b1 = _mm256_fmadd_ps(
                            _mm256_cvtepi32_ps(_mm256_cvtepi8_epi32(_mm_srli_si128(p1, 8))), x1, b1);
                    }
                    acc0 += s0[g] * hsum256_ps(_mm256_add_ps(a0, a1));
                    acc1 += s1[g] * hsum256_ps(_mm256_add_ps(b0, b1));
                }
                out[r] = acc0;
                out[r + 1U] = acc1;
            }
        }
        for (; r < r_end; r++) {
            const float *srow = m->scales + (size_t)r * (size_t)n_groups;
            const int8_t *qrow = m->q8 + (size_t)r * (size_t)cols;
            out[r] = dot_q8_row(srow, qrow, x, cols, group_size);
        }
    } else {
        const uint32_t n_groups = cols / group_size;
        const size_t row_bytes = (size_t)(cols / 2U);
        const size_t gs_bytes = (size_t)(group_size / 2U);
        uint32_t r = r_start;
        if ((group_size % 16U) == 0U) {
            const __m128i mask0f = _mm_set1_epi8(0x0F);
            const __m128i bias8 = _mm_set1_epi8(8);
            for (; r + 2U <= r_end; r += 2U) {
                const float *restrict s0 = m->scales + (size_t)r * (size_t)n_groups;
                const float *restrict s1 = s0 + (size_t)n_groups;
                const uint8_t *restrict q0 = m->q4 + (size_t)r * row_bytes;
                const uint8_t *restrict q1 = q0 + row_bytes;
                float acc0 = 0.0f;
                float acc1 = 0.0f;
                for (uint32_t g = 0U; g < n_groups; g++) {
                    const uint8_t *restrict qw0 = q0 + (size_t)g * gs_bytes;
                    const uint8_t *restrict qw1 = q1 + (size_t)g * gs_bytes;
                    const float *restrict xg = x + (size_t)g * (size_t)group_size;
                    __m256 a0 = _mm256_setzero_ps(), a1 = _mm256_setzero_ps();
                    __m256 b0 = _mm256_setzero_ps(), b1 = _mm256_setzero_ps();
                    for (uint32_t k = 0U; k < group_size; k += 16U) {
                        __m256 x0 = _mm256_loadu_ps(xg + k + 0U);
                        __m256 x1 = _mm256_loadu_ps(xg + k + 8U);

                        int64_t r0_raw = 0;
                        memcpy(&r0_raw, qw0 + (k >> 1), sizeof(r0_raw));
                        __m128i p0 = _mm_cvtsi64_si128(r0_raw);
                        __m128i p0lo = _mm_and_si128(p0, mask0f);
                        __m128i p0hi = _mm_and_si128(_mm_srli_epi16(p0, 4), mask0f);
                        __m128i w0 = _mm_sub_epi8(_mm_unpacklo_epi8(p0lo, p0hi), bias8);
                        a0 = _mm256_fmadd_ps(
                            _mm256_cvtepi32_ps(_mm256_cvtepi8_epi32(w0)), x0, a0);
                        a1 = _mm256_fmadd_ps(
                            _mm256_cvtepi32_ps(_mm256_cvtepi8_epi32(_mm_srli_si128(w0, 8))), x1, a1);

                        int64_t r1_raw = 0;
                        memcpy(&r1_raw, qw1 + (k >> 1), sizeof(r1_raw));
                        __m128i p1 = _mm_cvtsi64_si128(r1_raw);
                        __m128i p1lo = _mm_and_si128(p1, mask0f);
                        __m128i p1hi = _mm_and_si128(_mm_srli_epi16(p1, 4), mask0f);
                        __m128i w1 = _mm_sub_epi8(_mm_unpacklo_epi8(p1lo, p1hi), bias8);
                        b0 = _mm256_fmadd_ps(
                            _mm256_cvtepi32_ps(_mm256_cvtepi8_epi32(w1)), x0, b0);
                        b1 = _mm256_fmadd_ps(
                            _mm256_cvtepi32_ps(_mm256_cvtepi8_epi32(_mm_srli_si128(w1, 8))), x1, b1);
                    }
                    acc0 += s0[g] * hsum256_ps(_mm256_add_ps(a0, a1));
                    acc1 += s1[g] * hsum256_ps(_mm256_add_ps(b0, b1));
                }
                out[r] = acc0;
                out[r + 1U] = acc1;
            }
        }
        for (; r < r_end; r++) {
            const float *srow = m->scales + (size_t)r * (size_t)n_groups;
            const uint8_t *qrow = m->q4 + (size_t)r * row_bytes;
            out[r] = dot_q4_row(srow, qrow, x, cols, group_size);
        }
    }
#else
    matvec_range_portable(out, m, x, weight_type, group_size, r_start, r_end);
#endif
}

static void swiglu_q4_range(
    float *restrict out,
    const Matrix *w1,
    const Matrix *w3,
    const float *restrict x,
    uint32_t group_size,
    uint32_t r0,
    uint32_t r1
) {
    const uint32_t cols = w1->cols;
    const uint32_t n_groups = cols / group_size;
    const size_t row_bytes = (size_t)(cols / 2U);
#if XLM_USE_NEON
    if ((group_size % 32U) == 0U && cols <= XLM_Q4_PREP_MAX_COLS && r1 > r0) {
        float xe[XLM_Q4_PREP_MAX_COLS / 2U];
        float xo[XLM_Q4_PREP_MAX_COLS / 2U];
        q4_prep_x_neon(x, cols, xe, xo);
        for (uint32_t r = r0; r < r1; r++) {
            float u = 0.0f, v = 0.0f;
            q4_dot_pair_prepped_neon(
                w1->scales + (size_t)r * (size_t)n_groups,
                w1->q4 + (size_t)r * row_bytes,
                w3->scales + (size_t)r * (size_t)n_groups,
                w3->q4 + (size_t)r * row_bytes,
                xe, xo, n_groups, group_size, &u, &v);
            out[r] = silu_f32(u) * v;
        }
        return;
    }
#endif
    for (uint32_t r = r0; r < r1; r++) {
        float u = dot_q4_row(
            w1->scales + (size_t)r * (size_t)n_groups,
            w1->q4 + (size_t)r * row_bytes,
            x, cols, group_size);
        float v = dot_q4_row(
            w3->scales + (size_t)r * (size_t)n_groups,
            w3->q4 + (size_t)r * row_bytes,
            x, cols, group_size);
        out[r] = silu_f32(u) * v;
    }
}

/* -------------------------------------------------------------------------
 * --selftest: compare active SIMD matvec/dot against portable C11 on random matrices
 * ------------------------------------------------------------------------- */

static uint64_t selftest_splitmix64(uint64_t *state) {
    uint64_t z = (*state += UINT64_C(0x9E3779B97F4A7C15));
    z = (z ^ (z >> 30)) * UINT64_C(0xBF58476D1CE4E5B9);
    z = (z ^ (z >> 27)) * UINT64_C(0x94D049BB133111EB);
    return z ^ (z >> 31);
}

static float selftest_rand_f32(uint64_t *state) {
    double u = (double)(selftest_splitmix64(state) >> 11) * (1.0 / 9007199254740992.0);
    return (float)(u * 2.0 - 1.0);
}

static bool run_simd_selftest(void) {
    typedef struct {
        uint32_t rows;
        uint32_t cols;
        uint32_t gs;
    } Shape;

    static const Shape shapes[] = {
        {768U, 768U, 64U},
        {513U, 768U, 64U},
        {65U, 128U, 32U},
        {33U, 96U, 16U},
        {29U, 72U, 24U},
        {11U, 20U, 10U},
        {9U, 12U, 6U},
        {5U, 2U, 2U},
        {3U, 4160U, 64U},
        {1U, 64U, 32U},
        {19U, 37U, 37U},
        {17U, 45U, 15U},
        {7U, 1U, 1U},
    };
    const size_t n_shapes = sizeof(shapes) / sizeof(shapes[0]);
    uint64_t rng = UINT64_C(0x20261220C7514D00);

    float max_diff_f32 = 0.0f;
    float max_diff_q8 = 0.0f;
    float max_diff_q4 = 0.0f;

    for (size_t s = 0U; s < n_shapes; s++) {
        uint32_t rows = shapes[s].rows;
        uint32_t cols = shapes[s].cols;
        uint32_t gs = shapes[s].gs;
        uint32_t n_groups = cols / gs;
        bool has_q4 = (gs >= 2U) && ((gs % 2U) == 0U);

        size_t n_elems = (size_t)rows * (size_t)cols;
        size_t n_scales = (size_t)rows * (size_t)n_groups;
        size_t n_q4_bytes = has_q4 ? ((size_t)rows * (size_t)(cols / 2U)) : 1U;

        float *wf = (float *)malloc(n_elems * sizeof(float));
        int8_t *wq = (int8_t *)malloc(n_elems * sizeof(int8_t));
        uint8_t *wq4 = (uint8_t *)malloc(n_q4_bytes);
        float *sc = (float *)malloc(n_scales * sizeof(float));
        float *x = (float *)malloc((size_t)cols * sizeof(float));
        float *out_simd = (float *)malloc((size_t)rows * sizeof(float));
        float *out_port = (float *)malloc((size_t)rows * sizeof(float));

        if (!wf || !wq || !wq4 || !sc || !x || !out_simd || !out_port) {
            fprintf(stderr, "SELFTEST FAIL: out of memory\n");
            free(wf);
            free(wq);
            free(wq4);
            free(sc);
            free(x);
            free(out_simd);
            free(out_port);
            return false;
        }

        for (size_t i = 0U; i < n_elems; i++) {
            wf[i] = selftest_rand_f32(&rng) * 0.25f;
            int v = (int)(selftest_splitmix64(&rng) % 255ULL) - 127;
            wq[i] = (int8_t)v;
        }
        if (has_q4) {
            for (size_t i = 0U; i < n_q4_bytes; i++) {
                uint8_t lo = (uint8_t)(1U + (selftest_splitmix64(&rng) % 15ULL));
                uint8_t hi = (uint8_t)(1U + (selftest_splitmix64(&rng) % 15ULL));
                wq4[i] = (uint8_t)(lo | (uint8_t)(hi << 4));
            }
        }
        for (size_t i = 0U; i < n_scales; i++) {
            sc[i] = (i == 0U) ? 0.0f : (fabsf(selftest_rand_f32(&rng)) * 0.02f + 1e-5f);
        }
        float x_bias = (s % 2U == 1U) ? 2.5f : 0.0f;
        for (uint32_t k = 0U; k < cols; k++) {
            x[k] = selftest_rand_f32(&rng) + x_bias;
        }

        /* 1. f32 matvec + direct dot_f32 check */
        Matrix mf = {.f32 = wf, .scales = NULL, .q8 = NULL, .q4 = NULL, .rows = rows, .cols = cols};
        matvec_range(out_simd, &mf, x, 0U, 0U, 0U, rows);
        matvec_range_portable(out_port, &mf, x, 0U, 0U, 0U, rows);
        for (uint32_t r = 0U; r < rows; r++) {
            float d = fabsf(out_simd[r] - out_port[r]);
            float dr = fabsf(dot_f32(wf + (size_t)r * (size_t)cols, x, cols) - out_port[r]);
            if (!isfinite(d) || !isfinite(dr)) {
                fprintf(stderr, "SELFTEST FAIL: non-finite f32 diff at shape %zu row %" PRIu32 "\n", s, r);
                free(wf); free(wq); free(wq4); free(sc); free(x); free(out_simd); free(out_port);
                return false;
            }
            if (d > max_diff_f32) {
                max_diff_f32 = d;
            }
            if (dr > max_diff_f32) {
                max_diff_f32 = dr;
            }
        }

        /* 2. q8 matvec + direct dot_q8_row check */
        Matrix mq = {.f32 = NULL, .scales = sc, .q8 = wq, .q4 = NULL, .rows = rows, .cols = cols};
        matvec_range(out_simd, &mq, x, 1U, gs, 0U, rows);
        matvec_range_portable(out_port, &mq, x, 1U, gs, 0U, rows);
        for (uint32_t r = 0U; r < rows; r++) {
            float d = fabsf(out_simd[r] - out_port[r]);
            float dr = fabsf(
                dot_q8_row(sc + (size_t)r * (size_t)n_groups, wq + (size_t)r * (size_t)cols, x, cols, gs) -
                out_port[r]);
            if (!isfinite(d) || !isfinite(dr)) {
                fprintf(stderr, "SELFTEST FAIL: non-finite q8 diff at shape %zu row %" PRIu32 "\n", s, r);
                free(wf); free(wq); free(wq4); free(sc); free(x); free(out_simd); free(out_port);
                return false;
            }
            if (d > max_diff_q8) {
                max_diff_q8 = d;
            }
            if (dr > max_diff_q8) {
                max_diff_q8 = dr;
            }
        }

        /* 3. q4 matvec + direct dot_q4_row + swiglu_q4_range check */
        if (has_q4) {
            Matrix mq4 = {.f32 = NULL, .scales = sc, .q8 = NULL, .q4 = wq4, .rows = rows, .cols = cols};
            matvec_range(out_simd, &mq4, x, 2U, gs, 0U, rows);
            matvec_range_portable(out_port, &mq4, x, 2U, gs, 0U, rows);
            const size_t row_bytes = (size_t)(cols / 2U);
            for (uint32_t r = 0U; r < rows; r++) {
                float d = fabsf(out_simd[r] - out_port[r]);
                float dr = fabsf(
                    dot_q4_row(sc + (size_t)r * (size_t)n_groups, wq4 + (size_t)r * row_bytes, x, cols, gs) -
                    out_port[r]);
                if (!isfinite(d) || !isfinite(dr)) {
                    fprintf(stderr, "SELFTEST FAIL: non-finite q4 diff at shape %zu row %" PRIu32 "\n", s, r);
                    free(wf); free(wq); free(wq4); free(sc); free(x); free(out_simd); free(out_port);
                    return false;
                }
                if (d > max_diff_q4) {
                    max_diff_q4 = d;
                }
                if (dr > max_diff_q4) {
                    max_diff_q4 = dr;
                }
            }
            /* Also verify swiglu_q4_range matches portable silu(u) * v */
            swiglu_q4_range(out_simd, &mq4, &mq4, x, gs, 0U, rows);
            for (uint32_t r = 0U; r < rows; r++) {
                float u = out_port[r];
                float ref_sw = silu_f32(u) * u;
                float ds = fabsf(out_simd[r] - ref_sw);
                if (!isfinite(ds)) {
                    fprintf(stderr, "SELFTEST FAIL: non-finite q4 swiglu diff at shape %zu row %" PRIu32 "\n", s, r);
                    free(wf); free(wq); free(wq4); free(sc); free(x); free(out_simd); free(out_port);
                    return false;
                }
                if (ds > max_diff_q4) {
                    max_diff_q4 = ds;
                }
            }
        }

        free(wf);
        free(wq);
        free(wq4);
        free(sc);
        free(x);
        free(out_simd);
        free(out_port);
    }

    const float tol = 1e-4f;
    bool ok = (max_diff_f32 <= tol) && (max_diff_q8 <= tol) && (max_diff_q4 <= tol);
    printf("SELFTEST backend=%s shapes=%zu f32_max_diff=%.3e q8_max_diff=%.3e q4_max_diff=%.3e %s\n",
           xlm_simd_backend_name(), n_shapes, (double)max_diff_f32, (double)max_diff_q8,
           (double)max_diff_q4, ok ? "PASS" : "FAIL");
    return ok;
}

#endif /* XLM_SIMD_KERNELS_H */

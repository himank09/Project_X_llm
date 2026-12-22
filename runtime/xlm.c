/*
 * xlm.c - Portable C11 inference runtime for Project X (.xlm v1, Contracts W1–W6)
 *
 * Dependencies: libc, libm, and optional POSIX pthreads (disable with -DXLM_NO_THREADS).
 * Build (threaded):        cc -O3 -std=c11 -Wall -Wextra -Werror -pthread -o xlm xlm.c -lm
 * Build (single-threaded): cc -O3 -std=c11 -Wall -Wextra -Werror -DXLM_NO_THREADS -o xlm_st xlm.c -lm
 * Build (x86-64 AVX2+FMA): make xlm_x86_avx2
 */

#include "platform.h"

#include <ctype.h>
#include <errno.h>
#include <inttypes.h>
#include <limits.h>
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifndef XLM_NO_THREADS
#include <stdatomic.h>
#endif

#include "sha256.h"
#include "bpe_encode.h"
#include "simd_kernels.h"
#include "calc.h"
#include "serve.h"

#define XLM_HEADER_SIZE 256U
#define XLM_ALIGN_BYTES 64U
#define XLM_VERSION 1U
#define XLM_WTYPE_F32 0U
#define XLM_WTYPE_Q8 1U
#define XLM_WTYPE_Q4 2U

/* S1-E hard upper bounds on .xlm header fields (checked before any allocation) */
#define XLM_MAX_DIM        8192U
#define XLM_MAX_LAYERS     128U
#define XLM_MAX_HEADS      256U
#define XLM_MAX_FFN_DIM    65536U
#define XLM_MAX_VOCAB_SIZE 262144U
#define XLM_MAX_SEQ_LIMIT  32768U
#define XLM_MAX_GROUP_SIZE 4096U
#define XLM_MAX_THREADS    256U

#define XLM_VOCAB_SHA_OFFSET 48U
#define XLM_VOCAB_SHA_SIZE   32U
#define XLM_RESERVED_OFFSET  80U

#define XLM_MAX_TEXT_FILE_BYTES (128U * 1024U * 1024U)
#define XLM_CALC_MAX_CALLS 16U

/* -------------------------------------------------------------------------
 * Timing and safe integer helpers
 * ------------------------------------------------------------------------- */

static double now_sec(void) {
    return xlm_now();
}

static bool is_little_endian_host(void) {
    uint16_t v = 1U;
    uint8_t b = 0U;
    memcpy(&b, &v, 1U);
    return b == 1U;
}

static bool mul_u64(uint64_t a, uint64_t b, uint64_t *out) {
    if (a != 0U && b > UINT64_MAX / a) {
        return false;
    }
    *out = a * b;
    return true;
}

static bool add_u64(uint64_t a, uint64_t b, uint64_t *out) {
    if (b > UINT64_MAX - a) {
        return false;
    }
    *out = a + b;
    return true;
}

static bool align_up_u64(uint64_t v, uint64_t align, uint64_t *out) {
    uint64_t rem = v % align;
    if (rem == 0U) {
        *out = v;
        return true;
    }
    return add_u64(v, align - rem, out);
}

static uint32_t read_u32_le(const uint8_t *p) {
    return ((uint32_t)p[0]) |
           ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) |
           ((uint32_t)p[3] << 24);
}

static float read_f32_le(const uint8_t *p) {
    uint32_t u = read_u32_le(p);
    float f = 0.0f;
    memcpy(&f, &u, sizeof(f));
    return f;
}

static void *xcalloc_checked(uint64_t count, size_t elem_size) {
    uint64_t total = 0U;
    if (!mul_u64(count, (uint64_t)elem_size, &total) || total > (uint64_t)SIZE_MAX) {
        return NULL;
    }
    if (total == 0U) {
        return calloc(1U, 1U);
    }
    return calloc((size_t)count, elem_size);
}

/* -------------------------------------------------------------------------
 * Persistent Thread Pool (optional via XLM_NO_THREADS)
 * ------------------------------------------------------------------------- */

typedef void (*TaskFn)(void *ctx, uint32_t tid, uint32_t n_threads);

#ifndef XLM_NO_THREADS

typedef struct ThreadPool ThreadPool;

typedef struct {
    ThreadPool *pool;
    uint32_t tid;
} WorkerArg;

struct ThreadPool {
    uint32_t n_threads;
    xlm_thread_t *threads;
    WorkerArg *args;

    xlm_mutex_t mu;
    xlm_cond_t work_cv;
    xlm_cond_t done_cv;

    TaskFn fn;
    void *ctx;

    atomic_uint gen;
    atomic_uint done;
    atomic_uint sleeping;
    atomic_bool main_waiting;
    atomic_bool stop;
};

static XLM_THREAD_RET worker_loop(void *arg_ptr) {
    WorkerArg *warg = (WorkerArg *)arg_ptr;
    ThreadPool *pool = warg->pool;
    const uint32_t tid = warg->tid;
    const uint32_t n_workers = pool->n_threads - 1U;
    uint32_t seen_gen = 0U;

    for (;;) {
        uint32_t cur_gen = atomic_load_explicit(&pool->gen, memory_order_acquire);
        if (cur_gen == seen_gen) {
            bool got_work = false;
            for (int spin = 0; spin < 4000; spin++) {
                if (atomic_load_explicit(&pool->stop, memory_order_acquire)) {
                    XLM_THREAD_RETURN_ZERO;
                }
                cur_gen = atomic_load_explicit(&pool->gen, memory_order_acquire);
                if (cur_gen != seen_gen) {
                    got_work = true;
                    break;
                }
                xlm_cpu_relax();
            }
            if (!got_work) {
                xlm_mutex_lock(&pool->mu);
                atomic_fetch_add_explicit(&pool->sleeping, 1U, memory_order_seq_cst);
                while (atomic_load_explicit(&pool->gen, memory_order_seq_cst) == seen_gen &&
                       !atomic_load_explicit(&pool->stop, memory_order_seq_cst)) {
                    xlm_cond_wait(&pool->work_cv, &pool->mu);
                }
                atomic_fetch_sub_explicit(&pool->sleeping, 1U, memory_order_seq_cst);
                bool should_stop = atomic_load_explicit(&pool->stop, memory_order_acquire);
                cur_gen = atomic_load_explicit(&pool->gen, memory_order_acquire);
                xlm_mutex_unlock(&pool->mu);
                if (should_stop) {
                    XLM_THREAD_RETURN_ZERO;
                }
            }
        }

        if (atomic_load_explicit(&pool->stop, memory_order_acquire)) {
            XLM_THREAD_RETURN_ZERO;
        }

        seen_gen = cur_gen;
        TaskFn fn = pool->fn;
        void *ctx = pool->ctx;
        fn(ctx, tid, pool->n_threads);

        uint32_t prev_done = atomic_fetch_add_explicit(&pool->done, 1U, memory_order_seq_cst);
        if (prev_done + 1U == n_workers) {
            if (atomic_load_explicit(&pool->main_waiting, memory_order_seq_cst)) {
                xlm_mutex_lock(&pool->mu);
                xlm_cond_signal(&pool->done_cv);
                xlm_mutex_unlock(&pool->mu);
            }
        }
    }
}

static bool pool_init(ThreadPool *pool, uint32_t n_threads) {
    memset(pool, 0, sizeof(*pool));
    pool->n_threads = (n_threads < 1U) ? 1U : n_threads;
    atomic_init(&pool->gen, 0U);
    atomic_init(&pool->done, 0U);
    atomic_init(&pool->sleeping, 0U);
    atomic_init(&pool->main_waiting, false);
    atomic_init(&pool->stop, false);

    if (pool->n_threads == 1U) {
        return true;
    }

    if (xlm_mutex_init(&pool->mu) != 0) {
        return false;
    }
    if (xlm_cond_init(&pool->work_cv) != 0) {
        xlm_mutex_destroy(&pool->mu);
        return false;
    }
    if (xlm_cond_init(&pool->done_cv) != 0) {
        xlm_cond_destroy(&pool->work_cv);
        xlm_mutex_destroy(&pool->mu);
        return false;
    }

    uint32_t n_workers = pool->n_threads - 1U;
    pool->threads = (xlm_thread_t *)calloc(n_workers, sizeof(xlm_thread_t));
    pool->args = (WorkerArg *)calloc(n_workers, sizeof(WorkerArg));
    if (!pool->threads || !pool->args) {
        free(pool->threads);
        free(pool->args);
        xlm_cond_destroy(&pool->done_cv);
        xlm_cond_destroy(&pool->work_cv);
        xlm_mutex_destroy(&pool->mu);
        return false;
    }

    for (uint32_t i = 0U; i < n_workers; i++) {
        pool->args[i].pool = pool;
        pool->args[i].tid = i + 1U;
        if (xlm_thread_create(&pool->threads[i], worker_loop, &pool->args[i]) != 0) {
            xlm_mutex_lock(&pool->mu);
            atomic_store_explicit(&pool->stop, true, memory_order_seq_cst);
            xlm_cond_broadcast(&pool->work_cv);
            xlm_mutex_unlock(&pool->mu);
            for (uint32_t j = 0U; j < i; j++) {
                xlm_thread_join(pool->threads[j]);
            }
            free(pool->threads);
            free(pool->args);
            xlm_cond_destroy(&pool->done_cv);
            xlm_cond_destroy(&pool->work_cv);
            xlm_mutex_destroy(&pool->mu);
            return false;
        }
    }
    return true;
}

static void pool_run(ThreadPool *pool, TaskFn fn, void *ctx) {
    if (pool->n_threads <= 1U) {
        fn(ctx, 0U, 1U);
        return;
    }

    const uint32_t n_workers = pool->n_threads - 1U;
    pool->fn = fn;
    pool->ctx = ctx;
    atomic_store_explicit(&pool->done, 0U, memory_order_relaxed);
    atomic_fetch_add_explicit(&pool->gen, 1U, memory_order_seq_cst);

    if (atomic_load_explicit(&pool->sleeping, memory_order_seq_cst) > 0U) {
        xlm_mutex_lock(&pool->mu);
        xlm_cond_broadcast(&pool->work_cv);
        xlm_mutex_unlock(&pool->mu);
    }

    fn(ctx, 0U, pool->n_threads);

    for (int spin = 0; spin < 4000; spin++) {
        if (atomic_load_explicit(&pool->done, memory_order_acquire) == n_workers) {
            return;
        }
        xlm_cpu_relax();
    }

    xlm_mutex_lock(&pool->mu);
    atomic_store_explicit(&pool->main_waiting, true, memory_order_seq_cst);
    while (atomic_load_explicit(&pool->done, memory_order_seq_cst) < n_workers) {
        xlm_cond_wait(&pool->done_cv, &pool->mu);
    }
    atomic_store_explicit(&pool->main_waiting, false, memory_order_seq_cst);
    xlm_mutex_unlock(&pool->mu);
}

static void pool_destroy(ThreadPool *pool) {
    if (pool->n_threads <= 1U) {
        return;
    }
    uint32_t n_workers = pool->n_threads - 1U;
    xlm_mutex_lock(&pool->mu);
    atomic_store_explicit(&pool->stop, true, memory_order_seq_cst);
    xlm_cond_broadcast(&pool->work_cv);
    xlm_mutex_unlock(&pool->mu);

    for (uint32_t i = 0U; i < n_workers; i++) {
        xlm_thread_join(pool->threads[i]);
    }
    free(pool->threads);
    free(pool->args);
    xlm_cond_destroy(&pool->done_cv);
    xlm_cond_destroy(&pool->work_cv);
    xlm_mutex_destroy(&pool->mu);
    pool->threads = NULL;
    pool->args = NULL;
}

static uint32_t default_thread_count(void) {
    uint32_t n = xlm_ncpu();
    if (n <= 1U) {
        return 1U;
    }
    if (n > 8U) {
        return 8U;
    }
    return n;
}

#else /* XLM_NO_THREADS */

typedef struct {
    uint32_t n_threads;
} ThreadPool;

static bool pool_init(ThreadPool *pool, uint32_t n_threads) {
    pool->n_threads = (n_threads < 1U) ? 1U : n_threads;
    return true;
}

static void pool_run(ThreadPool *pool, TaskFn fn, void *ctx) {
    (void)pool;
    fn(ctx, 0U, 1U);
}

static void pool_destroy(ThreadPool *pool) {
    (void)pool;
}

static uint32_t default_thread_count(void) {
    return 1U;
}

#endif /* XLM_NO_THREADS */

/* -------------------------------------------------------------------------
 * Model structures and hardened .xlm loader (S1-E)
 * ------------------------------------------------------------------------- */

typedef struct {
    const float *attn_norm;
    Matrix wqkv;
    Matrix wo;
    const float *mlp_norm;
    Matrix w1;
    Matrix w3;
    Matrix w2;
} LayerWeights;

typedef struct {
    uint32_t weight_type;
    uint32_t dim;
    uint32_t n_layers;
    uint32_t n_heads;
    uint32_t head_dim;
    uint32_t ffn_dim;
    uint32_t vocab_size;
    uint32_t max_seq;
    uint32_t group_size;
    float norm_eps;
    float rope_base;
    uint8_t vocab_sha256[XLM_VOCAB_SHA_SIZE];

    XlmMap map;

    Matrix tok_emb;
    LayerWeights *layers;
    const float *final_norm;
} Model;

static bool advance_f32_vec(
    uint64_t *offset,
    uint32_t len,
    const uint8_t *base,
    const float **out_ptr
) {
    uint64_t aligned = 0U;
    uint64_t nbytes = 0U;
    uint64_t next = 0U;
    if (!align_up_u64(*offset, XLM_ALIGN_BYTES, &aligned)) {
        return false;
    }
    if (!mul_u64((uint64_t)len, (uint64_t)sizeof(float), &nbytes)) {
        return false;
    }
    if (!add_u64(aligned, nbytes, &next)) {
        return false;
    }
    if (base && out_ptr) {
        *out_ptr = (const float *)(const void *)(base + aligned);
    }
    *offset = next;
    return true;
}

static bool advance_matrix(
    uint64_t *offset,
    uint32_t rows,
    uint32_t cols,
    uint32_t weight_type,
    uint32_t group_size,
    const uint8_t *base,
    Matrix *out_mat
) {
    uint64_t aligned = 0U;
    if (!align_up_u64(*offset, XLM_ALIGN_BYTES, &aligned)) {
        return false;
    }

    uint64_t elems = 0U;
    if (!mul_u64((uint64_t)rows, (uint64_t)cols, &elems)) {
        return false;
    }

    if (weight_type == XLM_WTYPE_F32) {
        uint64_t nbytes = 0U;
        uint64_t next = 0U;
        if (!mul_u64(elems, (uint64_t)sizeof(float), &nbytes)) {
            return false;
        }
        if (!add_u64(aligned, nbytes, &next)) {
            return false;
        }
        if (base && out_mat) {
            out_mat->f32 = (const float *)(const void *)(base + aligned);
            out_mat->scales = NULL;
            out_mat->q8 = NULL;
            out_mat->q4 = NULL;
            out_mat->rows = rows;
            out_mat->cols = cols;
        }
        *offset = next;
        return true;
    }

    uint64_t n_groups_per_row = (uint64_t)(cols / group_size);
    uint64_t total_groups = 0U;
    uint64_t scale_bytes = 0U;
    uint64_t q_offset = 0U;
    uint64_t q_bytes = elems;
    uint64_t next = 0U;
    if (!mul_u64((uint64_t)rows, n_groups_per_row, &total_groups)) {
        return false;
    }
    if (!mul_u64(total_groups, (uint64_t)sizeof(float), &scale_bytes)) {
        return false;
    }
    if (!add_u64(aligned, scale_bytes, &q_offset)) {
        return false;
    }
    if (weight_type == XLM_WTYPE_Q4) {
        if ((cols % 2U) != 0U) {
            return false;
        }
        if (!mul_u64((uint64_t)rows, (uint64_t)(cols / 2U), &q_bytes)) {
            return false;
        }
    }
    if (!add_u64(q_offset, q_bytes, &next)) {
        return false;
    }
    if (base && out_mat) {
        out_mat->f32 = NULL;
        out_mat->scales = (const float *)(const void *)(base + aligned);
        if (weight_type == XLM_WTYPE_Q8) {
            out_mat->q8 = (const int8_t *)(const void *)(base + q_offset);
            out_mat->q4 = NULL;
        } else {
            out_mat->q8 = NULL;
            out_mat->q4 = (const uint8_t *)(const void *)(base + q_offset);
        }
        out_mat->rows = rows;
        out_mat->cols = cols;
    }
    *offset = next;
    return true;
}

static bool validate_q4_matrix(const Matrix *mat) {
    const size_t nbytes = (size_t)mat->rows * (size_t)(mat->cols / 2U);
    const uint8_t *p = mat->q4;
    size_t i = 0U;
    const uint64_t lo_mask = UINT64_C(0x0F0F0F0F0F0F0F0F);
    const uint64_t ones = UINT64_C(0x0101010101010101);
    const uint64_t highs = UINT64_C(0x8080808080808080);
    for (; i + 8U <= nbytes; i += 8U) {
        uint64_t w = 0U;
        memcpy(&w, p + i, sizeof(w));
        uint64_t lo = w & lo_mask;
        uint64_t hi = (w >> 4) & lo_mask;
        if ((((lo - ones) | (hi - ones)) & highs) != 0U) {
            return false;
        }
    }
    for (; i < nbytes; i++) {
        uint8_t b = p[i];
        if ((b & 0x0FU) == 0U || (b & 0xF0U) == 0U) {
            return false;
        }
    }
    return true;
}

static bool validate_q4_payload(const Model *m) {
    if (!validate_q4_matrix(&m->tok_emb)) {
        return false;
    }
    for (uint32_t l = 0U; l < m->n_layers; l++) {
        const LayerWeights *lw = &m->layers[l];
        if (!validate_q4_matrix(&lw->wqkv) ||
            !validate_q4_matrix(&lw->wo) ||
            !validate_q4_matrix(&lw->w1) ||
            !validate_q4_matrix(&lw->w3) ||
            !validate_q4_matrix(&lw->w2)) {
            return false;
        }
    }
    return true;
}

static bool walk_model_layout(
    Model *m,
    const uint8_t *base,
    uint64_t max_bytes,
    bool *out_exceeded,
    uint64_t *out_end
) {
    uint64_t off = XLM_HEADER_SIZE;
    uint64_t three_dim = 0U;
    if (out_exceeded) {
        *out_exceeded = false;
    }
    if (!mul_u64(3U, (uint64_t)m->dim, &three_dim) || three_dim > (uint64_t)UINT32_MAX) {
        return false;
    }

    if (!advance_matrix(
            &off, m->vocab_size, m->dim, m->weight_type, m->group_size,
            base, base ? &m->tok_emb : NULL)) {
        return false;
    }
    if (!base && off > max_bytes) {
        if (out_exceeded) *out_exceeded = true;
        *out_end = off;
        return true;
    }

    for (uint32_t i = 0U; i < m->n_layers; i++) {
        LayerWeights *lw = base ? &m->layers[i] : NULL;
        if (!advance_f32_vec(&off, m->dim, base, lw ? &lw->attn_norm : NULL)) {
            return false;
        }
        if (!advance_matrix(
                &off, (uint32_t)three_dim, m->dim, m->weight_type, m->group_size,
                base, lw ? &lw->wqkv : NULL)) {
            return false;
        }
        if (!advance_matrix(
                &off, m->dim, m->dim, m->weight_type, m->group_size,
                base, lw ? &lw->wo : NULL)) {
            return false;
        }
        if (!advance_f32_vec(&off, m->dim, base, lw ? &lw->mlp_norm : NULL)) {
            return false;
        }
        if (!advance_matrix(
                &off, m->ffn_dim, m->dim, m->weight_type, m->group_size,
                base, lw ? &lw->w1 : NULL)) {
            return false;
        }
        if (!advance_matrix(
                &off, m->ffn_dim, m->dim, m->weight_type, m->group_size,
                base, lw ? &lw->w3 : NULL)) {
            return false;
        }
        if (!advance_matrix(
                &off, m->dim, m->ffn_dim, m->weight_type, m->group_size,
                base, lw ? &lw->w2 : NULL)) {
            return false;
        }
        if (!base && off > max_bytes) {
            if (out_exceeded) *out_exceeded = true;
            *out_end = off;
            return true;
        }
    }

    if (!advance_f32_vec(&off, m->dim, base, base ? &m->final_norm : NULL)) {
        return false;
    }

    *out_end = off;
    return true;
}

static void model_free(Model *m) {
    if (m->layers) {
        free(m->layers);
        m->layers = NULL;
    }
    xlm_unmap(&m->map);
}

static bool model_load(const char *path, const uint8_t *expected_file_sha256, Model *m) {
    memset(m, 0, sizeof(*m));

    if (!is_little_endian_host()) {
        fprintf(stderr, "error: .xlm runtime requires a little-endian host\n");
        return false;
    }

    XlmFile mf;
    int os_err = 0;
    XlmFileStatus fst = xlm_file_open_ro(path, &mf, &os_err);
    if (fst != XLM_FILE_OK) {
        char err_buf[256];
        if (fst == XLM_FILE_ERR_OPEN) {
            fprintf(stderr, "error: failed to open model '%s': %s\n",
                    path, xlm_os_strerror(os_err, err_buf, sizeof(err_buf)));
        } else if (fst == XLM_FILE_ERR_STAT) {
            fprintf(stderr, "error: fstat failed on '%s': %s\n",
                    path, xlm_os_strerror(os_err, err_buf, sizeof(err_buf)));
        } else if (fst == XLM_FILE_ERR_NOT_REGULAR) {
            fprintf(stderr, "error: '%s' is not a regular file\n", path);
        } else {
            fprintf(stderr, "error: invalid negative file size for '%s'\n", path);
        }
        return false;
    }

    /* S1-E item 2: if --sha256 is provided, hash the whole .xlm file before loading */
    if (expected_file_sha256) {
        uint8_t actual_sha[32];
        if (!sha256_file(&mf, mf.size, actual_sha)) {
            fprintf(stderr, "error: failed reading '%s' for --sha256 verification\n", path);
            xlm_file_close(&mf);
            return false;
        }
        if (!sha256_equal_ct(actual_sha, expected_file_sha256)) {
            fprintf(stderr, "error: SHA-256 mismatch for '%s' (refusing to load)\n", path);
            xlm_file_close(&mf);
            return false;
        }
    }

    if (mf.size < (uint64_t)XLM_HEADER_SIZE) {
        fprintf(stderr, "error: model file '%s' is truncated (%" PRIu64 " bytes < %u-byte header)\n",
                path, mf.size, XLM_HEADER_SIZE);
        xlm_file_close(&mf);
        return false;
    }
    if (mf.size > (uint64_t)SIZE_MAX) {
        fprintf(stderr, "error: model file '%s' exceeds addressable size\n", path);
        xlm_file_close(&mf);
        return false;
    }
    size_t file_size = (size_t)mf.size;

    /* Read 256-byte header on stack and check all limits BEFORE mmap or malloc */
    uint8_t hdr[XLM_HEADER_SIZE];
    if (!xlm_file_pread_exact(&mf, hdr, XLM_HEADER_SIZE, 0U)) {
        fprintf(stderr, "error: short read on header of '%s'\n", path);
        xlm_file_close(&mf);
        return false;
    }

    if (memcmp(hdr, "XLM1", 4U) != 0) {
        fprintf(stderr, "error: invalid magic in '%s' (expected 'XLM1')\n", path);
        xlm_file_close(&mf);
        return false;
    }

    uint32_t version = read_u32_le(hdr + 4U);
    if (version != XLM_VERSION) {
        fprintf(stderr, "error: unsupported .xlm version %" PRIu32 " in '%s' (expected %u)\n",
                version, path, XLM_VERSION);
        xlm_file_close(&mf);
        return false;
    }

    m->weight_type = read_u32_le(hdr + 8U);
    m->dim = read_u32_le(hdr + 12U);
    m->n_layers = read_u32_le(hdr + 16U);
    m->n_heads = read_u32_le(hdr + 20U);
    m->ffn_dim = read_u32_le(hdr + 24U);
    m->vocab_size = read_u32_le(hdr + 28U);
    m->max_seq = read_u32_le(hdr + 32U);
    m->group_size = read_u32_le(hdr + 36U);
    m->norm_eps = read_f32_le(hdr + 40U);
    m->rope_base = read_f32_le(hdr + 44U);
    memcpy(m->vocab_sha256, hdr + XLM_VOCAB_SHA_OFFSET, XLM_VOCAB_SHA_SIZE);

    for (size_t i = XLM_RESERVED_OFFSET; i < XLM_HEADER_SIZE; i++) {
        if (hdr[i] != 0U) {
            fprintf(stderr, "error: non-zero reserved header byte at offset %zu in '%s'\n",
                    i, path);
            xlm_file_close(&mf);
            return false;
        }
    }

    if (m->weight_type != XLM_WTYPE_F32 && m->weight_type != XLM_WTYPE_Q8 &&
        m->weight_type != XLM_WTYPE_Q4) {
        fprintf(stderr, "error: unknown weight_type %" PRIu32 " in '%s'\n", m->weight_type, path);
        xlm_file_close(&mf);
        return false;
    }
    if (m->dim == 0U || m->n_layers == 0U || m->n_heads == 0U ||
        m->ffn_dim == 0U || m->vocab_size == 0U || m->max_seq == 0U) {
        fprintf(stderr, "error: zero architecture dimension in '%s'\n", path);
        xlm_file_close(&mf);
        return false;
    }
    if (m->dim > XLM_MAX_DIM) {
        fprintf(stderr, "error: dim %" PRIu32 " exceeds limit %u in '%s'\n",
                m->dim, XLM_MAX_DIM, path);
        xlm_file_close(&mf);
        return false;
    }
    if (m->n_layers > XLM_MAX_LAYERS) {
        fprintf(stderr, "error: n_layers %" PRIu32 " exceeds limit %u in '%s'\n",
                m->n_layers, XLM_MAX_LAYERS, path);
        xlm_file_close(&mf);
        return false;
    }
    if (m->n_heads > XLM_MAX_HEADS) {
        fprintf(stderr, "error: n_heads %" PRIu32 " exceeds limit %u in '%s'\n",
                m->n_heads, XLM_MAX_HEADS, path);
        xlm_file_close(&mf);
        return false;
    }
    if (m->ffn_dim > XLM_MAX_FFN_DIM) {
        fprintf(stderr, "error: ffn_dim %" PRIu32 " exceeds limit %u in '%s'\n",
                m->ffn_dim, XLM_MAX_FFN_DIM, path);
        xlm_file_close(&mf);
        return false;
    }
    if (m->vocab_size > XLM_MAX_VOCAB_SIZE) {
        fprintf(stderr, "error: vocab_size %" PRIu32 " exceeds limit %u in '%s'\n",
                m->vocab_size, XLM_MAX_VOCAB_SIZE, path);
        xlm_file_close(&mf);
        return false;
    }
    if (m->max_seq > XLM_MAX_SEQ_LIMIT) {
        fprintf(stderr, "error: max_seq %" PRIu32 " exceeds limit %u in '%s'\n",
                m->max_seq, XLM_MAX_SEQ_LIMIT, path);
        xlm_file_close(&mf);
        return false;
    }
    if (m->dim % m->n_heads != 0U) {
        fprintf(stderr, "error: dim (%" PRIu32 ") not divisible by n_heads (%" PRIu32 ")\n",
                m->dim, m->n_heads);
        xlm_file_close(&mf);
        return false;
    }
    m->head_dim = m->dim / m->n_heads;
    if (m->head_dim < 2U || (m->head_dim % 2U) != 0U) {
        fprintf(stderr, "error: head_dim (%" PRIu32 ") must be an even positive integer\n",
                m->head_dim);
        xlm_file_close(&mf);
        return false;
    }
    if (m->weight_type == XLM_WTYPE_F32) {
        if (m->group_size != 0U) {
            fprintf(stderr, "error: f32 model must have group_size=0, got %" PRIu32 "\n",
                    m->group_size);
            xlm_file_close(&mf);
            return false;
        }
    } else if (m->weight_type == XLM_WTYPE_Q8) {
        if (m->group_size < 1U || m->group_size > XLM_MAX_GROUP_SIZE) {
            fprintf(stderr, "error: q8 group_size %" PRIu32 " outside [1, %u] in '%s'\n",
                    m->group_size, XLM_MAX_GROUP_SIZE, path);
            xlm_file_close(&mf);
            return false;
        }
        if ((m->dim % m->group_size) != 0U || (m->ffn_dim % m->group_size) != 0U) {
            fprintf(stderr,
                    "error: invalid q8 group_size %" PRIu32 " for dim=%" PRIu32 ", ffn_dim=%" PRIu32 "\n",
                    m->group_size, m->dim, m->ffn_dim);
            xlm_file_close(&mf);
            return false;
        }
    } else {
        if (m->group_size < 2U || m->group_size > XLM_MAX_GROUP_SIZE || (m->group_size % 2U) != 0U) {
            fprintf(stderr, "error: q4 group_size %" PRIu32 " must be even and in [2, %u] in '%s'\n",
                    m->group_size, XLM_MAX_GROUP_SIZE, path);
            xlm_file_close(&mf);
            return false;
        }
        if ((m->dim % m->group_size) != 0U || (m->ffn_dim % m->group_size) != 0U) {
            fprintf(stderr,
                    "error: invalid q4 group_size %" PRIu32 " for dim=%" PRIu32 ", ffn_dim=%" PRIu32 "\n",
                    m->group_size, m->dim, m->ffn_dim);
            xlm_file_close(&mf);
            return false;
        }
    }
    if (!isfinite(m->norm_eps) || m->norm_eps <= 0.0f) {
        fprintf(stderr, "error: invalid norm_eps (%g) in '%s'\n", (double)m->norm_eps, path);
        xlm_file_close(&mf);
        return false;
    }
    if (!isfinite(m->rope_base) || m->rope_base <= 0.0f) {
        fprintf(stderr, "error: invalid rope_base (%g) in '%s'\n", (double)m->rope_base, path);
        xlm_file_close(&mf);
        return false;
    }

    uint64_t expected_size = 0U;
    bool exceeded = false;
    if (!walk_model_layout(m, NULL, (uint64_t)file_size, &exceeded, &expected_size)) {
        fprintf(stderr, "error: model dimensions overflow file offset calculation in '%s'\n", path);
        xlm_file_close(&mf);
        return false;
    }
    if (exceeded || expected_size != (uint64_t)file_size) {
        if (exceeded) {
            fprintf(stderr,
                    "error: file size mismatch in '%s': header requires more than %zu bytes\n",
                    path, file_size);
        } else {
            fprintf(stderr,
                    "error: file size mismatch in '%s': expected %" PRIu64 " bytes from header, got %zu bytes\n",
                    path, expected_size, file_size);
        }
        xlm_file_close(&mf);
        return false;
    }

    int map_err = 0;
    bool map_ok = xlm_map_file(&mf, file_size, &m->map, &map_err);
    xlm_file_close(&mf);
    if (!map_ok) {
        char err_buf[256];
        fprintf(stderr, "error: mmap failed on '%s': %s\n",
                path, xlm_os_strerror(map_err, err_buf, sizeof(err_buf)));
        return false;
    }
    void *mapped = m->map.base;

    /* Re-verify mapped header (and full mapped SHA-256 if requested) against concurrent rewrite */
    if (memcmp(mapped, hdr, XLM_HEADER_SIZE) != 0) {
        fprintf(stderr, "error: model header changed concurrently while loading '%s'\n", path);
        model_free(m);
        return false;
    }
    if (expected_file_sha256) {
        uint8_t mapped_sha[32];
        sha256_bytes((const uint8_t *)mapped, file_size, mapped_sha);
        if (!sha256_equal_ct(mapped_sha, expected_file_sha256)) {
            fprintf(stderr, "error: SHA-256 mismatch on mapped payload for '%s'\n", path);
            model_free(m);
            return false;
        }
    }

    m->layers = (LayerWeights *)xcalloc_checked(m->n_layers, sizeof(LayerWeights));
    if (!m->layers) {
        fprintf(stderr, "error: out of memory allocating layer table\n");
        model_free(m);
        return false;
    }

    uint64_t check_end = 0U;
    if (!walk_model_layout(m, (const uint8_t *)mapped, (uint64_t)file_size, NULL, &check_end) ||
        check_end != expected_size) {
        fprintf(stderr, "error: internal layout binding mismatch\n");
        model_free(m);
        return false;
    }

    if (m->weight_type == XLM_WTYPE_Q4 && !validate_q4_payload(m)) {
        fprintf(stderr, "error: invalid q4 payload in '%s' (forbidden code 0 / -8 encountered)\n",
                path);
        model_free(m);
        return false;
    }

    return true;
}

/* -------------------------------------------------------------------------
 * RunState allocation, KV cache, and forward pass
 * ------------------------------------------------------------------------- */

typedef struct {
    float *x;
    float *xb;
    float *xb2;
    float *qkv;
    float *att_out;
    float *att_scores;
    float *hb;
    float *logits;
    float *k_cache;  /* [n_layers, n_heads, max_seq, head_dim] */
    float *v_cache;  /* [n_layers, n_heads, max_seq, head_dim] */
    float *rope_cos; /* [max_seq, head_dim / 2] */
    float *rope_sin; /* [max_seq, head_dim / 2] */
} RunState;

static void runstate_free(RunState *s) {
    free(s->x);
    free(s->xb);
    free(s->xb2);
    free(s->qkv);
    free(s->att_out);
    free(s->att_scores);
    free(s->hb);
    free(s->logits);
    free(s->k_cache);
    free(s->v_cache);
    free(s->rope_cos);
    free(s->rope_sin);
    memset(s, 0, sizeof(*s));
}

static bool runstate_init(RunState *s, const Model *m) {
    memset(s, 0, sizeof(*s));

    uint64_t three_dim = 0U;
    uint64_t att_scores_len = 0U;
    uint64_t kv_per_layer = 0U;
    uint64_t kv_total = 0U;
    uint64_t rope_len = 0U;
    uint32_t half = m->head_dim / 2U;

    if (!mul_u64((uint64_t)m->dim, 3U, &three_dim) ||
        !mul_u64((uint64_t)m->n_heads, (uint64_t)m->max_seq, &att_scores_len) ||
        !mul_u64((uint64_t)m->max_seq, (uint64_t)m->dim, &kv_per_layer) ||
        !mul_u64((uint64_t)m->n_layers, kv_per_layer, &kv_total) ||
        !mul_u64((uint64_t)m->max_seq, (uint64_t)half, &rope_len)) {
        fprintf(stderr, "error: runtime buffer sizes overflow\n");
        return false;
    }

    s->x = (float *)xcalloc_checked(m->dim, sizeof(float));
    s->xb = (float *)xcalloc_checked(m->dim, sizeof(float));
    s->xb2 = (float *)xcalloc_checked(m->dim, sizeof(float));
    s->qkv = (float *)xcalloc_checked(three_dim, sizeof(float));
    s->att_out = (float *)xcalloc_checked(m->dim, sizeof(float));
    s->att_scores = (float *)xcalloc_checked(att_scores_len, sizeof(float));
    s->hb = (float *)xcalloc_checked(m->ffn_dim, sizeof(float));
    s->logits = (float *)xcalloc_checked(m->vocab_size, sizeof(float));
    s->k_cache = (float *)xcalloc_checked(kv_total, sizeof(float));
    s->v_cache = (float *)xcalloc_checked(kv_total, sizeof(float));
    s->rope_cos = (float *)xcalloc_checked(rope_len, sizeof(float));
    s->rope_sin = (float *)xcalloc_checked(rope_len, sizeof(float));

    if (!s->x || !s->xb || !s->xb2 || !s->qkv || !s->att_out || !s->att_scores ||
        !s->hb || !s->logits || !s->k_cache || !s->v_cache || !s->rope_cos || !s->rope_sin) {
        fprintf(stderr, "error: out of memory allocating runtime buffers\n");
        runstate_free(s);
        return false;
    }

    double base = (double)m->rope_base;
    double hd = (double)m->head_dim;
    for (uint32_t i = 0U; i < half; i++) {
        double inv_freq = 1.0 / pow(base, (2.0 * (double)i) / hd);
        for (uint32_t pos = 0U; pos < m->max_seq; pos++) {
            double angle = (double)pos * inv_freq;
            size_t idx = (size_t)pos * (size_t)half + (size_t)i;
            s->rope_cos[idx] = (float)cos(angle);
            s->rope_sin[idx] = (float)sin(angle);
        }
    }

    return true;
}

typedef struct {
    float *out;
    const Matrix *mat;
    const float *x;
    uint32_t weight_type;
    uint32_t group_size;
} MatvecCtx;

static void matvec_worker(void *arg, uint32_t tid, uint32_t n_threads) {
    MatvecCtx *c = (MatvecCtx *)arg;
    uint32_t rows = c->mat->rows;
    uint32_t r0 = (uint32_t)(((uint64_t)rows * (uint64_t)tid) / (uint64_t)n_threads);
    uint32_t r1 = (uint32_t)(((uint64_t)rows * (uint64_t)(tid + 1U)) / (uint64_t)n_threads);
    if (r0 < r1) {
        matvec_range(c->out, c->mat, c->x, c->weight_type, c->group_size, r0, r1);
    }
}

static void parallel_matvec(ThreadPool *pool, float *out, const Matrix *mat,
                            const float *x, const Model *m) {
    MatvecCtx ctx = {
        .out = out,
        .mat = mat,
        .x = x,
        .weight_type = m->weight_type,
        .group_size = m->group_size,
    };
    pool_run(pool, matvec_worker, &ctx);
}

typedef struct {
    float *out;
    const Matrix *w1;
    const Matrix *w3;
    const float *x;
    uint32_t weight_type;
    uint32_t group_size;
} SwigluCtx;

static void swiglu_worker(void *arg, uint32_t tid, uint32_t n_threads) {
    SwigluCtx *c = (SwigluCtx *)arg;
    uint32_t rows = c->w1->rows;
    uint32_t cols = c->w1->cols;
    uint32_t r0 = (uint32_t)(((uint64_t)rows * (uint64_t)tid) / (uint64_t)n_threads);
    uint32_t r1 = (uint32_t)(((uint64_t)rows * (uint64_t)(tid + 1U)) / (uint64_t)n_threads);
    if (r0 >= r1) {
        return;
    }

    if (c->weight_type == XLM_WTYPE_F32) {
        for (uint32_t r = r0; r < r1; r++) {
            float u = dot_f32(c->w1->f32 + (size_t)r * (size_t)cols, c->x, cols);
            float v = dot_f32(c->w3->f32 + (size_t)r * (size_t)cols, c->x, cols);
            c->out[r] = silu_f32(u) * v;
        }
    } else if (c->weight_type == XLM_WTYPE_Q8) {
        uint32_t n_groups = cols / c->group_size;
        for (uint32_t r = r0; r < r1; r++) {
            float u = dot_q8_row(
                c->w1->scales + (size_t)r * (size_t)n_groups,
                c->w1->q8 + (size_t)r * (size_t)cols,
                c->x, cols, c->group_size);
            float v = dot_q8_row(
                c->w3->scales + (size_t)r * (size_t)n_groups,
                c->w3->q8 + (size_t)r * (size_t)cols,
                c->x, cols, c->group_size);
            c->out[r] = silu_f32(u) * v;
        }
    } else {
        swiglu_q4_range(c->out, c->w1, c->w3, c->x, c->group_size, r0, r1);
    }
}

typedef struct {
    const Model *m;
    RunState *s;
    uint32_t layer;
    uint32_t pos;
    float scale;
} AttnCtx;

static void attn_worker(void *arg, uint32_t tid, uint32_t n_threads) {
    AttnCtx *c = (AttnCtx *)arg;
    const Model *m = c->m;
    RunState *s = c->s;
    const uint32_t n_heads = m->n_heads;
    const uint32_t hd = m->head_dim;
    const uint32_t max_seq = m->max_seq;
    const uint32_t pos = c->pos;
    const float scale = c->scale;

    uint32_t h0 = (uint32_t)(((uint64_t)n_heads * (uint64_t)tid) / (uint64_t)n_threads);
    uint32_t h1 = (uint32_t)(((uint64_t)n_heads * (uint64_t)(tid + 1U)) / (uint64_t)n_threads);
    const size_t layer_stride = (size_t)n_heads * (size_t)max_seq * (size_t)hd;
    const size_t head_stride = (size_t)max_seq * (size_t)hd;
    const float *k_layer = s->k_cache + (size_t)c->layer * layer_stride;
    const float *v_layer = s->v_cache + (size_t)c->layer * layer_stride;

    for (uint32_t h = h0; h < h1; h++) {
        const float *q_h = s->qkv + (size_t)h * (size_t)hd;
        const float *k_h = k_layer + (size_t)h * head_stride;
        const float *v_h = v_layer + (size_t)h * head_stride;
        float *scores = s->att_scores + (size_t)h * (size_t)max_seq;
        float *out_h = s->att_out + (size_t)h * (size_t)hd;

        float max_score = -INFINITY;
        for (uint32_t t = 0U; t <= pos; t++) {
            float sc = dot_f32(q_h, k_h + (size_t)t * (size_t)hd, hd) * scale;
            scores[t] = sc;
            if (sc > max_score) {
                max_score = sc;
            }
        }

        float sum_exp = 0.0f;
        for (uint32_t t = 0U; t <= pos; t++) {
            float e = expf(scores[t] - max_score);
            scores[t] = e;
            sum_exp += e;
        }
        float inv_sum = 1.0f / sum_exp;

        memset(out_h, 0, (size_t)hd * sizeof(float));
        for (uint32_t t = 0U; t <= pos; t++) {
            float p = scores[t] * inv_sum;
            const float *vt = v_h + (size_t)t * (size_t)hd;
            for (uint32_t d = 0U; d < hd; d++) {
                out_h[d] += p * vt[d];
            }
        }
    }
}

static void embed_lookup(float *out, const Model *m, uint32_t token_id) {
    const uint32_t dim = m->dim;
    if (m->weight_type == XLM_WTYPE_F32) {
        memcpy(out, m->tok_emb.f32 + (size_t)token_id * (size_t)dim, (size_t)dim * sizeof(float));
    } else if (m->weight_type == XLM_WTYPE_Q8) {
        const uint32_t gs = m->group_size;
        const uint32_t n_groups = dim / gs;
        const float *srow = m->tok_emb.scales + (size_t)token_id * (size_t)n_groups;
        const int8_t *qrow = m->tok_emb.q8 + (size_t)token_id * (size_t)dim;
        for (uint32_t g = 0U; g < n_groups; g++) {
            float scale = srow[g];
            const int8_t *qg = qrow + (size_t)g * (size_t)gs;
            float *og = out + (size_t)g * (size_t)gs;
            for (uint32_t k = 0U; k < gs; k++) {
                og[k] = (float)qg[k] * scale;
            }
        }
    } else {
        const uint32_t gs = m->group_size;
        const uint32_t gs_bytes = gs / 2U;
        const uint32_t n_groups = dim / gs;
        const float *srow = m->tok_emb.scales + (size_t)token_id * (size_t)n_groups;
        const uint8_t *qrow = m->tok_emb.q4 + (size_t)token_id * (size_t)(dim / 2U);
        for (uint32_t g = 0U; g < n_groups; g++) {
            float scale = srow[g];
            const uint8_t *qg = qrow + (size_t)g * (size_t)gs_bytes;
            float *og = out + (size_t)g * (size_t)gs;
            for (uint32_t j = 0U; j < gs_bytes; j++) {
                uint8_t b = qg[j];
                og[2U * j + 0U] = (float)((int)(b & 0x0FU) - 8) * scale;
                og[2U * j + 1U] = (float)((int)(b >> 4) - 8) * scale;
            }
        }
    }
}

static void forward_token(
    const Model *m,
    RunState *s,
    ThreadPool *pool,
    uint32_t token_id,
    uint32_t pos,
    bool compute_logits
) {
    const uint32_t dim = m->dim;
    const uint32_t n_heads = m->n_heads;
    const uint32_t hd = m->head_dim;
    const uint32_t half = hd / 2U;
    const uint32_t max_seq = m->max_seq;
    const float eps = m->norm_eps;
    const float attn_scale = 1.0f / sqrtf((float)hd);
    const float *cos_p = s->rope_cos + (size_t)pos * (size_t)half;
    const float *sin_p = s->rope_sin + (size_t)pos * (size_t)half;
    const size_t layer_stride = (size_t)n_heads * (size_t)max_seq * (size_t)hd;
    const size_t head_stride = (size_t)max_seq * (size_t)hd;

    embed_lookup(s->x, m, token_id);

    for (uint32_t l = 0U; l < m->n_layers; l++) {
        const LayerWeights *lw = &m->layers[l];

        rms_norm(s->xb, s->x, lw->attn_norm, dim, eps);
        parallel_matvec(pool, s->qkv, &lw->wqkv, s->xb, m);

        float *q_all = s->qkv;
        float *k_all = s->qkv + (size_t)dim;
        float *v_all = s->qkv + (size_t)dim * 2U;

        float *k_layer = s->k_cache + (size_t)l * layer_stride;
        float *v_layer = s->v_cache + (size_t)l * layer_stride;
        for (uint32_t h = 0U; h < n_heads; h++) {
            float *qh = q_all + (size_t)h * (size_t)hd;
            float *kh = k_all + (size_t)h * (size_t)hd;
            const float *vh = v_all + (size_t)h * (size_t)hd;
            float *k_dst = k_layer + (size_t)h * head_stride + (size_t)pos * (size_t)hd;
            float *v_dst = v_layer + (size_t)h * head_stride + (size_t)pos * (size_t)hd;

            for (uint32_t i = 0U; i < half; i++) {
                float c = cos_p[i];
                float sn = sin_p[i];

                float q0 = qh[i];
                float q1 = qh[i + half];
                qh[i] = q0 * c - q1 * sn;
                qh[i + half] = q0 * sn + q1 * c;

                float k0 = kh[i];
                float k1 = kh[i + half];
                k_dst[i] = k0 * c - k1 * sn;
                k_dst[i + half] = k0 * sn + k1 * c;
            }
            memcpy(v_dst, vh, (size_t)hd * sizeof(float));
        }

        AttnCtx actx = {
            .m = m,
            .s = s,
            .layer = l,
            .pos = pos,
            .scale = attn_scale,
        };
        if (pool->n_threads > 1U && pos >= 32U) {
            pool_run(pool, attn_worker, &actx);
        } else {
            attn_worker(&actx, 0U, 1U);
        }

        parallel_matvec(pool, s->xb2, &lw->wo, s->att_out, m);
        for (uint32_t i = 0U; i < dim; i++) {
            s->x[i] += s->xb2[i];
        }

        rms_norm(s->xb, s->x, lw->mlp_norm, dim, eps);
        SwigluCtx sctx = {
            .out = s->hb,
            .w1 = &lw->w1,
            .w3 = &lw->w3,
            .x = s->xb,
            .weight_type = m->weight_type,
            .group_size = m->group_size,
        };
        pool_run(pool, swiglu_worker, &sctx);

        parallel_matvec(pool, s->xb2, &lw->w2, s->hb, m);
        for (uint32_t i = 0U; i < dim; i++) {
            s->x[i] += s->xb2[i];
        }
    }

    if (compute_logits) {
        rms_norm(s->xb, s->x, m->final_norm, dim, eps);
        parallel_matvec(pool, s->logits, &m->tok_emb, s->xb, m);
    }
}

/* -------------------------------------------------------------------------
 * Deterministic sampler: greedy, temperature, and top-p (SplitMix64)
 * ------------------------------------------------------------------------- */

typedef struct {
    uint64_t state;
} Rng;

static uint64_t rng_next_u64(Rng *rng) {
    uint64_t z = (rng->state += UINT64_C(0x9E3779B97F4A7C15));
    z = (z ^ (z >> 30)) * UINT64_C(0xBF58476D1CE4E5B9);
    z = (z ^ (z >> 27)) * UINT64_C(0x94D049BB133111EB);
    return z ^ (z >> 31);
}

static double rng_next_f64(Rng *rng) {
    return (double)(rng_next_u64(rng) >> 11) * (1.0 / 9007199254740992.0);
}

typedef struct {
    double prob;
    uint32_t id;
} ProbIndex;

static int cmp_prob_desc(const void *a, const void *b) {
    const ProbIndex *pa = (const ProbIndex *)a;
    const ProbIndex *pb = (const ProbIndex *)b;
    bool a_nan = isnan(pa->prob);
    bool b_nan = isnan(pb->prob);
    if (a_nan != b_nan) {
        return a_nan ? 1 : -1;
    }
    if (!a_nan) {
        if (pa->prob > pb->prob) {
            return -1;
        }
        if (pa->prob < pb->prob) {
            return 1;
        }
    }
    if (pa->id < pb->id) {
        return -1;
    }
    if (pa->id > pb->id) {
        return 1;
    }
    return 0;
}

static uint32_t sample_argmax(const float *logits, uint32_t vocab_size) {
    uint32_t best = 0U;
    float best_val = -INFINITY;
    bool found_finite = false;
    for (uint32_t i = 0U; i < vocab_size; i++) {
        float v = logits[i];
        if (!isnan(v) && (!found_finite || v > best_val)) {
            best_val = v;
            best = i;
            found_finite = true;
        }
    }
    return best;
}

static uint32_t sample_token(
    const float *logits,
    uint32_t vocab_size,
    float temp,
    float top_p,
    Rng *rng,
    ProbIndex *scratch_pi,
    double *scratch_probs
) {
    if (temp <= 0.0f) {
        return sample_argmax(logits, vocab_size);
    }

    double max_val = -INFINITY;
    bool found_finite = false;
    for (uint32_t i = 0U; i < vocab_size; i++) {
        if (isfinite(logits[i])) {
            double v = (double)logits[i];
            if (!found_finite || v > max_val) {
                max_val = v;
                found_finite = true;
            }
        }
    }
    if (!found_finite) {
        return 0U;
    }

    double sum = 0.0;
    const double inv_temp = 1.0 / (double)temp;
    uint32_t last_nonzero = 0U;
    for (uint32_t i = 0U; i < vocab_size; i++) {
        double e = 0.0;
        if (isfinite(logits[i])) {
            e = exp(((double)logits[i] - max_val) * inv_temp);
            if (!isfinite(e) || e < 0.0) {
                e = 0.0;
            }
        }
        scratch_probs[i] = e;
        sum += e;
        if (e > 0.0) {
            last_nonzero = i;
        }
    }
    if (!(sum > 0.0) || !isfinite(sum)) {
        return sample_argmax(logits, vocab_size);
    }

    double inv_sum = 1.0 / sum;
    double norm_sum = 0.0;
    for (uint32_t i = 0U; i < vocab_size; i++) {
        scratch_probs[i] *= inv_sum;
        norm_sum += scratch_probs[i];
    }

    double u = rng_next_f64(rng);

    if (top_p >= 1.0f) {
        double target = u * norm_sum;
        double cdf = 0.0;
        for (uint32_t i = 0U; i < vocab_size; i++) {
            cdf += scratch_probs[i];
            if (target < cdf) {
                return i;
            }
        }
        return last_nonzero;
    }

    for (uint32_t i = 0U; i < vocab_size; i++) {
        scratch_pi[i].prob = scratch_probs[i];
        scratch_pi[i].id = i;
    }
    qsort(scratch_pi, vocab_size, sizeof(ProbIndex), cmp_prob_desc);

    double cum = 0.0;
    uint32_t keep = 0U;
    for (uint32_t i = 0U; i < vocab_size; i++) {
        cum += scratch_pi[i].prob;
        keep = i + 1U;
        if (cum >= (double)top_p) {
            break;
        }
    }

    double target = u * cum;
    double cdf = 0.0;
    for (uint32_t i = 0U; i < keep; i++) {
        cdf += scratch_pi[i].prob;
        if (target < cdf) {
            return scratch_pi[i].id;
        }
    }
    return scratch_pi[keep - 1U].id;
}

/* -------------------------------------------------------------------------
 * CLI parsing helpers and standalone encoder / batch modes
 * ------------------------------------------------------------------------- */

static bool parse_u32_strict(const char *s, uint32_t *out) {
    if (!s || *s == '\0' || *s == '-' || *s == '+' || isspace((unsigned char)*s)) {
        return false;
    }
    errno = 0;
    char *end = NULL;
    unsigned long long v = strtoull(s, &end, 10);
    if (errno != 0 || end == s || *end != '\0' || v > (unsigned long long)UINT32_MAX) {
        return false;
    }
    *out = (uint32_t)v;
    return true;
}

static bool parse_u64_strict(const char *s, uint64_t *out) {
    if (!s || *s == '\0' || *s == '-' || *s == '+' || isspace((unsigned char)*s)) {
        return false;
    }
    errno = 0;
    char *end = NULL;
    unsigned long long v = strtoull(s, &end, 10);
    if (errno != 0 || end == s || *end != '\0') {
        return false;
    }
    *out = (uint64_t)v;
    return true;
}

static bool parse_f32_strict(const char *s, float *out) {
    if (!s || *s == '\0' || isspace((unsigned char)*s)) {
        return false;
    }
    errno = 0;
    char *end = NULL;
    float v = strtof(s, &end);
    if (errno == ERANGE || end == s || *end != '\0' || !isfinite(v)) {
        return false;
    }
    *out = v;
    return true;
}

static bool parse_ids_csv(const char *s, size_t max_items, bool *out_too_many,
                          uint32_t **out_ids, size_t *out_len) {
    if (out_too_many) *out_too_many = false;
    if (!s || *s == '\0') {
        return false;
    }
    size_t cap = 16U;
    size_t len = 0U;
    uint32_t *arr = (uint32_t *)malloc(cap * sizeof(uint32_t));
    if (!arr) {
        return false;
    }

    const char *p = s;
    for (;;) {
        const char *comma = strchr(p, ',');
        size_t tok_len = comma ? (size_t)(comma - p) : strlen(p);
        if (tok_len == 0U || tok_len > 31U) {
            free(arr);
            return false;
        }
        char buf[32];
        memcpy(buf, p, tok_len);
        buf[tok_len] = '\0';
        uint32_t id = 0U;
        if (!parse_u32_strict(buf, &id)) {
            free(arr);
            return false;
        }
        if (max_items > 0U && len >= max_items) {
            if (out_too_many) *out_too_many = true;
            free(arr);
            return false;
        }
        if (len == cap) {
            cap *= 2U;
            uint32_t *next = (uint32_t *)realloc(arr, cap * sizeof(uint32_t));
            if (!next) {
                free(arr);
                return false;
            }
            arr = next;
        }
        arr[len++] = id;
        if (!comma) {
            break;
        }
        p = comma + 1;
    }

    *out_ids = arr;
    *out_len = len;
    return true;
}

static bool read_raw_file_bounded(const char *path, uint8_t **out_buf, size_t *out_len) {
    *out_buf = NULL;
    *out_len = 0U;
    XlmFile f;
    int os_err = 0;
    XlmFileStatus fst = xlm_file_open_ro(path, &f, &os_err);
    if (fst != XLM_FILE_OK) {
        if (fst == XLM_FILE_ERR_OPEN) {
            char err_buf[256];
            fprintf(stderr, "error: failed to open '%s': %s\n",
                    path, xlm_os_strerror(os_err, err_buf, sizeof(err_buf)));
        } else {
            fprintf(stderr, "error: '%s' is not a regular file\n", path);
        }
        return false;
    }
    if (f.size > (uint64_t)XLM_MAX_TEXT_FILE_BYTES || f.size > (uint64_t)SIZE_MAX) {
        fprintf(stderr, "error: text file '%s' exceeds %u-byte limit\n", path, XLM_MAX_TEXT_FILE_BYTES);
        xlm_file_close(&f);
        return false;
    }
    size_t len = (size_t)f.size;
    uint8_t *buf = (uint8_t *)malloc(len > 0U ? len : 1U);
    if (!buf) {
        fprintf(stderr, "error: out of memory reading '%s'\n", path);
        xlm_file_close(&f);
        return false;
    }
    if (!xlm_file_read_exact_eof(&f, buf, len)) {
        fprintf(stderr, "error: short read on '%s'\n", path);
        free(buf);
        xlm_file_close(&f);
        return false;
    }
    xlm_file_close(&f);
    *out_buf = buf;
    *out_len = len;
    return true;
}

static int run_encode_only_mode(
    const char *vocab_path,
    const char *text_str,
    const char *text_file_path,
    const char *encode_batch_path,
    bool bench
) {
    if (!vocab_path) {
        fprintf(stderr, "error: --encode-only / --encode-batch requires --vocab <path>\n");
        return 1;
    }

    Vocab vocab;
    if (!vocab_load_file(vocab_path, 0U, false, NULL, false, &vocab)) {
        return 1;
    }
    if (!vocab.has_merges || vocab.vocab_size < 256U) {
        fprintf(stderr, "error: vocab '%s' does not contain v2 BPE merges for text encoding\n", vocab_path);
        vocab_free(&vocab);
        return 1;
    }

    BpePieceCache *cache = (BpePieceCache *)calloc(1U, sizeof(BpePieceCache));

    if (encode_batch_path) {
        uint8_t *batch_buf = NULL;
        size_t batch_len = 0U;
        if (!read_raw_file_bounded(encode_batch_path, &batch_buf, &batch_len)) {
            free(cache);
            vocab_free(&vocab);
            return 1;
        }
        size_t off = 0U;
        uint64_t total_bytes = 0U;
        uint64_t total_tokens = 0U;
        uint64_t item_count = 0U;
        double t0 = now_sec();
        while (off < batch_len) {
            if (batch_len - off < 4U) {
                fprintf(stderr, "error: truncated item length in --encode-batch '%s'\n", encode_batch_path);
                free(batch_buf);
                free(cache);
                vocab_free(&vocab);
                return 1;
            }
            uint32_t item_len = read_u32_le(batch_buf + off);
            off += 4U;
            if ((size_t)item_len > batch_len - off) {
                fprintf(stderr, "error: truncated item payload in --encode-batch '%s'\n", encode_batch_path);
                free(batch_buf);
                free(cache);
                vocab_free(&vocab);
                return 1;
            }
            uint32_t *ids = NULL;
            size_t n_ids = 0U;
            bool bad_utf8 = false;
            if (!bpe_encode_utf8(&vocab, cache, batch_buf + off, (size_t)item_len,
                                 0U, NULL, &bad_utf8, &ids, &n_ids)) {
                fprintf(stderr, "error: failed encoding batch item %" PRIu64 " (%s)\n",
                        item_count, bad_utf8 ? "invalid UTF-8" : "internal error");
                free(batch_buf);
                free(cache);
                vocab_free(&vocab);
                return 1;
            }
            for (size_t k = 0U; k < n_ids; k++) {
                if (k > 0U) fputc(',', stdout);
                fprintf(stdout, "%" PRIu32, ids[k]);
            }
            fputc('\n', stdout);
            free(ids);
            off += (size_t)item_len;
            total_bytes += (uint64_t)item_len;
            total_tokens += (uint64_t)n_ids;
            item_count++;
        }
        double elapsed = now_sec() - t0;
        free(batch_buf);
        free(cache);
        vocab_free(&vocab);
        if (fflush(stdout) != 0 || ferror(stdout)) {
            fprintf(stderr, "error: failed writing batch output to stdout\n");
            return 1;
        }
        if (bench) {
            double mb_s = (elapsed > 0.0) ? (((double)total_bytes / 1e6) / elapsed) : 0.0;
            fprintf(stderr, "ENCODE_BATCH items=%" PRIu64 " bytes=%" PRIu64 " tokens=%" PRIu64
                            " ms=%.3f mb_s=%.2f\n",
                    item_count, total_bytes, total_tokens, elapsed * 1e3, mb_s);
        }
        return 0;
    }

    uint8_t *owned_buf = NULL;
    const uint8_t *input_ptr = NULL;
    size_t input_len = 0U;
    if (text_file_path) {
        if (!read_raw_file_bounded(text_file_path, &owned_buf, &input_len)) {
            free(cache);
            vocab_free(&vocab);
            return 1;
        }
        input_ptr = owned_buf;
    } else {
        input_ptr = (const uint8_t *)text_str;
        input_len = strlen(text_str);
    }

    double t0 = now_sec();
    uint32_t *ids = NULL;
    size_t n_ids = 0U;
    bool bad_utf8 = false;
    if (!bpe_encode_utf8(&vocab, cache, input_ptr, input_len, 0U, NULL, &bad_utf8, &ids, &n_ids)) {
        fprintf(stderr, "error: failed encoding text (%s)\n",
                bad_utf8 ? "input is not valid UTF-8" : "out of memory");
        free(owned_buf);
        free(cache);
        vocab_free(&vocab);
        return 1;
    }
    double elapsed = now_sec() - t0;

    fputs("ids: ", stdout);
    for (size_t i = 0U; i < n_ids; i++) {
        if (i > 0U) fputc(',', stdout);
        fprintf(stdout, "%" PRIu32, ids[i]);
    }
    fputc('\n', stdout);

    if (bench) {
        double mb_s = (elapsed > 0.0) ? (((double)input_len / 1e6) / elapsed) : 0.0;
        fprintf(stderr, "ENCODE bytes=%zu tokens=%zu ms=%.3f mb_s=%.2f\n",
                input_len, n_ids, elapsed * 1e3, mb_s);
    }

    free(ids);
    free(owned_buf);
    free(cache);
    vocab_free(&vocab);
    if (fflush(stdout) != 0 || ferror(stdout)) {
        fprintf(stderr, "error: failed writing encoded IDs to stdout\n");
        return 1;
    }
    return 0;
}

static bool lookup_special_or_fail(
    const Vocab *vocab,
    const char *vocab_path,
    const char *token,
    uint32_t *out_id
) {
    VocabLookupResult res = vocab_find_special(vocab, token, out_id);
    if (res == VOCAB_LOOKUP_OK) {
        return true;
    }
    if (res == VOCAB_LOOKUP_AMBIGUOUS) {
        fprintf(stderr, "error: special token '%s' appears multiple times in vocab '%s'\n",
                token, vocab_path);
    } else {
        fprintf(stderr, "error: required special token '%s' not found in vocab '%s'\n",
                token, vocab_path);
    }
    return false;
}

/* Build C8 chat prompt IDs matching train/sft/template.py prompt_ids(tok, user_text):
 *   [<|user|>] + encode("\n") + encode(user_text, allow_special=False) + encode("\n")
 *   + [<|assistant|>] + encode("\n")
 */
static bool build_chat_prompt_ids(
    const Vocab *vocab,
    const char *vocab_path,
    const char *chat_str,
    size_t max_total_tokens, /* 0 = unlimited */
    uint32_t *out_eos_id,
    uint32_t **out_ids,
    size_t *out_len
) {
    *out_ids = NULL;
    *out_len = 0U;

    if (!vocab->has_merges || vocab->vocab_size < 256U) {
        fprintf(stderr, "error: --chat requires a .vocab v2 file containing BPE merges\n");
        return false;
    }

    uint32_t user_id = 0U;
    uint32_t assistant_id = 0U;
    uint32_t eos_id = 0U;
    if (!lookup_special_or_fail(vocab, vocab_path, "<|user|>", &user_id) ||
        !lookup_special_or_fail(vocab, vocab_path, "<|assistant|>", &assistant_id) ||
        !lookup_special_or_fail(vocab, vocab_path, "<|eos|>", &eos_id)) {
        return false;
    }

    uint32_t *nl_ids = NULL;
    size_t nl_len = 0U;
    bool nl_bad_utf8 = false;
    static const uint8_t NL_BYTE[1] = {'\n'};
    if (!bpe_encode_utf8(vocab, NULL, NL_BYTE, 1U, 0U, NULL, &nl_bad_utf8, &nl_ids, &nl_len)) {
        fprintf(stderr, "error: failed encoding newline for --chat prompt\n");
        return false;
    }

    uint64_t three_nl = 0U;
    uint64_t overhead_u64 = 0U;
    if (!mul_u64(3U, (uint64_t)nl_len, &three_nl) ||
        !add_u64(2U, three_nl, &overhead_u64) ||
        overhead_u64 > (uint64_t)SIZE_MAX) {
        free(nl_ids);
        fprintf(stderr, "error: --chat prompt size overflow\n");
        return false;
    }
    size_t overhead = (size_t)overhead_u64;

    if (max_total_tokens > 0U && overhead > max_total_tokens) {
        free(nl_ids);
        fprintf(stderr, "error: encoded --chat prompt exceeds model max_seq=%zu\n", max_total_tokens);
        return false;
    }

    size_t user_text_len = strlen(chat_str);
    uint32_t *user_ids = NULL;
    size_t user_n = 0U;
    if (user_text_len > 0U) {
        if (max_total_tokens > 0U && overhead >= max_total_tokens) {
            free(nl_ids);
            fprintf(stderr, "error: encoded --chat prompt exceeds model max_seq=%zu\n", max_total_tokens);
            return false;
        }
        size_t max_user_tokens = (max_total_tokens > 0U) ? (max_total_tokens - overhead) : 0U;
        bool limit_exceeded = false;
        bool bad_utf8 = false;
        if (!bpe_encode_utf8(vocab, NULL, (const uint8_t *)chat_str, user_text_len,
                             max_user_tokens, &limit_exceeded, &bad_utf8, &user_ids, &user_n)) {
            free(nl_ids);
            if (limit_exceeded) {
                fprintf(stderr, "error: encoded --chat prompt exceeds model max_seq=%zu\n",
                        max_total_tokens);
            } else if (bad_utf8) {
                fprintf(stderr, "error: --chat input is not valid UTF-8\n");
            } else {
                fprintf(stderr, "error: failed encoding --chat prompt\n");
            }
            return false;
        }
    }

    uint64_t total_u64 = 0U;
    if (!add_u64((uint64_t)overhead, (uint64_t)user_n, &total_u64) ||
        total_u64 > (uint64_t)SIZE_MAX) {
        free(user_ids);
        free(nl_ids);
        fprintf(stderr, "error: --chat prompt size overflow\n");
        return false;
    }
    size_t total = (size_t)total_u64;
    if (max_total_tokens > 0U && total > max_total_tokens) {
        free(user_ids);
        free(nl_ids);
        fprintf(stderr, "error: encoded --chat prompt exceeds model max_seq=%zu\n", max_total_tokens);
        return false;
    }

    uint32_t *buf = (uint32_t *)xcalloc_checked(total > 0U ? total : 1U, sizeof(uint32_t));
    if (!buf) {
        free(user_ids);
        free(nl_ids);
        fprintf(stderr, "error: out of memory allocating --chat prompt IDs\n");
        return false;
    }

    size_t pos = 0U;
    buf[pos++] = user_id;
    if (nl_len > 0U) {
        memcpy(buf + pos, nl_ids, nl_len * sizeof(uint32_t));
        pos += nl_len;
    }
    if (user_n > 0U) {
        memcpy(buf + pos, user_ids, user_n * sizeof(uint32_t));
        pos += user_n;
    }
    if (nl_len > 0U) {
        memcpy(buf + pos, nl_ids, nl_len * sizeof(uint32_t));
        pos += nl_len;
    }
    buf[pos++] = assistant_id;
    if (nl_len > 0U) {
        memcpy(buf + pos, nl_ids, nl_len * sizeof(uint32_t));
        pos += nl_len;
    }

    free(user_ids);
    free(nl_ids);
    if (out_eos_id) {
        *out_eos_id = eos_id;
    }
    *out_ids = buf;
    *out_len = pos;
    return true;
}

static int run_chat_ids_only_mode(
    const char *vocab_path,
    const char *chat_str,
    bool bench
) {
    if (!vocab_path) {
        fprintf(stderr, "error: --chat-ids-only requires --vocab <path>\n");
        return 1;
    }
    if (!chat_str) {
        fprintf(stderr, "error: --chat-ids-only requires --chat \"<user text>\"\n");
        return 1;
    }

    Vocab vocab;
    if (!vocab_load_file(vocab_path, 0U, false, NULL, false, &vocab)) {
        return 1;
    }

    double t0 = now_sec();
    uint32_t *ids = NULL;
    size_t n_ids = 0U;
    if (!build_chat_prompt_ids(&vocab, vocab_path, chat_str, 0U, NULL, &ids, &n_ids)) {
        vocab_free(&vocab);
        return 1;
    }
    double elapsed = now_sec() - t0;

    fputs("ids: ", stdout);
    for (size_t i = 0U; i < n_ids; i++) {
        if (i > 0U) fputc(',', stdout);
        fprintf(stdout, "%" PRIu32, ids[i]);
    }
    fputc('\n', stdout);

    if (bench) {
        size_t input_len = strlen(chat_str);
        double mb_s = (elapsed > 0.0) ? (((double)input_len / 1e6) / elapsed) : 0.0;
        fprintf(stderr, "CHAT_IDS bytes=%zu tokens=%zu ms=%.3f mb_s=%.2f\n",
                input_len, n_ids, elapsed * 1e3, mb_s);
    }

    free(ids);
    vocab_free(&vocab);
    if (fflush(stdout) != 0 || ferror(stdout)) {
        fprintf(stderr, "error: failed writing chat prompt IDs to stdout\n");
        return 1;
    }
    return 0;
}

static bool gen_push_many(
    uint32_t **buf,
    size_t *len,
    size_t *cap,
    const uint32_t *src,
    size_t n
) {
    if (n == 0U) {
        return true;
    }
    if (n > SIZE_MAX - *len) {
        return false;
    }
    size_t need = *len + n;
    if (need > *cap) {
        size_t new_cap = (*cap == 0U) ? 16U : *cap;
        while (new_cap < need) {
            if (new_cap > SIZE_MAX / 2U) {
                new_cap = need;
                break;
            }
            new_cap *= 2U;
        }
        if (new_cap > SIZE_MAX / sizeof(uint32_t)) {
            return false;
        }
        uint32_t *next = (uint32_t *)realloc(*buf, new_cap * sizeof(uint32_t));
        if (!next) {
            return false;
        }
        *buf = next;
        *cap = new_cap;
    }
    memcpy(*buf + *len, src, n * sizeof(uint32_t));
    *len = need;
    return true;
}

/* Matches train/sft/template.py tool_output(tok, generated):
 *   - `gen_ids` must be non-empty and end with `result_id`.
 *   - Scan backwards over gen_ids[0 .. n_gen - 2]:
 *       if calc_id appears before any end_calc_id or result_id, decode raw bytes of
 *       gen_ids[k + 1 .. n_gen - 2] and evaluate with calc_eval_len(). Any byte >= 0x80
 *       or total length > CALC_MAX_LEN gives "error" (matching Python decode+isascii+len).
 *       Otherwise the result is "error".
 *   - Return encode(result, allow_special=False) + [end_calc_id].
 */
static bool calc_tool_output_ex(
    const Vocab *vocab,
    uint32_t calc_id,
    uint32_t result_id,
    uint32_t end_calc_id,
    const uint32_t *gen_ids,
    size_t n_gen,
    uint32_t **out_ids,
    size_t *out_len,
    char *out_expr,
    size_t expr_sz,
    char *out_res,
    size_t res_sz
) {
    *out_ids = NULL;
    *out_len = 0U;
    if (out_expr && expr_sz > 0U) out_expr[0] = '\0';
    if (out_res && res_sz > 0U) out_res[0] = '\0';

    if (!vocab || !vocab->loaded || !vocab->has_merges || vocab->vocab_size < 256U) {
        return false;
    }
    if (!gen_ids || n_gen == 0U || gen_ids[n_gen - 1U] != result_id) {
        return false;
    }
    if (calc_id == result_id || calc_id == end_calc_id || result_id == end_calc_id) {
        return false;
    }
    for (size_t i = 0U; i < n_gen; i++) {
        if (gen_ids[i] >= vocab->vocab_size) {
            return false;
        }
    }

    bool found_open = false;
    size_t open_k = 0U;
    for (size_t i = n_gen - 1U; i > 0U; i--) {
        uint32_t t = gen_ids[i - 1U];
        if (t == calc_id) {
            found_open = true;
            open_k = i - 1U;
            break;
        }
        if (t == end_calc_id || t == result_id) {
            break;
        }
    }

    char res_buf[64];
    if (!found_open) {
        snprintf(res_buf, sizeof(res_buf), "error");
    } else {
        char expr_buf[CALC_MAX_LEN + 1U];
        size_t expr_len = 0U;
        bool expr_valid = true;
        for (size_t i = open_k + 1U; i + 1U < n_gen; i++) {
            uint32_t id = gen_ids[i];
            uint32_t s = vocab->offsets[id];
            uint32_t e = vocab->offsets[id + 1U];
            uint32_t tlen = e - s;
            if ((size_t)tlen > CALC_MAX_LEN - expr_len) {
                expr_valid = false;
                break;
            }
            const uint8_t *src = vocab->pool + s;
            for (uint32_t j = 0U; j < tlen; j++) {
                if (src[j] >= 0x80U) {
                    expr_valid = false;
                    break;
                }
                expr_buf[expr_len++] = (char)src[j];
            }
            if (!expr_valid) {
                break;
            }
        }
        expr_buf[expr_len] = '\0';
        if (out_expr && expr_sz > 0U && expr_valid) {
            size_t copy_n = (expr_len < expr_sz - 1U) ? expr_len : (expr_sz - 1U);
            memcpy(out_expr, expr_buf, copy_n);
            out_expr[copy_n] = '\0';
        }
        if (!expr_valid) {
            snprintf(res_buf, sizeof(res_buf), "error");
        } else {
            calc_eval_len(expr_buf, expr_len, res_buf, sizeof(res_buf));
        }
    }

    if (out_res && res_sz > 0U) {
        snprintf(out_res, res_sz, "%s", res_buf);
    }

    size_t res_len = strlen(res_buf);
    uint32_t *enc_ids = NULL;
    size_t enc_len = 0U;
    bool bad_utf8 = false;
    if (!bpe_encode_utf8(vocab, NULL, (const uint8_t *)res_buf, res_len,
                         0U, NULL, &bad_utf8, &enc_ids, &enc_len)) {
        return false;
    }

    if (enc_len > SIZE_MAX - 1U) {
        free(enc_ids);
        return false;
    }
    size_t total = enc_len + 1U;
    uint32_t *out = (uint32_t *)xcalloc_checked(total, sizeof(uint32_t));
    if (!out) {
        free(enc_ids);
        return false;
    }
    if (enc_len > 0U) {
        memcpy(out, enc_ids, enc_len * sizeof(uint32_t));
    }
    out[enc_len] = end_calc_id;
    free(enc_ids);

    *out_ids = out;
    *out_len = total;
    return true;
}

static bool calc_tool_output(
    const Vocab *vocab,
    uint32_t calc_id,
    uint32_t result_id,
    uint32_t end_calc_id,
    const uint32_t *gen_ids,
    size_t n_gen,
    uint32_t **out_ids,
    size_t *out_len
) {
    return calc_tool_output_ex(
        vocab, calc_id, result_id, end_calc_id, gen_ids, n_gen,
        out_ids, out_len, NULL, 0U, NULL, 0U
    );
}

static int run_calc_eval_mode(const char *expr_str) {
    char out[64];
    calc_eval(expr_str, out, sizeof(out));
    fprintf(stdout, "%s\n", out);
    if (fflush(stdout) != 0 || ferror(stdout)) {
        fprintf(stderr, "error: failed writing --calc-eval output to stdout\n");
        return 1;
    }
    return 0;
}

static int run_calc_eval_batch_mode(const char *batch_path) {
    uint8_t *batch_buf = NULL;
    size_t batch_len = 0U;
    if (!read_raw_file_bounded(batch_path, &batch_buf, &batch_len)) {
        return 1;
    }
    size_t off = 0U;
    while (off < batch_len) {
        if (batch_len - off < 4U) {
            fprintf(stderr, "error: truncated item length in --calc-eval-batch '%s'\n", batch_path);
            free(batch_buf);
            return 1;
        }
        uint32_t item_len = read_u32_le(batch_buf + off);
        off += 4U;
        if ((size_t)item_len > batch_len - off) {
            fprintf(stderr, "error: truncated item payload in --calc-eval-batch '%s'\n", batch_path);
            free(batch_buf);
            return 1;
        }
        char out[64];
        calc_eval_len((const char *)(batch_buf + off), (size_t)item_len, out, sizeof(out));
        fprintf(stdout, "%s\n", out);
        off += (size_t)item_len;
    }
    free(batch_buf);
    if (fflush(stdout) != 0 || ferror(stdout)) {
        fprintf(stderr, "error: failed writing --calc-eval-batch output to stdout\n");
        return 1;
    }
    return 0;
}

static int run_calc_tool_only_mode(const char *vocab_path, const char *ids_str) {
    if (!vocab_path) {
        fprintf(stderr, "error: --calc-tool-only requires --vocab <path>\n");
        return 1;
    }
    if (!ids_str) {
        fprintf(stderr, "error: --calc-tool-only requires --ids <comma-separated-ids>\n");
        return 1;
    }

    Vocab vocab;
    if (!vocab_load_file(vocab_path, 0U, false, NULL, false, &vocab)) {
        return 1;
    }
    if (!vocab.has_merges || vocab.vocab_size < 256U) {
        fprintf(stderr, "error: --calc-tool-only requires a .vocab v2 file containing BPE merges\n");
        vocab_free(&vocab);
        return 1;
    }

    uint32_t calc_id = 0U;
    uint32_t result_id = 0U;
    uint32_t end_calc_id = 0U;
    if (!lookup_special_or_fail(&vocab, vocab_path, "<|calc|>", &calc_id) ||
        !lookup_special_or_fail(&vocab, vocab_path, "<|result|>", &result_id) ||
        !lookup_special_or_fail(&vocab, vocab_path, "<|end_calc|>", &end_calc_id)) {
        vocab_free(&vocab);
        return 1;
    }

    uint32_t *gen_ids = NULL;
    size_t n_gen = 0U;
    if (!parse_ids_csv(ids_str, 0U, NULL, &gen_ids, &n_gen) || n_gen == 0U) {
        fprintf(stderr, "error: failed to parse --ids '%s'\n", ids_str);
        vocab_free(&vocab);
        return 1;
    }
    for (size_t i = 0U; i < n_gen; i++) {
        if (gen_ids[i] >= vocab.vocab_size) {
            fprintf(stderr, "error: token ID %" PRIu32 " out of range [0, %" PRIu32 ")\n",
                    gen_ids[i], vocab.vocab_size);
            free(gen_ids);
            vocab_free(&vocab);
            return 1;
        }
    }
    if (gen_ids[n_gen - 1U] != result_id) {
        fprintf(stderr, "error: --calc-tool-only --ids sequence must end with <|result|> (id %" PRIu32 ")\n",
                result_id);
        free(gen_ids);
        vocab_free(&vocab);
        return 1;
    }

    uint32_t *tool_ids = NULL;
    size_t tool_n = 0U;
    if (!calc_tool_output(&vocab, calc_id, result_id, end_calc_id,
                          gen_ids, n_gen, &tool_ids, &tool_n)) {
        fprintf(stderr, "error: failed computing --calc-tool-only output\n");
        free(gen_ids);
        vocab_free(&vocab);
        return 1;
    }

    fputs("ids: ", stdout);
    for (size_t i = 0U; i < tool_n; i++) {
        if (i > 0U) fputc(',', stdout);
        fprintf(stdout, "%" PRIu32, tool_ids[i]);
    }
    fputc('\n', stdout);

    free(tool_ids);
    free(gen_ids);
    vocab_free(&vocab);
    if (fflush(stdout) != 0 || ferror(stdout)) {
        fprintf(stderr, "error: failed writing --calc-tool-only output to stdout\n");
        return 1;
    }
    return 0;
}

static int cmp_double_asc(const void *a, const void *b) {
    double da = *(const double *)a;
    double db = *(const double *)b;
    return (da > db) - (da < db);
}

typedef struct {
    const Model *model;
    const Vocab *vocab;
    RunState *state;
    ThreadPool *pool;
    ProbIndex *scratch_pi;
    double *scratch_probs;
    uint32_t calc_id;
    uint32_t result_id;
    uint32_t end_calc_id;
} XlmServeHost;

static bool serve_host_encode_utf8(
    void *ctx,
    const uint8_t *utf8,
    size_t len,
    uint32_t **out_ids,
    size_t *out_len,
    bool *out_bad_utf8
) {
    XlmServeHost *h = (XlmServeHost *)ctx;
    return bpe_encode_utf8(h->vocab, NULL, utf8, len, 0U, NULL, out_bad_utf8, out_ids, out_len);
}

static bool serve_host_has_non_ws_utf8(const uint8_t *utf8, size_t len) {
    uint32_t *cps = NULL;
    uint8_t *cls = NULL;
    size_t *bstarts = NULL;
    size_t n = 0U;
    if (!decode_strict_utf8_to_cps(utf8, len, &cps, &cls, &bstarts, &n)) {
        return false;
    }
    bool found = false;
    for (size_t i = 0U; i < n; i++) {
        if (cls[i] != XLM_UCLS_HSPACE && cls[i] != XLM_UCLS_NEWLINE) {
            found = true;
            break;
        }
    }
    free(cps);
    free(cls);
    free(bstarts);
    return found;
}

static bool serve_host_token_bytes(
    void *ctx,
    uint32_t tok_id,
    const uint8_t **out_ptr,
    uint32_t *out_len
) {
    XlmServeHost *h = (XlmServeHost *)ctx;
    if (!h->vocab || tok_id >= h->vocab->vocab_size) {
        return false;
    }
    uint32_t s = h->vocab->offsets[tok_id];
    uint32_t e = h->vocab->offsets[tok_id + 1U];
    *out_ptr = h->vocab->pool + s;
    *out_len = e - s;
    return true;
}

static bool serve_host_calc_tool(
    void *ctx,
    const uint32_t *gen_ids,
    size_t n_gen,
    uint32_t **out_ids,
    size_t *out_len,
    char *out_expr,
    size_t expr_sz,
    char *out_res,
    size_t res_sz
) {
    XlmServeHost *h = (XlmServeHost *)ctx;
    return calc_tool_output_ex(
        h->vocab, h->calc_id, h->result_id, h->end_calc_id,
        gen_ids, n_gen, out_ids, out_len, out_expr, expr_sz, out_res, res_sz
    );
}

static void serve_host_forward(void *ctx, uint32_t tok_id, uint32_t pos, bool compute_logits) {
    XlmServeHost *h = (XlmServeHost *)ctx;
    forward_token(h->model, h->state, h->pool, tok_id, pos, compute_logits);
}

static uint32_t serve_host_sample(void *ctx, float temp, float top_p, uint64_t *rng_state) {
    XlmServeHost *h = (XlmServeHost *)ctx;
    Rng rng = {.state = *rng_state};
    uint32_t tok = sample_token(
        h->state->logits, h->model->vocab_size, temp, top_p,
        &rng, h->scratch_pi, h->scratch_probs
    );
    *rng_state = rng.state;
    return tok;
}

static int run_serve_mode(
    const char *model_path,
    const char *vocab_path,
    const char *sha256_str,
    uint16_t port,
    uint32_t max_new,
    uint32_t n_threads,
    bool has_threads,
    float temp,
    float top_p,
    uint64_t seed,
    bool open_browser
) {
    if (!model_path) {
        fprintf(stderr, "error: --serve requires a model.xlm path\n");
        return 1;
    }
    if (!vocab_path) {
        fprintf(stderr, "error: --serve requires --vocab <path>\n");
        return 1;
    }
    if (max_new == 0U || max_new > XLM_SERVE_MAX_NEW_LIMIT) {
        fprintf(stderr, "error: --max-new must be in [1, %u]\n", XLM_SERVE_MAX_NEW_LIMIT);
        return 1;
    }

    uint8_t expected_sha[32];
    const uint8_t *expected_sha_ptr = NULL;
    if (sha256_str) {
        if (!parse_sha256_hex(sha256_str, expected_sha)) {
            fprintf(stderr, "error: --sha256 value must be exactly 64 hexadecimal characters\n");
            return 1;
        }
        expected_sha_ptr = expected_sha;
    }

#ifdef XLM_NO_THREADS
    if (has_threads && n_threads > 1U) {
        fprintf(stderr, "error: binary was built with XLM_NO_THREADS (only --threads 1 supported)\n");
        return 1;
    }
    n_threads = 1U;
#else
    (void)has_threads;
#endif

    Model model;
    if (!model_load(model_path, expected_sha_ptr, &model)) {
        return 1;
    }

    uint32_t effective_ctx = (model.max_seq < XLM_SERVE_CONTEXT_CAP)
        ? model.max_seq
        : XLM_SERVE_CONTEXT_CAP;
    if (max_new >= effective_ctx) {
        fprintf(stderr, "error: --max-new %" PRIu32 " must be less than context limit %" PRIu32 "\n",
                max_new, effective_ctx);
        model_free(&model);
        return 1;
    }

    Vocab vocab;
    memset(&vocab, 0, sizeof(vocab));
    if (!vocab_load_file(vocab_path, model.vocab_size, true, model.vocab_sha256, true, &vocab)) {
        model_free(&model);
        return 1;
    }
    if (!vocab.has_merges || vocab.vocab_size < 256U) {
        fprintf(stderr, "error: --serve requires a .vocab v2 file containing BPE merges\n");
        vocab_free(&vocab);
        model_free(&model);
        return 1;
    }

    uint32_t user_id = 0U, assistant_id = 0U, eos_id = 0U;
    uint32_t calc_id = 0U, result_id = 0U, end_calc_id = 0U;
    if (!lookup_special_or_fail(&vocab, vocab_path, "<|user|>", &user_id) ||
        !lookup_special_or_fail(&vocab, vocab_path, "<|assistant|>", &assistant_id) ||
        !lookup_special_or_fail(&vocab, vocab_path, "<|eos|>", &eos_id) ||
        !lookup_special_or_fail(&vocab, vocab_path, "<|calc|>", &calc_id) ||
        !lookup_special_or_fail(&vocab, vocab_path, "<|result|>", &result_id) ||
        !lookup_special_or_fail(&vocab, vocab_path, "<|end_calc|>", &end_calc_id)) {
        vocab_free(&vocab);
        model_free(&model);
        return 1;
    }

    RunState state;
    if (!runstate_init(&state, &model)) {
        vocab_free(&vocab);
        model_free(&model);
        return 1;
    }

    ThreadPool pool;
    if (!pool_init(&pool, n_threads)) {
        fprintf(stderr, "error: failed to initialize thread pool (%u threads)\n", n_threads);
        runstate_free(&state);
        vocab_free(&vocab);
        model_free(&model);
        return 1;
    }

    ProbIndex *scratch_pi = NULL;
    double *scratch_probs = NULL;
    if (temp > 0.0f) {
        scratch_probs = (double *)xcalloc_checked(model.vocab_size, sizeof(double));
        if (top_p < 1.0f) {
            scratch_pi = (ProbIndex *)xcalloc_checked(model.vocab_size, sizeof(ProbIndex));
        }
        if (!scratch_probs || (top_p < 1.0f && !scratch_pi)) {
            fprintf(stderr, "error: out of memory allocating sampling buffers\n");
            free(scratch_pi);
            free(scratch_probs);
            pool_destroy(&pool);
            runstate_free(&state);
            vocab_free(&vocab);
            model_free(&model);
            return 1;
        }
    }

    XlmServeHost host = {
        .model = &model,
        .vocab = &vocab,
        .state = &state,
        .pool = &pool,
        .scratch_pi = scratch_pi,
        .scratch_probs = scratch_probs,
        .calc_id = calc_id,
        .result_id = result_id,
        .end_calc_id = end_calc_id,
    };

    XlmServeConfig cfg = {
        .port = port,
        .max_new = max_new,
        .max_seq = model.max_seq,
        .temp = temp,
        .top_p = top_p,
        .seed = seed,
        .open_browser = open_browser,
        .user_id = user_id,
        .assistant_id = assistant_id,
        .eos_id = eos_id,
        .calc_id = calc_id,
        .result_id = result_id,
        .end_calc_id = end_calc_id,
        .calc_max_calls = XLM_CALC_MAX_CALLS,
    };

    XlmServeOps ops = {
        .ctx = &host,
        .encode_utf8 = serve_host_encode_utf8,
        .has_non_ws_utf8 = serve_host_has_non_ws_utf8,
        .calc_eval_fn = calc_eval_len,
        .token_bytes = serve_host_token_bytes,
        .calc_tool = serve_host_calc_tool,
        .forward_fn = serve_host_forward,
        .sample_fn = serve_host_sample,
        .now_fn = now_sec,
    };

    int rc = xlm_serve_run(&cfg, &ops);

    free(scratch_pi);
    free(scratch_probs);
    pool_destroy(&pool);
    runstate_free(&state);
    vocab_free(&vocab);
    model_free(&model);
    return rc;
}

static int run_serve_prompt_ids_mode(
    const char *vocab_path,
    const char *json_path,
    uint32_t max_new,
    uint32_t max_seq
) {
    if (!vocab_path || !json_path) {
        fprintf(stderr, "error: --serve-prompt-ids requires --vocab <path> and a JSON file path\n");
        return 1;
    }
    if (max_new == 0U || max_new > XLM_SERVE_MAX_NEW_LIMIT) {
        fprintf(stderr, "error: --max-new must be in [1, %u]\n", XLM_SERVE_MAX_NEW_LIMIT);
        return 1;
    }

    Vocab vocab;
    memset(&vocab, 0, sizeof(vocab));
    if (!vocab_load_file(vocab_path, 0U, false, NULL, false, &vocab)) {
        return 1;
    }
    if (!vocab.has_merges || vocab.vocab_size < 256U) {
        fprintf(stderr, "error: --serve-prompt-ids requires a .vocab v2 file\n");
        vocab_free(&vocab);
        return 1;
    }

    uint32_t user_id = 0U, assistant_id = 0U, eos_id = 0U;
    uint32_t calc_id = 0U, result_id = 0U, end_calc_id = 0U;
    if (!lookup_special_or_fail(&vocab, vocab_path, "<|user|>", &user_id) ||
        !lookup_special_or_fail(&vocab, vocab_path, "<|assistant|>", &assistant_id) ||
        !lookup_special_or_fail(&vocab, vocab_path, "<|eos|>", &eos_id) ||
        !lookup_special_or_fail(&vocab, vocab_path, "<|calc|>", &calc_id) ||
        !lookup_special_or_fail(&vocab, vocab_path, "<|result|>", &result_id) ||
        !lookup_special_or_fail(&vocab, vocab_path, "<|end_calc|>", &end_calc_id)) {
        vocab_free(&vocab);
        return 1;
    }

    XlmServeHost host = {.vocab = &vocab};
    XlmServeConfig cfg = {
        .max_new = max_new,
        .max_seq = max_seq,
        .user_id = user_id,
        .assistant_id = assistant_id,
        .eos_id = eos_id,
        .calc_id = calc_id,
        .result_id = result_id,
        .end_calc_id = end_calc_id,
    };
    XlmServeOps ops = {
        .ctx = &host,
        .encode_utf8 = serve_host_encode_utf8,
        .has_non_ws_utf8 = serve_host_has_non_ws_utf8,
        .calc_eval_fn = calc_eval_len,
    };

    int rc = xlm_serve_prompt_ids_cli(&cfg, &ops, json_path);
    vocab_free(&vocab);
    return rc;
}

static void print_usage(const char *prog) {
    fprintf(stderr,
            "Usage:\n"
            "  %s model.xlm (--ids 1,2,3 | --text \"...\" | --text-file path | --chat \"...\") --steps N "
            "[--stop-eos] [--calc] [--sha256 <64hex>] [--vocab path] [--temp T --top-p P --seed S] "
            "[--dump-logits path] [--threads K] [--bench]\n"
            "  %s --serve model.xlm --vocab path [--sha256 <64hex>] [--port N] [--max-new N] [--threads K] [--open]\n"
            "  %s --encode-only --vocab path (--text \"...\" | --text-file path) [--bench]\n"
            "  %s --encode-batch batch.bin --vocab path [--bench]\n"
            "  %s --chat-ids-only --vocab path --chat \"...\" [--bench]\n"
            "  %s --calc-eval \"<expr>\"\n"
            "  %s --calc-eval-batch batch.bin\n"
            "  %s --calc-tool-only --vocab path --ids 1,2,3\n"
            "  %s --selftest\n",
            prog, prog, prog, prog, prog, prog, prog, prog, prog);
}

static int xlm_main(int argc, char **argv) {
    const char *prog = (argc > 0 && argv && argv[0]) ? argv[0] : "xlm";
    const char *model_path = NULL;
    const char *ids_str = NULL;
    const char *text_str = NULL;
    const char *text_file_path = NULL;
    const char *chat_str = NULL;
    const char *encode_batch_path = NULL;
    const char *dump_logits_path = NULL;
    const char *vocab_path = NULL;
    const char *sha256_str = NULL;
    bool has_steps = false;
    uint32_t steps = 0U;
    float temp = 0.0f;
    float top_p = 1.0f;
    uint64_t seed = 0U;
    bool has_temp = false;
    bool has_top_p = false;
    bool has_seed = false;
    bool has_threads = false;
    uint32_t n_threads = default_thread_count();
    bool bench = false;
    bool selftest = false;
    bool encode_only = false;
    bool stop_eos = false;
    bool chat_ids_only = false;
    bool use_calc = false;
    const char *calc_eval_str = NULL;
    const char *calc_eval_batch_path = NULL;
    bool calc_tool_only = false;
    bool serve_mode = false;
    bool open_browser = false;
    bool has_port = false;
    uint32_t serve_port = 0U;
    bool has_max_new = false;
    uint32_t serve_max_new = XLM_SERVE_DEFAULT_MAX_NEW;
    const char *serve_prompt_ids_path = NULL;
    uint32_t serve_prompt_max_seq = XLM_SERVE_CONTEXT_CAP;
    const char *serve_fuzz_http_path = NULL;
    const char *serve_fuzz_json_path = NULL;

    for (int i = 1; i < argc; i++) {
        const char *arg = argv[i];
        if (strcmp(arg, "--ids") == 0) {
            if (i + 1 >= argc) {
                fprintf(stderr, "error: --ids requires a value\n");
                return 1;
            }
            ids_str = argv[++i];
        } else if (strcmp(arg, "--text") == 0) {
            if (i + 1 >= argc) {
                fprintf(stderr, "error: --text requires a string value\n");
                return 1;
            }
            text_str = argv[++i];
        } else if (strcmp(arg, "--text-file") == 0) {
            if (i + 1 >= argc) {
                fprintf(stderr, "error: --text-file requires a path\n");
                return 1;
            }
            text_file_path = argv[++i];
        } else if (strcmp(arg, "--chat") == 0) {
            if (i + 1 >= argc) {
                fprintf(stderr, "error: --chat requires a user text value\n");
                return 1;
            }
            chat_str = argv[++i];
        } else if (strcmp(arg, "--chat-ids-only") == 0) {
            chat_ids_only = true;
        } else if (strcmp(arg, "--stop-eos") == 0) {
            stop_eos = true;
        } else if (strcmp(arg, "--calc") == 0) {
            use_calc = true;
        } else if (strcmp(arg, "--calc-eval") == 0) {
            if (i + 1 >= argc) {
                fprintf(stderr, "error: --calc-eval requires an expression value\n");
                return 1;
            }
            calc_eval_str = argv[++i];
        } else if (strcmp(arg, "--calc-eval-batch") == 0) {
            if (i + 1 >= argc) {
                fprintf(stderr, "error: --calc-eval-batch requires a path\n");
                return 1;
            }
            calc_eval_batch_path = argv[++i];
        } else if (strcmp(arg, "--calc-tool-only") == 0) {
            calc_tool_only = true;
        } else if (strcmp(arg, "--serve") == 0) {
            serve_mode = true;
        } else if (strcmp(arg, "--open") == 0) {
            open_browser = true;
        } else if (strcmp(arg, "--port") == 0) {
            if (i + 1 >= argc || !parse_u32_strict(argv[i + 1], &serve_port) || serve_port > 65535U) {
                fprintf(stderr, "error: invalid --port value (must be in [0, 65535])\n");
                return 1;
            }
            has_port = true;
            i++;
        } else if (strcmp(arg, "--max-new") == 0) {
            if (i + 1 >= argc || !parse_u32_strict(argv[i + 1], &serve_max_new) ||
                serve_max_new == 0U || serve_max_new > XLM_SERVE_MAX_NEW_LIMIT) {
                fprintf(stderr, "error: invalid --max-new value (must be in [1, %u])\n",
                        XLM_SERVE_MAX_NEW_LIMIT);
                return 1;
            }
            has_max_new = true;
            i++;
        } else if (strcmp(arg, "--serve-prompt-ids") == 0) {
            if (i + 1 >= argc) {
                fprintf(stderr, "error: --serve-prompt-ids requires a JSON file path\n");
                return 1;
            }
            serve_prompt_ids_path = argv[++i];
        } else if (strcmp(arg, "--serve-max-seq") == 0) {
            if (i + 1 >= argc || !parse_u32_strict(argv[i + 1], &serve_prompt_max_seq) ||
                serve_prompt_max_seq == 0U || serve_prompt_max_seq > XLM_MAX_SEQ_LIMIT) {
                fprintf(stderr, "error: invalid --serve-max-seq value\n");
                return 1;
            }
            i++;
        } else if (strcmp(arg, "--serve-fuzz-http") == 0) {
            if (i + 1 >= argc) {
                fprintf(stderr, "error: --serve-fuzz-http requires a file path\n");
                return 1;
            }
            serve_fuzz_http_path = argv[++i];
        } else if (strcmp(arg, "--serve-fuzz-json") == 0) {
            if (i + 1 >= argc) {
                fprintf(stderr, "error: --serve-fuzz-json requires a file path\n");
                return 1;
            }
            serve_fuzz_json_path = argv[++i];
        } else if (strcmp(arg, "--encode-only") == 0) {
            encode_only = true;
        } else if (strcmp(arg, "--encode-batch") == 0) {
            if (i + 1 >= argc) {
                fprintf(stderr, "error: --encode-batch requires a path\n");
                return 1;
            }
            encode_batch_path = argv[++i];
        } else if (strcmp(arg, "--selftest") == 0) {
            selftest = true;
        } else if (strcmp(arg, "--sha256") == 0) {
            if (i + 1 >= argc) {
                fprintf(stderr, "error: --sha256 requires a 64-character hex digest\n");
                return 1;
            }
            sha256_str = argv[++i];
        } else if (strcmp(arg, "--steps") == 0) {
            if (i + 1 >= argc || !parse_u32_strict(argv[i + 1], &steps)) {
                fprintf(stderr, "error: invalid --steps value\n");
                return 1;
            }
            has_steps = true;
            i++;
        } else if (strcmp(arg, "--temp") == 0) {
            if (i + 1 >= argc || !parse_f32_strict(argv[i + 1], &temp) || temp < 0.0f) {
                fprintf(stderr, "error: invalid --temp value (must be finite >= 0)\n");
                return 1;
            }
            has_temp = true;
            i++;
        } else if (strcmp(arg, "--top-p") == 0) {
            if (i + 1 >= argc || !parse_f32_strict(argv[i + 1], &top_p) ||
                top_p <= 0.0f || top_p > 1.0f) {
                fprintf(stderr, "error: invalid --top-p value (must be in (0, 1])\n");
                return 1;
            }
            has_top_p = true;
            i++;
        } else if (strcmp(arg, "--seed") == 0) {
            if (i + 1 >= argc || !parse_u64_strict(argv[i + 1], &seed)) {
                fprintf(stderr, "error: invalid --seed value\n");
                return 1;
            }
            has_seed = true;
            i++;
        } else if (strcmp(arg, "--dump-logits") == 0) {
            if (i + 1 >= argc) {
                fprintf(stderr, "error: --dump-logits requires a path\n");
                return 1;
            }
            dump_logits_path = argv[++i];
        } else if (strcmp(arg, "--vocab") == 0) {
            if (i + 1 >= argc) {
                fprintf(stderr, "error: --vocab requires a path\n");
                return 1;
            }
            vocab_path = argv[++i];
        } else if (strcmp(arg, "--threads") == 0) {
            if (i + 1 >= argc || !parse_u32_strict(argv[i + 1], &n_threads) ||
                n_threads == 0U || n_threads > XLM_MAX_THREADS) {
                fprintf(stderr, "error: invalid --threads value (must be in [1, %u])\n",
                        XLM_MAX_THREADS);
                return 1;
            }
            has_threads = true;
            i++;
        } else if (strcmp(arg, "--bench") == 0) {
            bench = true;
        } else if (strcmp(arg, "-h") == 0 || strcmp(arg, "--help") == 0) {
            print_usage(prog);
            return 0;
        } else if (arg[0] == '-') {
            fprintf(stderr, "error: unknown flag '%s'\n", arg);
            print_usage(prog);
            return 1;
        } else if (!model_path) {
            model_path = arg;
        } else {
            fprintf(stderr, "error: unexpected positional argument '%s'\n", arg);
            print_usage(prog);
            return 1;
        }
    }

    if (serve_fuzz_http_path) {
        return xlm_serve_fuzz_http_file(serve_fuzz_http_path, (uint16_t)(has_port ? serve_port : 8080U));
    }
    if (serve_fuzz_json_path) {
        return xlm_serve_fuzz_json_file(serve_fuzz_json_path, serve_host_has_non_ws_utf8);
    }
    if (serve_prompt_ids_path) {
        return run_serve_prompt_ids_mode(vocab_path, serve_prompt_ids_path, serve_max_new, serve_prompt_max_seq);
    }

    if (serve_mode) {
        if (ids_str || text_str || text_file_path || chat_str || encode_only ||
            encode_batch_path || chat_ids_only || stop_eos || use_calc || has_steps ||
            calc_eval_str || calc_eval_batch_path || calc_tool_only || selftest ||
            dump_logits_path || bench) {
            fprintf(stderr, "error: --serve cannot be combined with CLI generation or standalone flags\n");
            return 1;
        }
        return run_serve_mode(
            model_path, vocab_path, sha256_str,
            (uint16_t)serve_port, serve_max_new,
            n_threads, has_threads, temp, top_p, seed, open_browser
        );
    }

    if (has_port || has_max_new || open_browser) {
        fprintf(stderr, "error: --port / --max-new / --open require --serve\n");
        return 1;
    }

    if (selftest) {
        if (model_path || ids_str || text_str || text_file_path || chat_str ||
            encode_only || encode_batch_path || chat_ids_only || stop_eos ||
            use_calc || calc_eval_str || calc_eval_batch_path || calc_tool_only) {
            fprintf(stderr, "error: --selftest takes no model or prompt arguments\n");
            return 1;
        }
        return run_simd_selftest() ? 0 : 1;
    }

    if (calc_eval_str || calc_eval_batch_path) {
        if (calc_eval_str && calc_eval_batch_path) {
            fprintf(stderr, "error: --calc-eval cannot be combined with --calc-eval-batch\n");
            return 1;
        }
        if (model_path || ids_str || text_str || text_file_path || chat_str ||
            encode_only || encode_batch_path || chat_ids_only || stop_eos ||
            use_calc || calc_tool_only || has_steps || sha256_str || dump_logits_path ||
            vocab_path || has_threads || has_temp || has_top_p || has_seed || bench) {
            fprintf(stderr, "error: --calc-eval / --calc-eval-batch cannot be combined with other flags\n");
            return 1;
        }
        if (calc_eval_batch_path) {
            return run_calc_eval_batch_mode(calc_eval_batch_path);
        }
        return run_calc_eval_mode(calc_eval_str);
    }

    if (calc_tool_only) {
        if (model_path || text_str || text_file_path || chat_str || encode_only ||
            encode_batch_path || chat_ids_only || stop_eos || use_calc || has_steps ||
            sha256_str || dump_logits_path || has_threads || has_temp || has_top_p || has_seed || bench) {
            fprintf(stderr, "error: --calc-tool-only cannot be combined with model inference or other mode flags\n");
            return 1;
        }
        return run_calc_tool_only_mode(vocab_path, ids_str);
    }

    if (chat_ids_only) {
        if (model_path || ids_str || text_str || text_file_path || encode_only ||
            encode_batch_path || stop_eos || use_calc || has_steps || sha256_str || dump_logits_path) {
            fprintf(stderr, "error: --chat-ids-only cannot be combined with model inference or other prompt flags\n");
            return 1;
        }
        return run_chat_ids_only_mode(vocab_path, chat_str, bench);
    }

    if (encode_batch_path || encode_only) {
        if (model_path || ids_str || chat_str || stop_eos || use_calc || has_steps || sha256_str || dump_logits_path) {
            fprintf(stderr, "error: --encode-only / --encode-batch cannot be combined with model inference flags\n");
            return 1;
        }
        if (encode_batch_path) {
            if (text_str || text_file_path) {
                fprintf(stderr, "error: --encode-batch cannot be combined with --text or --text-file\n");
                return 1;
            }
        } else {
            if ((text_str != NULL) == (text_file_path != NULL)) {
                fprintf(stderr, "error: --encode-only requires exactly one of --text or --text-file\n");
                return 1;
            }
        }
        return run_encode_only_mode(vocab_path, text_str, text_file_path, encode_batch_path, bench);
    }

    int prompt_sources = (ids_str != NULL) + (text_str != NULL) +
                         (text_file_path != NULL) + (chat_str != NULL);
    if (!model_path || prompt_sources != 1 || !has_steps) {
        fprintf(stderr,
                "error: model path, exactly one of (--ids, --text, --text-file, --chat), and --steps are required\n");
        print_usage(prog);
        return 1;
    }

    if (chat_str) {
        stop_eos = true;
    }

    uint8_t expected_sha[32];
    const uint8_t *expected_sha_ptr = NULL;
    if (sha256_str) {
        if (!parse_sha256_hex(sha256_str, expected_sha)) {
            fprintf(stderr, "error: --sha256 value must be exactly 64 hexadecimal characters\n");
            return 1;
        }
        expected_sha_ptr = expected_sha;
    }

#ifdef XLM_NO_THREADS
    if (has_threads && n_threads > 1U) {
        fprintf(stderr, "error: binary was built with XLM_NO_THREADS (only --threads 1 supported)\n");
        return 1;
    }
    n_threads = 1U;
#else
    (void)has_threads;
#endif

    if (chat_str && !vocab_path) {
        fprintf(stderr, "error: --chat requires --vocab <path>\n");
        return 1;
    }
    if (stop_eos && !vocab_path) {
        fprintf(stderr, "error: --stop-eos requires --vocab <path>\n");
        return 1;
    }
    if (use_calc && !vocab_path) {
        fprintf(stderr, "error: --calc requires --vocab <path>\n");
        return 1;
    }
    if ((text_str || text_file_path) && !vocab_path) {
        fprintf(stderr, "error: --text / --text-file requires --vocab <path>\n");
        return 1;
    }

    double t_load0 = now_sec();
    Model model;
    if (!model_load(model_path, expected_sha_ptr, &model)) {
        return 1;
    }
    double t_load1 = now_sec();

    if (steps > model.max_seq) {
        fprintf(stderr, "error: --steps %" PRIu32 " exceeds model max_seq=%" PRIu32 "\n",
                steps, model.max_seq);
        model_free(&model);
        return 1;
    }

    /* S1-E item 3: no vocab auto-discovery; load only when --vocab is explicitly passed */
    Vocab vocab;
    memset(&vocab, 0, sizeof(vocab));
    if (vocab_path) {
        if (!vocab_load_file(vocab_path, model.vocab_size, true, model.vocab_sha256, true, &vocab)) {
            model_free(&model);
            return 1;
        }
    }

    uint32_t eos_id = 0U;
    if (stop_eos && !chat_str) {
        if (!lookup_special_or_fail(&vocab, vocab_path, "<|eos|>", &eos_id)) {
            vocab_free(&vocab);
            model_free(&model);
            return 1;
        }
    }

    uint32_t calc_id = 0U;
    uint32_t result_id = 0U;
    uint32_t end_calc_id = 0U;
    if (use_calc) {
        if (!vocab.has_merges || vocab.vocab_size < 256U) {
            fprintf(stderr, "error: --calc requires a .vocab v2 file containing BPE merges\n");
            vocab_free(&vocab);
            model_free(&model);
            return 1;
        }
        if (!lookup_special_or_fail(&vocab, vocab_path, "<|calc|>", &calc_id) ||
            !lookup_special_or_fail(&vocab, vocab_path, "<|result|>", &result_id) ||
            !lookup_special_or_fail(&vocab, vocab_path, "<|end_calc|>", &end_calc_id)) {
            vocab_free(&vocab);
            model_free(&model);
            return 1;
        }
    }

    uint32_t *prompt_ids = NULL;
    size_t n_prompt = 0U;
    if (ids_str) {
        bool too_many = false;
        if (!parse_ids_csv(ids_str, (size_t)model.max_seq, &too_many, &prompt_ids, &n_prompt) ||
            n_prompt == 0U) {
            if (too_many) {
                fprintf(stderr, "error: --ids prompt length exceeds model max_seq=%" PRIu32 "\n",
                        model.max_seq);
            } else {
                fprintf(stderr, "error: failed to parse --ids '%s'\n", ids_str);
            }
            vocab_free(&vocab);
            model_free(&model);
            return 1;
        }
    } else if (chat_str) {
        if (!build_chat_prompt_ids(&vocab, vocab_path, chat_str, (size_t)model.max_seq,
                                   &eos_id, &prompt_ids, &n_prompt)) {
            vocab_free(&vocab);
            model_free(&model);
            return 1;
        }
    } else {
        if (!vocab.has_merges || vocab.vocab_size < 256U) {
            fprintf(stderr, "error: --text requires a .vocab v2 file containing BPE merges\n");
            vocab_free(&vocab);
            model_free(&model);
            return 1;
        }
        uint8_t *owned_text = NULL;
        const uint8_t *t_ptr = NULL;
        size_t t_len = 0U;
        if (text_file_path) {
            if (!read_raw_file_bounded(text_file_path, &owned_text, &t_len)) {
                vocab_free(&vocab);
                model_free(&model);
                return 1;
            }
            t_ptr = owned_text;
        } else {
            t_ptr = (const uint8_t *)text_str;
            t_len = strlen(text_str);
        }
        bool limit_exceeded = false;
        bool bad_utf8 = false;
        bool enc_ok = bpe_encode_utf8(&vocab, NULL, t_ptr, t_len, (size_t)model.max_seq,
                                      &limit_exceeded, &bad_utf8, &prompt_ids, &n_prompt);
        free(owned_text);
        if (!enc_ok) {
            if (limit_exceeded) {
                fprintf(stderr, "error: encoded --text prompt exceeds model max_seq=%" PRIu32 "\n",
                        model.max_seq);
            } else if (bad_utf8) {
                fprintf(stderr, "error: --text input is not valid UTF-8\n");
            } else {
                fprintf(stderr, "error: failed encoding --text prompt\n");
            }
            vocab_free(&vocab);
            model_free(&model);
            return 1;
        }
        if (n_prompt == 0U) {
            fprintf(stderr, "error: encoded --text prompt is empty (0 tokens)\n");
            free(prompt_ids);
            vocab_free(&vocab);
            model_free(&model);
            return 1;
        }
    }

    if (n_prompt > (size_t)model.max_seq) {
        fprintf(stderr, "error: prompt length %zu exceeds model max_seq=%" PRIu32 "\n",
                n_prompt, model.max_seq);
        free(prompt_ids);
        vocab_free(&vocab);
        model_free(&model);
        return 1;
    }

    for (size_t i = 0U; i < n_prompt; i++) {
        if (prompt_ids[i] >= model.vocab_size) {
            fprintf(stderr, "error: prompt token ID %" PRIu32 " out of range [0, %" PRIu32 ")\n",
                    prompt_ids[i], model.vocab_size);
            vocab_free(&vocab);
            model_free(&model);
            free(prompt_ids);
            return 1;
        }
    }

    uint64_t total_fwd = (steps == 0U)
        ? (uint64_t)n_prompt
        : ((uint64_t)n_prompt + (uint64_t)steps - 1U);
    if (total_fwd > (uint64_t)model.max_seq) {
        fprintf(stderr,
                "error: sequence requires %" PRIu64 " forward positions, exceeding max_seq=%" PRIu32 "\n",
                total_fwd, model.max_seq);
        vocab_free(&vocab);
        model_free(&model);
        free(prompt_ids);
        return 1;
    }

    FILE *dump_fp = NULL;
    if (dump_logits_path) {
        dump_fp = xlm_fopen_wb(dump_logits_path);
        if (!dump_fp) {
            fprintf(stderr, "error: failed to open --dump-logits '%s': %s\n",
                    dump_logits_path, strerror(errno));
            vocab_free(&vocab);
            model_free(&model);
            free(prompt_ids);
            return 1;
        }
    }

    RunState state;
    if (!runstate_init(&state, &model)) {
        if (dump_fp) fclose(dump_fp);
        vocab_free(&vocab);
        model_free(&model);
        free(prompt_ids);
        return 1;
    }

    ThreadPool pool;
    if (!pool_init(&pool, n_threads)) {
        fprintf(stderr, "error: failed to initialize thread pool (%u threads)\n", n_threads);
        runstate_free(&state);
        if (dump_fp) fclose(dump_fp);
        vocab_free(&vocab);
        model_free(&model);
        free(prompt_ids);
        return 1;
    }

    size_t gen_cap = (steps > 0U) ? (size_t)steps : 1U;
    uint32_t *gen_ids = (uint32_t *)xcalloc_checked(gen_cap, sizeof(uint32_t));
    ProbIndex *scratch_pi = NULL;
    double *scratch_probs = NULL;
    double *decode_times = NULL;
    if (temp > 0.0f) {
        scratch_probs = (double *)xcalloc_checked(model.vocab_size, sizeof(double));
        if (top_p < 1.0f) {
            scratch_pi = (ProbIndex *)xcalloc_checked(model.vocab_size, sizeof(ProbIndex));
        }
    }
    if (bench && steps > 0U) {
        decode_times = (double *)xcalloc_checked(steps, sizeof(double));
    }

    if (!gen_ids || (temp > 0.0f && !scratch_probs) ||
        (temp > 0.0f && top_p < 1.0f && !scratch_pi) ||
        (bench && steps > 0U && !decode_times)) {
        fprintf(stderr, "error: out of memory allocating sampling buffers\n");
        free(decode_times);
        free(scratch_pi);
        free(scratch_probs);
        free(gen_ids);
        pool_destroy(&pool);
        runstate_free(&state);
        if (dump_fp) fclose(dump_fp);
        vocab_free(&vocab);
        model_free(&model);
        free(prompt_ids);
        return 1;
    }

    double t_init1 = now_sec();
    Rng rng = {.state = seed};
    bool io_ok = true;
    double prompt_tok0_ms = 0.0;
    size_t n_generated = 0U;
    uint32_t model_steps = 0U;
    bool stopped_on_eos = false;

    /* Prefill prompt positions 0 .. n_prompt - 1 */
    double t_prefill0 = now_sec();
    for (size_t i = 0U; i < n_prompt; i++) {
        bool need_logits = (dump_fp != NULL) || (i + 1U == n_prompt && steps > 0U);
        double t_step0 = now_sec();
        forward_token(&model, &state, &pool, prompt_ids[i], (uint32_t)i, need_logits);
        if (i == 0U) {
            prompt_tok0_ms = (now_sec() - t_step0) * 1e3;
        }
        if (dump_fp) {
            if (fwrite(state.logits, sizeof(float), model.vocab_size, dump_fp) != model.vocab_size) {
                fprintf(stderr, "error: failed writing logits to '%s'\n", dump_logits_path);
                io_ok = false;
                break;
            }
        }
        if (i + 1U == n_prompt && steps > 0U) {
            gen_ids[0] = sample_token(
                state.logits, model.vocab_size, temp, top_p, &rng, scratch_pi, scratch_probs);
            n_generated = 1U;
            model_steps = 1U;
            if (decode_times) {
                decode_times[0] = now_sec() - t_step0;
            }
            if (stop_eos && gen_ids[0] == eos_id) {
                stopped_on_eos = true;
            }
        }
    }
    double t_prefill1 = now_sec();

    /* Autoregressive decode */
    double t_decode0 = now_sec();
    if (!use_calc) {
        if (io_ok && steps > 1U && !stopped_on_eos) {
            uint32_t next_tok = gen_ids[0];
            for (uint32_t s_idx = 1U; s_idx < steps; s_idx++) {
                uint32_t pos = (uint32_t)n_prompt + s_idx - 1U;
                double t_step0 = now_sec();
                forward_token(&model, &state, &pool, next_tok, pos, true);
                if (dump_fp) {
                    if (fwrite(state.logits, sizeof(float), model.vocab_size, dump_fp) != model.vocab_size) {
                        fprintf(stderr, "error: failed writing logits to '%s'\n", dump_logits_path);
                        io_ok = false;
                        break;
                    }
                }
                next_tok = sample_token(
                    state.logits, model.vocab_size, temp, top_p, &rng, scratch_pi, scratch_probs);
                gen_ids[s_idx] = next_tok;
                n_generated = (size_t)s_idx + 1U;
                model_steps = s_idx + 1U;
                if (decode_times) {
                    decode_times[s_idx] = now_sec() - t_step0;
                }
                if (stop_eos && next_tok == eos_id) {
                    stopped_on_eos = true;
                    break;
                }
            }
        }
    } else {
        uint32_t cur_pos = (uint32_t)n_prompt;
        size_t fed_gen = 0U;
        uint32_t calc_calls = 0U;
        while (io_ok && !stopped_on_eos && n_generated > 0U) {
            if (gen_ids[n_generated - 1U] == result_id) {
                calc_calls++;
                if (calc_calls > XLM_CALC_MAX_CALLS) {
                    fprintf(stderr,
                            "note: stopping generation after exceeding %u --calc tool calls\n",
                            XLM_CALC_MAX_CALLS);
                    break;
                }
                uint32_t *tool_ids = NULL;
                size_t tool_n = 0U;
                if (!calc_tool_output(&vocab, calc_id, result_id, end_calc_id,
                                      gen_ids, n_generated, &tool_ids, &tool_n)) {
                    fprintf(stderr, "error: failed computing --calc tool output\n");
                    io_ok = false;
                    break;
                }
                if (!gen_push_many(&gen_ids, &n_generated, &gen_cap, tool_ids, tool_n)) {
                    free(tool_ids);
                    fprintf(stderr, "error: out of memory appending --calc tool output\n");
                    io_ok = false;
                    break;
                }
                free(tool_ids);
            }

            if (model_steps >= steps) {
                break;
            }

            size_t pending = n_generated - fed_gen;
            if (pending > (size_t)model.max_seq - (size_t)cur_pos) {
                fprintf(stderr,
                        "note: stopping generation: sequence length %zu exceeds max_seq=%" PRIu32 " during --calc\n",
                        (size_t)cur_pos + pending, model.max_seq);
                break;
            }

            double t_step0 = now_sec();
            for (size_t j = fed_gen; j < n_generated; j++) {
                bool is_last = (j + 1U == n_generated);
                bool need_logits = is_last || (dump_fp != NULL);
                forward_token(&model, &state, &pool, gen_ids[j], cur_pos, need_logits);
                cur_pos++;
                if (dump_fp) {
                    if (fwrite(state.logits, sizeof(float), model.vocab_size, dump_fp) != model.vocab_size) {
                        fprintf(stderr, "error: failed writing logits to '%s'\n", dump_logits_path);
                        io_ok = false;
                        break;
                    }
                }
            }
            if (!io_ok) {
                break;
            }
            fed_gen = n_generated;

            uint32_t next_tok = sample_token(
                state.logits, model.vocab_size, temp, top_p, &rng, scratch_pi, scratch_probs);
            if (!gen_push_many(&gen_ids, &n_generated, &gen_cap, &next_tok, 1U)) {
                fprintf(stderr, "error: out of memory growing generation buffer\n");
                io_ok = false;
                break;
            }
            if (decode_times) {
                decode_times[model_steps] = now_sec() - t_step0;
            }
            model_steps++;
            if (stop_eos && next_tok == eos_id) {
                stopped_on_eos = true;
                break;
            }
        }
    }
    double t_decode1 = now_sec();

    if (dump_fp) {
        if (fclose(dump_fp) != 0) {
            fprintf(stderr, "error: failed closing '%s'\n", dump_logits_path);
            io_ok = false;
        }
        dump_fp = NULL;
    }

    if (io_ok) {
        fputs("ids: ", stdout);
        for (size_t i = 0U; i < n_generated; i++) {
            if (i > 0U) {
                fputc(',', stdout);
            }
            fprintf(stdout, "%" PRIu32, gen_ids[i]);
        }
        fputc('\n', stdout);
        fputs("text: ", stdout);
        size_t text_len = (stopped_on_eos && n_generated > 0U) ? (n_generated - 1U) : n_generated;
        if (!vocab_decode_print(&vocab, gen_ids, text_len, stdout)) {
            fprintf(stderr, "error: failed decoding generated IDs\n");
            io_ok = false;
        }
        fputc('\n', stdout);
        if (fflush(stdout) != 0 || ferror(stdout)) {
            fprintf(stderr, "error: failed writing output to stdout\n");
            io_ok = false;
        }
    }

    if (io_ok && bench) {
        double mmap_ms = (t_load1 - t_load0) * 1e3;
        double init_ms = (t_init1 - t_load0) * 1e3;
        double prefill_ms = (t_prefill1 - t_prefill0) * 1e3;
        double decode_ms = (t_decode1 - t_decode0) * 1e3;
        double step_min_ms = 0.0, step_med_ms = 0.0, step_max_ms = 0.0, avg_tps = 0.0, worst_tps = 0.0;
        if (model_steps > 0U && decode_times) {
            uint32_t start_idx = (model_steps > 1U) ? 1U : 0U;
            uint32_t count = model_steps - start_idx;
            double *sorted = (double *)malloc((size_t)count * sizeof(double));
            if (sorted) {
                double sum_t = 0.0;
                for (uint32_t i = 0U; i < count; i++) {
                    sorted[i] = decode_times[start_idx + i];
                    sum_t += sorted[i];
                }
                qsort(sorted, count, sizeof(double), cmp_double_asc);
                step_min_ms = sorted[0] * 1e3;
                step_med_ms = sorted[count / 2U] * 1e3;
                step_max_ms = sorted[count - 1U] * 1e3;
                avg_tps = (sum_t > 0.0) ? ((double)count / sum_t) : 0.0;
                worst_tps = (sorted[count - 1U] > 0.0) ? (1.0 / sorted[count - 1U]) : 0.0;
                free(sorted);
            }
        }
        fprintf(stderr,
                "BENCH threads=%u mmap_ms=%.3f init_ms=%.3f prompt_tok0_ms=%.3f "
                "prefill_ms=%.3f decode_ms=%.3f "
                "step_min_ms=%.3f step_median_ms=%.3f step_max_ms=%.3f "
                "avg_tok_s=%.2f worst_tok_s=%.2f\n",
                n_threads, mmap_ms, init_ms, prompt_tok0_ms, prefill_ms, decode_ms,
                step_min_ms, step_med_ms, step_max_ms, avg_tps, worst_tps);
    }

    free(decode_times);
    free(scratch_pi);
    free(scratch_probs);
    free(gen_ids);
    pool_destroy(&pool);
    runstate_free(&state);
    vocab_free(&vocab);
    model_free(&model);
    free(prompt_ids);
    return io_ok ? 0 : 1;
}

#ifdef _WIN32
int wmain(int argc, wchar_t **wargv) {
    xlm_init_stdio_binary();
    char **utf8_argv = NULL;
    if (!xlm_wargv_to_utf8(argc, wargv, &utf8_argv)) {
        fprintf(stderr, "error: invalid UTF-16 command-line argument\n");
        return 1;
    }
    int rc = xlm_main(argc, utf8_argv);
    xlm_free_utf8_argv(argc, utf8_argv);
    return rc;
}
#else
int main(int argc, char **argv) {
    return xlm_main(argc, argv);
}
#endif

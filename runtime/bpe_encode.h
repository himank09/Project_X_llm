/*
 * bpe_encode.h - .vocab (XLV1 v1/v2) loader, UTF-8 decoder, and C11 BPE text encoder
 *
 * Matches tokenizer/bpe.py Tokenizer.encode(text, allow_special=False) bit-for-bit.
 */

#ifndef XLM_BPE_ENCODE_H
#define XLM_BPE_ENCODE_H

#include "platform.h"

#include <errno.h>
#include <inttypes.h>
#include <limits.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "sha256.h"
#include "unicode_tables.h"

#define XLV_HEADER_V1_SIZE 16U
#define XLV_HEADER_V2_SIZE 20U
#define XLV_VERSION_1 1U
#define XLV_VERSION_2 2U

#define XLV_MAX_VOCAB_SIZE 262144U
#define XLV_MAX_POOL_BYTES (64U * 1024U * 1024U)
#define XLV_MAX_FILE_BYTES (80U * 1024U * 1024U)

#define BPE_SHORT_PIECE_MAX 64U
#define BPE_CACHE_SLOTS 4096U
#define BPE_CACHE_MASK (BPE_CACHE_SLOTS - 1U)

typedef struct {
    bool loaded;
    bool has_merges;
    uint32_t vocab_size;
    uint32_t total_bytes;
    uint32_t n_merges;
    uint32_t *offsets;
    uint8_t *pool;
    uint64_t *merge_keys; /* open-addressed hash table; empty = UINT64_MAX */
    uint32_t *merge_vals; /* merged token ID (256 + rank_idx) */
    uint32_t merge_mask;
} Vocab;

typedef struct {
    uint64_t tag;
    uint8_t key_len;
    uint8_t n_ids;
    uint8_t key[BPE_SHORT_PIECE_MAX];
    uint32_t ids[BPE_SHORT_PIECE_MAX];
} BpeCacheEntry;

typedef struct {
    BpeCacheEntry slots[BPE_CACHE_SLOTS];
} BpePieceCache;

static inline bool bpe_mul_u64(uint64_t a, uint64_t b, uint64_t *out) {
    if (a != 0U && b > UINT64_MAX / a) {
        return false;
    }
    *out = a * b;
    return true;
}

static inline bool bpe_add_u64(uint64_t a, uint64_t b, uint64_t *out) {
    if (b > UINT64_MAX - a) {
        return false;
    }
    *out = a + b;
    return true;
}

static inline uint32_t bpe_read_u32_le(const uint8_t *p) {
    return ((uint32_t)p[0]) |
           ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) |
           ((uint32_t)p[3] << 24);
}

static void *bpe_calloc_checked(uint64_t count, size_t elem_size) {
    uint64_t total = 0U;
    if (!bpe_mul_u64(count, (uint64_t)elem_size, &total) || total > (uint64_t)SIZE_MAX) {
        return NULL;
    }
    if (total == 0U) {
        return calloc(1U, 1U);
    }
    return calloc((size_t)count, elem_size);
}

static inline uint64_t bpe_hash_pair(uint64_t key) {
    key ^= key >> 33;
    key *= UINT64_C(0xff51afd7ed558ccd);
    key ^= key >> 33;
    key *= UINT64_C(0xc4ceb9fe1a85ec53);
    key ^= key >> 33;
    return key;
}

static inline uint32_t vocab_merge_lookup(const Vocab *v, uint32_t a, uint32_t b) {
    if (!v->merge_keys) {
        return UINT32_MAX;
    }
    uint64_t key = ((uint64_t)a << 32) | (uint64_t)b;
    uint32_t idx = (uint32_t)bpe_hash_pair(key) & v->merge_mask;
    for (;;) {
        uint64_t cur = v->merge_keys[idx];
        if (cur == key) {
            return v->merge_vals[idx];
        }
        if (cur == UINT64_MAX) {
            return UINT32_MAX;
        }
        idx = (idx + 1U) & v->merge_mask;
    }
}

static void vocab_free(Vocab *v) {
    free(v->offsets);
    free(v->pool);
    free(v->merge_keys);
    free(v->merge_vals);
    memset(v, 0, sizeof(*v));
}

static bool vocab_load_file(
    const char *path,
    uint32_t expected_vocab_size,
    bool check_expected_size,
    const uint8_t *expected_sha256,
    bool verify_model_vocab_hash,
    Vocab *v
) {
    memset(v, 0, sizeof(*v));
    XlmFile vf;
    int os_err = 0;
    XlmFileStatus st = xlm_file_open_ro(path, &vf, &os_err);
    if (st != XLM_FILE_OK) {
        if (st == XLM_FILE_ERR_OPEN) {
            char err_buf[256];
            fprintf(stderr, "error: failed to open vocab file '%s': %s\n",
                    path, xlm_os_strerror(os_err, err_buf, sizeof(err_buf)));
        } else {
            fprintf(stderr, "error: vocab path '%s' is not a regular file\n", path);
        }
        return false;
    }
    if (vf.size < (uint64_t)XLV_HEADER_V1_SIZE) {
        fprintf(stderr, "error: vocab file '%s' is truncated\n", path);
        xlm_file_close(&vf);
        return false;
    }
    if (vf.size > (uint64_t)XLV_MAX_FILE_BYTES || vf.size > (uint64_t)SIZE_MAX) {
        fprintf(stderr, "error: vocab file '%s' exceeds maximum allowed size\n", path);
        xlm_file_close(&vf);
        return false;
    }

    size_t file_size = (size_t)vf.size;
    uint8_t *raw = (uint8_t *)malloc(file_size);
    if (!raw) {
        fprintf(stderr, "error: out of memory reading vocab '%s'\n", path);
        xlm_file_close(&vf);
        return false;
    }
    if (!xlm_file_read_exact_eof(&vf, raw, file_size)) {
        fprintf(stderr, "error: failed reading vocab file '%s'\n", path);
        free(raw);
        xlm_file_close(&vf);
        return false;
    }
    xlm_file_close(&vf);

    if (verify_model_vocab_hash && expected_sha256) {
        if (sha256_is_zero(expected_sha256)) {
            fprintf(stderr,
                    "warning: model header has no recorded vocab_sha256; loading unverified vocab '%s'\n",
                    path);
        } else {
            uint8_t actual_sha[32];
            sha256_bytes(raw, file_size, actual_sha);
            if (!sha256_equal_ct(actual_sha, expected_sha256)) {
                fprintf(stderr, "error: vocab SHA-256 mismatch for '%s' against model header\n", path);
                free(raw);
                return false;
            }
        }
    }

    if (memcmp(raw, "XLV1", 4U) != 0) {
        fprintf(stderr, "error: invalid vocab magic in '%s' (expected 'XLV1')\n", path);
        free(raw);
        return false;
    }

    uint32_t version = bpe_read_u32_le(raw + 4U);
    if (version != XLV_VERSION_1 && version != XLV_VERSION_2) {
        fprintf(stderr, "error: unsupported vocab version %" PRIu32 " in '%s'\n", version, path);
        free(raw);
        return false;
    }

    uint32_t vocab_size = bpe_read_u32_le(raw + 8U);
    uint32_t total_bytes = bpe_read_u32_le(raw + 12U);
    if (vocab_size == 0U || vocab_size > XLV_MAX_VOCAB_SIZE) {
        fprintf(stderr, "error: vocab_size %" PRIu32 " out of bounds [1, %u] in '%s'\n",
                vocab_size, XLV_MAX_VOCAB_SIZE, path);
        free(raw);
        return false;
    }
    if (check_expected_size && vocab_size != expected_vocab_size) {
        fprintf(stderr,
                "error: vocab size mismatch in '%s': vocab has %" PRIu32 ", model has %" PRIu32 "\n",
                path, vocab_size, expected_vocab_size);
        free(raw);
        return false;
    }
    if (total_bytes > XLV_MAX_POOL_BYTES) {
        fprintf(stderr, "error: vocab byte pool %" PRIu32 " exceeds %u-byte limit in '%s'\n",
                total_bytes, XLV_MAX_POOL_BYTES, path);
        free(raw);
        return false;
    }

    uint64_t hdr_size = (version == XLV_VERSION_2) ? XLV_HEADER_V2_SIZE : XLV_HEADER_V1_SIZE;
    if ((uint64_t)file_size < hdr_size) {
        fprintf(stderr, "error: vocab file '%s' is truncated\n", path);
        free(raw);
        return false;
    }

    uint32_t n_merges = 0U;
    if (version == XLV_VERSION_2) {
        n_merges = bpe_read_u32_le(raw + 16U);
        if (vocab_size < 256U) {
            if (n_merges != 0U) {
                fprintf(stderr, "error: vocab '%s' has merges with vocab_size < 256\n", path);
                free(raw);
                return false;
            }
        } else if (n_merges > vocab_size - 256U) {
            fprintf(stderr, "error: invalid n_merges %" PRIu32 " for vocab_size %" PRIu32 " in '%s'\n",
                    n_merges, vocab_size, path);
            free(raw);
            return false;
        }
    }

    uint64_t off_count = (uint64_t)vocab_size + 1U;
    uint64_t off_bytes = 0U;
    uint64_t merge_bytes = 0U;
    uint64_t expected = 0U;
    if (!bpe_mul_u64(off_count, 4U, &off_bytes) ||
        !bpe_mul_u64((uint64_t)n_merges, 8U, &merge_bytes) ||
        !bpe_add_u64(hdr_size, off_bytes, &expected) ||
        !bpe_add_u64(expected, (uint64_t)total_bytes, &expected) ||
        !bpe_add_u64(expected, merge_bytes, &expected) ||
        expected != (uint64_t)file_size) {
        fprintf(stderr, "error: vocab file '%s' size mismatch (expected %" PRIu64 ", got %zu)\n",
                path, expected, file_size);
        free(raw);
        return false;
    }

    uint32_t *offsets = (uint32_t *)bpe_calloc_checked(off_count, sizeof(uint32_t));
    uint8_t *pool = (uint8_t *)bpe_calloc_checked(total_bytes > 0U ? total_bytes : 1U, 1U);
    if (!offsets || !pool) {
        fprintf(stderr, "error: out of memory loading vocab '%s'\n", path);
        free(offsets);
        free(pool);
        free(raw);
        return false;
    }

    const uint8_t *off_ptr = raw + hdr_size;
    for (uint64_t i = 0U; i < off_count; i++) {
        offsets[i] = bpe_read_u32_le(off_ptr + i * 4U);
    }
    if (offsets[0] != 0U || offsets[vocab_size] != total_bytes) {
        fprintf(stderr, "error: invalid boundary offsets in vocab '%s'\n", path);
        free(offsets);
        free(pool);
        free(raw);
        return false;
    }
    for (uint32_t i = 0U; i < vocab_size; i++) {
        if (offsets[i] > offsets[i + 1U]) {
            fprintf(stderr, "error: non-monotonic offset at token %" PRIu32 " in '%s'\n", i, path);
            free(offsets);
            free(pool);
            free(raw);
            return false;
        }
    }

    const uint8_t *pool_ptr = off_ptr + (size_t)off_bytes;
    if (total_bytes > 0U) {
        memcpy(pool, pool_ptr, (size_t)total_bytes);
    }

    uint64_t *merge_keys = NULL;
    uint32_t *merge_vals = NULL;
    uint32_t merge_mask = 0U;

    if (version == XLV_VERSION_2) {
        if (vocab_size >= 256U) {
            for (uint32_t b = 0U; b < 256U; b++) {
                uint32_t s = offsets[b];
                uint32_t e = offsets[b + 1U];
                if (e - s != 1U || pool[s] != (uint8_t)b) {
                    fprintf(stderr, "error: byte token %" PRIu32 " does not match raw byte in '%s'\n",
                            b, path);
                    free(offsets);
                    free(pool);
                    free(raw);
                    return false;
                }
            }
        }

        if (n_merges > 0U) {
            uint32_t cap = 16U;
            while (cap < n_merges * 2U) {
                cap <<= 1;
            }
            merge_keys = (uint64_t *)bpe_calloc_checked(cap, sizeof(uint64_t));
            merge_vals = (uint32_t *)bpe_calloc_checked(cap, sizeof(uint32_t));
            if (!merge_keys || !merge_vals) {
                fprintf(stderr, "error: out of memory building merge hash table\n");
                free(merge_keys);
                free(merge_vals);
                free(offsets);
                free(pool);
                free(raw);
                return false;
            }
            for (uint32_t i = 0U; i < cap; i++) {
                merge_keys[i] = UINT64_MAX;
            }
            merge_mask = cap - 1U;

            const uint8_t *m_ptr = pool_ptr + (size_t)total_bytes;
            for (uint32_t i = 0U; i < n_merges; i++) {
                uint32_t a = bpe_read_u32_le(m_ptr + (size_t)i * 8U);
                uint32_t b = bpe_read_u32_le(m_ptr + (size_t)i * 8U + 4U);
                uint32_t new_id = 256U + i;
                if (a >= new_id || b >= new_id) {
                    fprintf(stderr,
                            "error: invalid merge %" PRIu32 " (%" PRIu32 ", %" PRIu32 ") -> %" PRIu32 " in '%s'\n",
                            i, a, b, new_id, path);
                    free(merge_keys);
                    free(merge_vals);
                    free(offsets);
                    free(pool);
                    free(raw);
                    return false;
                }

                uint32_t la = offsets[a + 1U] - offsets[a];
                uint32_t lb = offsets[b + 1U] - offsets[b];
                uint32_t lm = offsets[new_id + 1U] - offsets[new_id];
                if ((uint64_t)la + (uint64_t)lb != (uint64_t)lm ||
                    (la > 0U && memcmp(pool + offsets[new_id], pool + offsets[a], la) != 0) ||
                    (lb > 0U && memcmp(pool + offsets[new_id] + la, pool + offsets[b], lb) != 0)) {
                    fprintf(stderr,
                            "error: merge %" PRIu32 " byte slice mismatch for token %" PRIu32 " in '%s'\n",
                            i, new_id, path);
                    free(merge_keys);
                    free(merge_vals);
                    free(offsets);
                    free(pool);
                    free(raw);
                    return false;
                }

                uint64_t key = ((uint64_t)a << 32) | (uint64_t)b;
                uint32_t slot = (uint32_t)bpe_hash_pair(key) & merge_mask;
                for (;;) {
                    if (merge_keys[slot] == key) {
                        fprintf(stderr, "error: duplicate merge pair at %" PRIu32 " in '%s'\n", i, path);
                        free(merge_keys);
                        free(merge_vals);
                        free(offsets);
                        free(pool);
                        free(raw);
                        return false;
                    }
                    if (merge_keys[slot] == UINT64_MAX) {
                        merge_keys[slot] = key;
                        merge_vals[slot] = new_id;
                        break;
                    }
                    slot = (slot + 1U) & merge_mask;
                }
            }
        }
    }

    free(raw);
    v->loaded = true;
    v->has_merges = (version == XLV_VERSION_2);
    v->vocab_size = vocab_size;
    v->total_bytes = total_bytes;
    v->n_merges = n_merges;
    v->offsets = offsets;
    v->pool = pool;
    v->merge_keys = merge_keys;
    v->merge_vals = merge_vals;
    v->merge_mask = merge_mask;
    return true;
}

/* Emit bytes as valid UTF-8, replacing invalid sequences with U+FFFD (WHATWG/Python rule). */
static void write_utf8_replace(FILE *out, const uint8_t *buf, size_t len) {
    static const uint8_t FFFD[3] = {0xEFU, 0xBFU, 0xBDU};
    size_t i = 0U;
    while (i < len) {
        uint8_t b0 = buf[i];
        if (b0 < 0x80U) {
            fputc((int)b0, out);
            i += 1U;
            continue;
        }
        if (b0 >= 0xC2U && b0 <= 0xDFU) {
            if (i + 1U < len && (buf[i + 1U] & 0xC0U) == 0x80U) {
                fwrite(buf + i, 1U, 2U, out);
                i += 2U;
            } else {
                fwrite(FFFD, 1U, 3U, out);
                i += 1U;
            }
            continue;
        }
        if (b0 >= 0xE0U && b0 <= 0xEFU) {
            uint8_t lo = (b0 == 0xE0U) ? 0xA0U : 0x80U;
            uint8_t hi = (b0 == 0xEDU) ? 0x9FU : 0xBFU;
            if (i + 1U < len && buf[i + 1U] >= lo && buf[i + 1U] <= hi) {
                if (i + 2U < len && (buf[i + 2U] & 0xC0U) == 0x80U) {
                    fwrite(buf + i, 1U, 3U, out);
                    i += 3U;
                } else {
                    fwrite(FFFD, 1U, 3U, out);
                    i += 2U;
                }
            } else {
                fwrite(FFFD, 1U, 3U, out);
                i += 1U;
            }
            continue;
        }
        if (b0 >= 0xF0U && b0 <= 0xF4U) {
            uint8_t lo = (b0 == 0xF0U) ? 0x90U : 0x80U;
            uint8_t hi = (b0 == 0xF4U) ? 0x8FU : 0xBFU;
            if (i + 1U < len && buf[i + 1U] >= lo && buf[i + 1U] <= hi) {
                if (i + 2U < len && (buf[i + 2U] & 0xC0U) == 0x80U) {
                    if (i + 3U < len && (buf[i + 3U] & 0xC0U) == 0x80U) {
                        fwrite(buf + i, 1U, 4U, out);
                        i += 4U;
                    } else {
                        fwrite(FFFD, 1U, 3U, out);
                        i += 3U;
                    }
                } else {
                    fwrite(FFFD, 1U, 3U, out);
                    i += 2U;
                }
            } else {
                fwrite(FFFD, 1U, 3U, out);
                i += 1U;
            }
            continue;
        }
        fwrite(FFFD, 1U, 3U, out);
        i += 1U;
    }
}

static bool vocab_decode_print(const Vocab *v, const uint32_t *ids, size_t n_ids, FILE *out) {
    if (!v->loaded || n_ids == 0U) {
        return true;
    }
    uint64_t total = 0U;
    for (size_t i = 0U; i < n_ids; i++) {
        uint32_t id = ids[i];
        if (id >= v->vocab_size) {
            return false;
        }
        uint32_t tok_len = v->offsets[id + 1U] - v->offsets[id];
        if (!bpe_add_u64(total, (uint64_t)tok_len, &total)) {
            return false;
        }
    }
    if (total == 0U) {
        return true;
    }
    uint8_t *buf = (uint8_t *)bpe_calloc_checked(total, 1U);
    if (!buf) {
        return false;
    }
    size_t pos = 0U;
    for (size_t i = 0U; i < n_ids; i++) {
        uint32_t id = ids[i];
        uint32_t start = v->offsets[id];
        uint32_t tok_len = v->offsets[id + 1U] - start;
        if (tok_len > 0U) {
            memcpy(buf + pos, v->pool + start, tok_len);
            pos += tok_len;
        }
    }
    write_utf8_replace(out, buf, pos);
    free(buf);
    return true;
}

typedef enum {
    VOCAB_LOOKUP_OK = 0,
    VOCAB_LOOKUP_NOT_FOUND = 1,
    VOCAB_LOOKUP_AMBIGUOUS = 2
} VocabLookupResult;

/* Look up a special token ID by exact byte string (never assumes count or position). */
static VocabLookupResult vocab_find_special(
    const Vocab *v,
    const char *token,
    uint32_t *out_id
) {
    if (!v || !v->loaded || !token || !out_id) {
        return VOCAB_LOOKUP_NOT_FOUND;
    }
    size_t tok_len = strlen(token);
    if (tok_len == 0U) {
        return VOCAB_LOOKUP_NOT_FOUND;
    }

    uint32_t start_id = 0U;
    if (v->has_merges && v->vocab_size >= 256U) {
        /* In .vocab v2 (vocab_size >= 256), IDs 0..255 are raw bytes,
         * 256..256+n_merges-1 are BPE merges, and 256+n_merges..vocab_size-1
         * are the special tokens. */
        start_id = 256U + v->n_merges;
    }

    uint32_t found_id = 0U;
    uint32_t matches = 0U;
    for (uint32_t id = start_id; id < v->vocab_size; id++) {
        uint32_t s = v->offsets[id];
        uint32_t e = v->offsets[id + 1U];
        uint32_t len = e - s;
        if ((size_t)len == tok_len && memcmp(v->pool + s, token, tok_len) == 0) {
            found_id = id;
            matches++;
            if (matches > 1U) {
                return VOCAB_LOOKUP_AMBIGUOUS;
            }
        }
    }
    if (matches == 0U) {
        return VOCAB_LOOKUP_NOT_FOUND;
    }
    *out_id = found_id;
    return VOCAB_LOOKUP_OK;
}

/* -------------------------------------------------------------------------
 * Strict UTF-8 decoder + DEFAULT_PATTERN pre-splitter + BPE piece encoder
 * ------------------------------------------------------------------------- */

typedef struct {
    uint32_t *data;
    size_t len;
    size_t cap;
    size_t max_tokens; /* 0 = unlimited */
    bool limit_exceeded;
} IdVec;

static bool idvec_push_many(IdVec *vec, const uint32_t *ids, size_t n) {
    if (n == 0U) {
        return true;
    }
    if (vec->max_tokens > 0U && (n > vec->max_tokens || vec->len > vec->max_tokens - n)) {
        vec->limit_exceeded = true;
        return false;
    }
    if (n > SIZE_MAX - vec->len) {
        return false;
    }
    size_t need = vec->len + n;
    if (need > vec->cap) {
        size_t new_cap = (vec->cap == 0U) ? 64U : vec->cap;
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
        uint32_t *next = (uint32_t *)realloc(vec->data, new_cap * sizeof(uint32_t));
        if (!next) {
            return false;
        }
        vec->data = next;
        vec->cap = new_cap;
    }
    memcpy(vec->data + vec->len, ids, n * sizeof(uint32_t));
    vec->len += n;
    return true;
}

static inline uint64_t bpe_fnv1a(const uint8_t *p, size_t n) {
    uint64_t h = UINT64_C(14695981039346656037);
    for (size_t i = 0U; i < n; i++) {
        h ^= (uint64_t)p[i];
        h *= UINT64_C(1099511628211);
    }
    return h;
}

static size_t bpe_encode_piece_short(const Vocab *v, const uint8_t *raw, size_t len,
                                     uint32_t out_ids[BPE_SHORT_PIECE_MAX]) {
    for (size_t i = 0U; i < len; i++) {
        out_ids[i] = (uint32_t)raw[i];
    }
    size_t n = len;
    while (n >= 2U) {
        uint32_t best_rank = UINT32_MAX;
        uint32_t best_a = 0U;
        uint32_t best_b = 0U;
        for (size_t i = 0U; i + 1U < n; i++) {
            uint32_t rank = vocab_merge_lookup(v, out_ids[i], out_ids[i + 1U]);
            if (rank < best_rank) {
                best_rank = rank;
                best_a = out_ids[i];
                best_b = out_ids[i + 1U];
            }
        }
        if (best_rank == UINT32_MAX) {
            break;
        }
        size_t w = 0U;
        size_t i = 0U;
        while (i < n) {
            if (i + 1U < n && out_ids[i] == best_a && out_ids[i + 1U] == best_b) {
                out_ids[w++] = best_rank;
                i += 2U;
            } else {
                out_ids[w++] = out_ids[i];
                i += 1U;
            }
        }
        n = w;
    }
    return n;
}

typedef struct {
    uint32_t rank;
    uint32_t pos;
} BpeHeapNode;

static inline bool bpe_heap_less(BpeHeapNode a, BpeHeapNode b) {
    return (a.rank < b.rank) || (a.rank == b.rank && a.pos < b.pos);
}

static bool bpe_heap_push(BpeHeapNode **heap, size_t *len, size_t *cap, BpeHeapNode node) {
    if (*len == *cap) {
        if (*cap > SIZE_MAX / (2U * sizeof(BpeHeapNode))) {
            return false;
        }
        size_t next_cap = (*cap) * 2U;
        BpeHeapNode *next = (BpeHeapNode *)realloc(*heap, next_cap * sizeof(BpeHeapNode));
        if (!next) {
            return false;
        }
        *heap = next;
        *cap = next_cap;
    }
    BpeHeapNode *h = *heap;
    size_t idx = (*len)++;
    while (idx > 0U) {
        size_t parent = (idx - 1U) >> 1;
        if (!bpe_heap_less(node, h[parent])) {
            break;
        }
        h[idx] = h[parent];
        idx = parent;
    }
    h[idx] = node;
    return true;
}

static BpeHeapNode bpe_heap_pop(BpeHeapNode *h, size_t *len) {
    BpeHeapNode top = h[0];
    size_t n = --(*len);
    if (n > 0U) {
        BpeHeapNode last = h[n];
        size_t idx = 0U;
        for (;;) {
            size_t left = idx * 2U + 1U;
            if (left >= n) {
                break;
            }
            size_t right = left + 1U;
            size_t best = (right < n && bpe_heap_less(h[right], h[left])) ? right : left;
            if (!bpe_heap_less(h[best], last)) {
                break;
            }
            h[idx] = h[best];
            idx = best;
        }
        h[idx] = last;
    }
    return top;
}

static bool bpe_encode_piece_long(const Vocab *v, const uint8_t *raw, size_t len, IdVec *out) {
    if (len > (size_t)INT32_MAX) {
        return false;
    }
    uint32_t *vals = (uint32_t *)bpe_calloc_checked(len, sizeof(uint32_t));
    int32_t *prev = (int32_t *)bpe_calloc_checked(len, sizeof(int32_t));
    int32_t *nxt = (int32_t *)bpe_calloc_checked(len, sizeof(int32_t));
    uint8_t *alive = (uint8_t *)bpe_calloc_checked(len, sizeof(uint8_t));
    size_t heap_cap = (len <= SIZE_MAX / 4U) ? (len * 2U + 16U) : len;
    BpeHeapNode *heap = (BpeHeapNode *)bpe_calloc_checked(heap_cap, sizeof(BpeHeapNode));

    if (!vals || !prev || !nxt || !alive || !heap) {
        free(vals);
        free(prev);
        free(nxt);
        free(alive);
        free(heap);
        return false;
    }

    for (size_t i = 0U; i < len; i++) {
        vals[i] = (uint32_t)raw[i];
        prev[i] = (int32_t)i - 1;
        nxt[i] = (i + 1U < len) ? (int32_t)(i + 1U) : -1;
        alive[i] = 1U;
    }

    size_t heap_len = 0U;
    for (size_t i = 0U; i + 1U < len; i++) {
        uint32_t rank = vocab_merge_lookup(v, vals[i], vals[i + 1U]);
        if (rank != UINT32_MAX) {
            BpeHeapNode node = {.rank = rank, .pos = (uint32_t)i};
            if (!bpe_heap_push(&heap, &heap_len, &heap_cap, node)) {
                free(vals); free(prev); free(nxt); free(alive); free(heap);
                return false;
            }
        }
    }

    while (heap_len > 0U) {
        BpeHeapNode top = bpe_heap_pop(heap, &heap_len);
        uint32_t pos = top.pos;
        if (!alive[pos]) {
            continue;
        }
        int32_t r = nxt[pos];
        if (r < 0 || !alive[r]) {
            continue;
        }
        if (vocab_merge_lookup(v, vals[pos], vals[r]) != top.rank) {
            continue;
        }

        vals[pos] = top.rank;
        alive[r] = 0U;
        int32_t rr = nxt[r];
        nxt[pos] = rr;
        if (rr >= 0) {
            prev[rr] = (int32_t)pos;
        }

        int32_t l = prev[pos];
        if (l >= 0) {
            uint32_t lr = vocab_merge_lookup(v, vals[l], top.rank);
            if (lr != UINT32_MAX) {
                BpeHeapNode ln = {.rank = lr, .pos = (uint32_t)l};
                if (!bpe_heap_push(&heap, &heap_len, &heap_cap, ln)) {
                    free(vals); free(prev); free(nxt); free(alive); free(heap);
                    return false;
                }
            }
        }
        if (rr >= 0) {
            uint32_t rrank = vocab_merge_lookup(v, top.rank, vals[rr]);
            if (rrank != UINT32_MAX) {
                BpeHeapNode rn = {.rank = rrank, .pos = pos};
                if (!bpe_heap_push(&heap, &heap_len, &heap_cap, rn)) {
                    free(vals); free(prev); free(nxt); free(alive); free(heap);
                    return false;
                }
            }
        }
    }

    bool ok = true;
    int32_t cur = 0;
    while (cur >= 0) {
        uint32_t tok = vals[cur];
        if (!idvec_push_many(out, &tok, 1U)) {
            ok = false;
            break;
        }
        cur = nxt[cur];
    }

    free(vals);
    free(prev);
    free(nxt);
    free(alive);
    free(heap);
    return ok;
}

static bool bpe_emit_piece(const Vocab *v, BpePieceCache *cache,
                           const uint8_t *raw, size_t piece_len, IdVec *out) {
    if (piece_len == 0U) {
        return true;
    }
    if (piece_len == 1U) {
        uint32_t single = (uint32_t)raw[0];
        return idvec_push_many(out, &single, 1U);
    }
    if (piece_len <= BPE_SHORT_PIECE_MAX) {
        if (cache) {
            uint64_t h = bpe_fnv1a(raw, piece_len);
            BpeCacheEntry *slot = &cache->slots[(size_t)(h & BPE_CACHE_MASK)];
            if (slot->key_len == (uint8_t)piece_len && slot->tag == h &&
                memcmp(slot->key, raw, piece_len) == 0) {
                return idvec_push_many(out, slot->ids, (size_t)slot->n_ids);
            }
            size_t n_ids = bpe_encode_piece_short(v, raw, piece_len, slot->ids);
            slot->tag = h;
            slot->key_len = (uint8_t)piece_len;
            slot->n_ids = (uint8_t)n_ids;
            memcpy(slot->key, raw, piece_len);
            return idvec_push_many(out, slot->ids, n_ids);
        }
        uint32_t tmp_ids[BPE_SHORT_PIECE_MAX];
        size_t n_ids = bpe_encode_piece_short(v, raw, piece_len, tmp_ids);
        return idvec_push_many(out, tmp_ids, n_ids);
    }
    return bpe_encode_piece_long(v, raw, piece_len, out);
}

static inline bool bpe_is_fold_s(uint32_t cp) {
    /* Python `re` (?i:s) matches 'S' (0x53), 's' (0x73), and 'ſ' (0x017F) */
    return cp == 0x53U || cp == 0x73U || cp == 0x017FU;
}

static inline bool bpe_is_ascii_ci(uint32_t cp, char lower) {
    uint32_t lo = (uint32_t)(unsigned char)lower;
    uint32_t hi = lo - 32U;
    return cp == lo || cp == hi;
}

static bool decode_strict_utf8_to_cps(
    const uint8_t *utf8,
    size_t len,
    uint32_t **out_cps,
    uint8_t **out_cls,
    size_t **out_bstarts,
    size_t *out_n
) {
    /* A UTF-8 buffer of length `len` decodes to at most `len` codepoints. */
    uint32_t *cps = (uint32_t *)bpe_calloc_checked(len > 0U ? len : 1U, sizeof(uint32_t));
    uint8_t *cls = (uint8_t *)bpe_calloc_checked(len > 0U ? len : 1U, sizeof(uint8_t));
    size_t *bstarts = (size_t *)bpe_calloc_checked(len + 1U, sizeof(size_t));
    if (!cps || !cls || !bstarts) {
        free(cps);
        free(cls);
        free(bstarts);
        return false;
    }

    size_t i = 0U;
    size_t n = 0U;
    while (i < len) {
        bstarts[n] = i;
        uint8_t b0 = utf8[i];
        uint32_t cp = 0U;
        if (b0 < 0x80U) {
            cp = (uint32_t)b0;
            i += 1U;
        } else if (b0 >= 0xC2U && b0 <= 0xDFU) {
            if (i + 1U >= len || (utf8[i + 1U] & 0xC0U) != 0x80U) {
                free(cps); free(cls); free(bstarts);
                return false;
            }
            cp = (((uint32_t)b0 & 0x1FU) << 6) | ((uint32_t)utf8[i + 1U] & 0x3FU);
            i += 2U;
        } else if (b0 >= 0xE0U && b0 <= 0xEFU) {
            uint8_t lo = (b0 == 0xE0U) ? 0xA0U : 0x80U;
            uint8_t hi = (b0 == 0xEDU) ? 0x9FU : 0xBFU;
            if (i + 2U >= len || utf8[i + 1U] < lo || utf8[i + 1U] > hi ||
                (utf8[i + 2U] & 0xC0U) != 0x80U) {
                free(cps); free(cls); free(bstarts);
                return false;
            }
            cp = (((uint32_t)b0 & 0x0FU) << 12) |
                 (((uint32_t)utf8[i + 1U] & 0x3FU) << 6) |
                 ((uint32_t)utf8[i + 2U] & 0x3FU);
            i += 3U;
        } else if (b0 >= 0xF0U && b0 <= 0xF4U) {
            uint8_t lo = (b0 == 0xF0U) ? 0x90U : 0x80U;
            uint8_t hi = (b0 == 0xF4U) ? 0x8FU : 0xBFU;
            if (i + 3U >= len || utf8[i + 1U] < lo || utf8[i + 1U] > hi ||
                (utf8[i + 2U] & 0xC0U) != 0x80U || (utf8[i + 3U] & 0xC0U) != 0x80U) {
                free(cps); free(cls); free(bstarts);
                return false;
            }
            cp = (((uint32_t)b0 & 0x07U) << 18) |
                 (((uint32_t)utf8[i + 1U] & 0x3FU) << 12) |
                 (((uint32_t)utf8[i + 2U] & 0x3FU) << 6) |
                 ((uint32_t)utf8[i + 3U] & 0x3FU);
            i += 4U;
        } else {
            free(cps); free(cls); free(bstarts);
            return false;
        }
        cps[n] = cp;
        cls[n] = (uint8_t)xlm_unicode_class(cp);
        n++;
    }
    bstarts[n] = len;

    *out_cps = cps;
    *out_cls = cls;
    *out_bstarts = bstarts;
    *out_n = n;
    return true;
}

static bool bpe_encode_utf8(
    const Vocab *v,
    BpePieceCache *cache,
    const uint8_t *utf8,
    size_t utf8_len,
    size_t max_out_tokens,
    bool *out_limit_exceeded,
    bool *out_bad_utf8,
    uint32_t **out_ids,
    size_t *out_len
) {
    if (out_limit_exceeded) *out_limit_exceeded = false;
    if (out_bad_utf8) *out_bad_utf8 = false;
    *out_ids = NULL;
    *out_len = 0U;

    if (!v || !v->loaded || !v->has_merges || v->vocab_size < 256U) {
        return false;
    }

    if (utf8_len == 0U) {
        uint32_t *empty = (uint32_t *)calloc(1U, sizeof(uint32_t));
        if (!empty) {
            return false;
        }
        *out_ids = empty;
        *out_len = 0U;
        return true;
    }

    uint32_t *cps = NULL;
    uint8_t *cls = NULL;
    size_t *bstarts = NULL;
    size_t n = 0U;
    if (!decode_strict_utf8_to_cps(utf8, utf8_len, &cps, &cls, &bstarts, &n)) {
        if (out_bad_utf8) *out_bad_utf8 = true;
        return false;
    }

    if (v->n_merges == 0U) {
        free(cps);
        free(cls);
        free(bstarts);
        if (max_out_tokens > 0U && utf8_len > max_out_tokens) {
            if (out_limit_exceeded) *out_limit_exceeded = true;
            return false;
        }
        uint32_t *raw_ids = (uint32_t *)bpe_calloc_checked(utf8_len, sizeof(uint32_t));
        if (!raw_ids) {
            return false;
        }
        for (size_t k = 0U; k < utf8_len; k++) {
            raw_ids[k] = (uint32_t)utf8[k];
        }
        *out_ids = raw_ids;
        *out_len = utf8_len;
        return true;
    }

    BpePieceCache *active_cache = cache;
    BpePieceCache *owned_cache = NULL;
    if (!active_cache && utf8_len >= 64U) {
        owned_cache = (BpePieceCache *)calloc(1U, sizeof(BpePieceCache));
        active_cache = owned_cache; /* safe even if NULL; bpe_emit_piece handles NULL cache */
    }

    IdVec vec = {.data = NULL, .len = 0U, .cap = 0U, .max_tokens = max_out_tokens, .limit_exceeded = false};
    bool ok = true;
    size_t i = 0U;

    while (i < n) {
        uint32_t cp = cps[i];
        size_t next_i = 0U;

        /* Branch 1: (?i:'s|'t|'re|'ve|'m|'ll|'d) */
        if (cp == 0x27U && i + 1U < n) {
            uint32_t c1 = cps[i + 1U];
            if (bpe_is_fold_s(c1) || bpe_is_ascii_ci(c1, 't') ||
                bpe_is_ascii_ci(c1, 'm') || bpe_is_ascii_ci(c1, 'd')) {
                next_i = i + 2U;
            } else if (i + 2U < n) {
                uint32_t c2 = cps[i + 2U];
                if ((bpe_is_ascii_ci(c1, 'r') && bpe_is_ascii_ci(c2, 'e')) ||
                    (bpe_is_ascii_ci(c1, 'v') && bpe_is_ascii_ci(c2, 'e')) ||
                    (bpe_is_ascii_ci(c1, 'l') && bpe_is_ascii_ci(c2, 'l'))) {
                    next_i = i + 3U;
                }
            }
        }

        if (next_i == 0U) {
            uint8_t c0 = cls[i];
            /* Branch 2:  ?[^\W\d_]+ */
            if (c0 == XLM_UCLS_LETTER ||
                (cp == 0x20U && i + 1U < n && cls[i + 1U] == XLM_UCLS_LETTER)) {
                size_t j = (cp == 0x20U) ? (i + 2U) : (i + 1U);
                while (j < n && cls[j] == XLM_UCLS_LETTER) {
                    j++;
                }
                next_i = j;
            } else if (c0 == XLM_UCLS_DIGIT) {
                /* Branch 3: \d */
                next_i = i + 1U;
            } else if (c0 == XLM_UCLS_PUNCT ||
                       (cp == 0x20U && i + 1U < n && cls[i + 1U] == XLM_UCLS_PUNCT)) {
                /* Branch 4:  ?(?:[^\s\w]|_)+ */
                size_t j = (cp == 0x20U) ? (i + 2U) : (i + 1U);
                while (j < n && cls[j] == XLM_UCLS_PUNCT) {
                    j++;
                }
                next_i = j;
            } else if (c0 == XLM_UCLS_NEWLINE) {
                /* Branch 5: [\r\n]+ */
                size_t j = i + 1U;
                while (j < n && cls[j] == XLM_UCLS_NEWLINE) {
                    j++;
                }
                next_i = j;
            } else {
                /* Branches 6 & 7: [^\S\r\n]+(?=[ ][^\s\d]) | [^\S\r\n]+ */
                size_t j = i + 1U;
                while (j < n && cls[j] == XLM_UCLS_HSPACE) {
                    j++;
                }
                if (j - i >= 2U && cps[j - 1U] == 0x20U && j < n &&
                    (cls[j] == XLM_UCLS_LETTER || cls[j] == XLM_UCLS_PUNCT)) {
                    next_i = j - 1U;
                } else {
                    next_i = j;
                }
            }
        }

        size_t b0 = bstarts[i];
        size_t b1 = bstarts[next_i];
        if (!bpe_emit_piece(v, active_cache, utf8 + b0, b1 - b0, &vec)) {
            ok = false;
            break;
        }
        i = next_i;
    }

    free(owned_cache);
    free(cps);
    free(cls);
    free(bstarts);

    if (!ok) {
        if (vec.limit_exceeded && out_limit_exceeded) {
            *out_limit_exceeded = true;
        }
        free(vec.data);
        return false;
    }

    if (!vec.data) {
        vec.data = (uint32_t *)calloc(1U, sizeof(uint32_t));
        if (!vec.data) {
            return false;
        }
    }
    *out_ids = vec.data;
    *out_len = vec.len;
    return true;
}

#endif /* XLM_BPE_ENCODE_H */

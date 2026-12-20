/*
 * sha256.h - Portable C11 FIPS 180-4 SHA-256 implementation for runtime/xlm.c
 */

#ifndef XLM_SHA256_H
#define XLM_SHA256_H

#include "platform.h"

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

typedef struct {
    uint32_t state[8];
    uint64_t total_bytes;
    uint8_t buf[64];
    size_t buf_len;
    bool overflow;
} Sha256Ctx;

static const uint32_t SHA256_K[64] = {
    0x428a2f98U, 0x71374491U, 0xb5c0fbcfU, 0xe9b5dba5U,
    0x3956c25bU, 0x59f111f1U, 0x923f82a4U, 0xab1c5ed5U,
    0xd807aa98U, 0x12835b01U, 0x243185beU, 0x550c7dc3U,
    0x72be5d74U, 0x80deb1feU, 0x9bdc06a7U, 0xc19bf174U,
    0xe49b69c1U, 0xefbe4786U, 0x0fc19dc6U, 0x240ca1ccU,
    0x2de92c6fU, 0x4a7484aaU, 0x5cb0a9dcU, 0x76f988daU,
    0x983e5152U, 0xa831c66dU, 0xb00327c8U, 0xbf597fc7U,
    0xc6e00bf3U, 0xd5a79147U, 0x06ca6351U, 0x14292967U,
    0x27b70a85U, 0x2e1b2138U, 0x4d2c6dfcU, 0x53380d13U,
    0x650a7354U, 0x766a0abbU, 0x81c2c92eU, 0x92722c85U,
    0xa2bfe8a1U, 0xa81a664bU, 0xc24b8b70U, 0xc76c51a3U,
    0xd192e819U, 0xd6990624U, 0xf40e3585U, 0x106aa070U,
    0x19a4c116U, 0x1e376c08U, 0x2748774cU, 0x34b0bcb5U,
    0x391c0cb3U, 0x4ed8aa4aU, 0x5b9cca4fU, 0x682e6ff3U,
    0x748f82eeU, 0x78a5636fU, 0x84c87814U, 0x8cc70208U,
    0x90befffaU, 0xa4506cebU, 0xbef9a3f7U, 0xc67178f2U
};

/* Shift amount n is strictly in [1, 31], avoiding C11 shift-by-32 UB. */
static inline uint32_t sha256_rotr(uint32_t x, uint32_t n) {
    return (x >> n) | (x << (32U - n));
}

static void sha256_transform(uint32_t state[8], const uint8_t block[64]) {
    uint32_t w[64];
    for (uint32_t i = 0U; i < 16U; i++) {
        size_t j = (size_t)i * 4U;
        w[i] = ((uint32_t)block[j] << 24) |
               ((uint32_t)block[j + 1U] << 16) |
               ((uint32_t)block[j + 2U] << 8) |
               ((uint32_t)block[j + 3U]);
    }
    for (uint32_t i = 16U; i < 64U; i++) {
        uint32_t s0 = sha256_rotr(w[i - 15U], 7U) ^ sha256_rotr(w[i - 15U], 18U) ^ (w[i - 15U] >> 3);
        uint32_t s1 = sha256_rotr(w[i - 2U], 17U) ^ sha256_rotr(w[i - 2U], 19U) ^ (w[i - 2U] >> 10);
        w[i] = w[i - 16U] + s0 + w[i - 7U] + s1;
    }

    uint32_t a = state[0];
    uint32_t b = state[1];
    uint32_t c = state[2];
    uint32_t d = state[3];
    uint32_t e = state[4];
    uint32_t f = state[5];
    uint32_t g = state[6];
    uint32_t h = state[7];

    for (uint32_t i = 0U; i < 64U; i++) {
        uint32_t S1 = sha256_rotr(e, 6U) ^ sha256_rotr(e, 11U) ^ sha256_rotr(e, 25U);
        uint32_t ch = (e & f) ^ ((~e) & g);
        uint32_t temp1 = h + S1 + ch + SHA256_K[i] + w[i];
        uint32_t S0 = sha256_rotr(a, 2U) ^ sha256_rotr(a, 13U) ^ sha256_rotr(a, 22U);
        uint32_t maj = (a & b) ^ (a & c) ^ (b & c);
        uint32_t temp2 = S0 + maj;

        h = g;
        g = f;
        f = e;
        e = d + temp1;
        d = c;
        c = b;
        b = a;
        a = temp1 + temp2;
    }

    state[0] += a;
    state[1] += b;
    state[2] += c;
    state[3] += d;
    state[4] += e;
    state[5] += f;
    state[6] += g;
    state[7] += h;
}

static void sha256_init(Sha256Ctx *ctx) {
    ctx->state[0] = 0x6a09e667U;
    ctx->state[1] = 0xbb67ae85U;
    ctx->state[2] = 0x3c6ef372U;
    ctx->state[3] = 0xa54ff53aU;
    ctx->state[4] = 0x510e527fU;
    ctx->state[5] = 0x9b05688cU;
    ctx->state[6] = 0x1f83d9abU;
    ctx->state[7] = 0x5be0cd19U;
    ctx->total_bytes = 0U;
    ctx->buf_len = 0U;
    ctx->overflow = false;
}

static void sha256_update(Sha256Ctx *ctx, const uint8_t *data, size_t len) {
    if (len == 0U) {
        return;
    }
    if ((uint64_t)len > (UINT64_MAX >> 3) - ctx->total_bytes) {
        ctx->overflow = true;
    }
    ctx->total_bytes += (uint64_t)len;
    size_t off = 0U;

    if (ctx->buf_len > 0U) {
        size_t take = 64U - ctx->buf_len;
        if (take > len) {
            take = len;
        }
        memcpy(ctx->buf + ctx->buf_len, data, take);
        ctx->buf_len += take;
        off += take;
        if (ctx->buf_len == 64U) {
            sha256_transform(ctx->state, ctx->buf);
            ctx->buf_len = 0U;
        }
    }

    while (len - off >= 64U) {
        sha256_transform(ctx->state, data + off);
        off += 64U;
    }

    if (off < len) {
        size_t rem = len - off;
        memcpy(ctx->buf, data + off, rem);
        ctx->buf_len = rem;
    }
}

static void sha256_final(Sha256Ctx *ctx, uint8_t out[32]) {
    uint64_t bit_len = ctx->total_bytes * 8U;
    ctx->buf[ctx->buf_len++] = 0x80U;

    if (ctx->buf_len > 56U) {
        while (ctx->buf_len < 64U) {
            ctx->buf[ctx->buf_len++] = 0x00U;
        }
        sha256_transform(ctx->state, ctx->buf);
        ctx->buf_len = 0U;
    }
    while (ctx->buf_len < 56U) {
        ctx->buf[ctx->buf_len++] = 0x00U;
    }

    for (int i = 0; i < 8; i++) {
        ctx->buf[56 + i] = (uint8_t)(bit_len >> (56 - i * 8));
    }
    sha256_transform(ctx->state, ctx->buf);

    for (uint32_t i = 0U; i < 8U; i++) {
        out[i * 4U + 0U] = (uint8_t)(ctx->state[i] >> 24);
        out[i * 4U + 1U] = (uint8_t)(ctx->state[i] >> 16);
        out[i * 4U + 2U] = (uint8_t)(ctx->state[i] >> 8);
        out[i * 4U + 3U] = (uint8_t)(ctx->state[i]);
    }
}

static void sha256_bytes(const uint8_t *data, size_t len, uint8_t out[32]) {
    Sha256Ctx ctx;
    sha256_init(&ctx);
    sha256_update(&ctx, data, len);
    sha256_final(&ctx, out);
}

static bool sha256_file(const XlmFile *f, uint64_t expected_size, uint8_t out[32]) {
    if (!f || expected_size > (UINT64_MAX >> 3)) {
        return false;
    }
    Sha256Ctx ctx;
    sha256_init(&ctx);
    uint8_t chunk[65536];
    uint64_t pos = 0U;
    while (pos < expected_size) {
        uint64_t rem = expected_size - pos;
        size_t want = (rem > sizeof(chunk)) ? sizeof(chunk) : (size_t)rem;
        size_t got = 0U;
        if (!xlm_file_pread_some(f, chunk, want, pos, &got) || got == 0U) {
            return false; /* I/O error or unexpected EOF (concurrent truncation) */
        }
        sha256_update(&ctx, chunk, got);
        pos += (uint64_t)got;
    }
    /* Verify file did not grow past expected_size while hashing */
    uint8_t probe = 0U;
    size_t extra = 0U;
    if (!xlm_file_pread_some(f, &probe, 1U, expected_size, &extra) || extra != 0U || ctx.overflow) {
        return false;
    }
    sha256_final(&ctx, out);
    return true;
}

static int hex_nibble_val(char c) {
    if (c >= '0' && c <= '9') return (int)(c - '0');
    if (c >= 'a' && c <= 'f') return 10 + (int)(c - 'a');
    if (c >= 'A' && c <= 'F') return 10 + (int)(c - 'A');
    return -1;
}

static bool parse_sha256_hex(const char *s, uint8_t out[32]) {
    if (!s || strlen(s) != 64U) {
        return false;
    }
    for (size_t i = 0U; i < 32U; i++) {
        int hi = hex_nibble_val(s[i * 2U]);
        int lo = hex_nibble_val(s[i * 2U + 1U]);
        if (hi < 0 || lo < 0) {
            return false;
        }
        out[i] = (uint8_t)((hi << 4) | lo);
    }
    return true;
}

static bool sha256_is_zero(const uint8_t d[32]) {
    uint32_t acc = 0U;
    for (size_t i = 0U; i < 32U; i++) {
        acc |= (uint32_t)d[i];
    }
    return acc == 0U;
}

static bool sha256_equal_ct(const uint8_t a[32], const uint8_t b[32]) {
    uint32_t diff = 0U;
    for (size_t i = 0U; i < 32U; i++) {
        diff |= (uint32_t)(a[i] ^ b[i]);
    }
    return diff == 0U;
}

#endif /* XLM_SHA256_H */

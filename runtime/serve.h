/*
 * serve.h - Local HTTP/1.1 chat server for xlm --serve (Contract W8, D48-D51)
 */

#ifndef XLM_SERVE_H
#define XLM_SERVE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define XLM_SERVE_DEFAULT_MAX_NEW 384U
#define XLM_SERVE_MAX_NEW_LIMIT   768U
#define XLM_SERVE_CONTEXT_CAP     1024U

typedef struct {
    uint16_t port;
    uint32_t max_new;
    uint32_t max_seq;
    float temp;
    float top_p;
    uint64_t seed;
    bool open_browser;

    uint32_t user_id;
    uint32_t assistant_id;
    uint32_t eos_id;
    uint32_t calc_id;
    uint32_t result_id;
    uint32_t end_calc_id;
    uint32_t calc_max_calls;
} XlmServeConfig;

typedef struct {
    void *ctx;
    bool (*encode_utf8)(
        void *ctx,
        const uint8_t *utf8,
        size_t len,
        uint32_t **out_ids,
        size_t *out_len,
        bool *out_bad_utf8
    );
    bool (*has_non_ws_utf8)(const uint8_t *utf8, size_t len);
    void (*calc_eval_fn)(const char *expr, size_t len, char *out, size_t outsz);
    bool (*token_bytes)(
        void *ctx,
        uint32_t tok_id,
        const uint8_t **out_ptr,
        uint32_t *out_len
    );
    bool (*calc_tool)(
        void *ctx,
        const uint32_t *gen_ids,
        size_t n_gen,
        uint32_t **out_ids,
        size_t *out_len,
        char *out_expr,
        size_t expr_sz,
        char *out_res,
        size_t res_sz
    );
    void (*forward_fn)(void *ctx, uint32_t tok_id, uint32_t pos, bool compute_logits);
    uint32_t (*sample_fn)(void *ctx, float temp, float top_p, uint64_t *rng_state);
    double (*now_fn)(void);
} XlmServeOps;

/* Run the localhost HTTP/1.1 server (blocks until SIGINT/SIGTERM or fatal error). */
int xlm_serve_run(const XlmServeConfig *cfg, const XlmServeOps *ops);

/* Standalone CLI mode: parse chat JSON file and print prompt IDs + dropped exchanges. */
int xlm_serve_prompt_ids_cli(const XlmServeConfig *cfg, const XlmServeOps *ops, const char *json_path);

/* Standalone ASan/UBSan fuzz harnesses for the exact HTTP and JSON parsers. */
int xlm_serve_fuzz_http_file(const char *path, uint16_t port);
int xlm_serve_fuzz_json_file(const char *path, bool (*has_non_ws_utf8)(const uint8_t *, size_t));

#endif /* XLM_SERVE_H */

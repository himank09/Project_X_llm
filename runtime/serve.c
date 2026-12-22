/*
 * serve.c - Localhost HTTP/1.1 server, strict JSON parser, multi-turn prompt
 * builder, and SSE token streamer for xlm --serve (Contract W8, D48-D51).
 */

#ifdef _WIN32

#ifndef _CRT_SECURE_NO_WARNINGS
#define _CRT_SECURE_NO_WARNINGS
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0601
#endif

#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <bcrypt.h>
#include <shellapi.h>
#include <sddl.h>

#pragma comment(lib, "ws2_32.lib")
#pragma comment(lib, "bcrypt.lib")
#pragma comment(lib, "shell32.lib")
#pragma comment(lib, "advapi32.lib")

#else /* POSIX */

#if defined(__APPLE__) && !defined(_DARWIN_C_SOURCE)
#define _DARWIN_C_SOURCE
#endif
#ifndef _POSIX_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#endif

#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <signal.h>
#include <spawn.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <sys/types.h>
#include <unistd.h>

#ifdef __linux__
#include <sys/random.h>
#endif

extern char **environ;

#endif /* _WIN32 */

#include <ctype.h>
#include <inttypes.h>
#include <limits.h>
#include <math.h>
#include <signal.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "serve.h"
#include "web_assets.h"

/* Protocol and parser hard limits (Contract W8) */
#define SERVE_MAX_REQ_LINE        8192U
#define SERVE_MAX_HEADERS_BYTES   16384U
#define SERVE_MAX_HEADER_COUNT    64U
#define SERVE_MAX_BODY_BYTES      65536U
#define SERVE_READ_TIMEOUT_MS     10000
#define SERVE_WRITE_TIMEOUT_MS    10000
#define SERVE_READ_TIMEOUT_SEC    10.0

#define SERVE_JSON_MAX_DEPTH      8U
#define SERVE_MAX_MESSAGES        32U
#define SERVE_MAX_CONTENT_BYTES   16384U
#define SERVE_MAX_ASST_PIECES     256U

#define SERVE_SEC_HEADERS \
    "Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'\r\n" \
    "X-Content-Type-Options: nosniff\r\n" \
    "X-Frame-Options: DENY\r\n" \
    "Referrer-Policy: no-referrer\r\n" \
    "Cache-Control: no-store\r\n" \
    "Connection: close\r\n"

#ifdef _WIN32
typedef SOCKET ServeSock;
#define SERVE_INVALID_SOCK INVALID_SOCKET
#else
typedef int ServeSock;
#define SERVE_INVALID_SOCK (-1)
#endif

static volatile sig_atomic_t g_serve_stop = 0;

static void serve_sig_handler(int sig) {
    (void)sig;
    g_serve_stop = 1;
}

/* -------------------------------------------------------------------------
 * Small portable helpers: CSPRNG, constant-time compare, strict UTF-8
 * ------------------------------------------------------------------------- */

static bool serve_csprng_bytes(uint8_t *out, size_t len) {
    if (!out || len == 0U) {
        return false;
    }
#ifdef _WIN32
    NTSTATUS st = BCryptGenRandom(NULL, out, (ULONG)len, BCRYPT_USE_SYSTEM_PREFERRED_RNG);
    return st == 0;
#elif defined(__linux__)
    size_t got = 0U;
    while (got < len) {
        ssize_t n = getrandom(out + got, len - got, 0U);
        if (n < 0) {
            if (errno == EINTR) {
                continue;
            }
            return false;
        }
        if (n == 0) {
            return false;
        }
        got += (size_t)n;
    }
    return true;
#elif defined(__APPLE__) || defined(__FreeBSD__) || defined(__OpenBSD__) || defined(__NetBSD__)
    arc4random_buf(out, len);
    return true;
#else
    return false;
#endif
}

static void serve_hex_encode(const uint8_t *src, size_t len, char *dst) {
    static const char HEX[17] = "0123456789abcdef";
    for (size_t i = 0U; i < len; i++) {
        dst[i * 2U] = HEX[(src[i] >> 4) & 0x0FU];
        dst[i * 2U + 1U] = HEX[src[i] & 0x0FU];
    }
    dst[len * 2U] = '\0';
}

static bool serve_ct_token_equal(const char *got, size_t got_len, const char expected[64]) {
    volatile uint8_t diff = (got_len == 64U) ? 0U : 1U;
    for (size_t i = 0U; i < 64U; i++) {
        uint8_t a = (got && i < got_len) ? (uint8_t)got[i] : 0U;
        uint8_t b = (uint8_t)expected[i];
        diff |= (uint8_t)(a ^ b);
    }
    return diff == 0U;
}

static bool serve_ascii_ieq_n(const char *a, size_t alen, const char *b, size_t blen) {
    if (alen != blen) {
        return false;
    }
    for (size_t i = 0U; i < alen; i++) {
        unsigned char ca = (unsigned char)a[i];
        unsigned char cb = (unsigned char)b[i];
        if (ca >= 'A' && ca <= 'Z') ca = (unsigned char)(ca - 'A' + 'a');
        if (cb >= 'A' && cb <= 'Z') cb = (unsigned char)(cb - 'A' + 'a');
        if (ca != cb) {
            return false;
        }
    }
    return true;
}

static bool serve_is_valid_utf8_no_nul(const uint8_t *s, size_t len) {
    size_t i = 0U;
    while (i < len) {
        uint8_t b0 = s[i];
        if (b0 == 0x00U) {
            return false;
        }
        if (b0 < 0x80U) {
            i += 1U;
        } else if (b0 >= 0xC2U && b0 <= 0xDFU) {
            if (i + 1U >= len || (s[i + 1U] & 0xC0U) != 0x80U) {
                return false;
            }
            i += 2U;
        } else if (b0 >= 0xE0U && b0 <= 0xEFU) {
            uint8_t lo = (b0 == 0xE0U) ? 0xA0U : 0x80U;
            uint8_t hi = (b0 == 0xEDU) ? 0x9FU : 0xBFU;
            if (i + 2U >= len || s[i + 1U] < lo || s[i + 1U] > hi ||
                (s[i + 2U] & 0xC0U) != 0x80U) {
                return false;
            }
            i += 3U;
        } else if (b0 >= 0xF0U && b0 <= 0xF4U) {
            uint8_t lo = (b0 == 0xF0U) ? 0x90U : 0x80U;
            uint8_t hi = (b0 == 0xF4U) ? 0x8FU : 0xBFU;
            if (i + 3U >= len || s[i + 1U] < lo || s[i + 1U] > hi ||
                (s[i + 2U] & 0xC0U) != 0x80U || (s[i + 3U] & 0xC0U) != 0x80U) {
                return false;
            }
            i += 4U;
        } else {
            return false;
        }
    }
    return true;
}

static bool serve_default_has_non_ws(const uint8_t *s, size_t len) {
    for (size_t i = 0U; i < len; i++) {
        uint8_t c = s[i];
        if (c != ' ' && c != '\t' && c != '\n' && c != '\r' && c != '\v' && c != '\f') {
            return true;
        }
    }
    return false;
}

/* -------------------------------------------------------------------------
 * Socket portability helpers
 * ------------------------------------------------------------------------- */

static void serve_sock_close(ServeSock fd) {
    if (fd == SERVE_INVALID_SOCK) {
        return;
    }
#ifdef _WIN32
    closesocket(fd);
#else
    close(fd);
#endif
}

static void serve_sock_set_timeouts(ServeSock fd) {
#ifdef _WIN32
    DWORD rto = (DWORD)SERVE_READ_TIMEOUT_MS;
    DWORD sto = (DWORD)SERVE_WRITE_TIMEOUT_MS;
    (void)setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, (const char *)&rto, (int)sizeof(rto));
    (void)setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, (const char *)&sto, (int)sizeof(sto));
#else
    struct timeval tv;
    tv.tv_sec = SERVE_READ_TIMEOUT_MS / 1000;
    tv.tv_usec = (SERVE_READ_TIMEOUT_MS % 1000) * 1000;
    (void)setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, (socklen_t)sizeof(tv));
    tv.tv_sec = SERVE_WRITE_TIMEOUT_MS / 1000;
    tv.tv_usec = (SERVE_WRITE_TIMEOUT_MS % 1000) * 1000;
    (void)setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, (socklen_t)sizeof(tv));
#ifdef SO_NOSIGPIPE
    int one = 1;
    (void)setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &one, (socklen_t)sizeof(one));
#endif
#endif
    int nodelay = 1;
    (void)setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, (const char *)&nodelay, (int)sizeof(nodelay));
}

static bool serve_send_all(ServeSock fd, const uint8_t *buf, size_t len) {
    size_t sent = 0U;
    while (sent < len) {
        size_t rem = len - sent;
#ifdef _WIN32
        int chunk = (rem > (size_t)INT_MAX) ? INT_MAX : (int)rem;
        int n = send(fd, (const char *)(buf + sent), chunk, 0);
        if (n <= 0) {
            return false;
        }
        sent += (size_t)n;
#else
        int flags = 0;
#ifdef MSG_NOSIGNAL
        flags = MSG_NOSIGNAL;
#endif
        ssize_t n = send(fd, buf + sent, rem, flags);
        if (n < 0) {
            if (errno == EINTR) {
                if (g_serve_stop) {
                    return false;
                }
                continue;
            }
            return false;
        }
        if (n == 0) {
            return false;
        }
        sent += (size_t)n;
#endif
    }
    return true;
}

/* Non-blocking check whether the client has already closed/reset the connection. */
static bool serve_client_disconnected(ServeSock fd) {
#ifdef _WIN32
    WSAPOLLFD pfd;
    pfd.fd = fd;
    pfd.events = 0;
    pfd.revents = 0;
    int pr = WSAPoll(&pfd, 1U, 0);
    if (pr < 0) {
        return true;
    }
    return (pr > 0) && ((pfd.revents & (POLLERR | POLLNVAL)) != 0);
#else
    struct pollfd pfd;
    pfd.fd = fd;
    pfd.events = 0;
    pfd.revents = 0;
    int pr = poll(&pfd, 1, 0);
    if (pr < 0) {
        return errno != EINTR;
    }
    return (pr > 0) && ((pfd.revents & (POLLERR | POLLNVAL)) != 0);
#endif
}

/* Wait for socket readability up to remaining milliseconds (0 = timed out, -1 = error, 1 = ready). */
static int serve_wait_readable(ServeSock fd, int timeout_ms) {
    if (timeout_ms <= 0) {
        return 0;
    }
#ifdef _WIN32
    WSAPOLLFD pfd;
    pfd.fd = fd;
    pfd.events = POLLRDNORM;
    pfd.revents = 0;
    int pr = WSAPoll(&pfd, 1U, timeout_ms);
    if (pr < 0) return -1;
    if (pr == 0) return 0;
    return 1;
#else
    struct pollfd pfd;
    pfd.fd = fd;
    pfd.events = POLLIN;
    pfd.revents = 0;
    int pr = poll(&pfd, 1, timeout_ms);
    if (pr < 0) {
        if (errno == EINTR) {
            return g_serve_stop ? -1 : 0;
        }
        return -1;
    }
    if (pr == 0) return 0;
    return 1;
#endif
}

static void serve_sock_graceful_close(ServeSock fd, double (*now_fn)(void)) {
    if (fd == SERVE_INVALID_SOCK) {
        return;
    }
#ifdef _WIN32
    (void)shutdown(fd, SD_SEND);
#else
    (void)shutdown(fd, SHUT_WR);
#endif
    /* Drain unread request bytes briefly (RFC 7230 §6.6) so early 413/414/431
     * responses finish cleanly with FIN instead of TCP RST. */
    double deadline = now_fn ? (now_fn() + 0.15) : 0.0;
    size_t drained = 0U;
    uint8_t sink[4096];
    while (drained < 262144U) {
        int wait_ms = 50;
        if (now_fn) {
            double rem = deadline - now_fn();
            if (rem <= 0.0) break;
            wait_ms = (int)(rem * 1000.0);
            if (wait_ms < 1) wait_ms = 1;
        }
        if (serve_wait_readable(fd, wait_ms) <= 0) {
            break;
        }
#ifdef _WIN32
        int n = recv(fd, (char *)sink, (int)sizeof(sink), 0);
#else
        ssize_t n = recv(fd, sink, sizeof(sink), 0);
#endif
        if (n <= 0) {
            break;
        }
        drained += (size_t)n;
    }
    serve_sock_close(fd);
}

/* -------------------------------------------------------------------------
 * Secure --open launch file (owner-only permissions, fixed argv, auto-delete)
 * ------------------------------------------------------------------------- */

typedef struct {
    bool active;
#ifdef _WIN32
    wchar_t path_w[MAX_PATH + 128];
#else
    char path[1024];
#endif
} ServeLaunchFile;

static void serve_launch_file_delete(ServeLaunchFile *lf) {
    if (!lf || !lf->active) {
        return;
    }
#ifdef _WIN32
    (void)DeleteFileW(lf->path_w);
    lf->path_w[0] = L'\0';
#else
    (void)unlink(lf->path);
    lf->path[0] = '\0';
#endif
    lf->active = false;
}

static bool serve_launch_browser(uint16_t port, const char token[64], ServeLaunchFile *lf) {
    memset(lf, 0, sizeof(*lf));
    uint8_t rnd[16];
    if (!serve_csprng_bytes(rnd, sizeof(rnd))) {
        return false;
    }
    char rnd_hex[33];
    serve_hex_encode(rnd, sizeof(rnd), rnd_hex);

    char html[512];
    int hlen = snprintf(
        html, sizeof(html),
        "<!DOCTYPE html>\n"
        "<html><head><meta charset=\"utf-8\">"
        "<meta http-equiv=\"refresh\" content=\"0;url=http://127.0.0.1:%u/#t=%s\">"
        "<title>Opening Vyom</title></head>"
        "<body><p>Opening Vyom... <a href=\"http://127.0.0.1:%u/#t=%s\">Continue</a></p></body></html>\n",
        (unsigned)port, token, (unsigned)port, token
    );
    if (hlen <= 0 || (size_t)hlen >= sizeof(html)) {
        return false;
    }

#ifdef _WIN32
    wchar_t tmp_dir[MAX_PATH + 1];
    DWORD tlen = GetTempPathW(MAX_PATH, tmp_dir);
    if (tlen == 0U || tlen >= MAX_PATH) {
        return false;
    }
    wchar_t wprefix[] = L"vyom-launch-";
    wchar_t wsuffix[] = L".html";
    size_t pos = 0U;
    for (DWORD i = 0U; i < tlen && pos + 1U < MAX_PATH + 128U; i++) {
        lf->path_w[pos++] = tmp_dir[i];
    }
    for (size_t i = 0U; wprefix[i] != L'\0' && pos + 1U < MAX_PATH + 128U; i++) {
        lf->path_w[pos++] = wprefix[i];
    }
    for (size_t i = 0U; rnd_hex[i] != '\0' && pos + 1U < MAX_PATH + 128U; i++) {
        lf->path_w[pos++] = (wchar_t)(unsigned char)rnd_hex[i];
    }
    for (size_t i = 0U; wsuffix[i] != L'\0' && pos + 1U < MAX_PATH + 128U; i++) {
        lf->path_w[pos++] = wsuffix[i];
    }
    if (pos >= MAX_PATH + 127U) {
        return false;
    }
    lf->path_w[pos] = L'\0';
    /* Create with owner-only DACL (S-1-3-0 / current user) via SDDL. */
    SECURITY_ATTRIBUTES sa;
    memset(&sa, 0, sizeof(sa));
    sa.nLength = sizeof(sa);
    PSECURITY_DESCRIPTOR sd = NULL;
    if (ConvertStringSecurityDescriptorToSecurityDescriptorW(
            L"D:P(A;;FA;;;OW)", SDDL_REVISION_1, &sd, NULL)) {
        sa.lpSecurityDescriptor = sd;
    }
    HANDLE h = CreateFileW(
        lf->path_w,
        GENERIC_WRITE,
        0U,
        sd ? &sa : NULL,
        CREATE_NEW,
        FILE_ATTRIBUTE_TEMPORARY,
        NULL
    );
    if (sd) {
        LocalFree(sd);
    }
    if (h == INVALID_HANDLE_VALUE) {
        return false;
    }
    DWORD written = 0U;
    BOOL wok = WriteFile(h, html, (DWORD)hlen, &written, NULL);
    CloseHandle(h);
    if (!wok || written != (DWORD)hlen) {
        (void)DeleteFileW(lf->path_w);
        return false;
    }
    lf->active = true;
    HINSTANCE res = ShellExecuteW(NULL, L"open", lf->path_w, NULL, NULL, SW_SHOWNORMAL);
    if ((INT_PTR)res <= 32) {
        return false;
    }
    return true;
#else
    const char *base_dir = NULL;
#ifdef __linux__
    base_dir = getenv("XDG_RUNTIME_DIR");
#endif
    if (!base_dir || base_dir[0] == '\0') {
        base_dir = getenv("TMPDIR");
    }
    if (!base_dir || base_dir[0] == '\0') {
        base_dir = "/tmp";
    }
    size_t blen = strlen(base_dir);
    while (blen > 1U && base_dir[blen - 1U] == '/') {
        blen--;
    }
    int plen = snprintf(
        lf->path, sizeof(lf->path), "%.*s/vyom-launch-%s.html",
        (int)blen, base_dir, rnd_hex
    );
    if (plen <= 0 || (size_t)plen >= sizeof(lf->path)) {
        return false;
    }
    int open_flags = O_WRONLY | O_CREAT | O_EXCL;
#ifdef O_NOFOLLOW
    open_flags |= O_NOFOLLOW;
#endif
    int fd = open(lf->path, open_flags, (mode_t)0600);
    if (fd < 0) {
        return false;
    }
    (void)fchmod(fd, (mode_t)0600);
    size_t off = 0U;
    while (off < (size_t)hlen) {
        ssize_t w = write(fd, html + off, (size_t)hlen - off);
        if (w < 0) {
            if (errno == EINTR) continue;
            close(fd);
            (void)unlink(lf->path);
            return false;
        }
        off += (size_t)w;
    }
    if (close(fd) != 0) {
        (void)unlink(lf->path);
        return false;
    }
    lf->active = true;

#ifdef __APPLE__
    const char *opener = "open";
#else
    const char *opener = "xdg-open";
#endif
    char *argv_open[3];
    argv_open[0] = (char *)opener;
    argv_open[1] = lf->path;
    argv_open[2] = NULL;
    pid_t pid = 0;
    int rc = posix_spawnp(&pid, opener, NULL, NULL, argv_open, environ);
    return rc == 0;
#endif
}

/* -------------------------------------------------------------------------
 * HTTP/1.1 subset parser (shared by live server and fuzz harness)
 * ------------------------------------------------------------------------- */

typedef struct {
    char method[16];
    size_t method_len;
    char target[SERVE_MAX_REQ_LINE + 1U];
    size_t target_len;
    size_t path_len;   /* prefix of target before '?' */
    bool has_query;

    bool has_host;
    bool dup_host;
    char host[256];
    size_t host_len;

    bool has_origin;
    bool dup_origin;
    char origin[256];
    size_t origin_len;

    bool has_token;
    bool dup_token;
    char token[128];
    size_t token_len;

    bool has_content_type;
    bool dup_content_type;
    char content_type[256];
    size_t content_type_len;

    bool has_content_length;
    bool dup_content_length;
    uint64_t content_length;

    bool has_transfer_encoding;
    size_t head_total_len;
} HttpReq;

static bool serve_is_tchar(unsigned char c) {
    if ((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9')) {
        return true;
    }
    switch (c) {
        case '!': case '#': case '$': case '%': case '&': case '\'':
        case '*': case '+': case '-': case '.': case '^': case '_':
        case '`': case '|': case '~':
            return true;
        default:
            return false;
    }
}

static bool serve_parse_u64_digits(const char *s, size_t len, uint64_t *out) {
    if (len == 0U) {
        return false;
    }
    uint64_t v = 0U;
    for (size_t i = 0U; i < len; i++) {
        unsigned char c = (unsigned char)s[i];
        if (c < '0' || c > '9') {
            return false;
        }
        uint64_t d = (uint64_t)(c - '0');
        if (v > (UINT64_MAX - d) / 10U) {
            return false;
        }
        v = v * 10U + d;
    }
    *out = v;
    return true;
}

static void serve_trim_ows(const char **p, size_t *len) {
    while (*len > 0U && ((*p)[0] == ' ' || (*p)[0] == '\t')) {
        (*p)++;
        (*len)--;
    }
    while (*len > 0U && ((*p)[*len - 1U] == ' ' || (*p)[*len - 1U] == '\t')) {
        (*len)--;
    }
}

/* Parse HTTP request line and headers from raw buffer [0..buf_len).
 * Returns:
 *   0   : parsed successfully (req->head_total_len set to offset right after \r\n\r\n)
 *  -1   : incomplete (need more bytes)
 *  >0   : HTTP error status code (400, 413, 414, 431)
 */
static int serve_parse_http_head(const uint8_t *buf, size_t buf_len, HttpReq *req) {
    memset(req, 0, sizeof(*req));

    /* Find end of request line (\r\n). */
    size_t line_end = SIZE_MAX;
    size_t scan_limit = (buf_len < SERVE_MAX_REQ_LINE + 2U) ? buf_len : (SERVE_MAX_REQ_LINE + 2U);
    for (size_t i = 0U; i < scan_limit; i++) {
        if (buf[i] == 0x00U) {
            return 400;
        }
        if (buf[i] == '\r') {
            if (i + 1U < buf_len) {
                if (buf[i + 1U] == '\n') {
                    line_end = i;
                    break;
                }
                return 400;
            }
            return -1;
        }
        if (buf[i] == '\n') {
            return 400;
        }
    }
    if (line_end == SIZE_MAX) {
        if (buf_len > SERVE_MAX_REQ_LINE) {
            return 414;
        }
        return -1;
    }
    if (line_end > SERVE_MAX_REQ_LINE) {
        return 414;
    }

    /* Request line: METHOD SP TARGET SP HTTP/1.x */
    const char *line = (const char *)buf;
    size_t sp1 = SIZE_MAX;
    size_t sp2 = SIZE_MAX;
    for (size_t i = 0U; i < line_end; i++) {
        unsigned char c = (unsigned char)line[i];
        if (c < 0x20U || c == 0x7FU) {
            return 400;
        }
        if (c == ' ') {
            if (sp1 == SIZE_MAX) {
                sp1 = i;
            } else if (sp2 == SIZE_MAX) {
                sp2 = i;
            } else {
                return 400;
            }
        }
    }
    if (sp1 == SIZE_MAX || sp2 == SIZE_MAX || sp1 == 0U || sp2 <= sp1 + 1U || sp2 + 1U >= line_end) {
        return 400;
    }
    if (sp1 >= sizeof(req->method)) {
        return 400;
    }
    for (size_t i = 0U; i < sp1; i++) {
        if (!serve_is_tchar((unsigned char)line[i])) {
            return 400;
        }
    }
    memcpy(req->method, line, sp1);
    req->method[sp1] = '\0';
    req->method_len = sp1;

    size_t target_len = sp2 - (sp1 + 1U);
    if (target_len == 0U || target_len > SERVE_MAX_REQ_LINE || line[sp1 + 1U] != '/') {
        return 400;
    }
    memcpy(req->target, line + sp1 + 1U, target_len);
    req->target[target_len] = '\0';
    req->target_len = target_len;

    const char *q = (const char *)memchr(req->target, '?', target_len);
    if (q) {
        req->path_len = (size_t)(q - req->target);
        req->has_query = true;
    } else {
        req->path_len = target_len;
        req->has_query = false;
    }

    const char *ver = line + sp2 + 1U;
    size_t ver_len = line_end - (sp2 + 1U);
    if (!(ver_len == 8U && (memcmp(ver, "HTTP/1.1", 8U) == 0 || memcmp(ver, "HTTP/1.0", 8U) == 0))) {
        return 400;
    }

    /* Scan header lines after line_end + 2. */
    size_t hdr_start = line_end + 2U;
    size_t pos = hdr_start;
    size_t hdr_count = 0U;

    for (;;) {
        if (pos - hdr_start > SERVE_MAX_HEADERS_BYTES) {
            return 431;
        }
        size_t eol = SIZE_MAX;
        size_t max_pos = hdr_start + SERVE_MAX_HEADERS_BYTES;
        if (max_pos > buf_len) {
            max_pos = buf_len;
        }
        for (size_t i = pos; i < max_pos; i++) {
            if (buf[i] == 0x00U) {
                return 400;
            }
            if (buf[i] == '\r') {
                if (i + 1U < buf_len) {
                    if (buf[i + 1U] == '\n') {
                        eol = i;
                        break;
                    }
                    return 400;
                }
                return -1;
            }
            if (buf[i] == '\n') {
                return 400;
            }
        }
        if (eol == SIZE_MAX) {
            if (buf_len >= hdr_start + SERVE_MAX_HEADERS_BYTES) {
                return 431;
            }
            return -1;
        }
        size_t next_pos = eol + 2U;
        if (next_pos - hdr_start > SERVE_MAX_HEADERS_BYTES) {
            return 431;
        }

        /* Empty line terminates headers. */
        if (eol == pos) {
            req->head_total_len = next_pos;
            return 0;
        }

        hdr_count++;
        if (hdr_count > SERVE_MAX_HEADER_COUNT) {
            return 431;
        }

        const char *h = (const char *)(buf + pos);
        size_t hlen = eol - pos;
        const char *colon = (const char *)memchr(h, ':', hlen);
        if (!colon || colon == h) {
            return 400;
        }
        size_t name_len = (size_t)(colon - h);
        for (size_t i = 0U; i < name_len; i++) {
            if (!serve_is_tchar((unsigned char)h[i])) {
                return 400;
            }
        }
        const char *val = colon + 1;
        size_t val_len = hlen - name_len - 1U;
        for (size_t i = 0U; i < val_len; i++) {
            unsigned char c = (unsigned char)val[i];
            if ((c < 0x20U && c != '\t') || c == 0x7FU) {
                return 400;
            }
        }
        serve_trim_ows(&val, &val_len);

        if (serve_ascii_ieq_n(h, name_len, "host", 4U)) {
            if (req->has_host) {
                req->dup_host = true;
            } else {
                req->has_host = true;
                if (val_len < sizeof(req->host)) {
                    memcpy(req->host, val, val_len);
                    req->host[val_len] = '\0';
                    req->host_len = val_len;
                } else {
                    req->host[0] = '\0';
                    req->host_len = val_len; /* will fail host check */
                }
            }
        } else if (serve_ascii_ieq_n(h, name_len, "origin", 6U)) {
            if (req->has_origin) {
                req->dup_origin = true;
            } else {
                req->has_origin = true;
                if (val_len < sizeof(req->origin)) {
                    memcpy(req->origin, val, val_len);
                    req->origin[val_len] = '\0';
                    req->origin_len = val_len;
                } else {
                    req->origin[0] = '\0';
                    req->origin_len = val_len;
                }
            }
        } else if (serve_ascii_ieq_n(h, name_len, "x-vyom-token", 12U)) {
            if (req->has_token) {
                req->dup_token = true;
            } else {
                req->has_token = true;
                if (val_len < sizeof(req->token)) {
                    memcpy(req->token, val, val_len);
                    req->token[val_len] = '\0';
                    req->token_len = val_len;
                } else {
                    req->token[0] = '\0';
                    req->token_len = val_len;
                }
            }
        } else if (serve_ascii_ieq_n(h, name_len, "content-type", 12U)) {
            if (req->has_content_type) {
                req->dup_content_type = true;
            } else {
                req->has_content_type = true;
                if (val_len < sizeof(req->content_type)) {
                    memcpy(req->content_type, val, val_len);
                    req->content_type[val_len] = '\0';
                    req->content_type_len = val_len;
                } else {
                    req->content_type[0] = '\0';
                    req->content_type_len = val_len;
                }
            }
        } else if (serve_ascii_ieq_n(h, name_len, "content-length", 14U)) {
            if (req->has_content_length) {
                req->dup_content_length = true;
            } else {
                uint64_t cl = 0U;
                if (!serve_parse_u64_digits(val, val_len, &cl)) {
                    return 400;
                }
                req->has_content_length = true;
                req->content_length = cl;
            }
        } else if (serve_ascii_ieq_n(h, name_len, "transfer-encoding", 17U)) {
            req->has_transfer_encoding = true;
        }

        pos = next_pos;
    }
}

static bool serve_host_allowed(const HttpReq *req, uint16_t port) {
    if (!req->has_host || req->dup_host) {
        return false;
    }
    char expect1[64];
    char expect2[64];
    int n1 = snprintf(expect1, sizeof(expect1), "127.0.0.1:%u", (unsigned)port);
    int n2 = snprintf(expect2, sizeof(expect2), "localhost:%u", (unsigned)port);
    if (n1 <= 0 || n2 <= 0) {
        return false;
    }
    return serve_ascii_ieq_n(req->host, req->host_len, expect1, (size_t)n1) ||
           serve_ascii_ieq_n(req->host, req->host_len, expect2, (size_t)n2);
}

static bool serve_origin_allowed(const HttpReq *req, uint16_t port) {
    if (!req->has_origin || req->dup_origin) {
        return false;
    }
    char expect1[64];
    char expect2[64];
    int n1 = snprintf(expect1, sizeof(expect1), "http://127.0.0.1:%u", (unsigned)port);
    int n2 = snprintf(expect2, sizeof(expect2), "http://localhost:%u", (unsigned)port);
    if (n1 <= 0 || n2 <= 0) {
        return false;
    }
    return serve_ascii_ieq_n(req->origin, req->origin_len, expect1, (size_t)n1) ||
           serve_ascii_ieq_n(req->origin, req->origin_len, expect2, (size_t)n2);
}

static bool serve_content_type_is_json(const HttpReq *req) {
    if (!req->has_content_type || req->dup_content_type || req->content_type_len >= sizeof(req->content_type)) {
        return false;
    }
    const char *s = req->content_type;
    size_t len = req->content_type_len;
    const char *semi = (const char *)memchr(s, ';', len);
    const char *media = s;
    size_t media_len = semi ? (size_t)(semi - s) : len;
    serve_trim_ows(&media, &media_len);
    if (!serve_ascii_ieq_n(media, media_len, "application/json", 16U)) {
        return false;
    }
    if (!semi) {
        return true;
    }
    /* Optional parameter: only charset=utf-8 (or charset="utf-8") accepted. */
    const char *param = semi + 1;
    size_t plen = len - (size_t)(param - s);
    serve_trim_ows(&param, &plen);
    if (plen == 0U) {
        return true;
    }
    const char *eq = (const char *)memchr(param, '=', plen);
    if (!eq) {
        return false;
    }
    const char *k = param;
    size_t klen = (size_t)(eq - param);
    serve_trim_ows(&k, &klen);
    if (!serve_ascii_ieq_n(k, klen, "charset", 7U)) {
        return false;
    }
    const char *v = eq + 1;
    size_t vlen = plen - (size_t)(v - param);
    serve_trim_ows(&v, &vlen);
    if (vlen >= 2U && v[0] == '"' && v[vlen - 1U] == '"') {
        v++;
        vlen -= 2U;
    }
    return serve_ascii_ieq_n(v, vlen, "utf-8", 5U);
}

/* -------------------------------------------------------------------------
 * Strict RFC 8259 JSON parser & chat request schema validator
 * ------------------------------------------------------------------------- */

typedef struct {
    bool is_calc;
    uint8_t *text;
    size_t len;
} ChatPiece;

typedef struct {
    bool is_assistant;
    ChatPiece *pieces;
    size_t n_pieces;
} ChatMessage;

typedef struct {
    ChatMessage *msgs;
    size_t n_msgs;
} ChatRequest;

static void chat_request_free(ChatRequest *cr) {
    if (!cr) {
        return;
    }
    if (cr->msgs) {
        for (size_t i = 0U; i < cr->n_msgs; i++) {
            for (size_t j = 0U; j < cr->msgs[i].n_pieces; j++) {
                free(cr->msgs[i].pieces[j].text);
            }
            free(cr->msgs[i].pieces);
        }
        free(cr->msgs);
    }
    memset(cr, 0, sizeof(*cr));
}

typedef struct {
    const uint8_t *s;
    size_t len;
    size_t pos;
    uint32_t depth;
    bool err;
    bool (*has_non_ws)(const uint8_t *, size_t);
} JsonParser;

static void jp_skip_ws(JsonParser *p) {
    while (p->pos < p->len) {
        uint8_t c = p->s[p->pos];
        if (c == ' ' || c == '\t' || c == '\n' || c == '\r') {
            p->pos++;
        } else {
            break;
        }
    }
}

static bool jp_enter(JsonParser *p) {
    p->depth++;
    if (p->depth > SERVE_JSON_MAX_DEPTH) {
        p->err = true;
        return false;
    }
    return true;
}

static void jp_leave(JsonParser *p) {
    if (p->depth > 0U) {
        p->depth--;
    }
}

static int jp_hex4(const uint8_t *p, uint32_t *out) {
    uint32_t v = 0U;
    for (size_t i = 0U; i < 4U; i++) {
        uint8_t c = p[i];
        uint32_t d = 0U;
        if (c >= '0' && c <= '9') d = (uint32_t)(c - '0');
        else if (c >= 'a' && c <= 'f') d = 10U + (uint32_t)(c - 'a');
        else if (c >= 'A' && c <= 'F') d = 10U + (uint32_t)(c - 'A');
        else return 0;
        v = (v << 4) | d;
    }
    *out = v;
    return 1;
}

static bool jp_buf_push(uint8_t **buf, size_t *len, size_t *cap, size_t max_len, uint8_t b) {
    if (*len >= max_len) {
        return false;
    }
    if (*len == *cap) {
        size_t new_cap = (*cap == 0U) ? 64U : (*cap * 2U);
        if (new_cap > max_len + 1U) {
            new_cap = max_len + 1U;
        }
        uint8_t *next = (uint8_t *)realloc(*buf, new_cap);
        if (!next) {
            return false;
        }
        *buf = next;
        *cap = new_cap;
    }
    (*buf)[(*len)++] = b;
    return true;
}

static bool jp_emit_utf8_cp(uint8_t **buf, size_t *len, size_t *cap, size_t max_len, uint32_t cp) {
    if (cp <= 0x7FU) {
        return jp_buf_push(buf, len, cap, max_len, (uint8_t)cp);
    }
    if (cp <= 0x7FFU) {
        return jp_buf_push(buf, len, cap, max_len, (uint8_t)(0xC0U | (cp >> 6))) &&
               jp_buf_push(buf, len, cap, max_len, (uint8_t)(0x80U | (cp & 0x3FU)));
    }
    if (cp <= 0xFFFFU) {
        return jp_buf_push(buf, len, cap, max_len, (uint8_t)(0xE0U | (cp >> 12))) &&
               jp_buf_push(buf, len, cap, max_len, (uint8_t)(0x80U | ((cp >> 6) & 0x3FU))) &&
               jp_buf_push(buf, len, cap, max_len, (uint8_t)(0x80U | (cp & 0x3FU)));
    }
    if (cp <= 0x10FFFFU) {
        return jp_buf_push(buf, len, cap, max_len, (uint8_t)(0xF0U | (cp >> 18))) &&
               jp_buf_push(buf, len, cap, max_len, (uint8_t)(0x80U | ((cp >> 12) & 0x3FU))) &&
               jp_buf_push(buf, len, cap, max_len, (uint8_t)(0x80U | ((cp >> 6) & 0x3FU))) &&
               jp_buf_push(buf, len, cap, max_len, (uint8_t)(0x80U | (cp & 0x3FU)));
    }
    return false;
}

static bool jp_parse_string(JsonParser *p, size_t max_bytes, uint8_t **out_buf, size_t *out_len) {
    *out_buf = NULL;
    *out_len = 0U;
    jp_skip_ws(p);
    if (p->pos >= p->len || p->s[p->pos] != '"') {
        p->err = true;
        return false;
    }
    p->pos++; /* skip opening '"' */

    uint8_t *buf = NULL;
    size_t len = 0U;
    size_t cap = 0U;

    while (p->pos < p->len) {
        uint8_t c = p->s[p->pos++];
        if (c == '"') {
            uint8_t *final_buf = (uint8_t *)realloc(buf, len + 1U);
            if (!final_buf) {
                free(buf);
                p->err = true;
                return false;
            }
            final_buf[len] = '\0';
            *out_buf = final_buf;
            *out_len = len;
            return true;
        }
        if (c < 0x20U) {
            free(buf);
            p->err = true;
            return false;
        }
        if (c == '\\') {
            if (p->pos >= p->len) {
                free(buf);
                p->err = true;
                return false;
            }
            uint8_t esc = p->s[p->pos++];
            switch (esc) {
                case '"':  if (!jp_buf_push(&buf, &len, &cap, max_bytes, '"'))  { free(buf); p->err = true; return false; } break;
                case '\\': if (!jp_buf_push(&buf, &len, &cap, max_bytes, '\\')) { free(buf); p->err = true; return false; } break;
                case '/':  if (!jp_buf_push(&buf, &len, &cap, max_bytes, '/'))  { free(buf); p->err = true; return false; } break;
                case 'b':  if (!jp_buf_push(&buf, &len, &cap, max_bytes, '\b')) { free(buf); p->err = true; return false; } break;
                case 'f':  if (!jp_buf_push(&buf, &len, &cap, max_bytes, '\f')) { free(buf); p->err = true; return false; } break;
                case 'n':  if (!jp_buf_push(&buf, &len, &cap, max_bytes, '\n')) { free(buf); p->err = true; return false; } break;
                case 'r':  if (!jp_buf_push(&buf, &len, &cap, max_bytes, '\r')) { free(buf); p->err = true; return false; } break;
                case 't':  if (!jp_buf_push(&buf, &len, &cap, max_bytes, '\t')) { free(buf); p->err = true; return false; } break;
                case 'u': {
                    if (p->pos + 4U > p->len) {
                        free(buf);
                        p->err = true;
                        return false;
                    }
                    uint32_t u1 = 0U;
                    if (!jp_hex4(p->s + p->pos, &u1)) {
                        free(buf);
                        p->err = true;
                        return false;
                    }
                    p->pos += 4U;
                    uint32_t cp = u1;
                    if (u1 >= 0xD800U && u1 <= 0xDBFFU) {
                        /* Must be followed by \uDC00..\uDFFF low surrogate. */
                        if (p->pos + 6U > p->len || p->s[p->pos] != '\\' || p->s[p->pos + 1U] != 'u') {
                            free(buf);
                            p->err = true;
                            return false;
                        }
                        uint32_t u2 = 0U;
                        if (!jp_hex4(p->s + p->pos + 2U, &u2) || u2 < 0xDC00U || u2 > 0xDFFFU) {
                            free(buf);
                            p->err = true;
                            return false;
                        }
                        p->pos += 6U;
                        cp = 0x10000U + (((u1 - 0xD800U) << 10) | (u2 - 0xDC00U));
                    } else if (u1 >= 0xDC00U && u1 <= 0xDFFFU) {
                        /* Lone low surrogate is invalid UTF-8. */
                        free(buf);
                        p->err = true;
                        return false;
                    }
                    if (!jp_emit_utf8_cp(&buf, &len, &cap, max_bytes, cp)) {
                        free(buf);
                        p->err = true;
                        return false;
                    }
                    break;
                }
                default:
                    free(buf);
                    p->err = true;
                    return false;
            }
        } else {
            if (!jp_buf_push(&buf, &len, &cap, max_bytes, c)) {
                free(buf);
                p->err = true;
                return false;
            }
        }
    }

    free(buf);
    p->err = true;
    return false;
}

/* Generic strict RFC 8259 validator (enforces depth <= 8 across the entire input). */
static bool jp_validate_any(JsonParser *p);

static bool jp_validate_number(JsonParser *p) {
    if (p->pos < p->len && p->s[p->pos] == '-') {
        p->pos++;
    }
    if (p->pos >= p->len) return false;
    if (p->s[p->pos] == '0') {
        p->pos++;
    } else if (p->s[p->pos] >= '1' && p->s[p->pos] <= '9') {
        p->pos++;
        while (p->pos < p->len && p->s[p->pos] >= '0' && p->s[p->pos] <= '9') {
            p->pos++;
        }
    } else {
        return false;
    }
    if (p->pos < p->len && p->s[p->pos] == '.') {
        p->pos++;
        if (p->pos >= p->len || p->s[p->pos] < '0' || p->s[p->pos] > '9') return false;
        while (p->pos < p->len && p->s[p->pos] >= '0' && p->s[p->pos] <= '9') p->pos++;
    }
    if (p->pos < p->len && (p->s[p->pos] == 'e' || p->s[p->pos] == 'E')) {
        p->pos++;
        if (p->pos < p->len && (p->s[p->pos] == '+' || p->s[p->pos] == '-')) p->pos++;
        if (p->pos >= p->len || p->s[p->pos] < '0' || p->s[p->pos] > '9') return false;
        while (p->pos < p->len && p->s[p->pos] >= '0' && p->s[p->pos] <= '9') p->pos++;
    }
    return true;
}

static bool jp_validate_any(JsonParser *p) {
    jp_skip_ws(p);
    if (p->pos >= p->len) {
        p->err = true;
        return false;
    }
    uint8_t c = p->s[p->pos];
    if (c == '"') {
        uint8_t *tmp = NULL;
        size_t tlen = 0U;
        bool ok = jp_parse_string(p, SERVE_MAX_BODY_BYTES, &tmp, &tlen);
        free(tmp);
        return ok;
    }
    if (c == '{') {
        if (!jp_enter(p)) return false;
        p->pos++;
        jp_skip_ws(p);
        if (p->pos < p->len && p->s[p->pos] == '}') {
            p->pos++;
            jp_leave(p);
            return true;
        }
        for (;;) {
            uint8_t *k = NULL;
            size_t klen = 0U;
            if (!jp_parse_string(p, SERVE_MAX_BODY_BYTES, &k, &klen)) {
                return false;
            }
            free(k);
            jp_skip_ws(p);
            if (p->pos >= p->len || p->s[p->pos] != ':') {
                p->err = true;
                return false;
            }
            p->pos++;
            if (!jp_validate_any(p)) return false;
            jp_skip_ws(p);
            if (p->pos < p->len && p->s[p->pos] == ',') {
                p->pos++;
                continue;
            }
            if (p->pos < p->len && p->s[p->pos] == '}') {
                p->pos++;
                jp_leave(p);
                return true;
            }
            p->err = true;
            return false;
        }
    }
    if (c == '[') {
        if (!jp_enter(p)) return false;
        p->pos++;
        jp_skip_ws(p);
        if (p->pos < p->len && p->s[p->pos] == ']') {
            p->pos++;
            jp_leave(p);
            return true;
        }
        for (;;) {
            if (!jp_validate_any(p)) return false;
            jp_skip_ws(p);
            if (p->pos < p->len && p->s[p->pos] == ',') {
                p->pos++;
                continue;
            }
            if (p->pos < p->len && p->s[p->pos] == ']') {
                p->pos++;
                jp_leave(p);
                return true;
            }
            p->err = true;
            return false;
        }
    }
    if (c == 't' && p->pos + 4U <= p->len && memcmp(p->s + p->pos, "true", 4U) == 0) {
        p->pos += 4U;
        return true;
    }
    if (c == 'f' && p->pos + 5U <= p->len && memcmp(p->s + p->pos, "false", 5U) == 0) {
        p->pos += 5U;
        return true;
    }
    if (c == 'n' && p->pos + 4U <= p->len && memcmp(p->s + p->pos, "null", 4U) == 0) {
        p->pos += 4U;
        return true;
    }
    if (c == '-' || (c >= '0' && c <= '9')) {
        if (!jp_validate_number(p)) {
            p->err = true;
            return false;
        }
        return true;
    }
    p->err = true;
    return false;
}

static bool jp_parse_calc_piece(JsonParser *p, size_t *msg_bytes, ChatPiece *out_piece) {
    memset(out_piece, 0, sizeof(*out_piece));
    if (!jp_enter(p)) {
        return false;
    }
    p->pos++; /* '{' */
    jp_skip_ws(p);
    if (p->pos >= p->len || p->s[p->pos] == '}') {
        p->err = true;
        return false;
    }

    bool has_calc = false;
    bool has_result = false;
    uint8_t *calc_expr = NULL;
    size_t calc_len = 0U;

    for (;;) {
        uint8_t *key = NULL;
        size_t klen = 0U;
        if (!jp_parse_string(p, 64U, &key, &klen)) {
            free(calc_expr);
            return false;
        }
        jp_skip_ws(p);
        if (p->pos >= p->len || p->s[p->pos] != ':') {
            free(key);
            free(calc_expr);
            p->err = true;
            return false;
        }
        p->pos++;
        jp_skip_ws(p);

        if (klen == 4U && memcmp(key, "calc", 4U) == 0) {
            free(key);
            if (has_calc) {
                free(calc_expr);
                p->err = true;
                return false;
            }
            if (!jp_parse_string(p, SERVE_MAX_CONTENT_BYTES, &calc_expr, &calc_len)) {
                return false;
            }
            if (calc_len == 0U || !p->has_non_ws(calc_expr, calc_len)) {
                free(calc_expr);
                p->err = true;
                return false;
            }
            if (calc_len > SERVE_MAX_CONTENT_BYTES - *msg_bytes) {
                free(calc_expr);
                p->err = true;
                return false;
            }
            *msg_bytes += calc_len;
            has_calc = true;
        } else if (klen == 6U && memcmp(key, "result", 6U) == 0) {
            /* Contract W8 Test 4: planted calc result is explicitly ignored, never trusted. */
            free(key);
            if (has_result) {
                free(calc_expr);
                p->err = true;
                return false;
            }
            uint8_t *ignored = NULL;
            size_t ilen = 0U;
            if (!jp_parse_string(p, SERVE_MAX_CONTENT_BYTES, &ignored, &ilen)) {
                free(calc_expr);
                return false;
            }
            free(ignored);
            has_result = true;
        } else {
            /* Unknown key rejected with 400 (Contract W8). */
            free(key);
            free(calc_expr);
            p->err = true;
            return false;
        }

        jp_skip_ws(p);
        if (p->pos < p->len && p->s[p->pos] == ',') {
            p->pos++;
            continue;
        }
        if (p->pos < p->len && p->s[p->pos] == '}') {
            p->pos++;
            jp_leave(p);
            break;
        }
        free(calc_expr);
        p->err = true;
        return false;
    }

    if (!has_calc) {
        free(calc_expr);
        p->err = true;
        return false;
    }

    out_piece->is_calc = true;
    out_piece->text = calc_expr;
    out_piece->len = calc_len;
    return true;
}

static bool jp_parse_message(JsonParser *p, size_t idx, ChatMessage *out_msg) {
    memset(out_msg, 0, sizeof(*out_msg));
    jp_skip_ws(p);
    if (p->pos >= p->len || p->s[p->pos] != '{') {
        p->err = true;
        return false;
    }
    if (!jp_enter(p)) {
        return false;
    }
    p->pos++;

    bool has_role = false;
    bool role_is_asst = false;
    bool has_content = false;
    bool content_was_list = false;
    ChatPiece *pieces = NULL;
    size_t n_pieces = 0U;
    size_t cap_pieces = 0U;
    size_t msg_bytes = 0U;
    bool has_non_empty_content = false;

    jp_skip_ws(p);
    if (p->pos >= p->len || p->s[p->pos] == '}') {
        p->err = true;
        return false;
    }

    for (;;) {
        uint8_t *key = NULL;
        size_t klen = 0U;
        if (!jp_parse_string(p, 64U, &key, &klen)) {
            goto fail;
        }
        jp_skip_ws(p);
        if (p->pos >= p->len || p->s[p->pos] != ':') {
            free(key);
            p->err = true;
            goto fail;
        }
        p->pos++;
        jp_skip_ws(p);

        if (klen == 4U && memcmp(key, "role", 4U) == 0) {
            free(key);
            if (has_role) {
                p->err = true;
                goto fail;
            }
            uint8_t *rval = NULL;
            size_t rlen = 0U;
            if (!jp_parse_string(p, 32U, &rval, &rlen)) {
                goto fail;
            }
            if (rlen == 4U && memcmp(rval, "user", 4U) == 0) {
                role_is_asst = false;
            } else if (rlen == 9U && memcmp(rval, "assistant", 9U) == 0) {
                role_is_asst = true;
            } else {
                free(rval);
                p->err = true;
                goto fail;
            }
            free(rval);
            has_role = true;
        } else if (klen == 7U && memcmp(key, "content", 7U) == 0) {
            free(key);
            if (has_content) {
                p->err = true;
                goto fail;
            }
            if (p->pos >= p->len) {
                p->err = true;
                goto fail;
            }
            if (p->s[p->pos] == '"') {
                uint8_t *txt = NULL;
                size_t tlen = 0U;
                if (!jp_parse_string(p, SERVE_MAX_CONTENT_BYTES, &txt, &tlen)) {
                    goto fail;
                }
                pieces = (ChatPiece *)calloc(1U, sizeof(ChatPiece));
                if (!pieces) {
                    free(txt);
                    p->err = true;
                    goto fail;
                }
                pieces[0].is_calc = false;
                pieces[0].text = txt;
                pieces[0].len = tlen;
                n_pieces = 1U;
                cap_pieces = 1U;
                msg_bytes = tlen;
                has_non_empty_content = (tlen > 0U && p->has_non_ws(txt, tlen));
                content_was_list = false;
                has_content = true;
            } else if (p->s[p->pos] == '[') {
                if (!jp_enter(p)) {
                    goto fail;
                }
                p->pos++;
                jp_skip_ws(p);
                if (p->pos >= p->len || p->s[p->pos] == ']') {
                    p->err = true;
                    goto fail;
                }
                content_was_list = true;
                for (;;) {
                    jp_skip_ws(p);
                    if (p->pos >= p->len || n_pieces >= SERVE_MAX_ASST_PIECES) {
                        p->err = true;
                        goto fail;
                    }
                    if (n_pieces == cap_pieces) {
                        size_t ncap = (cap_pieces == 0U) ? 8U : (cap_pieces * 2U);
                        ChatPiece *next = (ChatPiece *)realloc(pieces, ncap * sizeof(ChatPiece));
                        if (!next) {
                            p->err = true;
                            goto fail;
                        }
                        pieces = next;
                        cap_pieces = ncap;
                    }
                    if (p->s[p->pos] == '"') {
                        uint8_t *txt = NULL;
                        size_t tlen = 0U;
                        if (!jp_parse_string(p, SERVE_MAX_CONTENT_BYTES, &txt, &tlen)) {
                            goto fail;
                        }
                        if (tlen > SERVE_MAX_CONTENT_BYTES - msg_bytes) {
                            free(txt);
                            p->err = true;
                            goto fail;
                        }
                        msg_bytes += tlen;
                        if (tlen > 0U && p->has_non_ws(txt, tlen)) {
                            has_non_empty_content = true;
                        }
                        pieces[n_pieces].is_calc = false;
                        pieces[n_pieces].text = txt;
                        pieces[n_pieces].len = tlen;
                        n_pieces++;
                    } else if (p->s[p->pos] == '{') {
                        ChatPiece cp;
                        if (!jp_parse_calc_piece(p, &msg_bytes, &cp)) {
                            goto fail;
                        }
                        has_non_empty_content = true;
                        pieces[n_pieces++] = cp;
                    } else {
                        p->err = true;
                        goto fail;
                    }

                    jp_skip_ws(p);
                    if (p->pos < p->len && p->s[p->pos] == ',') {
                        p->pos++;
                        continue;
                    }
                    if (p->pos < p->len && p->s[p->pos] == ']') {
                        p->pos++;
                        jp_leave(p);
                        break;
                    }
                    p->err = true;
                    goto fail;
                }
                has_content = true;
            } else {
                p->err = true;
                goto fail;
            }
        } else {
            free(key);
            p->err = true;
            goto fail;
        }

        jp_skip_ws(p);
        if (p->pos < p->len && p->s[p->pos] == ',') {
            p->pos++;
            continue;
        }
        if (p->pos < p->len && p->s[p->pos] == '}') {
            p->pos++;
            jp_leave(p);
            break;
        }
        p->err = true;
        goto fail;
    }

    if (!has_role || !has_content || !has_non_empty_content) {
        p->err = true;
        goto fail;
    }
    bool want_asst = (idx % 2U) == 1U;
    if (role_is_asst != want_asst) {
        p->err = true;
        goto fail;
    }
    if (!role_is_asst && content_was_list) {
        /* Only assistant content may be a list of strings/calc pieces. */
        p->err = true;
        goto fail;
    }

    out_msg->is_assistant = role_is_asst;
    out_msg->pieces = pieces;
    out_msg->n_pieces = n_pieces;
    return true;

fail:
    for (size_t i = 0U; i < n_pieces; i++) {
        free(pieces[i].text);
    }
    free(pieces);
    return false;
}

static bool serve_parse_chat_json(
    const uint8_t *body,
    size_t body_len,
    bool (*has_non_ws_fn)(const uint8_t *, size_t),
    ChatRequest *out_req
) {
    memset(out_req, 0, sizeof(*out_req));
    if (!body || body_len == 0U || body_len > SERVE_MAX_BODY_BYTES) {
        return false;
    }
    if (!serve_is_valid_utf8_no_nul(body, body_len)) {
        return false;
    }

    /* Pass 1: Strict RFC 8259 syntax + depth <= 8 validation over the entire document. */
    JsonParser vp = {
        .s = body,
        .len = body_len,
        .pos = 0U,
        .depth = 0U,
        .err = false,
        .has_non_ws = has_non_ws_fn ? has_non_ws_fn : serve_default_has_non_ws,
    };
    if (!jp_validate_any(&vp)) {
        return false;
    }
    jp_skip_ws(&vp);
    if (vp.pos != vp.len || vp.depth != 0U) {
        return false;
    }

    /* Pass 2: Extract exact chat schema {"messages": [...]}. */
    JsonParser p = {
        .s = body,
        .len = body_len,
        .pos = 0U,
        .depth = 0U,
        .err = false,
        .has_non_ws = has_non_ws_fn ? has_non_ws_fn : serve_default_has_non_ws,
    };
    jp_skip_ws(&p);
    if (p.pos >= p.len || p.s[p.pos] != '{') {
        return false;
    }
    if (!jp_enter(&p)) {
        return false;
    }
    p.pos++;
    jp_skip_ws(&p);
    if (p.pos >= p.len || p.s[p.pos] == '}') {
        return false;
    }

    bool has_messages = false;
    ChatMessage *msgs = NULL;
    size_t n_msgs = 0U;

    for (;;) {
        uint8_t *key = NULL;
        size_t klen = 0U;
        if (!jp_parse_string(&p, 64U, &key, &klen)) {
            goto fail;
        }
        jp_skip_ws(&p);
        if (p.pos >= p.len || p.s[p.pos] != ':') {
            free(key);
            goto fail;
        }
        p.pos++;
        jp_skip_ws(&p);

        if (!(klen == 8U && memcmp(key, "messages", 8U) == 0) || has_messages) {
            free(key);
            goto fail;
        }
        free(key);
        has_messages = true;

        if (p.pos >= p.len || p.s[p.pos] != '[') {
            goto fail;
        }
        if (!jp_enter(&p)) {
            goto fail;
        }
        p.pos++;
        jp_skip_ws(&p);
        if (p.pos >= p.len || p.s[p.pos] == ']') {
            goto fail;
        }

        msgs = (ChatMessage *)calloc(SERVE_MAX_MESSAGES, sizeof(ChatMessage));
        if (!msgs) {
            goto fail;
        }

        for (;;) {
            if (n_msgs >= SERVE_MAX_MESSAGES) {
                goto fail;
            }
            if (!jp_parse_message(&p, n_msgs, &msgs[n_msgs])) {
                goto fail;
            }
            n_msgs++;
            jp_skip_ws(&p);
            if (p.pos < p.len && p.s[p.pos] == ',') {
                p.pos++;
                continue;
            }
            if (p.pos < p.len && p.s[p.pos] == ']') {
                p.pos++;
                jp_leave(&p);
                break;
            }
            goto fail;
        }

        jp_skip_ws(&p);
        if (p.pos < p.len && p.s[p.pos] == ',') {
            p.pos++;
            continue;
        }
        if (p.pos < p.len && p.s[p.pos] == '}') {
            p.pos++;
            jp_leave(&p);
            break;
        }
        goto fail;
    }

    jp_skip_ws(&p);
    if (p.pos != p.len || !has_messages || n_msgs == 0U || (n_msgs % 2U) != 1U) {
        goto fail;
    }

    out_req->msgs = msgs;
    out_req->n_msgs = n_msgs;
    return true;

fail:
    if (msgs) {
        ChatRequest tmp = {.msgs = msgs, .n_msgs = n_msgs};
        chat_request_free(&tmp);
    }
    return false;
}

/* -------------------------------------------------------------------------
 * Multi-turn prompt builder & oldest-exchange memory trimmer
 * ------------------------------------------------------------------------- */

typedef struct {
    uint32_t *data;
    size_t len;
    size_t cap;
} ServeIdBuf;

static bool sidbuf_push(ServeIdBuf *b, const uint32_t *src, size_t n) {
    if (n == 0U) {
        return true;
    }
    if (n > SIZE_MAX - b->len) {
        return false;
    }
    size_t need = b->len + n;
    if (need > b->cap) {
        size_t ncap = (b->cap == 0U) ? 64U : b->cap;
        while (ncap < need) {
            if (ncap > SIZE_MAX / 2U) {
                ncap = need;
                break;
            }
            ncap *= 2U;
        }
        if (ncap > SIZE_MAX / sizeof(uint32_t)) {
            return false;
        }
        uint32_t *next = (uint32_t *)realloc(b->data, ncap * sizeof(uint32_t));
        if (!next) {
            return false;
        }
        b->data = next;
        b->cap = ncap;
    }
    memcpy(b->data + b->len, src, n * sizeof(uint32_t));
    b->len = need;
    return true;
}

static bool sidbuf_push_one(ServeIdBuf *b, uint32_t tok) {
    return sidbuf_push(b, &tok, 1U);
}

static bool sidbuf_push_encoded(
    ServeIdBuf *b,
    const XlmServeOps *ops,
    const uint8_t *utf8,
    size_t len
) {
    if (len == 0U) {
        return true;
    }
    uint32_t *ids = NULL;
    size_t n_ids = 0U;
    bool bad_utf8 = false;
    if (!ops->encode_utf8(ops->ctx, utf8, len, &ids, &n_ids, &bad_utf8)) {
        return false;
    }
    bool ok = sidbuf_push(b, ids, n_ids);
    free(ids);
    return ok;
}

typedef enum {
    SERVE_PROMPT_OK = 0,
    SERVE_PROMPT_TOO_LARGE = 1,
    SERVE_PROMPT_ERROR = 2
} ServePromptStatus;

static ServePromptStatus serve_build_prompt(
    const XlmServeConfig *cfg,
    const XlmServeOps *ops,
    const ChatRequest *req,
    uint32_t **out_ids,
    size_t *out_len,
    size_t *out_dropped
) {
    *out_ids = NULL;
    *out_len = 0U;
    *out_dropped = 0U;

    uint32_t *nl_ids = NULL;
    size_t nl_len = 0U;
    bool nl_bad = false;
    static const uint8_t NL_BYTE[1] = {'\n'};
    if (!ops->encode_utf8(ops->ctx, NL_BYTE, 1U, &nl_ids, &nl_len, &nl_bad)) {
        return SERVE_PROMPT_ERROR;
    }

    size_t n_exchanges = (req->n_msgs - 1U) / 2U;
    ServeIdBuf *ex_bufs = NULL;
    if (n_exchanges > 0U) {
        ex_bufs = (ServeIdBuf *)calloc(n_exchanges, sizeof(ServeIdBuf));
        if (!ex_bufs) {
            free(nl_ids);
            return SERVE_PROMPT_ERROR;
        }
    }

    /* Build each prior (user, assistant) exchange matching train/sft/template.py render(). */
    for (size_t k = 0U; k < n_exchanges; k++) {
        const ChatMessage *um = &req->msgs[k * 2U];
        const ChatMessage *am = &req->msgs[k * 2U + 1U];
        ServeIdBuf *eb = &ex_bufs[k];

        if (!sidbuf_push_one(eb, cfg->user_id) ||
            !sidbuf_push(eb, nl_ids, nl_len) ||
            !sidbuf_push_encoded(eb, ops, um->pieces[0].text, um->pieces[0].len) ||
            !sidbuf_push(eb, nl_ids, nl_len) ||
            !sidbuf_push_one(eb, cfg->assistant_id) ||
            !sidbuf_push(eb, nl_ids, nl_len)) {
            goto err_cleanup;
        }

        for (size_t j = 0U; j < am->n_pieces; j++) {
            const ChatPiece *pc = &am->pieces[j];
            if (!pc->is_calc) {
                if (!sidbuf_push_encoded(eb, ops, pc->text, pc->len)) {
                    goto err_cleanup;
                }
            } else {
                char res_buf[64];
                ops->calc_eval_fn((const char *)pc->text, pc->len, res_buf, sizeof(res_buf));
                if (!sidbuf_push_one(eb, cfg->calc_id) ||
                    !sidbuf_push_encoded(eb, ops, pc->text, pc->len) ||
                    !sidbuf_push_one(eb, cfg->result_id) ||
                    !sidbuf_push_encoded(eb, ops, (const uint8_t *)res_buf, strlen(res_buf)) ||
                    !sidbuf_push_one(eb, cfg->end_calc_id)) {
                    goto err_cleanup;
                }
            }
        }

        if (!sidbuf_push_one(eb, cfg->eos_id)) {
            goto err_cleanup;
        }
    }

    /* Build newest user message + assistant header: <|user|>\n{text}\n<|assistant|>\n */
    const ChatMessage *last_u = &req->msgs[req->n_msgs - 1U];
    ServeIdBuf newest = {0};
    if (!sidbuf_push_one(&newest, cfg->user_id) ||
        !sidbuf_push(&newest, nl_ids, nl_len) ||
        !sidbuf_push_encoded(&newest, ops, last_u->pieces[0].text, last_u->pieces[0].len) ||
        !sidbuf_push(&newest, nl_ids, nl_len) ||
        !sidbuf_push_one(&newest, cfg->assistant_id) ||
        !sidbuf_push(&newest, nl_ids, nl_len)) {
        free(newest.data);
        goto err_cleanup;
    }

    uint32_t effective_ctx = (cfg->max_seq < XLM_SERVE_CONTEXT_CAP)
        ? cfg->max_seq
        : XLM_SERVE_CONTEXT_CAP;
    if (cfg->max_new > effective_ctx || newest.len > (size_t)(effective_ctx - cfg->max_new)) {
        free(newest.data);
        for (size_t k = 0U; k < n_exchanges; k++) free(ex_bufs[k].data);
        free(ex_bufs);
        free(nl_ids);
        return SERVE_PROMPT_TOO_LARGE;
    }

    size_t max_prompt_tokens = (size_t)(effective_ctx - cfg->max_new);
    size_t total = newest.len;
    size_t keep_from = n_exchanges;
    for (size_t k = n_exchanges; k > 0U; k--) {
        size_t elen = ex_bufs[k - 1U].len;
        if (elen <= max_prompt_tokens - total) {
            total += elen;
            keep_from = k - 1U;
        } else {
            break;
        }
    }

    uint32_t *final_ids = (uint32_t *)malloc((total > 0U ? total : 1U) * sizeof(uint32_t));
    if (!final_ids) {
        free(newest.data);
        goto err_cleanup;
    }
    size_t off = 0U;
    for (size_t k = keep_from; k < n_exchanges; k++) {
        if (ex_bufs[k].len > 0U) {
            memcpy(final_ids + off, ex_bufs[k].data, ex_bufs[k].len * sizeof(uint32_t));
            off += ex_bufs[k].len;
        }
    }
    if (newest.len > 0U) {
        memcpy(final_ids + off, newest.data, newest.len * sizeof(uint32_t));
        off += newest.len;
    }

    free(newest.data);
    for (size_t k = 0U; k < n_exchanges; k++) free(ex_bufs[k].data);
    free(ex_bufs);
    free(nl_ids);

    *out_ids = final_ids;
    *out_len = off;
    *out_dropped = keep_from;
    return SERVE_PROMPT_OK;

err_cleanup:
    for (size_t k = 0U; k < n_exchanges; k++) free(ex_bufs[k].data);
    free(ex_bufs);
    free(nl_ids);
    return SERVE_PROMPT_ERROR;
}

/* -------------------------------------------------------------------------
 * HTTP response writers, JSON string escaping, and SSE streaming
 * ------------------------------------------------------------------------- */

static const char *serve_status_reason(int code) {
    switch (code) {
        case 200: return "OK";
        case 400: return "Bad Request";
        case 401: return "Unauthorized";
        case 403: return "Forbidden";
        case 404: return "Not Found";
        case 405: return "Method Not Allowed";
        case 408: return "Request Timeout";
        case 411: return "Length Required";
        case 413: return "Payload Too Large";
        case 414: return "URI Too Long";
        case 415: return "Unsupported Media Type";
        case 431: return "Request Header Fields Too Large";
        case 500: return "Internal Server Error";
        default:  return "Error";
    }
}

static void serve_log_request(const char *method, size_t mlen, const char *path, size_t plen, int status) {
    char sm[16];
    char sp[129];
    size_t ml = (mlen < sizeof(sm) - 1U) ? mlen : (sizeof(sm) - 1U);
    size_t pl = (plen < sizeof(sp) - 1U) ? plen : (sizeof(sp) - 1U);
    for (size_t i = 0U; i < ml; i++) {
        unsigned char c = (unsigned char)method[i];
        sm[i] = (c >= 0x20U && c < 0x7FU) ? (char)c : '?';
    }
    sm[ml] = '\0';
    for (size_t i = 0U; i < pl; i++) {
        unsigned char c = (unsigned char)path[i];
        sp[i] = (c >= 0x20U && c < 0x7FU) ? (char)c : '?';
    }
    sp[pl] = '\0';
    fprintf(stderr, "HTTP %s %s %d\n", ml > 0U ? sm : "-", pl > 0U ? sp : "-", status);
    fflush(stderr);
}

static void serve_send_error(ServeSock fd, int status, const char *msg) {
    char body[512];
    int blen = snprintf(body, sizeof(body), "{\"error\":\"%s\"}\n", msg ? msg : "Request error");
    if (blen < 0 || (size_t)blen >= sizeof(body)) {
        blen = snprintf(body, sizeof(body), "{\"error\":\"Request error\"}\n");
    }
    char hdr[1024];
    int hlen = snprintf(
        hdr, sizeof(hdr),
        "HTTP/1.1 %d %s\r\n"
        "Content-Type: application/json; charset=utf-8\r\n"
        "Content-Length: %d\r\n"
        SERVE_SEC_HEADERS
        "\r\n",
        status, serve_status_reason(status), blen
    );
    if (hlen > 0 && (size_t)hlen < sizeof(hdr)) {
        if (serve_send_all(fd, (const uint8_t *)hdr, (size_t)hlen)) {
            (void)serve_send_all(fd, (const uint8_t *)body, (size_t)blen);
        }
    }
}

static void serve_send_asset(ServeSock fd, const WebAsset *asset, uint16_t bound_port) {
    char hdr[1024];
    int hlen = 0;
    if (asset->is_sandbox_frame) {
        /* Sandboxed opaque-origin iframe: framed only by our own page, can load scripts only
         * from this exact localhost server, and cannot fetch, connect, or load images. */
        hlen = snprintf(
            hdr, sizeof(hdr),
            "HTTP/1.1 200 OK\r\n"
            "Content-Type: %s\r\n"
            "Content-Length: %zu\r\n"
            "Content-Security-Policy: default-src 'none'; script-src http://127.0.0.1:%u http://localhost:%u; style-src 'none'; img-src 'none'; connect-src 'none'; frame-ancestors 'self'; base-uri 'none'; form-action 'none'\r\n"
            "X-Content-Type-Options: nosniff\r\n"
            "X-Frame-Options: SAMEORIGIN\r\n"
            "Referrer-Policy: no-referrer\r\n"
            "Cache-Control: no-store\r\n"
            "Connection: close\r\n"
            "\r\n",
            asset->content_type, asset->len, (unsigned)bound_port, (unsigned)bound_port
        );
    } else {
        hlen = snprintf(
            hdr, sizeof(hdr),
            "HTTP/1.1 200 OK\r\n"
            "Content-Type: %s\r\n"
            "Content-Length: %zu\r\n"
            SERVE_SEC_HEADERS
            "\r\n",
            asset->content_type, asset->len
        );
    }
    if (hlen > 0 && (size_t)hlen < sizeof(hdr)) {
        if (serve_send_all(fd, (const uint8_t *)hdr, (size_t)hlen)) {
            for (size_t i = 0U; i < asset->n_chunks; i++) {
                if (!serve_send_all(fd, (const uint8_t *)asset->chunks[i].data, asset->chunks[i].len)) {
                    return;
                }
            }
        }
    }
}

typedef struct {
    char *data;
    size_t len;
    size_t cap;
} StrBuf;

static bool sb_append(StrBuf *sb, const char *s, size_t n) {
    if (n == 0U) return true;
    if (n > SIZE_MAX - sb->len - 1U) return false;
    size_t need = sb->len + n + 1U;
    if (need > sb->cap) {
        size_t ncap = (sb->cap == 0U) ? 128U : sb->cap;
        while (ncap < need) {
            if (ncap > SIZE_MAX / 2U) {
                ncap = need;
                break;
            }
            ncap *= 2U;
        }
        char *next = (char *)realloc(sb->data, ncap);
        if (!next) return false;
        sb->data = next;
        sb->cap = ncap;
    }
    memcpy(sb->data + sb->len, s, n);
    sb->len += n;
    sb->data[sb->len] = '\0';
    return true;
}

static bool sb_append_cstr(StrBuf *sb, const char *s) {
    return sb_append(sb, s, strlen(s));
}

static bool sb_append_json_escaped(StrBuf *sb, const uint8_t *s, size_t len) {
    for (size_t i = 0U; i < len; i++) {
        uint8_t c = s[i];
        switch (c) {
            case '"':  if (!sb_append(sb, "\\\"", 2U)) return false; break;
            case '\\': if (!sb_append(sb, "\\\\", 2U)) return false; break;
            case '\b': if (!sb_append(sb, "\\b", 2U)) return false; break;
            case '\f': if (!sb_append(sb, "\\f", 2U)) return false; break;
            case '\n': if (!sb_append(sb, "\\n", 2U)) return false; break;
            case '\r': if (!sb_append(sb, "\\r", 2U)) return false; break;
            case '\t': if (!sb_append(sb, "\\t", 2U)) return false; break;
            default:
                if (c < 0x20U) {
                    char esc[7];
                    snprintf(esc, sizeof(esc), "\\u%04x", (unsigned)c);
                    if (!sb_append(sb, esc, 6U)) return false;
                } else {
                    char ch = (char)c;
                    if (!sb_append(sb, &ch, 1U)) return false;
                }
                break;
        }
    }
    return true;
}

static bool serve_sse_send_token(ServeSock fd, const uint8_t *utf8, size_t len) {
    if (len == 0U) {
        return true;
    }
    StrBuf sb = {0};
    bool ok = sb_append_cstr(&sb, "event: token\ndata: {\"text\":\"") &&
              sb_append_json_escaped(&sb, utf8, len) &&
              sb_append_cstr(&sb, "\"}\n\n");
    if (ok) {
        ok = serve_send_all(fd, (const uint8_t *)sb.data, sb.len);
    }
    free(sb.data);
    return ok;
}

static bool serve_sse_send_calc(ServeSock fd, const char *expr, const char *result) {
    StrBuf sb = {0};
    bool ok = sb_append_cstr(&sb, "event: calc\ndata: {\"expr\":\"") &&
              sb_append_json_escaped(&sb, (const uint8_t *)expr, strlen(expr)) &&
              sb_append_cstr(&sb, "\",\"result\":\"") &&
              sb_append_json_escaped(&sb, (const uint8_t *)result, strlen(result)) &&
              sb_append_cstr(&sb, "\"}\n\n");
    if (ok) {
        ok = serve_send_all(fd, (const uint8_t *)sb.data, sb.len);
    }
    free(sb.data);
    return ok;
}

static bool serve_sse_send_done(
    ServeSock fd,
    const char *ended,
    size_t prompt_tokens,
    size_t generated_tokens,
    size_t dropped_exchanges,
    double ms_to_first_token,
    double tokens_per_s
) {
    char buf[512];
    int n = snprintf(
        buf, sizeof(buf),
        "event: done\ndata: {\"ended\":\"%s\",\"prompt_tokens\":%zu,\"generated_tokens\":%zu,"
        "\"dropped_exchanges\":%zu,\"ms_to_first_token\":%.2f,\"tokens_per_s\":%.2f}\n\n",
        ended, prompt_tokens, generated_tokens, dropped_exchanges,
        isfinite(ms_to_first_token) ? ms_to_first_token : 0.0,
        isfinite(tokens_per_s) ? tokens_per_s : 0.0
    );
    if (n <= 0 || (size_t)n >= sizeof(buf)) {
        return false;
    }
    return serve_send_all(fd, (const uint8_t *)buf, (size_t)n);
}

static bool serve_sse_send_error(ServeSock fd, const char *msg) {
    StrBuf sb = {0};
    bool ok = sb_append_cstr(&sb, "event: error\ndata: {\"message\":\"") &&
              sb_append_json_escaped(&sb, (const uint8_t *)msg, strlen(msg)) &&
              sb_append_cstr(&sb, "\"}\n\n");
    if (ok) {
        ok = serve_send_all(fd, (const uint8_t *)sb.data, sb.len);
    }
    free(sb.data);
    return ok;
}

/* Incremental UTF-8 decoder for byte-level BPE streaming:
 * Holds incomplete valid trailing bytes (0..3 bytes) across token boundaries,
 * emits all complete valid UTF-8 immediately, replaces invalid bytes with U+FFFD.
 */
typedef struct {
    uint8_t pend[4];
    size_t pend_len;
} Utf8StreamState;

static bool utf8_stream_push_and_send(
    ServeSock fd,
    Utf8StreamState *st,
    const uint8_t *in,
    size_t in_len,
    bool flush_all
) {
    static const uint8_t REPL[3] = {0xEFU, 0xBFU, 0xBDU};
    size_t total = st->pend_len + in_len;
    if (total == 0U) {
        return true;
    }

    uint8_t *comb = (uint8_t *)malloc(total);
    if (!comb) {
        return false;
    }
    if (st->pend_len > 0U) {
        memcpy(comb, st->pend, st->pend_len);
    }
    if (in_len > 0U) {
        memcpy(comb + st->pend_len, in, in_len);
    }
    st->pend_len = 0U;

    StrBuf out = {0};
    size_t i = 0U;
    bool ok = true;
    while (i < total) {
        uint8_t b0 = comb[i];
        if (b0 < 0x80U) {
            ok = sb_append(&out, (const char *)(comb + i), 1U);
            i += 1U;
        } else if (b0 >= 0xC2U && b0 <= 0xDFU) {
            if (i + 1U >= total) {
                if (!flush_all) {
                    st->pend[0] = b0;
                    st->pend_len = 1U;
                    break;
                }
                ok = sb_append(&out, (const char *)REPL, 3U);
                i += 1U;
            } else if ((comb[i + 1U] & 0xC0U) == 0x80U) {
                ok = sb_append(&out, (const char *)(comb + i), 2U);
                i += 2U;
            } else {
                ok = sb_append(&out, (const char *)REPL, 3U);
                i += 1U;
            }
        } else if (b0 >= 0xE0U && b0 <= 0xEFU) {
            uint8_t lo = (b0 == 0xE0U) ? 0xA0U : 0x80U;
            uint8_t hi = (b0 == 0xEDU) ? 0x9FU : 0xBFU;
            if (i + 1U >= total) {
                if (!flush_all) {
                    st->pend[0] = b0;
                    st->pend_len = 1U;
                    break;
                }
                ok = sb_append(&out, (const char *)REPL, 3U);
                i += 1U;
            } else if (comb[i + 1U] < lo || comb[i + 1U] > hi) {
                ok = sb_append(&out, (const char *)REPL, 3U);
                i += 1U;
            } else if (i + 2U >= total) {
                if (!flush_all) {
                    st->pend[0] = b0;
                    st->pend[1] = comb[i + 1U];
                    st->pend_len = 2U;
                    break;
                }
                ok = sb_append(&out, (const char *)REPL, 3U);
                i += 2U;
            } else if ((comb[i + 2U] & 0xC0U) == 0x80U) {
                ok = sb_append(&out, (const char *)(comb + i), 3U);
                i += 3U;
            } else {
                ok = sb_append(&out, (const char *)REPL, 3U);
                i += 2U;
            }
        } else if (b0 >= 0xF0U && b0 <= 0xF4U) {
            uint8_t lo = (b0 == 0xF0U) ? 0x90U : 0x80U;
            uint8_t hi = (b0 == 0xF4U) ? 0x8FU : 0xBFU;
            if (i + 1U >= total) {
                if (!flush_all) {
                    st->pend[0] = b0;
                    st->pend_len = 1U;
                    break;
                }
                ok = sb_append(&out, (const char *)REPL, 3U);
                i += 1U;
            } else if (comb[i + 1U] < lo || comb[i + 1U] > hi) {
                ok = sb_append(&out, (const char *)REPL, 3U);
                i += 1U;
            } else if (i + 2U >= total) {
                if (!flush_all) {
                    st->pend[0] = b0;
                    st->pend[1] = comb[i + 1U];
                    st->pend_len = 2U;
                    break;
                }
                ok = sb_append(&out, (const char *)REPL, 3U);
                i += 2U;
            } else if ((comb[i + 2U] & 0xC0U) != 0x80U) {
                ok = sb_append(&out, (const char *)REPL, 3U);
                i += 2U;
            } else if (i + 3U >= total) {
                if (!flush_all) {
                    st->pend[0] = b0;
                    st->pend[1] = comb[i + 1U];
                    st->pend[2] = comb[i + 2U];
                    st->pend_len = 3U;
                    break;
                }
                ok = sb_append(&out, (const char *)REPL, 3U);
                i += 3U;
            } else if ((comb[i + 3U] & 0xC0U) == 0x80U) {
                ok = sb_append(&out, (const char *)(comb + i), 4U);
                i += 4U;
            } else {
                ok = sb_append(&out, (const char *)REPL, 3U);
                i += 3U;
            }
        } else {
            ok = sb_append(&out, (const char *)REPL, 3U);
            i += 1U;
        }
        if (!ok) {
            break;
        }
    }

    free(comb);
    if (ok && out.len > 0U) {
        ok = serve_sse_send_token(fd, (const uint8_t *)out.data, out.len);
    }
    free(out.data);
    return ok;
}

/* -------------------------------------------------------------------------
 * Streaming chat generation handler
 * ------------------------------------------------------------------------- */

static bool serve_emit_sampled_token(
    ServeSock fd,
    const XlmServeConfig *cfg,
    const XlmServeOps *ops,
    uint32_t tok,
    Utf8StreamState *utf8_st,
    bool *in_calc,
    StrBuf *calc_raw
) {
    if (tok == cfg->calc_id) {
        if (!utf8_stream_push_and_send(fd, utf8_st, NULL, 0U, true)) {
            return false;
        }
        if (*in_calc && calc_raw->len > 0U) {
            /* Previous <|calc|> never saw <|result|>; flush it as text. */
            if (!utf8_stream_push_and_send(fd, utf8_st, (const uint8_t *)calc_raw->data, calc_raw->len, true)) {
                return false;
            }
        }
        calc_raw->len = 0U;
        *in_calc = true;
        return true;
    }

    const uint8_t *tptr = NULL;
    uint32_t tlen = 0U;
    if (!ops->token_bytes(ops->ctx, tok, &tptr, &tlen)) {
        return true;
    }
    if (*in_calc) {
        if (calc_raw->len < 512U) {
            (void)sb_append(calc_raw, (const char *)tptr, (size_t)tlen);
        }
        return true;
    }
    return utf8_stream_push_and_send(fd, utf8_st, tptr, (size_t)tlen, false);
}

static void serve_handle_chat_stream(
    ServeSock fd,
    const XlmServeConfig *cfg,
    const XlmServeOps *ops,
    const uint32_t *prompt_ids,
    size_t n_prompt,
    size_t dropped_exchanges
) {
    static const char SSE_HDR[] =
        "HTTP/1.1 200 OK\r\n"
        "Content-Type: text/event-stream; charset=utf-8\r\n"
        "X-Accel-Buffering: no\r\n"
        SERVE_SEC_HEADERS
        "\r\n";

    if (!serve_send_all(fd, (const uint8_t *)SSE_HDR, sizeof(SSE_HDR) - 1U)) {
        return;
    }

    uint32_t effective_ctx = (cfg->max_seq < XLM_SERVE_CONTEXT_CAP)
        ? cfg->max_seq
        : XLM_SERVE_CONTEXT_CAP;

    ServeIdBuf gen = {0};
    Utf8StreamState utf8_st;
    memset(&utf8_st, 0, sizeof(utf8_st));
    StrBuf calc_raw = {0};
    bool in_calc = false;
    bool client_ok = true;
    bool internal_err = false;
    const char *ended = "max_new";

    uint64_t rng_state = cfg->seed;
    double t_req0 = ops->now_fn();
    double t_last_prompt0 = t_req0;
    double t_first = t_req0;
    uint32_t model_steps = 0U;
    uint32_t calc_calls = 0U;
    bool stopped = false;

    /* Prefill prompt tokens 0 .. n_prompt - 1 */
    for (size_t i = 0U; i < n_prompt; i++) {
        if ((i & 15U) == 0U && (g_serve_stop || serve_client_disconnected(fd))) {
            client_ok = false;
            break;
        }
        bool is_last = (i + 1U == n_prompt);
        if (is_last) {
            t_last_prompt0 = ops->now_fn();
        }
        ops->forward_fn(ops->ctx, prompt_ids[i], (uint32_t)i, is_last);
        if (is_last) {
            uint32_t tok0 = ops->sample_fn(ops->ctx, cfg->temp, cfg->top_p, &rng_state);
            t_first = ops->now_fn();
            if (!sidbuf_push_one(&gen, tok0)) {
                internal_err = true;
                break;
            }
            model_steps = 1U;
            if (tok0 == cfg->eos_id) {
                ended = "eos";
                stopped = true;
            } else if (tok0 != cfg->result_id) {
                if (!serve_emit_sampled_token(fd, cfg, ops, tok0, &utf8_st, &in_calc, &calc_raw)) {
                    client_ok = false;
                }
            }
        }
    }

    uint32_t cur_pos = (uint32_t)n_prompt;
    size_t fed_gen = 0U;

    while (client_ok && !internal_err && !stopped && gen.len > 0U) {
        if (g_serve_stop || serve_client_disconnected(fd)) {
            client_ok = false;
            break;
        }

        if (gen.data[gen.len - 1U] == cfg->result_id) {
            calc_calls++;
            if (calc_calls > cfg->calc_max_calls) {
                ended = "calc_loop";
                stopped = true;
                break;
            }
            uint32_t *tool_ids = NULL;
            size_t tool_n = 0U;
            char expr_out[256];
            char res_out[64];
            expr_out[0] = '\0';
            res_out[0] = '\0';
            if (!ops->calc_tool(ops->ctx, gen.data, gen.len, &tool_ids, &tool_n,
                                expr_out, sizeof(expr_out), res_out, sizeof(res_out))) {
                internal_err = true;
                break;
            }
            in_calc = false;
            calc_raw.len = 0U;
            if (!utf8_stream_push_and_send(fd, &utf8_st, NULL, 0U, true) ||
                !serve_sse_send_calc(fd, expr_out, res_out)) {
                free(tool_ids);
                client_ok = false;
                break;
            }
            if (!sidbuf_push(&gen, tool_ids, tool_n)) {
                free(tool_ids);
                internal_err = true;
                break;
            }
            free(tool_ids);
        }

        if (model_steps >= cfg->max_new) {
            ended = "max_new";
            stopped = true;
            break;
        }

        size_t pending = gen.len - fed_gen;
        if (pending > (size_t)effective_ctx - (size_t)cur_pos) {
            ended = "max_seq";
            stopped = true;
            break;
        }

        for (size_t j = fed_gen; j < gen.len; j++) {
            if (g_serve_stop || serve_client_disconnected(fd)) {
                client_ok = false;
                break;
            }
            bool is_last = (j + 1U == gen.len);
            ops->forward_fn(ops->ctx, gen.data[j], cur_pos, is_last);
            cur_pos++;
        }
        if (!client_ok) {
            break;
        }
        fed_gen = gen.len;

        uint32_t next_tok = ops->sample_fn(ops->ctx, cfg->temp, cfg->top_p, &rng_state);
        if (!sidbuf_push_one(&gen, next_tok)) {
            internal_err = true;
            break;
        }
        model_steps++;

        if (next_tok == cfg->eos_id) {
            ended = "eos";
            stopped = true;
            break;
        }
        if (next_tok != cfg->result_id) {
            if (!serve_emit_sampled_token(fd, cfg, ops, next_tok, &utf8_st, &in_calc, &calc_raw)) {
                client_ok = false;
                break;
            }
        }
    }

    double t_end = ops->now_fn();

    if (client_ok) {
        if (internal_err) {
            (void)serve_sse_send_error(fd, "Internal generation error");
        } else {
            if (in_calc && calc_raw.len > 0U) {
                client_ok = utf8_stream_push_and_send(
                    fd, &utf8_st, (const uint8_t *)calc_raw.data, calc_raw.len, true);
            }
            if (client_ok) {
                client_ok = utf8_stream_push_and_send(fd, &utf8_st, NULL, 0U, true);
            }
            if (client_ok) {
                double ms_ttft = (t_first - t_req0) * 1000.0;
                double tps = 0.0;
                if (model_steps > 1U) {
                    double dec_s = t_end - t_first;
                    if (dec_s > 0.0) {
                        tps = (double)(model_steps - 1U) / dec_s;
                    }
                } else if (model_steps == 1U) {
                    double step_s = t_first - t_last_prompt0;
                    if (step_s > 0.0) {
                        tps = 1.0 / step_s;
                    }
                }
                (void)serve_sse_send_done(
                    fd, ended, n_prompt, (size_t)model_steps,
                    dropped_exchanges, ms_ttft, tps
                );
            }
        }
    }

    free(calc_raw.data);
    free(gen.data);
}

/* -------------------------------------------------------------------------
 * Per-connection HTTP request dispatch
 * ------------------------------------------------------------------------- */

static void serve_handle_client(
    ServeSock client_fd,
    uint16_t bound_port,
    const char token[64],
    const XlmServeConfig *cfg,
    const XlmServeOps *ops,
    ServeLaunchFile *launch_file
) {
    serve_sock_set_timeouts(client_fd);

    /* Head buffer holds at most request line (8 KiB) + \r\n + headers (16 KiB) + \r\n + slack. */
    const size_t head_cap = SERVE_MAX_REQ_LINE + SERVE_MAX_HEADERS_BYTES + 256U;
    uint8_t *head_buf = (uint8_t *)malloc(head_cap);
    if (!head_buf) {
        serve_send_error(client_fd, 500, "Out of memory");
        serve_log_request("-", 1U, "-", 1U, 500);
        return;
    }

    double deadline = ops->now_fn() + SERVE_READ_TIMEOUT_SEC;
    size_t head_len = 0U;
    HttpReq req;
    memset(&req, 0, sizeof(req));
    int parse_rc = -1;

    while (parse_rc == -1) {
        double rem = deadline - ops->now_fn();
        if (rem <= 0.0) {
            serve_send_error(client_fd, 408, "Request timeout");
            serve_log_request("-", 1U, "-", 1U, 408);
            free(head_buf);
            return;
        }
        int wait_ms = (int)(rem * 1000.0);
        if (wait_ms < 1) wait_ms = 1;
        int wr = serve_wait_readable(client_fd, wait_ms);
        if (wr == 0) {
            serve_send_error(client_fd, 408, "Request timeout");
            serve_log_request("-", 1U, "-", 1U, 408);
            free(head_buf);
            return;
        }
        if (wr < 0) {
            free(head_buf);
            return;
        }

        size_t avail = head_cap - head_len;
        if (avail == 0U) {
            parse_rc = 431;
            break;
        }
#ifdef _WIN32
        int n = recv(client_fd, (char *)(head_buf + head_len), (int)avail, 0);
        if (n <= 0) {
            if (head_len > 0U) {
                serve_send_error(client_fd, 400, "Malformed HTTP request");
                serve_log_request("-", 1U, "-", 1U, 400);
            }
            free(head_buf);
            return;
        }
        head_len += (size_t)n;
#else
        ssize_t n = recv(client_fd, head_buf + head_len, avail, 0);
        if (n < 0) {
            if (errno == EINTR) {
                if (g_serve_stop) {
                    free(head_buf);
                    return;
                }
                continue;
            }
            if (errno == EAGAIN || errno == EWOULDBLOCK) {
                serve_send_error(client_fd, 408, "Request timeout");
                serve_log_request("-", 1U, "-", 1U, 408);
            }
            free(head_buf);
            return;
        }
        if (n == 0) {
            if (head_len > 0U) {
                serve_send_error(client_fd, 400, "Malformed HTTP request");
                serve_log_request("-", 1U, "-", 1U, 400);
            }
            free(head_buf);
            return;
        }
        head_len += (size_t)n;
#endif
        parse_rc = serve_parse_http_head(head_buf, head_len, &req);
    }

    if (parse_rc != 0) {
        const char *msg = (parse_rc == 414) ? "Request line too long"
                        : (parse_rc == 431) ? "Request headers too large"
                        : "Malformed HTTP request";
        serve_send_error(client_fd, parse_rc, msg);
        serve_log_request(req.method, req.method_len, req.target, req.path_len, parse_rc);
        free(head_buf);
        return;
    }

    /* Host check on EVERY request (DNS-rebinding defense). */
    if (!serve_host_allowed(&req, bound_port)) {
        serve_send_error(client_fd, 403, "Forbidden host");
        serve_log_request(req.method, req.method_len, req.target, req.path_len, 403);
        free(head_buf);
        return;
    }

    /* Route: /api/chat */
    if (req.path_len == 9U && memcmp(req.target, "/api/chat", 9U) == 0) {
        if (!(req.method_len == 4U && memcmp(req.method, "POST", 4U) == 0)) {
            serve_send_error(client_fd, 405, "Method not allowed");
            serve_log_request(req.method, req.method_len, req.target, req.path_len, 405);
            free(head_buf);
            return;
        }
        if (!serve_origin_allowed(&req, bound_port)) {
            serve_send_error(client_fd, 403, "Forbidden origin");
            serve_log_request(req.method, req.method_len, req.target, req.path_len, 403);
            free(head_buf);
            return;
        }
        if (!req.has_token || req.dup_token || !serve_ct_token_equal(req.token, req.token_len, token)) {
            serve_send_error(client_fd, 401, "Unauthorized");
            serve_log_request(req.method, req.method_len, req.target, req.path_len, 401);
            free(head_buf);
            return;
        }
        /* First authenticated request deletes the --open launch file immediately. */
        serve_launch_file_delete(launch_file);

        if (!serve_content_type_is_json(&req)) {
            serve_send_error(client_fd, 415, "Content-Type must be application/json");
            serve_log_request(req.method, req.method_len, req.target, req.path_len, 415);
            free(head_buf);
            return;
        }
        if (req.has_transfer_encoding || req.dup_content_length) {
            serve_send_error(client_fd, 400, "Invalid Content-Length or Transfer-Encoding");
            serve_log_request(req.method, req.method_len, req.target, req.path_len, 400);
            free(head_buf);
            return;
        }
        if (!req.has_content_length) {
            serve_send_error(client_fd, 411, "Content-Length required");
            serve_log_request(req.method, req.method_len, req.target, req.path_len, 411);
            free(head_buf);
            return;
        }
        if (req.content_length > (uint64_t)SERVE_MAX_BODY_BYTES) {
            serve_send_error(client_fd, 413, "Request body exceeds 64 KiB limit");
            serve_log_request(req.method, req.method_len, req.target, req.path_len, 413);
            free(head_buf);
            return;
        }
        if (req.content_length == 0U) {
            serve_send_error(client_fd, 400, "Empty request body");
            serve_log_request(req.method, req.method_len, req.target, req.path_len, 400);
            free(head_buf);
            return;
        }

        size_t want_body = (size_t)req.content_length;
        uint8_t *body = (uint8_t *)malloc(want_body);
        if (!body) {
            serve_send_error(client_fd, 500, "Out of memory");
            serve_log_request(req.method, req.method_len, req.target, req.path_len, 500);
            free(head_buf);
            return;
        }
        size_t already = head_len - req.head_total_len;
        if (already > want_body) {
            already = want_body;
        }
        if (already > 0U) {
            memcpy(body, head_buf + req.head_total_len, already);
        }
        free(head_buf);
        head_buf = NULL;

        size_t body_got = already;
        while (body_got < want_body) {
            double rem = deadline - ops->now_fn();
            if (rem <= 0.0) {
                serve_send_error(client_fd, 408, "Request timeout");
                serve_log_request(req.method, req.method_len, req.target, req.path_len, 408);
                free(body);
                return;
            }
            int wait_ms = (int)(rem * 1000.0);
            if (wait_ms < 1) wait_ms = 1;
            int wr = serve_wait_readable(client_fd, wait_ms);
            if (wr == 0) {
                serve_send_error(client_fd, 408, "Request timeout");
                serve_log_request(req.method, req.method_len, req.target, req.path_len, 408);
                free(body);
                return;
            }
            if (wr < 0) {
                free(body);
                return;
            }
#ifdef _WIN32
            int n = recv(client_fd, (char *)(body + body_got), (int)(want_body - body_got), 0);
            if (n <= 0) {
                serve_send_error(client_fd, 400, "Incomplete request body");
                serve_log_request(req.method, req.method_len, req.target, req.path_len, 400);
                free(body);
                return;
            }
            body_got += (size_t)n;
#else
            ssize_t n = recv(client_fd, body + body_got, want_body - body_got, 0);
            if (n < 0) {
                if (errno == EINTR) {
                    if (g_serve_stop) {
                        free(body);
                        return;
                    }
                    continue;
                }
                serve_send_error(client_fd, 408, "Request timeout");
                serve_log_request(req.method, req.method_len, req.target, req.path_len, 408);
                free(body);
                return;
            }
            if (n == 0) {
                serve_send_error(client_fd, 400, "Incomplete request body");
                serve_log_request(req.method, req.method_len, req.target, req.path_len, 400);
                free(body);
                return;
            }
            body_got += (size_t)n;
#endif
        }

        ChatRequest chat_req;
        if (!serve_parse_chat_json(body, body_got, ops->has_non_ws_utf8, &chat_req)) {
            free(body);
            serve_send_error(client_fd, 400, "Invalid chat JSON payload");
            serve_log_request(req.method, req.method_len, req.target, req.path_len, 400);
            return;
        }
        free(body);

        uint32_t *prompt_ids = NULL;
        size_t n_prompt = 0U;
        size_t dropped = 0U;
        ServePromptStatus pst = serve_build_prompt(
            cfg, ops, &chat_req, &prompt_ids, &n_prompt, &dropped);
        chat_request_free(&chat_req);

        if (pst == SERVE_PROMPT_TOO_LARGE) {
            serve_send_error(
                client_fd, 413,
                "Your message is too long for Vyom's 1,024-token memory limit."
            );
            serve_log_request(req.method, req.method_len, req.target, req.path_len, 413);
            return;
        }
        if (pst != SERVE_PROMPT_OK) {
            serve_send_error(client_fd, 500, "Failed to prepare prompt");
            serve_log_request(req.method, req.method_len, req.target, req.path_len, 500);
            return;
        }

        serve_log_request(req.method, req.method_len, req.target, req.path_len, 200);
        serve_handle_chat_stream(client_fd, cfg, ops, prompt_ids, n_prompt, dropped);
        free(prompt_ids);
        return;
    }

    /* Static embedded assets: exact path match, no query string, GET only. */
    if (!req.has_query) {
        for (size_t i = 0U; i < WEB_ASSET_COUNT; i++) {
            const WebAsset *a = &WEB_ASSETS[i];
            if (req.target_len == strlen(a->path) && memcmp(req.target, a->path, req.target_len) == 0) {
                if (!(req.method_len == 3U && memcmp(req.method, "GET", 3U) == 0)) {
                    serve_send_error(client_fd, 405, "Method not allowed");
                    serve_log_request(req.method, req.method_len, req.target, req.path_len, 405);
                    free(head_buf);
                    return;
                }
                serve_send_asset(client_fd, a, bound_port);
                serve_log_request(req.method, req.method_len, req.target, req.path_len, 200);
                free(head_buf);
                return;
            }
        }
    }

    serve_send_error(client_fd, 404, "Not found");
    serve_log_request(req.method, req.method_len, req.target, req.path_len, 404);
    free(head_buf);
}

/* -------------------------------------------------------------------------
 * Public entry point: xlm_serve_run()
 * ------------------------------------------------------------------------- */

int xlm_serve_run(const XlmServeConfig *cfg, const XlmServeOps *ops) {
    if (!cfg || !ops) {
        return 1;
    }

    /* Generate 256-bit token from OS CSPRNG; refuse to start on failure. */
    uint8_t tok_bytes[32];
    if (!serve_csprng_bytes(tok_bytes, sizeof(tok_bytes))) {
        fprintf(stderr, "error: OS CSPRNG failed; refusing to start server\n");
        return 1;
    }
    char token[65];
    serve_hex_encode(tok_bytes, sizeof(tok_bytes), token);

#ifdef _WIN32
    WSADATA wsa;
    if (WSAStartup(MAKEWORD(2, 2), &wsa) != 0) {
        fprintf(stderr, "error: WSAStartup failed\n");
        return 1;
    }
#else
    (void)signal(SIGPIPE, SIG_IGN);
    struct sigaction sa;
    memset(&sa, 0, sizeof(sa));
    sa.sa_handler = serve_sig_handler;
    sigemptyset(&sa.sa_mask);
    sa.sa_flags = 0; /* no SA_RESTART so accept() unblocks cleanly */
    (void)sigaction(SIGINT, &sa, NULL);
    (void)sigaction(SIGTERM, &sa, NULL);
#endif
#ifdef _WIN32
    (void)signal(SIGINT, serve_sig_handler);
    (void)signal(SIGTERM, serve_sig_handler);
#endif

    ServeSock listen_fd = socket(AF_INET, SOCK_STREAM, 0);
    if (listen_fd == SERVE_INVALID_SOCK) {
        fprintf(stderr, "error: failed to create TCP socket\n");
#ifdef _WIN32
        WSACleanup();
#endif
        return 1;
    }

#ifndef _WIN32
    int reuse = 1;
    (void)setsockopt(listen_fd, SOL_SOCKET, SO_REUSEADDR, &reuse, (socklen_t)sizeof(reuse));
#endif

    struct sockaddr_in addr;
    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK); /* 127.0.0.1 ONLY */
    addr.sin_port = htons(cfg->port);

    if (bind(listen_fd, (struct sockaddr *)&addr, (socklen_t)sizeof(addr)) != 0) {
        fprintf(stderr, "error: failed to bind 127.0.0.1:%u\n", (unsigned)cfg->port);
        serve_sock_close(listen_fd);
#ifdef _WIN32
        WSACleanup();
#endif
        return 1;
    }

    if (listen(listen_fd, 16) != 0) {
        fprintf(stderr, "error: failed to listen on 127.0.0.1:%u\n", (unsigned)cfg->port);
        serve_sock_close(listen_fd);
#ifdef _WIN32
        WSACleanup();
#endif
        return 1;
    }

    struct sockaddr_in bound_addr;
    socklen_t bound_len = (socklen_t)sizeof(bound_addr);
    if (getsockname(listen_fd, (struct sockaddr *)&bound_addr, &bound_len) != 0) {
        fprintf(stderr, "error: getsockname failed\n");
        serve_sock_close(listen_fd);
#ifdef _WIN32
        WSACleanup();
#endif
        return 1;
    }
    uint16_t bound_port = ntohs(bound_addr.sin_port);

    fprintf(stdout, "Vyom is running at http://127.0.0.1:%u/#t=%s\n", (unsigned)bound_port, token);
    fflush(stdout);

    ServeLaunchFile launch_file;
    memset(&launch_file, 0, sizeof(launch_file));
    if (cfg->open_browser) {
        if (!serve_launch_browser(bound_port, token, &launch_file)) {
            fprintf(stderr, "warning: failed to launch browser automatically\n");
        }
    }

    g_serve_stop = 0;
    while (!g_serve_stop) {
        int wr = serve_wait_readable(listen_fd, 250);
        if (wr <= 0) {
            continue;
        }
        ServeSock client_fd = accept(listen_fd, NULL, NULL);
        if (client_fd == SERVE_INVALID_SOCK) {
            continue;
        }
        serve_handle_client(client_fd, bound_port, token, cfg, ops, &launch_file);
        serve_sock_graceful_close(client_fd, ops->now_fn);
    }

    serve_launch_file_delete(&launch_file);
    serve_sock_close(listen_fd);
#ifdef _WIN32
    WSACleanup();
#endif
    return 0;
}

/* -------------------------------------------------------------------------
 * Standalone prompt-parity CLI & ASan/UBSan parser fuzz entry points
 * ------------------------------------------------------------------------- */

static bool serve_read_file_all(const char *path, size_t max_bytes, uint8_t **out_buf, size_t *out_len) {
    *out_buf = NULL;
    *out_len = 0U;
    FILE *fp = fopen(path, "rb");
    if (!fp) {
        return false;
    }
    if (fseek(fp, 0, SEEK_END) != 0) {
        fclose(fp);
        return false;
    }
    long sz = ftell(fp);
    if (sz < 0 || (uint64_t)sz > (uint64_t)max_bytes) {
        fclose(fp);
        return false;
    }
    if (fseek(fp, 0, SEEK_SET) != 0) {
        fclose(fp);
        return false;
    }
    size_t len = (size_t)sz;
    uint8_t *buf = (uint8_t *)malloc(len > 0U ? len : 1U);
    if (!buf) {
        fclose(fp);
        return false;
    }
    if (len > 0U && fread(buf, 1U, len, fp) != len) {
        free(buf);
        fclose(fp);
        return false;
    }
    fclose(fp);
    *out_buf = buf;
    *out_len = len;
    return true;
}

int xlm_serve_prompt_ids_cli(const XlmServeConfig *cfg, const XlmServeOps *ops, const char *json_path) {
    uint8_t *raw = NULL;
    size_t raw_len = 0U;
    if (!serve_read_file_all(json_path, SERVE_MAX_BODY_BYTES + 1024U, &raw, &raw_len)) {
        fprintf(stderr, "error: failed to read JSON file '%s'\n", json_path);
        return 1;
    }
    if (raw_len > SERVE_MAX_BODY_BYTES) {
        fprintf(stdout, "status: 413\n");
        free(raw);
        return 1;
    }
    ChatRequest cr;
    if (!serve_parse_chat_json(raw, raw_len, ops->has_non_ws_utf8, &cr)) {
        fprintf(stdout, "status: 400\n");
        free(raw);
        return 1;
    }
    free(raw);

    uint32_t *ids = NULL;
    size_t n_ids = 0U;
    size_t dropped = 0U;
    ServePromptStatus pst = serve_build_prompt(cfg, ops, &cr, &ids, &n_ids, &dropped);
    chat_request_free(&cr);

    if (pst == SERVE_PROMPT_TOO_LARGE) {
        fprintf(stdout, "status: 413\n");
        return 1;
    }
    if (pst != SERVE_PROMPT_OK) {
        fprintf(stdout, "status: 500\n");
        return 1;
    }

    fprintf(stdout, "status: 200\ndropped: %zu\nids: ", dropped);
    for (size_t i = 0U; i < n_ids; i++) {
        if (i > 0U) fputc(',', stdout);
        fprintf(stdout, "%" PRIu32, ids[i]);
    }
    fputc('\n', stdout);
    free(ids);
    return (fflush(stdout) == 0 && !ferror(stdout)) ? 0 : 1;
}

int xlm_serve_fuzz_http_file(const char *path, uint16_t port) {
    uint8_t *raw = NULL;
    size_t raw_len = 0U;
    if (!serve_read_file_all(path, 256U * 1024U, &raw, &raw_len)) {
        return 1;
    }
    HttpReq req;
    int rc = serve_parse_http_head(raw, raw_len, &req);
    if (rc != 0) {
        free(raw);
        return 1;
    }
    bool ok = serve_host_allowed(&req, port);
    if (ok && req.path_len == 9U && memcmp(req.target, "/api/chat", 9U) == 0) {
        ok = (req.method_len == 4U && memcmp(req.method, "POST", 4U) == 0) &&
             serve_origin_allowed(&req, port) &&
             serve_content_type_is_json(&req) &&
             req.has_content_length && !req.dup_content_length &&
             !req.has_transfer_encoding &&
             req.content_length <= (uint64_t)SERVE_MAX_BODY_BYTES;
    }
    free(raw);
    return ok ? 0 : 1;
}

int xlm_serve_fuzz_json_file(const char *path, bool (*has_non_ws_utf8)(const uint8_t *, size_t)) {
    uint8_t *raw = NULL;
    size_t raw_len = 0U;
    if (!serve_read_file_all(path, 256U * 1024U, &raw, &raw_len)) {
        return 1;
    }
    ChatRequest cr;
    bool ok = serve_parse_chat_json(raw, raw_len, has_non_ws_utf8, &cr);
    chat_request_free(&cr);
    free(raw);
    return ok ? 0 : 1;
}

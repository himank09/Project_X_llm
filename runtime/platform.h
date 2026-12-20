/*
 * platform.h - Thin OS portability layer for runtime/xlm.c (Contract W5, D20/D25)
 *
 * Isolates all POSIX and Win32 calls (file I/O, mmap, threads, mutexes,
 * condition variables, CPU count, monotonic clock, and Windows wmain UTF-16->UTF-8
 * conversion) so xlm.c and sibling headers make no direct OS/POSIX calls.
 */

#ifndef XLM_PLATFORM_H
#define XLM_PLATFORM_H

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

#include <errno.h>
#include <fcntl.h>
#include <io.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>
#include <windows.h>

#ifndef XLM_NO_THREADS
#include <intrin.h>
#include <process.h>
#endif

#else /* POSIX */

#if defined(__APPLE__) && !defined(_DARWIN_C_SOURCE)
#define _DARWIN_C_SOURCE
#endif
#ifndef _POSIX_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#endif

#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#ifndef XLM_NO_THREADS
#include <pthread.h>
#endif

#endif /* _WIN32 */

/* -------------------------------------------------------------------------
 * Monotonic clock and CPU count
 * ------------------------------------------------------------------------- */

static inline double xlm_now(void) {
#ifdef _WIN32
    LARGE_INTEGER freq;
    LARGE_INTEGER ctr;
    if (!QueryPerformanceFrequency(&freq) || freq.QuadPart <= 0 ||
        !QueryPerformanceCounter(&ctr)) {
        return 0.0;
    }
    return (double)ctr.QuadPart / (double)freq.QuadPart;
#else
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0) {
        return 0.0;
    }
    return (double)ts.tv_sec + (double)ts.tv_nsec * 1e-9;
#endif
}

static inline uint32_t xlm_ncpu(void) {
#ifdef _WIN32
    DWORD n = GetActiveProcessorCount(ALL_PROCESSOR_GROUPS);
    return (n > 0U) ? (uint32_t)n : 1U;
#elif defined(_SC_NPROCESSORS_ONLN)
    long n = sysconf(_SC_NPROCESSORS_ONLN);
    return (n > 0) ? (uint32_t)n : 1U;
#else
    return 4U;
#endif
}

/* -------------------------------------------------------------------------
 * Threads, mutexes, condition variables, and spin pause (when threaded)
 * ------------------------------------------------------------------------- */

#ifndef XLM_NO_THREADS

static inline void xlm_cpu_relax(void) {
#ifdef _WIN32
#if defined(_M_X64) || defined(_M_IX86)
    _mm_pause();
#elif defined(_M_ARM64)
    __yield();
#endif
#else
#if defined(__aarch64__)
    __asm__ __volatile__("yield" ::: "memory");
#elif defined(__x86_64__) || defined(__i386__)
    __asm__ __volatile__("pause" ::: "memory");
#endif
#endif
}

#ifdef _WIN32

typedef HANDLE xlm_thread_t;
typedef SRWLOCK xlm_mutex_t;
typedef CONDITION_VARIABLE xlm_cond_t;
typedef unsigned (__stdcall *xlm_thread_fn)(void *);

#define XLM_THREAD_RET unsigned __stdcall
#define XLM_THREAD_RETURN_ZERO return 0U

static inline int xlm_mutex_init(xlm_mutex_t *m) {
    InitializeSRWLock(m);
    return 0;
}

static inline void xlm_mutex_destroy(xlm_mutex_t *m) {
    (void)m;
}

static inline void xlm_mutex_lock(xlm_mutex_t *m) {
    AcquireSRWLockExclusive(m);
}

static inline void xlm_mutex_unlock(xlm_mutex_t *m) {
    ReleaseSRWLockExclusive(m);
}

static inline int xlm_cond_init(xlm_cond_t *c) {
    InitializeConditionVariable(c);
    return 0;
}

static inline void xlm_cond_destroy(xlm_cond_t *c) {
    (void)c;
}

static inline void xlm_cond_wait(xlm_cond_t *c, xlm_mutex_t *m) {
    (void)SleepConditionVariableSRW(c, m, INFINITE, 0);
}

static inline void xlm_cond_signal(xlm_cond_t *c) {
    WakeConditionVariable(c);
}

static inline void xlm_cond_broadcast(xlm_cond_t *c) {
    WakeAllConditionVariable(c);
}

static inline int xlm_thread_create(xlm_thread_t *t, xlm_thread_fn fn, void *arg) {
    uintptr_t h = _beginthreadex(NULL, 0U, fn, arg, 0U, NULL);
    if (h == 0U) {
        return -1;
    }
    *t = (HANDLE)h;
    return 0;
}

static inline void xlm_thread_join(xlm_thread_t t) {
    (void)WaitForSingleObject(t, INFINITE);
    (void)CloseHandle(t);
}

#else /* POSIX threads */

typedef pthread_t xlm_thread_t;
typedef pthread_mutex_t xlm_mutex_t;
typedef pthread_cond_t xlm_cond_t;
typedef void *(*xlm_thread_fn)(void *);

#define XLM_THREAD_RET void *
#define XLM_THREAD_RETURN_ZERO return NULL

static inline int xlm_mutex_init(xlm_mutex_t *m) {
    return pthread_mutex_init(m, NULL);
}

static inline void xlm_mutex_destroy(xlm_mutex_t *m) {
    (void)pthread_mutex_destroy(m);
}

static inline void xlm_mutex_lock(xlm_mutex_t *m) {
    (void)pthread_mutex_lock(m);
}

static inline void xlm_mutex_unlock(xlm_mutex_t *m) {
    (void)pthread_mutex_unlock(m);
}

static inline int xlm_cond_init(xlm_cond_t *c) {
    return pthread_cond_init(c, NULL);
}

static inline void xlm_cond_destroy(xlm_cond_t *c) {
    (void)pthread_cond_destroy(c);
}

static inline void xlm_cond_wait(xlm_cond_t *c, xlm_mutex_t *m) {
    (void)pthread_cond_wait(c, m);
}

static inline void xlm_cond_signal(xlm_cond_t *c) {
    (void)pthread_cond_signal(c);
}

static inline void xlm_cond_broadcast(xlm_cond_t *c) {
    (void)pthread_cond_broadcast(c);
}

static inline int xlm_thread_create(xlm_thread_t *t, xlm_thread_fn fn, void *arg) {
    return pthread_create(t, NULL, fn, arg);
}

static inline void xlm_thread_join(xlm_thread_t t) {
    (void)pthread_join(t, NULL);
}

#endif /* _WIN32 */

#endif /* XLM_NO_THREADS */

/* -------------------------------------------------------------------------
 * OS error formatting, binary file I/O (UTF-8 paths on Windows), and mmap
 * ------------------------------------------------------------------------- */

static inline const char *xlm_os_strerror(int err_code, char *buf, size_t bufsz) {
#ifdef _WIN32
    if (!buf || bufsz == 0U) {
        return "Win32 error";
    }
    DWORD len = FormatMessageA(
        FORMAT_MESSAGE_FROM_SYSTEM | FORMAT_MESSAGE_IGNORE_INSERTS,
        NULL,
        (DWORD)err_code,
        0U,
        buf,
        (DWORD)bufsz,
        NULL
    );
    while (len > 0U && (buf[len - 1U] == '\r' || buf[len - 1U] == '\n' || buf[len - 1U] == ' ')) {
        buf[--len] = '\0';
    }
    if (len == 0U) {
        snprintf(buf, bufsz, "Win32 error %lu", (unsigned long)(DWORD)err_code);
    }
    return buf;
#else
    (void)buf;
    (void)bufsz;
    return strerror(err_code);
#endif
}

#ifdef _WIN32

static inline wchar_t *xlm_utf8_to_wide(const char *utf8) {
    if (!utf8) {
        SetLastError(ERROR_INVALID_PARAMETER);
        return NULL;
    }
    int need = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, utf8, -1, NULL, 0);
    if (need <= 0) {
        return NULL;
    }
    wchar_t *wbuf = (wchar_t *)malloc((size_t)need * sizeof(wchar_t));
    if (!wbuf) {
        SetLastError(ERROR_OUTOFMEMORY);
        return NULL;
    }
    if (MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, utf8, -1, wbuf, need) != need) {
        DWORD err = GetLastError();
        free(wbuf);
        SetLastError(err);
        return NULL;
    }
    return wbuf;
}

static inline void xlm_init_stdio_binary(void) {
    int fd_out = _fileno(stdout);
    if (fd_out >= 0) {
        (void)_setmode(fd_out, _O_BINARY);
    }
    int fd_err = _fileno(stderr);
    if (fd_err >= 0) {
        (void)_setmode(fd_err, _O_BINARY);
    }
}

static inline void xlm_free_utf8_argv(int argc, char **argv) {
    if (!argv) {
        return;
    }
    for (int i = 0; i < argc; i++) {
        free(argv[i]);
    }
    free(argv);
}

static inline bool xlm_wargv_to_utf8(int argc, wchar_t **wargv, char ***out_argv) {
    *out_argv = NULL;
    if (argc < 0) {
        return false;
    }
    size_t count = (size_t)argc + 1U;
    char **argv = (char **)calloc(count, sizeof(char *));
    if (!argv) {
        return false;
    }
    for (int i = 0; i < argc; i++) {
        const wchar_t *ws = wargv[i] ? wargv[i] : L"";
        int need = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, ws, -1, NULL, 0, NULL, NULL);
        if (need <= 0) {
            xlm_free_utf8_argv(i, argv);
            return false;
        }
        char *s = (char *)malloc((size_t)need);
        if (!s) {
            xlm_free_utf8_argv(i, argv);
            return false;
        }
        if (WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, ws, -1, s, need, NULL, NULL) != need) {
            free(s);
            xlm_free_utf8_argv(i, argv);
            return false;
        }
        argv[i] = s;
    }
    argv[argc] = NULL;
    *out_argv = argv;
    return true;
}

#endif /* _WIN32 */

typedef enum {
    XLM_FILE_OK = 0,
    XLM_FILE_ERR_OPEN = 1,
    XLM_FILE_ERR_STAT = 2,
    XLM_FILE_ERR_NOT_REGULAR = 3,
    XLM_FILE_ERR_NEGATIVE_SIZE = 4
} XlmFileStatus;

typedef struct {
#ifdef _WIN32
    HANDLE handle;
#else
    int fd;
#endif
    uint64_t size;
} XlmFile;

static inline XlmFileStatus xlm_file_open_ro(const char *path, XlmFile *out, int *out_err) {
    if (out_err) {
        *out_err = 0;
    }
#ifdef _WIN32
    out->handle = INVALID_HANDLE_VALUE;
    out->size = 0U;
    wchar_t *wpath = xlm_utf8_to_wide(path);
    if (!wpath) {
        if (out_err) {
            *out_err = (int)GetLastError();
        }
        return XLM_FILE_ERR_OPEN;
    }
    DWORD attrs = GetFileAttributesW(wpath);
    HANDLE h = CreateFileW(
        wpath,
        GENERIC_READ,
        FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
        NULL,
        OPEN_EXISTING,
        FILE_ATTRIBUTE_NORMAL,
        NULL
    );
    DWORD open_err = GetLastError();
    free(wpath);
    if (h == INVALID_HANDLE_VALUE) {
        if (attrs != INVALID_FILE_ATTRIBUTES && (attrs & FILE_ATTRIBUTE_DIRECTORY) != 0U) {
            return XLM_FILE_ERR_NOT_REGULAR;
        }
        if (out_err) {
            *out_err = (int)open_err;
        }
        return XLM_FILE_ERR_OPEN;
    }
    if (GetFileType(h) != FILE_TYPE_DISK) {
        CloseHandle(h);
        return XLM_FILE_ERR_NOT_REGULAR;
    }
    BY_HANDLE_FILE_INFORMATION fi;
    if (!GetFileInformationByHandle(h, &fi)) {
        if (out_err) {
            *out_err = (int)GetLastError();
        }
        CloseHandle(h);
        return XLM_FILE_ERR_STAT;
    }
    if ((fi.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) != 0U) {
        CloseHandle(h);
        return XLM_FILE_ERR_NOT_REGULAR;
    }
    LARGE_INTEGER li;
    if (!GetFileSizeEx(h, &li)) {
        if (out_err) {
            *out_err = (int)GetLastError();
        }
        CloseHandle(h);
        return XLM_FILE_ERR_STAT;
    }
    if (li.QuadPart < 0) {
        CloseHandle(h);
        return XLM_FILE_ERR_NEGATIVE_SIZE;
    }
    out->handle = h;
    out->size = (uint64_t)li.QuadPart;
    return XLM_FILE_OK;
#else
    out->fd = -1;
    out->size = 0U;
    int fd = open(path, O_RDONLY);
    if (fd < 0) {
        if (out_err) {
            *out_err = errno;
        }
        return XLM_FILE_ERR_OPEN;
    }
    struct stat st;
    if (fstat(fd, &st) != 0) {
        if (out_err) {
            *out_err = errno;
        }
        close(fd);
        return XLM_FILE_ERR_STAT;
    }
    if (!S_ISREG(st.st_mode)) {
        close(fd);
        return XLM_FILE_ERR_NOT_REGULAR;
    }
    if (st.st_size < 0) {
        close(fd);
        return XLM_FILE_ERR_NEGATIVE_SIZE;
    }
    out->fd = fd;
    out->size = (uint64_t)st.st_size;
    return XLM_FILE_OK;
#endif
}

static inline void xlm_file_close(XlmFile *f) {
    if (!f) {
        return;
    }
#ifdef _WIN32
    if (f->handle != INVALID_HANDLE_VALUE && f->handle != NULL) {
        CloseHandle(f->handle);
        f->handle = INVALID_HANDLE_VALUE;
    }
#else
    if (f->fd >= 0) {
        close(f->fd);
        f->fd = -1;
    }
#endif
    f->size = 0U;
}

static inline bool xlm_file_pread_some(
    const XlmFile *f,
    uint8_t *buf,
    size_t len,
    uint64_t off,
    size_t *out_got
) {
    *out_got = 0U;
    if (len == 0U) {
        return true;
    }
#ifdef _WIN32
    OVERLAPPED ov;
    memset(&ov, 0, sizeof(ov));
    ov.Offset = (DWORD)(off & UINT64_C(0xFFFFFFFF));
    ov.OffsetHigh = (DWORD)(off >> 32);
    DWORD want = (len > (size_t)0x40000000U) ? (DWORD)0x40000000U : (DWORD)len;
    DWORD got = 0U;
    if (!ReadFile(f->handle, buf, want, &got, &ov)) {
        if (GetLastError() == ERROR_HANDLE_EOF) {
            *out_got = 0U;
            return true;
        }
        return false;
    }
    *out_got = (size_t)got;
    return true;
#else
    off_t pos = (off_t)off;
    if (pos < 0 || (uint64_t)pos != off) {
        return false;
    }
    for (;;) {
        ssize_t got = pread(f->fd, buf, len, pos);
        if (got < 0) {
            if (errno == EINTR) {
                continue;
            }
            return false;
        }
        *out_got = (size_t)got;
        return true;
    }
#endif
}

static inline bool xlm_file_pread_exact(
    const XlmFile *f,
    uint8_t *buf,
    size_t len,
    uint64_t off
) {
    size_t pos = 0U;
    while (pos < len) {
        if ((uint64_t)pos > UINT64_MAX - off) {
            return false;
        }
        size_t got = 0U;
        if (!xlm_file_pread_some(f, buf + pos, len - pos, off + (uint64_t)pos, &got) || got == 0U) {
            return false;
        }
        pos += got;
    }
    return true;
}

static inline bool xlm_file_read_exact_eof(
    const XlmFile *f,
    uint8_t *buf,
    size_t expected_len
) {
    if (!xlm_file_pread_exact(f, buf, expected_len, 0U)) {
        return false;
    }
    uint8_t extra = 0U;
    size_t got = 0U;
    if (!xlm_file_pread_some(f, &extra, 1U, (uint64_t)expected_len, &got)) {
        return false;
    }
    return got == 0U;
}

typedef struct {
    void *base;
    size_t size;
} XlmMap;

static inline bool xlm_map_file(const XlmFile *f, size_t size, XlmMap *out, int *out_err) {
    out->base = NULL;
    out->size = 0U;
    if (out_err) {
        *out_err = 0;
    }
    if (size == 0U) {
        if (out_err) {
#ifdef _WIN32
            *out_err = (int)ERROR_INVALID_PARAMETER;
#else
            *out_err = EINVAL;
#endif
        }
        return false;
    }
#ifdef _WIN32
    HANDLE mh = CreateFileMappingW(f->handle, NULL, PAGE_READONLY, 0U, 0U, NULL);
    if (mh == NULL) {
        if (out_err) {
            *out_err = (int)GetLastError();
        }
        return false;
    }
    void *base = MapViewOfFile(mh, FILE_MAP_READ, 0U, 0U, size);
    DWORD map_err = GetLastError();
    CloseHandle(mh);
    if (!base) {
        if (out_err) {
            *out_err = (int)map_err;
        }
        return false;
    }
    out->base = base;
    out->size = size;
    return true;
#else
    void *base = mmap(NULL, size, PROT_READ, MAP_PRIVATE, f->fd, 0);
    if (base == MAP_FAILED) {
        if (out_err) {
            *out_err = errno;
        }
        return false;
    }
    out->base = base;
    out->size = size;
    return true;
#endif
}

static inline void xlm_unmap(XlmMap *m) {
    if (m && m->base) {
#ifdef _WIN32
        (void)UnmapViewOfFile(m->base);
#else
        (void)munmap(m->base, m->size);
#endif
        m->base = NULL;
        m->size = 0U;
    }
}

static inline FILE *xlm_fopen_wb(const char *path) {
#ifdef _WIN32
    wchar_t *wpath = xlm_utf8_to_wide(path);
    if (!wpath) {
        errno = (GetLastError() == ERROR_OUTOFMEMORY) ? ENOMEM : EINVAL;
        return NULL;
    }
    FILE *fp = _wfopen(wpath, L"wb");
    int saved = errno;
    free(wpath);
    errno = saved;
    return fp;
#else
    return fopen(path, "wb");
#endif
}

#endif /* XLM_PLATFORM_H */

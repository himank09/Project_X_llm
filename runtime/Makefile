CC ?= cc
GCC ?= gcc
CLANG ?= clang
CFLAGS ?= -O3 -std=c11 -Wall -Wextra -Werror
ASAN_CFLAGS ?= -O1 -g -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined -fno-omit-frame-pointer
LDFLAGS ?= -lm
PTHREAD_FLAGS ?= -pthread

UNAME_S := $(shell uname -s)
UNAME_M := $(shell uname -m)
ifeq ($(UNAME_S)-$(UNAME_M),Darwin-arm64)
X86_AVX2_FLAGS ?= -target x86_64-apple-macos -mavx2 -mfma
else
X86_AVX2_FLAGS ?= -mavx2 -mfma
endif

HDRS := platform.h sha256.h unicode_tables.h bpe_encode.h simd_kernels.h calc.h

.PHONY: all single portable asan x86_avx2 linux-gcc linux-clang linux-all clean

all: xlm

xlm: xlm.c $(HDRS)
	$(CC) $(CFLAGS) $(PTHREAD_FLAGS) -o $@ xlm.c $(LDFLAGS)

single: xlm_st

xlm_st: xlm.c $(HDRS)
	$(CC) $(CFLAGS) -DXLM_NO_THREADS -o $@ xlm.c $(LDFLAGS)

portable: xlm_portable

xlm_portable: xlm.c $(HDRS)
	$(CC) $(CFLAGS) -DXLM_NO_SIMD $(PTHREAD_FLAGS) -o $@ xlm.c $(LDFLAGS)

asan: xlm_asan

xlm_asan: xlm.c $(HDRS)
	$(CC) $(ASAN_CFLAGS) $(PTHREAD_FLAGS) -o $@ xlm.c $(LDFLAGS)

x86_avx2: xlm_x86_avx2

xlm_x86_avx2: xlm.c $(HDRS)
	$(CC) $(CFLAGS) $(X86_AVX2_FLAGS) $(PTHREAD_FLAGS) -o $@ xlm.c $(LDFLAGS)

# Linux x86-64 targets (gcc and clang: portable, AVX2+FMA, ASan+UBSan)
linux-gcc: xlm_gcc_portable xlm_gcc_avx2 xlm_gcc_asan

xlm_gcc_portable: xlm.c $(HDRS)
	$(GCC) $(CFLAGS) -DXLM_NO_SIMD $(PTHREAD_FLAGS) -o $@ xlm.c $(LDFLAGS)

xlm_gcc_avx2: xlm.c $(HDRS)
	$(GCC) $(CFLAGS) -mavx2 -mfma $(PTHREAD_FLAGS) -o $@ xlm.c $(LDFLAGS)

xlm_gcc_asan: xlm.c $(HDRS)
	$(GCC) $(ASAN_CFLAGS) $(PTHREAD_FLAGS) -o $@ xlm.c $(LDFLAGS)

linux-clang: xlm_clang_portable xlm_clang_avx2 xlm_clang_asan

xlm_clang_portable: xlm.c $(HDRS)
	$(CLANG) $(CFLAGS) -DXLM_NO_SIMD $(PTHREAD_FLAGS) -o $@ xlm.c $(LDFLAGS)

xlm_clang_avx2: xlm.c $(HDRS)
	$(CLANG) $(CFLAGS) -mavx2 -mfma $(PTHREAD_FLAGS) -o $@ xlm.c $(LDFLAGS)

xlm_clang_asan: xlm.c $(HDRS)
	$(CLANG) $(ASAN_CFLAGS) $(PTHREAD_FLAGS) -o $@ xlm.c $(LDFLAGS)

linux-all: all single portable asan x86_avx2 linux-gcc linux-clang

clean:
	rm -rf xlm xlm_st xlm_portable xlm_asan xlm_x86_avx2 \
		xlm_gcc_portable xlm_gcc_avx2 xlm_gcc_asan \
		xlm_clang_portable xlm_clang_avx2 xlm_clang_asan \
		xlm.dSYM xlm_st.dSYM xlm_portable.dSYM xlm_asan.dSYM xlm_x86_avx2.dSYM \
		xlm_gcc_asan.dSYM xlm_clang_asan.dSYM

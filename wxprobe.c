// wxprobe.c — 拦截 CommonCrypto 的 CCKeyDerivationPBKDF（9 参数版），
// 把每次调用的 算法/PRF/密码/盐/轮数/派生结果 记录到日志文件。
// 用法: DYLD_INSERT_LIBRARIES=./wxprobe.dylib WXPROBE_LOG=/path/probe.log <app>
#include <dlfcn.h>
#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <stdarg.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <time.h>
#include <stdio.h>
#include <pthread.h>
#include <crt_externs.h>

typedef int (*pbkdf_fn)(int, const char *, size_t, const uint8_t *, size_t,
                        uint32_t, unsigned, uint8_t *, size_t);
typedef void (*exit_fn)(int);

static void log_line(const char *fmt, ...) __attribute__((format(printf, 1, 2)));

static exit_fn g_real_exit = NULL;

static void my_exit(int code) {
    log_line("EXIT code=%d pid=%d t=%ld", code, (int)getpid(), (long)time(NULL));
    if (g_real_exit) g_real_exit(code);
    _exit(code);
}

static int my_pbkdf(int algorithm,
                    const char *password, size_t passwordLen,
                    const uint8_t *salt, size_t saltLen,
                    uint32_t prf, unsigned rounds,
                    uint8_t *derivedKey, size_t derivedKeyLen);

/* 原始函数声明（与 libcommonCrypto 完全一致，9 个参数） */
extern int CCKeyDerivationPBKDF(int algorithm,
                                const char *password, size_t passwordLen,
                                const uint8_t *salt, size_t saltLen,
                                uint32_t prf, unsigned rounds,
                                uint8_t *derivedKey, size_t derivedKeyLen);

typedef struct {
    const void *to;      /* 替代实现 */
    const void *replace; /* 被替代的符号（本 image 的引用，dyld 绑定） */
} wx_interpose_pair_t;

static void log_line(const char *fmt, ...) __attribute__((format(printf, 1, 2)));

/* 前向声明：interpose 表定义在文件后部 */
static wx_interpose_pair_t kInterposers[];

static pbkdf_fn g_real = NULL;
static int g_logfd = -1;
static int g_init_done = 0;
static pthread_mutex_t g_lock = PTHREAD_MUTEX_INITIALIZER;

static const struct {
    const char *tag;
    uint8_t b[16];
} kKnownSalts[] = {
    {"MSG0", {0xe8,0xb5,0x2b,0x48,0xd4,0x76,0xae,0xcb,0xda,0x21,0xc6,0xc0,0x74,0xb3,0xd1,0x11}},
    {"SESS", {0xab,0x6a,0x5c,0x22,0x4b,0xe8,0x02,0x9d,0x73,0xc8,0x38,0x29,0x64,0x20,0x29,0x00}},
    {"GEN",  {0xb6,0x95,0x9a,0x32,0x11,0x75,0xb9,0xc5,0x0b,0x43,0xfa,0xb0,0xe2,0xd7,0x17,0xf0}},
};

static const char *tag_for_salt(const uint8_t *s, size_t n) {
    if (!s || n < 16) return "-";
    for (size_t i = 0; i < sizeof(kKnownSalts) / sizeof(kKnownSalts[0]); i++)
        if (memcmp(s, kKnownSalts[i].b, 16) == 0) return kKnownSalts[i].tag;
    return "?";
}

static void append_hex(char *out, size_t outsz, const uint8_t *b, size_t n) {
    static const char *H = "0123456789abcdef";
    size_t j = 0;
    if (!b) { out[0] = 0; return; }
    if (n > (outsz - 1) / 2) n = (outsz - 1) / 2;
    for (size_t i = 0; i < n; i++) {
        out[j++] = H[b[i] >> 4];
        out[j++] = H[b[i] & 15];
    }
    out[j] = 0;
}

static void log_line(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
static void log_line(const char *fmt, ...) {
    char buf[2048];
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(buf, sizeof(buf), fmt, ap);
    va_end(ap);
    if (n <= 0) return;
    pthread_mutex_lock(&g_lock);
    if (g_logfd >= 0) {
        buf[n] = '\n';
        ssize_t w = write(g_logfd, buf, (size_t)n + 1);
        (void)w;
    }
    pthread_mutex_unlock(&g_lock);
}

static void open_log(void) {
    if (g_logfd >= 0) return;
    const char *p = getenv("WXPROBE_LOG");
    if (!p || !*p) p = "/tmp/wxprobe.log";
    g_logfd = open(p, O_WRONLY | O_CREAT | O_APPEND, 0644);
}

static void ensure_init(void) {
    if (g_init_done) return;
    g_init_done = 1;
    const void *slot = kInterposers[0].replace;
    g_real = (slot && slot != (const void *)kInterposers[0].to)
                 ? (pbkdf_fn)slot : NULL;
    if (!g_real)
        g_real = (pbkdf_fn)dlsym(RTLD_NEXT, "CCKeyDerivationPBKDF");
    if (!g_real || g_real == (pbkdf_fn)kInterposers[0].to) {
        void *d = dlsym(RTLD_DEFAULT, "CCKeyDerivationPBKDF");
        if (d && d != (void *)my_pbkdf) g_real = (pbkdf_fn)d;
    }
    if (g_real == (pbkdf_fn)kInterposers[0].to) g_real = NULL;
    open_log();
    const char *p = getenv("WXPROBE_LOG");
    if (!p || !*p) p = "/tmp/wxprobe.log";
    log_line("LOADED pid=%d log=%s self=%p slot=%p real=%p t=%ld",
             (int)getpid(), p, (void *)kInterposers[0].to, slot,
             (void *)g_real, (long)time(NULL));
}

static int my_pbkdf(int algorithm,
                    const char *password, size_t passwordLen,
                    const uint8_t *salt, size_t saltLen,
                    uint32_t prf, unsigned rounds,
                    uint8_t *derivedKey, size_t derivedKeyLen) {
    static _Thread_local int depth = 0;
    depth++;
    if (depth > 3) {
        log_line("RECURSION depth=%d t=%ld", depth, (long)time(NULL));
        depth--;
        return -999;
    }
    ensure_init();
    if (!g_real) { log_line("NO_REAL t=%ld", (long)time(NULL)); depth--; return -1; }

    char pwhex[513], slhex[129], outhex[257];
    append_hex(pwhex, sizeof(pwhex), (const uint8_t *)password,
               passwordLen > 256 ? 256 : passwordLen);
    append_hex(slhex, sizeof(slhex), salt, saltLen > 64 ? 64 : saltLen);

    int ret = g_real(algorithm, password, passwordLen, salt, saltLen,
                     prf, rounds, derivedKey, derivedKeyLen);

    append_hex(outhex, sizeof(outhex), derivedKey,
               (derivedKey && derivedKeyLen > 0 && derivedKeyLen <= 128)
                   ? derivedKeyLen : 0);

    struct timespec ts;
    clock_gettime(CLOCK_REALTIME, &ts);
    log_line("HIT t=%lld.%03ld pid=%d algo=%u prf=%u pwlen=%zu pw=%s saltlen=%zu salt=%s rounds=%u outlen=%zu out=%s ret=%d tag=%s",
             (long long)ts.tv_sec, ts.tv_nsec / 1000000, (int)getpid(),
             (unsigned)algorithm, (unsigned)prf, passwordLen, pwhex,
             saltLen, slhex, (unsigned)rounds, derivedKeyLen, outhex, ret,
             tag_for_salt(salt, saltLen));
    depth--;
    return ret;
}

/* interpose 表：把所有对 CCKeyDerivationPBKDF 的调用改到 my_pbkdf */
__attribute__((used, section("__DATA,__interpose")))
static wx_interpose_pair_t kInterposers[] = {
    { (const void *)my_pbkdf, (const void *)CCKeyDerivationPBKDF },
    { (const void *)my_exit, (const void *)exit },
    { NULL, NULL },
};

__attribute__((constructor))
static void wxprobe_init(void) {
    open_log();
    const char *p = getenv("WXPROBE_LOG");
    if (!p || !*p) p = "/tmp/wxprobe.log";
    log_line("INIT pid=%d WXPROBE_LOG=%s", (int)getpid(), p ? p : "(default)");
    /* argv 记录 */
    int argc = *_NSGetArgc();
    char **argv = *_NSGetArgv();
    char abuf[1024]; int off = 0;
    for (int i = 0; i < argc && off < 900; i++) {
        int n = snprintf(abuf + off, sizeof(abuf) - off, "%s ", argv[i] ? argv[i] : "(null)");
        if (n > 0) off += n;
    }
    log_line("ARGV[%d] %s", argc, abuf);
    g_real_exit = (exit_fn)kInterposers[1].replace;
    if (g_real_exit == (exit_fn)kInterposers[1].to) g_real_exit = NULL;
    log_line("EXITBIND real=%p slot=%p", (void *)g_real_exit, (void *)kInterposers[1].replace);
}

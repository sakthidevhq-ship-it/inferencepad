#!/usr/bin/env python3
"""Expert pool: the server keeps experts in its own fixed set of RAM slots and decides itself what to load and what to drop.
Usage: patches/apply_trace.py && patches/apply_residency.py && patches/apply_pool.py   (from the repo root)

GGML_EXPERT_POOL_MB=<n> turns it on (off by default, then nothing changes). The pool is n MB of the server's own memory,
cut into slots of one expert slice each (one expert = 3 slices: gate, up, down; about 4.4 MB each for gpt-oss-20b).
When a step needs an expert slice that is not in a slot, it is read from the model file with direct I/O (no Linux file cache)
into a free slot, or into the slot that was used longest ago (LRU). All threads share the reading of a step's missing slices.
The maths then reads from the slot. Output is unchanged.
Trace line per expert step (thread 0):  M <0> <tensor> <ids found in the pool> <ids loaded> <microseconds spent loading>"""
import os, shutil, subprocess
f = "src/ggml/src/ggml-cpu/ggml-cpu.c"; ft = "src/ggml/src/ggml-cpu/tiled/tiled.cpp"
if not os.path.exists(ft + ".orig"): shutil.copy(ft, ft + ".orig")
shutil.copy(ft + ".orig", ft)
s = open(f).read(); t = open(ft).read()
assert "ntrace_picks" in s, "run patches/apply_trace.py and patches/apply_residency.py first"
assert "xp_prepare" not in s, "already applied"
def rep(src, old, new):
    assert src.count(old) == 1, (src.count(old), old[:70]); return src.replace(old, new)

s = rep(s, "static void ggml_compute_forward_mul_mat_id(\n", r'''// ---- expert pool (patches/apply_pool.py) ----
#include <sys/mman.h>
#include <fcntl.h>
#include <unistd.h>
#ifndef O_DIRECT
#define O_DIRECT 040000
#endif
struct xp_tensor { const char * data; int n_as; size_t per; off_t off; int * slot; char name[GGML_MAX_NAME]; };   // slot[e] = slot holding expert e, or -1
struct xp_slot { int t, e; uint64_t last; };
static struct xp_tensor xp_t[256]; static int xp_nt = 0;
static struct xp_slot * xp_s = NULL; static int xp_ns = 0, xp_used = 0;
static char * xp_mem = NULL; static size_t xp_slot_sz = 0, xp_pool_bytes = 0;
static int xp_state = 0;                       // 0 = not checked yet, 1 = on, -1 = off
static uint64_t xp_tick = 0, xp_n_hit = 0, xp_n_miss = 0, xp_n_evict = 0;
static int xp_fd = -1; static char xp_path[4096];
static char xp_ev[1 << 16]; static int xp_ev_len = 0, xp_log = 0;
struct xp_job { int sl, ti, e; };
static struct xp_job xp_jobs[256]; static int xp_njobs = 0; static atomic_int xp_job_next;   // loads of the current step, shared by all threads
static char xp_hs[1536], xp_ms[1536]; static const struct xp_tensor * xp_cur = NULL; static int64_t xp_t0 = 0;
static struct xp_tensor * xp_find(const void * data) {
    for (int i = 0; i < xp_nt; i++) { if (xp_t[i].data == (const char *) data) { return &xp_t[i]; } }
    return NULL;
}
// thread 0 only. Finds where in the model file this tensor lives; slot stays NULL if the pool cannot manage it.
static struct xp_tensor * xp_register(const struct ggml_tensor * w) {
    if (xp_nt >= 256) { return NULL; }
    struct xp_tensor * t = &xp_t[xp_nt];
    memset(t, 0, sizeof(*t)); t->data = (const char *) w->data; t->n_as = (int) w->ne[2]; t->per = w->nb[2];
    snprintf(t->name, sizeof(t->name), "%s", w->name);
    FILE * fm = fopen("/proc/self/maps", "r");
    char line[4400], path[4096]; unsigned long a = 0, b = 0, off = 0; int ok = 0;
    while (fm && fgets(line, sizeof(line), fm)) {
        path[0] = 0;
        if (sscanf(line, "%lx-%lx %*s %lx %*s %*s %4095[^\n]", &a, &b, &off, path) >= 3 && (uintptr_t) w->data >= a && (uintptr_t) w->data < b && path[0] == '/') { ok = 1; break; }
    }
    if (fm) { fclose(fm); }
    if (ok && xp_fd < 0) { xp_fd = open(path, O_RDONLY | O_DIRECT); snprintf(xp_path, sizeof(xp_path), "%s", path); }
    const size_t need = ((t->per + 4095) & ~(size_t) 4095) + 4096;
    if (ok && xp_fd >= 0 && strcmp(path, xp_path) == 0 && t->n_as > 0 && t->n_as <= 256) {
        if (!xp_mem) {
            xp_slot_sz = need; xp_ns = (int) (xp_pool_bytes / xp_slot_sz);
            void * m = mmap(NULL, (size_t) xp_ns * xp_slot_sz, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
            if (m != MAP_FAILED) { xp_mem = (char *) m; madvise(m, (size_t) xp_ns * xp_slot_sz, MADV_HUGEPAGE); xp_s = calloc((size_t) xp_ns, sizeof(struct xp_slot)); }
            fprintf(stderr, "expert pool: %d slots of %.2f MB (%.0f MB), LRU, file %s\n", xp_ns, xp_slot_sz / 1048576.0, xp_ns * (xp_slot_sz / 1048576.0), xp_path);
        }
        if (xp_mem && xp_s && need <= xp_slot_sz && xp_ns >= 2 * t->n_as) {
            t->off = (off_t) off + (off_t) ((uintptr_t) w->data - a);
            t->slot = malloc((size_t) t->n_as * sizeof(int));
            for (int e = 0; e < t->n_as; e++) { t->slot[e] = -1; }
        }
    }
    if (!t->slot) { fprintf(stderr, "expert pool: %s not managed\n", w->name); }
    xp_nt++;
    return t;
}
// thread 0 only: make sure expert e of tensor ti is in a slot. Returns 1 = was there, 0 = loaded now, -1 = no slot could be freed.
static int xp_ensure(int ti, int e) {
    struct xp_tensor * t = &xp_t[ti];
    int sl = t->slot[e];
    if (sl >= 0) { xp_s[sl].last = xp_tick; xp_n_hit++; return 1; }
    if (xp_used < xp_ns) { sl = xp_used++; }
    else {
        uint64_t best = UINT64_MAX;
        for (int i = 0; i < xp_ns; i++) { if (xp_s[i].last < xp_tick && xp_s[i].last < best) { best = xp_s[i].last; sl = i; } }   // used longest ago, not needed by this step
        if (sl < 0) { return -1; }
        xp_t[xp_s[sl].t].slot[xp_s[sl].e] = -1; xp_n_evict++;
    }
    xp_s[sl].t = ti; xp_s[sl].e = e; xp_s[sl].last = xp_tick; t->slot[e] = sl; xp_n_miss++;
    xp_jobs[xp_njobs].sl = sl; xp_jobs[xp_njobs].ti = ti; xp_jobs[xp_njobs].e = e; xp_njobs++;   // the bytes are read later, by all threads
    return 0;
}
// any thread: take the next waiting load and read it from the model file into its slot
static void xp_load(void) {
    int j;
    while ((j = atomic_fetch_add_explicit(&xp_job_next, 1, memory_order_relaxed)) < xp_njobs) {
        const struct xp_tensor * t = &xp_t[xp_jobs[j].ti]; const int e = xp_jobs[j].e;
        const off_t pos = t->off + (off_t) e * (off_t) t->per, a = pos & ~(off_t) 4095;
        const size_t len = (size_t) (((pos + (off_t) t->per + 4095) & ~(off_t) 4095) - a);
        char * buf = xp_mem + (size_t) xp_jobs[j].sl * xp_slot_sz; size_t got = 0;
        while (got < len) { const ssize_t r = pread(xp_fd, buf + got, len - got, a + (off_t) got); if (r <= 0) { break; } got += (size_t) r; }
        if (got < (size_t) (pos - a) + t->per) { memcpy(buf + (pos - a), t->data + (size_t) e * t->per, t->per); }   // direct read failed: copy through the mapped file
    }
}
// thread 0, once the loads of this step are finished
static void xp_done(void) {
    if (xp_cur && xp_log && xp_ev_len < (int) sizeof(xp_ev) - 3400) {
        xp_ev_len += snprintf(xp_ev + xp_ev_len, sizeof(xp_ev) - xp_ev_len, "M\t0\t%s\t%s\t%s\t%lld\n", xp_cur->name, xp_hs, xp_ms, (long long) (ggml_time_us() - xp_t0));
    }
    xp_cur = NULL;
}
// thread 0, before the other threads start on this step: give every expert this step uses a slot and list what must be loaded
static void xp_prepare(const struct ggml_tensor * w, const int64_t * counts, int n_as) {
    xp_njobs = 0; xp_job_next = 0; xp_cur = NULL;
    if (xp_state == 0) {
        const char * v = getenv("GGML_EXPERT_POOL_MB");
        xp_pool_bytes = v ? (size_t) atoll(v) << 20 : 0; xp_log = getenv("GGML_NODE_TRACE") != NULL; xp_state = xp_pool_bytes ? 1 : -1;
    }
    if (xp_state != 1 || w->op != GGML_OP_NONE || !w->data || strstr(w->name, "_exps") == NULL) { return; }
    struct xp_tensor * t = xp_find(w->data);
    if (!t) { t = xp_register(w); }
    if (!t || !t->slot || n_as != t->n_as) { return; }
    const int ti = (int) (t - xp_t);
    xp_tick++;
    char * hs = xp_hs, * ms = xp_ms; int hl = 0, ml = 0; hs[0] = ms[0] = 0;
    xp_t0 = ggml_time_us(); xp_cur = t;
    for (int e = 0; e < n_as; e++) { if (counts[e] > 0 && t->slot[e] >= 0) { xp_s[t->slot[e]].last = xp_tick; } }   // keep what this step needs
    for (int e = 0; e < n_as; e++) {
        if (counts[e] <= 0) { continue; }
        const int r = xp_ensure(ti, e);
        if (r == 1) { hl += snprintf(hs + hl, sizeof(xp_hs) - hl, hl ? ",%d" : "%d", e); }
        else        { ml += snprintf(ms + ml, sizeof(xp_ms) - ml, ml ? ",%d" : "%d", e); }
    }
}
// any thread, after xp_prepare: where the maths should read expert e of this tensor from
const char * ggml_xpool_ptr(const struct ggml_tensor * w, int64_t e);
const char * ggml_xpool_ptr(const struct ggml_tensor * w, int64_t e) {
    const char * def = (const char *) w->data + e * w->nb[2];
    if (xp_state != 1) { return def; }
    const struct xp_tensor * t = xp_find(w->data);
    if (!t || !t->slot || t->slot[e] < 0) { return def; }
    return xp_mem + (size_t) t->slot[e] * xp_slot_sz + (size_t) ((t->off + (off_t) e * (off_t) t->per) & 4095);
}

static void ggml_compute_forward_mul_mat_id(
''')
s = rep(s, '''                matrix_row_counts[i02] += 1;
            }
        }
    }
''', '''                matrix_row_counts[i02] += 1;
            }
        }
        xp_prepare(src0, matrix_row_counts, n_as);
    }
''')
s = rep(s, """    ggml_barrier(params->threadpool);

    for (int cur_a = 0; cur_a < n_as; ++cur_a) {
        const int64_t cne1 = matrix_row_counts[cur_a];
""", """    ggml_barrier(params->threadpool);

    if (xp_njobs > 0) {            // expert pool: every thread helps to read the missing experts, then all wait until they are in
        xp_load();
        ggml_barrier(params->threadpool);
    }
    if (ith == 0) { xp_done(); }

    for (int cur_a = 0; cur_a < n_as; ++cur_a) {
        const int64_t cne1 = matrix_row_counts[cur_a];
""")
s = rep(s, "        const char * src0_cur = (const char *) src0->data + cur_a * nb02;\n", "        const char * src0_cur = ggml_xpool_ptr(src0, cur_a);\n")
s = rep(s, '''                ntrace_picks(k, cgraph->nodes[k]);
            }
''', '''                ntrace_picks(k, cgraph->nodes[k]);
            }
            if (xp_ev_len > 0) { fwrite(xp_ev, 1, (size_t) xp_ev_len, g_ntrace); xp_ev_len = 0; }
''')
t = rep(t, "    const char * src0_cur = (const char *) src0->data + cur_a * nb02;\n", "    const char * src0_cur = ggml_xpool_ptr(src0, cur_a);\n")
t = rep(t, '#include "ggml.h"\n', '#include "ggml.h"\nextern "C" const char * ggml_xpool_ptr(const struct ggml_tensor * w, int64_t e);   // expert pool, ggml-cpu.c\n')
open(f, "w").write(s); open(ft, "w").write(t)
p = subprocess.run(["diff", "-u", f + ".orig", f], capture_output=True, text=True).stdout + subprocess.run(["diff", "-u", ft + ".orig", ft], capture_output=True, text=True).stdout
open("patches/node-trace.patch", "w").write(p)
print("pool patched;", len(p.splitlines()), "patch lines")

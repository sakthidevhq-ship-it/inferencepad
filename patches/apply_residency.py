#!/usr/bin/env python3
"""Second tracing layer, on top of patches/apply_trace.py: for every step that multiplies by a weight matrix,
log which experts the router picked and how much of each weight was already in RAM before and after the step.
Usage: patches/apply_trace.py && patches/apply_residency.py   (from the repo root; rewrites patches/node-trace.patch)

Extra lines in the trace file (all written by thread 0):
  P <graph> <node> <tensor> <picks per token> <tokens> <id,id,...>   router picks, token by token
  B <graph> <node> <tensor> <expert or -1> <pages> <pages in RAM>    just before the step (other threads held back)
  A <graph> <node> <tensor> <expert or -1> <pages> <pages in RAM>    just after the step
expert = -1 means the whole tensor (attention, router, output matrix). A page is 4 KiB."""
import os, subprocess
f = "src/ggml/src/ggml-cpu/ggml-cpu.c"
s = open(f).read()
assert "g_ntrace" in s, "run patches/apply_trace.py first"
assert "ntrace_res" not in s, "already applied"
def rep(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:60])
    s = s.replace(old, new)

rep("static thread_ret_t ggml_graph_compute_thread(void * data) {", r'''#include <sys/mman.h>
static const struct ggml_tensor * ntrace_weight(const struct ggml_tensor * nd) {
    if (nd->op != GGML_OP_MUL_MAT && nd->op != GGML_OP_MUL_MAT_ID) { return NULL; }
    for (int i = 0; i < GGML_MAX_SRC; i++) {
        const struct ggml_tensor * sx = nd->src[i];
        if (sx && sx->op == GGML_OP_NONE && sx->data &&
                (strncmp(sx->name, "blk.", 4) == 0 || strncmp(sx->name, "output", 6) == 0)) { return sx; }
    }
    return NULL;
}
static long ntrace_incore(const char * p, size_t n, long * tot) {
    static unsigned char vec[1 << 18];
    const uintptr_t a = (uintptr_t) p & ~(uintptr_t) 4095;
    const uintptr_t b = ((uintptr_t) p + n + 4095) & ~(uintptr_t) 4095;
    const size_t np = (b - a) / 4096;
    *tot = (long) np;
    if (np > sizeof(vec) || mincore((void *) a, b - a, vec) != 0) { return -1; }
    long in = 0;
    for (size_t i = 0; i < np; i++) { in += vec[i] & 1; }
    return in;
}
static void ntrace_res(char tag, int node_n, const struct ggml_tensor * nd) {
    const struct ggml_tensor * w = ntrace_weight(nd);
    if (!w) { return; }
    long tot = 0, in = 0;
    if (nd->op == GGML_OP_MUL_MAT_ID && nd->src[2] && nd->src[2]->type == GGML_TYPE_I32 && w->ne[2] > 0 && w->ne[2] <= 512) {
        const struct ggml_tensor * ids = nd->src[2];
        const int n_as = (int) w->ne[2];
        const size_t per = ggml_nbytes(w) / n_as;
        char seen[512] = {0};
        if (tag == 'B') { fprintf(g_ntrace, "P\t%d\t%d\t%s\t%d\t%d\t", g_ntrace_graph, node_n, w->name, (int) ids->ne[0], (int) ids->ne[1]); }
        for (int64_t i1 = 0; i1 < ids->ne[1]; i1++) {
            for (int64_t i0 = 0; i0 < ids->ne[0]; i0++) {
                const int32_t e = *(const int32_t *) ((const char *) ids->data + i1*ids->nb[1] + i0*ids->nb[0]);
                if (tag == 'B') { fprintf(g_ntrace, (i0 || i1) ? ",%d" : "%d", e); }
                if (e >= 0 && e < n_as) { seen[e] = 1; }
            }
        }
        if (tag == 'B') { fputc('\n', g_ntrace); }
        for (int e = 0; e < n_as; e++) {
            if (!seen[e]) { continue; }
            in = ntrace_incore((const char *) w->data + (size_t) e * per, per, &tot);
            fprintf(g_ntrace, "%c\t%d\t%d\t%s\t%d\t%ld\t%ld\n", tag, g_ntrace_graph, node_n, w->name, e, tot, in);
        }
    } else {
        in = ntrace_incore((const char *) w->data, ggml_nbytes(w), &tot);
        fprintf(g_ntrace, "%c\t%d\t%d\t%s\t-1\t%ld\t%ld\n", tag, g_ntrace_graph, node_n, w->name, tot, in);
    }
}
static thread_ret_t ggml_graph_compute_thread(void * data) {''')

rep("        const int tr = (g_ntrace != NULL && state->ith == 0);\n",
'''        if (g_ntrace != NULL && ntrace_weight(node) != NULL) {
            // look at what is in RAM while every other thread is held at the barrier
            if (state->ith == 0) { ntrace_res('B', node_n, node); }
            ggml_barrier(state->threadpool);
        }
        const int tr = (g_ntrace != NULL && state->ith == 0);
''')

rep('''            const char * wname = "-";
''', '''            for (int k = tr_n0; k <= node_n && k < cgraph->n_nodes; k++) { ntrace_res('A', k, cgraph->nodes[k]); }
            const char * wname = "-";
''')

open(f, "w").write(s)
p = subprocess.run(["diff", "-u", f + ".orig", f], capture_output=True, text=True).stdout
open("patches/node-trace.patch", "w").write(p)
print("patched;", len(p.splitlines()), "patch lines")

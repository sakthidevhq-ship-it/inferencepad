#!/usr/bin/env python3
"""Second tracing layer, on top of patches/apply_trace.py: for every step that multiplies by a weight matrix,
log which experts the router picked and how much of each weight was already in RAM before and after the step.
Usage: patches/apply_trace.py && patches/apply_residency.py   (from the repo root; rewrites patches/node-trace.patch)

Extra lines in the trace file (all written by thread 0):
  P <graph> <node> <tensor> <picks per token> <tokens> <id,id,...>   router picks, token by token
  B <graph> <node> <tensor> <expert or -1> <pages> <pages in RAM>    just before the step (other threads held back)
  A <graph> <node> <tensor> <expert or -1> <pages> <pages in RAM>    just after the step
  S <graph> <node> <layer> <experts> <tokens> <score,score,...>     all router scores, token by token (before any swap)
  X <graph> <node> <layer> <token> <rank> <old expert> <new expert> <old score> <new score>   a swap made by the routing policy
expert = -1 means the whole tensor (attention, router, output matrix). A page is 4 KiB.

Routing policy (off by default): GGML_ROUTE_MARGIN=<m> makes the router prefer experts that are already in RAM.
For each picked expert with less than GGML_ROUTE_LO (default 0.5) of its bytes in RAM, take instead the best-scoring
unpicked expert that has at least GGML_ROUTE_HI (default 0.95) in RAM, if its score is within m of the one it replaces.
This changes the model's output. It works with or without GGML_NODE_TRACE."""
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
static float g_route_margin = 0.0f, g_route_lo = 0.5f, g_route_hi = 0.95f;
static unsigned char g_ntrace_vec[1 << 18];
static long ntrace_incore(const char * p, size_t n, long * tot) {
    unsigned char * vec = g_ntrace_vec;
    const uintptr_t a = (uintptr_t) p & ~(uintptr_t) 4095;
    const uintptr_t b = ((uintptr_t) p + n + 4095) & ~(uintptr_t) 4095;
    const size_t np = (b - a) / 4096;
    *tot = (long) np;
    if (np > sizeof(g_ntrace_vec) || mincore((void *) a, b - a, vec) != 0) { return -1; }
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
// called for the node that reads the router scores of the picked experts, with every other thread held back
static void ntrace_route(const struct ggml_cgraph * cgraph, int node_n, const struct ggml_tensor * nd) {
    const struct ggml_tensor * probs = nd->src[0];
    const struct ggml_tensor * ids   = nd->src[1];
    if (!probs || !ids || ids->type != GGML_TYPE_I32 || probs->type != GGML_TYPE_F32) { return; }
    const struct ggml_tensor * full = ids->view_src ? ids->view_src : ids;
    const int n_exp = (int) probs->ne[1], n_tok = (int) probs->ne[2], n_used = (int) ids->ne[0];
    if (n_exp <= 0 || n_exp > 512 || full->ne[0] != n_exp || n_tok <= 0) { return; }
    const char * dash = strrchr(nd->name, '-');
    const int layer = dash ? atoi(dash + 1) : -1;
    const float * p = (const float *) probs->data;
    if (g_ntrace) {
        fprintf(g_ntrace, "S\t%d\t%d\t%d\t%d\t%d\t", g_ntrace_graph, node_n, layer, n_exp, n_tok);
        for (int i = 0; i < n_exp * n_tok; i++) { fprintf(g_ntrace, i ? ",%.4g" : "%.4g", p[i]); }
        fputc('\n', g_ntrace);
    }
    if (g_route_margin <= 0.0f) { return; }
    // share of each expert that is in RAM, over the expert tensors used by the next steps
    static long r_in[512], r_tot[512];
    for (int e = 0; e < n_exp; e++) { r_in[e] = 0; r_tot[e] = 0; }
    int found = 0;
    for (int k = node_n + 1; k < cgraph->n_nodes && k < node_n + 24 && found < 3; k++) {
        const struct ggml_tensor * x = cgraph->nodes[k];
        if (x->op != GGML_OP_MUL_MAT_ID) { continue; }
        const struct ggml_tensor * w = ntrace_weight(x);
        if (!w || w->ne[2] != n_exp) { continue; }
        long tot = 0;
        if (ntrace_incore((const char *) w->data, ggml_nbytes(w), &tot) < 0) { return; }
        const size_t per = ggml_nbytes(w) / n_exp, off0 = (uintptr_t) w->data & 4095;
        for (int e = 0; e < n_exp; e++) {
            const size_t a = (off0 + (size_t) e * per) / 4096, b = (off0 + (size_t) (e + 1) * per + 4095) / 4096;
            for (size_t i = a; i < b && i < (size_t) tot; i++) { r_in[e] += g_ntrace_vec[i] & 1; r_tot[e]++; }
        }
        found++;
    }
    if (!found) { return; }
    for (int t = 0; t < n_tok; t++) {
        int32_t * o = (int32_t *) ((char *) full->data + (size_t) t * full->nb[1]);
        const float * pt = p + (size_t) t * n_exp;
        for (int j = n_used - 1; j >= 0; j--) {
            const int a = o[j];
            if (a < 0 || a >= n_exp || r_in[a] >= g_route_lo * r_tot[a]) { continue; }
            for (int r = n_used; r < n_exp; r++) {
                const int b = o[r];
                if (b < 0 || b >= n_exp || pt[a] - pt[b] > g_route_margin) { break; }
                if (r_in[b] >= g_route_hi * r_tot[b]) {
                    o[j] = b; o[r] = a;
                    if (g_ntrace) { fprintf(g_ntrace, "X\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%.4g\t%.4g\n", g_ntrace_graph, node_n, layer, t, j, a, b, pt[a], pt[b]); }
                    break;
                }
            }
        }
    }
}
static thread_ret_t ggml_graph_compute_thread(void * data) {''')

rep("        const int tr = (g_ntrace != NULL && state->ith == 0);\n",
'''        if ((g_ntrace != NULL || g_route_margin > 0.0f) && node->op == GGML_OP_GET_ROWS && strncmp(node->name, "ffn_moe_weights-", 16) == 0) {
            // router scores are ready and the picks are not used yet: log them, and let the routing policy change the picks
            if (state->ith == 0) { ntrace_route(cgraph, node_n, node); }
            ggml_barrier(state->threadpool);
        }
        if (g_ntrace != NULL && ntrace_weight(node) != NULL) {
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

rep('''        const char * tr_path = getenv("GGML_NODE_TRACE");''', '''        if (getenv("GGML_ROUTE_MARGIN")) { g_route_margin = (float) atof(getenv("GGML_ROUTE_MARGIN")); }
        if (getenv("GGML_ROUTE_LO")) { g_route_lo = (float) atof(getenv("GGML_ROUTE_LO")); }
        if (getenv("GGML_ROUTE_HI")) { g_route_hi = (float) atof(getenv("GGML_ROUTE_HI")); }
        const char * tr_path = getenv("GGML_NODE_TRACE");''')
open(f, "w").write(s)
p = subprocess.run(["diff", "-u", f + ".orig", f], capture_output=True, text=True).stdout
open("patches/node-trace.patch", "w").write(p)
print("patched;", len(p.splitlines()), "patch lines")

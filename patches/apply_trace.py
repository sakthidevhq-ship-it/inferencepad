#!/usr/bin/env python3
"""Add per-node timing to llama.cpp's CPU compute loop (off unless GGML_NODE_TRACE=<file> is set).
Usage: patches/apply_trace.py   (run from the repo root; keeps ggml-cpu.c.orig and writes patches/node-trace.patch)"""
import os, shutil, subprocess, sys
f = "src/ggml/src/ggml-cpu/ggml-cpu.c"
if not os.path.exists(f + ".orig"): shutil.copy(f, f + ".orig")
s = open(f + ".orig").read()
def rep(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:60])
    s = s.replace(old, new)
rep("static thread_ret_t ggml_graph_compute_thread(void * data) {", r'''// --- InferencePad node trace: one line per executed graph node, written by thread 0 ---
#include <sys/resource.h>
static FILE * g_ntrace       = NULL;
static int    g_ntrace_init  = 0;
static int    g_ntrace_graph = 0;
static inline int64_t ntrace_ns(void) {
    struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts);
    return (int64_t) ts.tv_sec * 1000000000LL + ts.tv_nsec;
}

static thread_ret_t ggml_graph_compute_thread(void * data) {''')
rep('''        // TODO: move fused-op detection into ggml_graph_plan so fusion decisions are made once at planning time''',
'''        const int tr = (g_ntrace != NULL && state->ith == 0);
        const int tr_n0 = node_n;
        int64_t tr_t0 = 0; struct rusage tr_r0;
        if (tr) { getrusage(RUSAGE_SELF, &tr_r0); tr_t0 = ntrace_ns(); }

        // TODO: move fused-op detection into ggml_graph_plan so fusion decisions are made once at planning time''')
rep('''        if (node_n + 1 < cgraph->n_nodes) {
            ggml_barrier(state->threadpool);
        }
    }
''', '''        if (node_n + 1 < cgraph->n_nodes) {
            ggml_barrier(state->threadpool);
        }

        if (tr) {
            const int64_t tr_t1 = ntrace_ns(); struct rusage tr_r1; getrusage(RUSAGE_SELF, &tr_r1);
            const char * wname = "-";
            for (int k = tr_n0; k <= node_n; k++) {
                const struct ggml_tensor * nd = cgraph->nodes[k];
                for (int i = 0; i < GGML_MAX_SRC; i++) {
                    const struct ggml_tensor * sx = nd->src[i];
                    if (sx && sx->op == GGML_OP_NONE && (strncmp(sx->name, "blk.", 4) == 0 ||
                            strncmp(sx->name, "output", 6) == 0 || strncmp(sx->name, "token_embd", 10) == 0)) {
                        if (wname[0] == '-' || strstr(sx->name, ".weight")) { wname = sx->name; }
                    }
                }
            }
            fprintf(g_ntrace, "N\\t%d\\t%d\\t%s\\t%s\\t%s\\t%lld\\t%ld\\t%ld\\t%ld\\n", g_ntrace_graph, tr_n0,
                    ggml_op_name(node->op), node->name[0] ? node->name : "-", wname,
                    (long long) (tr_t1 - tr_t0), tr_r1.ru_majflt - tr_r0.ru_majflt,
                    tr_r1.ru_minflt - tr_r0.ru_minflt, tr_r1.ru_inblock - tr_r0.ru_inblock);
        }
    }
''')
rep("enum ggml_status ggml_graph_compute(struct ggml_cgraph * cgraph, struct ggml_cplan * cplan) {",
'''enum ggml_status ggml_graph_compute(struct ggml_cgraph * cgraph, struct ggml_cplan * cplan) {
    if (!g_ntrace_init) {
        g_ntrace_init = 1;
        const char * tr_path = getenv("GGML_NODE_TRACE");
        if (tr_path) { g_ntrace = fopen(tr_path, "w"); if (g_ntrace) { setvbuf(g_ntrace, NULL, _IOFBF, 1 << 20); } }
    }
    if (g_ntrace) {
        g_ntrace_graph++;
        fprintf(g_ntrace, "G\\t%d\\t%d\\t%lld\\n", g_ntrace_graph, cgraph->n_nodes, (long long) ntrace_ns());
        fflush(g_ntrace);
    }
''')
open(f, "w").write(s)
os.makedirs("patches", exist_ok=True)
p = subprocess.run(["diff", "-u", f + ".orig", f], capture_output=True, text=True).stdout
open("patches/node-trace.patch", "w").write(p)
print("patched;", len(p.splitlines()), "patch lines")

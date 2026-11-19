// memcheck: user-space RAM test. Fills N GiB with patterns, reads back several times, reports flipped bits.
// usage: ./memcheck <GiB> <read-passes>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <sys/mman.h>
int main(int argc, char **argv) {
  size_t gib = argc > 1 ? atoi(argv[1]) : 8; int passes = argc > 2 ? atoi(argv[2]) : 3;
  size_t n = (gib << 30) / 8;
  uint64_t *m = mmap(NULL, n * 8, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
  if (m == MAP_FAILED) { perror("mmap"); return 1; }
  uint64_t pats[] = {0xFFFFFFFFFFFFFFFFull, 0x0000000000000000ull, 0xAAAAAAAAAAAAAAAAull, 0x5555555555555555ull};
  long total = 0;
  for (int p = 0; p < 4; p++) {
    for (size_t i = 0; i < n; i++) m[i] = pats[p];
    for (int r = 0; r < passes; r++) {
      long bad = 0;
      for (size_t i = 0; i < n; i++) if (m[i] != pats[p]) {
        if (bad < 8) printf("  pattern %016lx pass %d: offset %#zx (page %zu, +%#zx) got %016lx xor %016lx\n",
            pats[p], r, i * 8, i * 8 / 4096, (i * 8) % 4096, m[i], m[i] ^ pats[p]);
        bad++;
      }
      printf("pattern %016lx read-pass %d: %ld bad words\n", pats[p], r, bad); fflush(stdout); total += bad;
    }
  }
  printf("TOTAL bad words: %ld over %zu GiB\n", total, gib);
  return total != 0;
}

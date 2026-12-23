/*
 * SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * A stand-in for libFuzzer's driver where the compiler has none (Apple
 * clang, GCC): runs each file, or every file in each directory, through
 * LLVMFuzzerTestOneInput once, under ASan and UBSan. It does not mutate.
 * Arguments that start with '-' (libFuzzer flags) are ignored.
 *
 *   fuzz_rx_stream [-flags] <file|dir>...
 */
#include <dirent.h>
#include <string.h>
#include <sys/stat.h>

#include "fuzz_common.h"

static unsigned runs;

static void run_file(const char *path)
{
    FILE *f = fopen(path, "rb");
    if (!f) {
        perror(path);
        exit(2);
    }
    uint8_t *buf = NULL;
    size_t len = 0, cap = 0;
    for (;;) {
        if (len == cap) {
            cap = cap ? cap * 2 : 4096;
            buf = realloc(buf, cap);
            if (!buf) {
                exit(2);
            }
        }
        size_t got = fread(buf + len, 1, cap - len, f);
        if (got == 0) {
            break;
        }
        len += got;
    }
    fclose(f);
    /* An exact-size copy, as libFuzzer passes it, so over-reads are caught. */
    uint8_t *exact = malloc(len ? len : 1);
    if (!exact) {
        exit(2);
    }
    if (len) {
        memcpy(exact, buf, len);
    }
    free(buf);
    (void)LLVMFuzzerTestOneInput(exact, len);
    free(exact);
    runs++;
}

static void run_path(const char *path)
{
    struct stat st;
    if (stat(path, &st) != 0) {
        perror(path);
        exit(2);
    }
    if (!S_ISDIR(st.st_mode)) {
        run_file(path);
        return;
    }
    DIR *d = opendir(path);
    if (!d) {
        perror(path);
        exit(2);
    }
    struct dirent *e;
    while ((e = readdir(d)) != NULL) {
        if (e->d_name[0] == '.') {
            continue;
        }
        char sub[4096];
        int w = snprintf(sub, sizeof(sub), "%s/%s", path, e->d_name);
        if (w < 0 || (size_t)w >= sizeof(sub)) {
            exit(2);
        }
        run_path(sub);
    }
    closedir(d);
}

int main(int argc, char **argv)
{
    for (int i = 1; i < argc; i++) {
        if (argv[i][0] != '-') {
            run_path(argv[i]);
        }
    }
    printf("replayed %u inputs, no findings\n", runs);
    return runs ? 0 : 1;
}

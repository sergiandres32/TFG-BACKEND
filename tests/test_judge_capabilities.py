"""Tests de las capacidades nuevas del juez (mejora 03: tests para SIOP).

Solo usan la librería estándar y gcc:  python3 -m unittest tests/test_judge_capabilities.py
"""
import base64
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src import judge_v2  # noqa: E402


USAGE_PROG = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
int main(int argc, char *argv[]) {
    if (argc != 2) {
        char *msg = "Usage: myprog <n>\n";
        write(2, msg, strlen(msg));
        exit(1);
    }
    char buf[64];
    int n = snprintf(buf, sizeof buf, "n=%s\n", argv[1]);
    write(1, buf, n);
    return 0;
}
"""

KEY_STDERR_PROG = r"""
#include <stdio.h>
int main(void) { fprintf(stderr, "Key: 8\n"); printf("hola\n"); return 0; }
"""

SEGV_PROG = r"""
int main(void) { int *p = 0; *p = 1; return 0; }
"""

GENERA_NUM_PROG = r"""
#include <unistd.h>
int main(void) { for (int i = 1; i <= 3; i++) write(1, &i, sizeof(int)); return 0; }
"""

SUMA_NUM_PROG = r"""
#include <stdio.h>
#include <unistd.h>
int main(void) { int x, s = 0; while (read(0, &x, sizeof x) == sizeof x) s += x; printf("%d\n", s); return 0; }
"""

SLOW_PROG = r"""
#include <stdio.h>
#include <unistd.h>
int main(void) { sleep(2); printf("fet\n"); return 0; }
"""

LINES_PROG = r"""
#include <stdio.h>
int main(void) { printf("linia1\nlinia2\nlinia3\n"); return 0; }
"""

WARNING_PROG = r"""
#include <stdio.h>
int main(void) { int unused; printf("ok\n"); return 0; }
"""

READ_FILE_PROG = r"""
#include <fcntl.h>
#include <unistd.h>
int main(int argc, char *argv[]) {
    char c; int fd = open(argv[1], O_RDONLY);
    if (fd < 0) return 1;
    while (read(fd, &c, 1) == 1) write(1, &c, 1);
    close(fd); return 0;
}
"""


def run(code, tests, **tests_obj):
    return judge_v2.run_and_evaluate_all_tests(code, {"tests": tests, **tests_obj}, timeout=5)


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


class ExitCodeAndStderr(unittest.TestCase):
    def test_legacy_nonzero_exit_is_still_rte(self):
        r = run(USAGE_PROG, [{"id": "sense_args", "expected": ""}])
        self.assertEqual(r["verdict"], "RTE")
        self.assertEqual(r["results"][0]["reason"], "runtime_error")

    def test_expected_exit_code_and_stderr_regex(self):
        r = run(USAGE_PROG, [
            {"id": "ok", "args": ["5"], "expected": "n=5\n"},
            {"id": "sense_args", "mode": "ignore", "expected_exit_code": 1,
             "expected_stderr": "^Usage:", "stderr_mode": "regex"},
        ])
        self.assertEqual(r["verdict"], "AC", r["results"])

    def test_wrong_exit_code_is_wa_with_detail(self):
        r = run(USAGE_PROG, [{"id": "sense_args", "mode": "ignore", "expected_exit_code": 0}])
        res = r["results"][0]
        self.assertEqual(r["verdict"], "WA")
        self.assertEqual(res["reason"], "wrong_exit_code")
        self.assertEqual(res["detail"]["actual_excerpt"], "1")

    def test_exit_code_list(self):
        r = run(USAGE_PROG, [{"id": "sense_args", "mode": "ignore", "expected_exit_code": [1, 255]}])
        self.assertEqual(r["verdict"], "AC")

    def test_wrong_stderr(self):
        r = run(KEY_STDERR_PROG, [{"id": "clau", "expected": "hola\n", "expected_stderr": "Key: 9\n"}])
        res = r["results"][0]
        self.assertEqual(res["reason"], "wrong_stderr")
        self.assertEqual(res["detail"]["expected_excerpt"], "Key: 9")
        self.assertEqual(res["detail"]["actual_excerpt"], "Key: 8")

    def test_signal_is_rte_even_with_expected_exit_code(self):
        r = run(SEGV_PROG, [{"id": "segv", "mode": "ignore", "expected_exit_code": 0}])
        self.assertEqual(r["verdict"], "RTE")
        self.assertIn("signal", r["results"][0]["details"])


class BinaryStreams(unittest.TestCase):
    def test_binary_stdout(self):
        expected = struct.pack("=3i", 1, 2, 3)
        r = run(GENERA_NUM_PROG, [{"id": "bin", "expected_stdout_b64": b64(expected)}])
        self.assertEqual(r["verdict"], "AC", r["results"])

    def test_binary_stdout_mismatch_shows_hex(self):
        r = run(GENERA_NUM_PROG, [{"id": "bin", "expected_stdout_b64": b64(struct.pack("=3i", 1, 2, 4))}])
        res = r["results"][0]
        self.assertEqual(res["reason"], "wrong_output")
        self.assertIn("03 00 00 00", res["detail"]["actual_excerpt"])

    def test_binary_stdin(self):
        r = run(SUMA_NUM_PROG, [{"id": "bin_in", "input_b64": b64(struct.pack("=3i", 10, 20, 12)), "expected": "42\n"}])
        self.assertEqual(r["verdict"], "AC", r["results"])


class Timeouts(unittest.TestCase):
    def test_test_timeout_shorter_than_program(self):
        r = run(SLOW_PROG, [{"id": "lent", "expected": "fet\n", "timeout_s": 1}])
        self.assertEqual(r["verdict"], "TLE")

    def test_exercise_timeout(self):
        r = run(SLOW_PROG, [{"id": "lent", "expected": "fet\n"}], timeout_s=3)
        self.assertEqual(r["verdict"], "AC")

    def test_timeout_is_capped(self):
        self.assertEqual(judge_v2.resolve_timeout({"timeout_s": 999}, {}, 5), judge_v2.MAX_TIMEOUT_S)


class FeedbackDetail(unittest.TestCase):
    def test_public_test_gets_first_diff(self):
        r = run(LINES_PROG, [{"id": "pub", "expected": "linia1\nlinia2\nLINIA3\n"}])
        detail = r["results"][0]["detail"]
        self.assertEqual(detail["first_diff_line"], 3)
        self.assertEqual(detail["expected_excerpt"], "LINIA3")
        self.assertEqual(detail["actual_excerpt"], "linia3")

    def test_hidden_test_has_no_detail(self):
        r = run(LINES_PROG, [{"id": "ocult", "hidden": True, "expected": "x\n"}])
        self.assertNotIn("detail", r["results"][0])
        self.assertTrue(r["results"][0]["hidden"])

    def test_warnings_are_returned_with_clean_filename(self):
        r = run(WARNING_PROG, [{"id": "t", "expected": "ok\n"}])
        self.assertEqual(r["verdict"], "AC")
        self.assertIn("submission.c", r["compile_warnings"])
        self.assertIn("unused", r["compile_warnings"])

    def test_compile_error_uses_clean_filename(self):
        r = run("int main(void) { return 0 }", [{"id": "t", "expected": ""}])
        self.assertEqual(r["verdict"], "CE")
        self.assertIn("submission.c:1:", r["compile_error"])


class ExistingFeaturesStillWork(unittest.TestCase):
    def test_input_files_from_062(self):
        r = run(READ_FILE_PROG, [{"id": "fitxer", "args": ["f1.txt"], "input_files": {"f1.txt": "abc\n"}, "expected": "abc\n"}])
        self.assertEqual(r["verdict"], "AC", r["results"])

    def test_unordered_and_regex_modes(self):
        r = run(LINES_PROG, [
            {"id": "u", "mode": "unordered_lines", "expected": "linia3\nlinia1\nlinia2\n"},
            {"id": "re", "mode": "regex", "expected": "linia2"},
        ])
        self.assertEqual(r["verdict"], "AC", r["results"])


if __name__ == "__main__":
    unittest.main()

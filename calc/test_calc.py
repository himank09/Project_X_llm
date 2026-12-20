"""Calculator compound tests. Run: .venv/bin/python -m unittest calc.test_calc

1. Independent arithmetic check: 3,000 random expressions over + - * / ^ ( ) and unary minus give
   exactly what Python's own arithmetic gives (same IEEE-754 operations, same order), formatted
   by the spec, with division by zero as "error". Python evaluates the generated strings, which
   contain only digits, operators, parentheses, and spaces.
2. Safety: the module never calls eval/exec/compile/__import__/getattr; 20,000 random printable
   strings (and deep nesting, very long input, non-ASCII) never raise, never hang, and only return
   a number or "error"; code-like input returns "error".
3. The runtime parity vectors (calc/vectors.jsonl) match the current implementation, so the C
   runtime is always tested against what Python actually does.
"""

import ast
import json
import math
import random
import re
import time
import unittest
from pathlib import Path

from calc.calc import MAX_DEPTH, VECTOR_INPUTS, calc, format_result

HERE = Path(__file__).resolve().parent


def rand_expr(rng, depth=0):
    if depth > 3 or rng.random() < 0.3:
        n = rng.choice([str(rng.randint(0, 99)), f"{rng.randint(0, 99)}.{rng.randint(0, 99)}"])
        return ("-" + n) if rng.random() < 0.15 else n
    op = rng.choice(["+", "-", "*", "/", "^"])
    a, b = rand_expr(rng, depth + 1), rand_expr(rng, depth + 1)
    if op == "^":  # keep powers in range and real: small non-negative integer exponent
        b = str(rng.randint(0, 3))
    if rng.random() < 0.4:
        return f"({a} {op} {b})"
    return f"{a} {op} {b}"


def python_reference(text):
    try:
        x = eval(text.replace("^", "**"), {"__builtins__": {}}, {})  # test-generated arithmetic only
    except ZeroDivisionError:
        return "error"
    x = float(x)
    if not math.isfinite(x) or abs(x) > 1e300:
        return "error"
    return format_result(x)


class TestCalc(unittest.TestCase):
    def test_1_matches_python_arithmetic(self):
        rng = random.Random(7)
        n_err = 0
        for _ in range(3000):
            t = rand_expr(rng)
            want = python_reference(t)
            self.assertEqual(calc(t), want, t)
            n_err += want == "error"
        self.assertGreater(n_err, 5)  # the generator does reach division by zero
        cases = {"2^3^2": "512", "-2^2": "-4", "2^-2": "0.25", "(-2)^2": "4", "2*3^2": "18", "-3!": "-6",
                 "10-2-3": "5", "100/10/5": "2", "1/3": "0.3333333333", "2e3": "2000", "1e15": "1e+15",
                 "1e14": "100000000000000", "-0*5": "0", "sqrt(16)+log(100)": "6", "5 !": "120"}
        for t, want in cases.items():
            self.assertEqual(calc(t), want, t)

    def test_2_safety(self):
        tree = ast.parse((HERE / "calc.py").read_text())
        banned = {"eval", "exec", "compile", "__import__", "getattr", "open", "globals", "locals"}
        called = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        self.assertFalse(called & banned, called & banned)
        rng = random.Random(11)
        alphabet = "0123456789+-*/^().!eE pisqrtlogxabc_'\";[]{}=,<>|&%$#@~`\\\t\n"
        ok = re.compile(r"^(error|-?\d+|-?\d\.?\d*(e[+-]\d+)?|-?\d*\.\d+(e[+-]\d+)?)$")
        t0 = time.time()
        for _ in range(20_000):
            s = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 60)))
            out = calc(s)
            self.assertRegex(out, ok, s)
        self.assertLess(time.time() - t0, 30)
        for s in ["(" * 5000 + "1" + ")" * 5000, "-" * 5000 + "1", "2^" * 3000 + "2", "1" * 201, "1+" * 100 + "1",
                  "sqrt(" * 40 + "4" + ")" * 40, "\u0661+\u0662", "2\u00b2", "1\x002"]:
            self.assertEqual(calc(s), "error", s[:30])
        self.assertEqual(calc("(" * (MAX_DEPTH - 1) + "1" + ")" * (MAX_DEPTH - 1)), "1")
        for s in ["__import__('os').system('ls')", "open('/etc/passwd')", "().__class__", "lambda: 1", "1 if 1 else 2",
                  "[1]", "{}", "'a'*3", "x", "e e", "pi pi", "sqrt 4", "abs(-1)(2)", "2 3"]:
            self.assertEqual(calc(s), "error", s)
        for bad in [None, 3, b"1+1"]:
            self.assertEqual(calc(bad), "error")

    def test_3_runtime_vectors_current(self):
        rows = [json.loads(l) for l in (HERE / "vectors.jsonl").read_text().splitlines()]
        self.assertEqual([r["input"] for r in rows], VECTOR_INPUTS)
        for r in rows:
            self.assertEqual(calc(r["input"]), r["output"], r["input"])
        self.assertGreater(sum(r["output"] == "error" for r in rows), 15)


if __name__ == "__main__":
    unittest.main()

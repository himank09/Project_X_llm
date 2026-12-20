"""Calculator tool (D23): the reference evaluator. The C runtime must match it exactly.

The model writes  <|calc|>EXPR<|result|>  and the tool appends  RESULT<|end_calc|>.
This module defines EXPR's grammar, how it's evaluated, and exactly how RESULT is written.
It never executes code: a hand-written parser over a fixed grammar (no eval, no ast).

Grammar (whitespace allowed between tokens):
    expr    := term (('+' | '-') term)*
    term    := unary (('*' | '/') unary)*
    unary   := ('+' | '-') unary | power
    power   := postfix (('^' | '**') unary)?      right-associative; -2^2 = -(2^2) = -4
    postfix := atom '!'*                           factorial: integers 0..170 only
    atom    := NUMBER | CONST | FUNC '(' expr ')' | '(' expr ')'
    NUMBER  := digits ['.' digits] [('e'|'E') ['+'|'-'] digits]   or   '.' digits [...]
    CONST   := 'pi' | 'e'
    FUNC    := sqrt cbrt abs exp ln log log2 log10 sin cos tan asin acos atan sinh cosh tanh floor ceil
               ('log' is base 10; angles in radians)

Evaluation: IEEE-754 double. Any of these gives the result "error":
    a syntax error; an unknown name; input over MAX_LEN characters or nesting over MAX_DEPTH;
    division by zero; a domain error (sqrt(-1), ln(0), asin(2), 0^-1, (-8)^(1/3));
    a factorial of a non-integer or negative number (computed as the ascending product 1*2*...*n in
    double, so the 1e300 limit caps it at 166!); a non-finite or |x| > 1e300 result (checked after
    every operation). cbrt is copysign(pow(|x|, 1/3), x), the same formula in C.

RESULT formatting (deterministic, identical in C):
    "error"                                  on any error
    the integer, no decimal point            if x is an integer and |x| < 1e15   (-0 -> "0")
    C printf("%.10g", x)                     otherwise (e.g. 0.1428571429, 1.5e+20, 1e-07)
"""

import math

MAX_LEN = 200
MAX_DEPTH = 32
LIMIT = 1e300

FUNCS = {
    "sqrt": math.sqrt, "cbrt": lambda x: math.copysign(abs(x) ** (1.0 / 3.0), x) if x else 0.0,
    "abs": abs, "exp": math.exp, "ln": math.log, "log": math.log10, "log2": math.log2, "log10": math.log10,
    "sin": math.sin, "cos": math.cos, "tan": math.tan, "asin": math.asin, "acos": math.acos, "atan": math.atan,
    "sinh": math.sinh, "cosh": math.cosh, "tanh": math.tanh,
    "floor": lambda x: float(math.floor(x)), "ceil": lambda x: float(math.ceil(x)),
}
CONSTS = {"pi": math.pi, "e": math.e}


class CalcError(Exception):
    pass


def _check(x):
    if not math.isfinite(x) or abs(x) > LIMIT:
        raise CalcError("out of range")
    return x


class _Parser:
    def __init__(self, text):
        self.s, self.i, self.depth = text, 0, 0

    def peek(self):
        while self.i < len(self.s) and self.s[self.i] in " \t":
            self.i += 1
        return self.s[self.i] if self.i < len(self.s) else ""

    def eat(self, tok):
        if self.peek() and self.s.startswith(tok, self.i):
            self.i += len(tok)
            return True
        return False

    def enter(self):
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise CalcError("too deep")

    def expr(self):
        self.enter()
        x = self.term()
        while True:
            if self.eat("+"):
                x = _check(x + self.term())
            elif self.eat("-"):
                x = _check(x - self.term())
            else:
                self.depth -= 1
                return x

    def term(self):
        x = self.unary()
        while True:
            if self.peek() == "*" and not self.s.startswith("**", self.i):
                self.i += 1
                x = _check(x * self.unary())
            elif self.eat("/"):
                d = self.unary()
                if d == 0:
                    raise CalcError("division by zero")
                x = _check(x / d)
            else:
                return x

    def unary(self):
        if self.eat("-"):
            self.enter()
            x = -self.unary()
            self.depth -= 1
            return x
        if self.eat("+"):
            self.enter()
            x = self.unary()
            self.depth -= 1
            return x
        return self.power()

    def power(self):
        base = self.postfix()
        if self.eat("**") or self.eat("^"):
            self.enter()
            ex = self.unary()
            self.depth -= 1
            if base == 0 and ex < 0:
                raise CalcError("zero to a negative power")
            if base < 0 and ex != math.floor(ex):
                raise CalcError("negative base, fractional exponent")
            try:
                return _check(math.pow(base, ex))
            except (OverflowError, ValueError):
                raise CalcError("power out of range")
        return base

    def postfix(self):
        x = self.atom()
        while self.eat("!"):
            if x != math.floor(x) or x < 0 or x > 170:
                raise CalcError("factorial needs an integer 0..170")
            f = 1.0
            for k in range(2, int(x) + 1):  # ascending product in double: the C runtime does exactly this
                f *= k
            x = _check(f)
        return x

    def atom(self):
        c = self.peek()
        if c == "(":
            self.i += 1
            x = self.expr()
            if not self.eat(")"):
                raise CalcError("missing )")
            return x
        if c.isdigit() or c == ".":
            return self.number()
        if c.isalpha():
            j = self.i
            while j < len(self.s) and (self.s[j].isalnum()):
                j += 1
            name = self.s[self.i:j]
            self.i = j
            if name in CONSTS:
                return CONSTS[name]
            if name in FUNCS:
                if not self.eat("("):
                    raise CalcError("function needs (")
                arg = self.expr()
                if not self.eat(")"):
                    raise CalcError("missing )")
                try:
                    return _check(float(FUNCS[name](arg)))
                except (ValueError, OverflowError):
                    raise CalcError("domain error")
            raise CalcError(f"unknown name {name!r}")
        raise CalcError("unexpected character" if c else "unexpected end")

    def number(self):
        j, s = self.i, self.s
        while j < len(s) and s[j].isdigit():
            j += 1
        if j < len(s) and s[j] == ".":
            j += 1
            while j < len(s) and s[j].isdigit():
                j += 1
        if s[self.i:j] in (".", ""):
            raise CalcError("bad number")
        if j < len(s) and s[j] in "eE":
            k = j + 1
            if k < len(s) and s[k] in "+-":
                k += 1
            if k < len(s) and s[k].isdigit():
                while k < len(s) and s[k].isdigit():
                    k += 1
                j = k
        text, self.i = s[self.i:j], j
        return _check(float(text))


def evaluate(text):
    """-> float. Raises CalcError for anything outside the grammar or the limits."""
    if not isinstance(text, str) or len(text) > MAX_LEN or not text.isascii():
        raise CalcError("input too long or not ASCII")
    p = _Parser(text)
    x = p.expr()
    if p.peek():
        raise CalcError(f"unexpected {p.peek()!r}")
    return _check(x)


def format_result(x):
    if x == math.floor(x) and abs(x) < 1e15:
        return str(int(x))  # also turns -0.0 into "0"
    return "%.10g" % x


def calc(text):
    """The tool: expression text -> result text, exactly what follows <|result|>. Never raises."""
    try:
        return format_result(evaluate(text))
    except (CalcError, RecursionError):
        return "error"


VECTOR_INPUTS = [
    "2+3*4", "(2+3)*4", "2^3^2", "-2^2", "2^-1", "2**10", "7/2", "1/3", "10/4*2", "-0", "0*-1", "5!", "3!!", "0!",
    "166!", "167!", "3.5!", "(-1)!", "sqrt(2)", "sqrt(-1)", "cbrt(-27)", "ln(e)", "ln(0)", "log(1000)", "log2(1024)",
    "sin(pi/6)", "cos(pi)", "tan(pi/4)", "asin(1)", "asin(2)", "atan(1)*4", "exp(1)", "exp(1000)", "abs(-3.25)",
    "floor(-2.5)", "ceil(2.1)", "sinh(1)", "tanh(0.5)", "1e10*1e10", "1e300*10", "1e-7", "123456789012345",
    "1234567890123456", "0.1+0.2", "6.02e23*2", "1.5e+3", ".5*4", "2.", "1/0", "0^-1", "(-8)^(1/3)", "(-8)^2",
    "0^0", "2pi", "2*pi", "pi*e", "((((1))))", "(" * 33 + "1" + ")" * 33, "-" * 40 + "1", "", " ", "1+", "*2", "2)",
    "(2", "x+1", "__import__('os')", "open('f')", "1;2", "2²", "9.81*2.5^2/2", "(3^2+4^2)^0.5",
    "6.674e-11*5.972e24/6.371e6^2", "100*(1+0.05)^10", "log10(0.001)", "1-1e-16", "  3 * 4  ",
]


def write_vectors(path):
    """Test vectors for the C runtime's calculator (exact parity): one JSON object per line."""
    import json
    from pathlib import Path as _P
    _P(path).write_text("".join(json.dumps({"input": t, "output": calc(t)}) + "\n" for t in VECTOR_INPUTS))


if __name__ == "__main__":
    import sys
    write_vectors(sys.argv[1] if len(sys.argv) > 1 else "calc/vectors.jsonl")

/*
 * calc.h - Portable C11 calculator evaluator for Project X (Contract W6, D23)
 *
 * Hand-written recursive-descent parser matching calc/calc.py exactly:
 *   - No system(), no eval, no dynamic code, no recursion deeper than CALC_MAX_DEPTH (32).
 *   - Input must be pure ASCII and <= CALC_MAX_LEN (200) bytes.
 *   - IEEE-754 double arithmetic with |x| <= 1e300 and isfinite(x) checked after every op.
 *   - Factorial: ascending product 1*2*...*n in double for integers 0..170, checking <= 1e300
 *     after every multiply (so 166! succeeds and 167! returns "error").
 *   - cbrt(x): copysign(pow(fabs(x), 1.0 / 3.0), x) for x != 0, and 0.0 for x == 0.
 *   - Formatting: "error"; integer with no decimal point when x == floor(x) && |x| < 1e15
 *     (-0 -> "0"); otherwise snprintf("%.10g", x).
 */

#ifndef XLM_CALC_H
#define XLM_CALC_H

#include <inttypes.h>
#include <math.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CALC_MAX_LEN 200U
#define CALC_MAX_DEPTH 32U
#define CALC_LIMIT 1e300
#define CALC_INT_FORMAT_LIMIT 1e15

/* Exact IEEE-754 double representations of Python's math.pi and math.e */
#define CALC_PI 0x1.921fb54442d18p+1
#define CALC_E  0x1.5bf0a8b145769p+1

typedef enum {
    CALC_FN_NONE = 0,
    CALC_FN_SQRT,
    CALC_FN_CBRT,
    CALC_FN_ABS,
    CALC_FN_EXP,
    CALC_FN_LN,
    CALC_FN_LOG,
    CALC_FN_LOG2,
    CALC_FN_LOG10,
    CALC_FN_SIN,
    CALC_FN_COS,
    CALC_FN_TAN,
    CALC_FN_ASIN,
    CALC_FN_ACOS,
    CALC_FN_ATAN,
    CALC_FN_SINH,
    CALC_FN_COSH,
    CALC_FN_TANH,
    CALC_FN_FLOOR,
    CALC_FN_CEIL
} CalcFuncId;

typedef struct {
    const char *s;
    size_t len;
    size_t i;
    uint32_t depth;
    bool err;
} CalcParser;

static inline bool calc_is_digit(unsigned char c) {
    return c >= (unsigned char)'0' && c <= (unsigned char)'9';
}

static inline bool calc_is_alpha(unsigned char c) {
    return (c >= (unsigned char)'a' && c <= (unsigned char)'z') ||
           (c >= (unsigned char)'A' && c <= (unsigned char)'Z');
}

static inline bool calc_is_alnum(unsigned char c) {
    return calc_is_digit(c) || calc_is_alpha(c);
}

static inline double calc_check(CalcParser *p, double x) {
    if (!isfinite(x) || fabs(x) > CALC_LIMIT) {
        p->err = true;
        return 0.0;
    }
    return x;
}

static inline int calc_peek(CalcParser *p) {
    while (p->i < p->len && (p->s[p->i] == ' ' || p->s[p->i] == '\t')) {
        p->i++;
    }
    return (p->i < p->len) ? (int)(unsigned char)p->s[p->i] : -1;
}

static inline bool calc_eat_char(CalcParser *p, char ch) {
    if (calc_peek(p) == (int)(unsigned char)ch) {
        p->i++;
        return true;
    }
    return false;
}

static inline bool calc_eat_str2(CalcParser *p, char c0, char c1) {
    if (calc_peek(p) == (int)(unsigned char)c0 &&
        p->i + 1U < p->len &&
        p->s[p->i + 1U] == c1) {
        p->i += 2U;
        return true;
    }
    return false;
}

static inline bool calc_enter(CalcParser *p) {
    p->depth++;
    if (p->depth > CALC_MAX_DEPTH) {
        p->err = true;
        return false;
    }
    return true;
}

static CalcFuncId calc_lookup_func(const char *name, size_t nlen) {
    if (nlen == 2U && memcmp(name, "ln", 2U) == 0) return CALC_FN_LN;
    if (nlen == 3U) {
        if (memcmp(name, "abs", 3U) == 0) return CALC_FN_ABS;
        if (memcmp(name, "exp", 3U) == 0) return CALC_FN_EXP;
        if (memcmp(name, "log", 3U) == 0) return CALC_FN_LOG;
        if (memcmp(name, "sin", 3U) == 0) return CALC_FN_SIN;
        if (memcmp(name, "cos", 3U) == 0) return CALC_FN_COS;
        if (memcmp(name, "tan", 3U) == 0) return CALC_FN_TAN;
    } else if (nlen == 4U) {
        if (memcmp(name, "sqrt", 4U) == 0) return CALC_FN_SQRT;
        if (memcmp(name, "cbrt", 4U) == 0) return CALC_FN_CBRT;
        if (memcmp(name, "log2", 4U) == 0) return CALC_FN_LOG2;
        if (memcmp(name, "asin", 4U) == 0) return CALC_FN_ASIN;
        if (memcmp(name, "acos", 4U) == 0) return CALC_FN_ACOS;
        if (memcmp(name, "atan", 4U) == 0) return CALC_FN_ATAN;
        if (memcmp(name, "sinh", 4U) == 0) return CALC_FN_SINH;
        if (memcmp(name, "cosh", 4U) == 0) return CALC_FN_COSH;
        if (memcmp(name, "tanh", 4U) == 0) return CALC_FN_TANH;
        if (memcmp(name, "ceil", 4U) == 0) return CALC_FN_CEIL;
    } else if (nlen == 5U) {
        if (memcmp(name, "log10", 5U) == 0) return CALC_FN_LOG10;
        if (memcmp(name, "floor", 5U) == 0) return CALC_FN_FLOOR;
    }
    return CALC_FN_NONE;
}

static double calc_apply_func(CalcParser *p, CalcFuncId fn, double arg) {
    double r = 0.0;
    switch (fn) {
        case CALC_FN_SQRT:
            if (arg < 0.0) {
                p->err = true;
                return 0.0;
            }
            r = sqrt(arg);
            break;
        case CALC_FN_CBRT:
            r = (arg != 0.0) ? copysign(pow(fabs(arg), 1.0 / 3.0), arg) : 0.0;
            break;
        case CALC_FN_ABS:
            r = fabs(arg);
            break;
        case CALC_FN_EXP:
            r = exp(arg);
            break;
        case CALC_FN_LN:
            if (arg <= 0.0) {
                p->err = true;
                return 0.0;
            }
            r = log(arg);
            break;
        case CALC_FN_LOG:
        case CALC_FN_LOG10:
            if (arg <= 0.0) {
                p->err = true;
                return 0.0;
            }
            r = log10(arg);
            break;
        case CALC_FN_LOG2:
            if (arg <= 0.0) {
                p->err = true;
                return 0.0;
            }
            r = log2(arg);
            break;
        case CALC_FN_SIN:
            r = sin(arg);
            break;
        case CALC_FN_COS:
            r = cos(arg);
            break;
        case CALC_FN_TAN:
            r = tan(arg);
            break;
        case CALC_FN_ASIN:
            if (arg < -1.0 || arg > 1.0) {
                p->err = true;
                return 0.0;
            }
            r = asin(arg);
            break;
        case CALC_FN_ACOS:
            if (arg < -1.0 || arg > 1.0) {
                p->err = true;
                return 0.0;
            }
            r = acos(arg);
            break;
        case CALC_FN_ATAN:
            r = atan(arg);
            break;
        case CALC_FN_SINH:
            r = sinh(arg);
            break;
        case CALC_FN_COSH:
            r = cosh(arg);
            break;
        case CALC_FN_TANH:
            r = tanh(arg);
            break;
        case CALC_FN_FLOOR:
            r = floor(arg);
            if (r == 0.0) {
                r = 0.0; /* match Python float(math.floor(-0.0)) == +0.0 */
            }
            break;
        case CALC_FN_CEIL:
            r = ceil(arg);
            if (r == 0.0) {
                r = 0.0; /* match Python float(math.ceil(-0.5)) == +0.0 */
            }
            break;
        case CALC_FN_NONE:
        default:
            p->err = true;
            return 0.0;
    }
    return calc_check(p, r);
}

static double calc_parse_expr(CalcParser *p);
static double calc_parse_term(CalcParser *p);
static double calc_parse_unary(CalcParser *p);
static double calc_parse_power(CalcParser *p);
static double calc_parse_postfix(CalcParser *p);
static double calc_parse_atom(CalcParser *p);
static double calc_parse_number(CalcParser *p);

static double calc_parse_expr(CalcParser *p) {
    if (!calc_enter(p)) {
        return 0.0;
    }
    double x = calc_parse_term(p);
    while (!p->err) {
        if (calc_eat_char(p, '+')) {
            double rhs = calc_parse_term(p);
            if (!p->err) {
                x = calc_check(p, x + rhs);
            }
        } else if (calc_eat_char(p, '-')) {
            double rhs = calc_parse_term(p);
            if (!p->err) {
                x = calc_check(p, x - rhs);
            }
        } else {
            break;
        }
    }
    p->depth--;
    return x;
}

static double calc_parse_term(CalcParser *p) {
    double x = calc_parse_unary(p);
    while (!p->err) {
        int c = calc_peek(p);
        if (c == '*' && !(p->i + 1U < p->len && p->s[p->i + 1U] == '*')) {
            p->i++;
            double rhs = calc_parse_unary(p);
            if (!p->err) {
                x = calc_check(p, x * rhs);
            }
        } else if (calc_eat_char(p, '/')) {
            double d = calc_parse_unary(p);
            if (!p->err) {
                if (d == 0.0) {
                    p->err = true;
                    return 0.0;
                }
                x = calc_check(p, x / d);
            }
        } else {
            break;
        }
    }
    return x;
}

static double calc_parse_unary(CalcParser *p) {
    if (calc_eat_char(p, '-')) {
        if (!calc_enter(p)) {
            return 0.0;
        }
        double x = -calc_parse_unary(p);
        p->depth--;
        return x;
    }
    if (calc_eat_char(p, '+')) {
        if (!calc_enter(p)) {
            return 0.0;
        }
        double x = calc_parse_unary(p);
        p->depth--;
        return x;
    }
    return calc_parse_power(p);
}

static double calc_parse_power(CalcParser *p) {
    double base = calc_parse_postfix(p);
    if (p->err) {
        return 0.0;
    }
    if (calc_eat_str2(p, '*', '*') || calc_eat_char(p, '^')) {
        if (!calc_enter(p)) {
            return 0.0;
        }
        double ex = calc_parse_unary(p);
        p->depth--;
        if (p->err) {
            return 0.0;
        }
        if (base == 0.0 && ex < 0.0) {
            p->err = true;
            return 0.0;
        }
        if (base < 0.0 && ex != floor(ex)) {
            p->err = true;
            return 0.0;
        }
        return calc_check(p, pow(base, ex));
    }
    return base;
}

static double calc_parse_postfix(CalcParser *p) {
    double x = calc_parse_atom(p);
    while (!p->err && calc_eat_char(p, '!')) {
        if (x != floor(x) || x < 0.0 || x > 170.0) {
            p->err = true;
            return 0.0;
        }
        int n = (int)x;
        double f = 1.0;
        for (int k = 2; k <= n; k++) {
            f = calc_check(p, f * (double)k);
            if (p->err) {
                return 0.0;
            }
        }
        x = calc_check(p, f);
    }
    return x;
}

static double calc_parse_atom(CalcParser *p) {
    int c = calc_peek(p);
    if (c == '(') {
        p->i++;
        double x = calc_parse_expr(p);
        if (p->err) {
            return 0.0;
        }
        if (!calc_eat_char(p, ')')) {
            p->err = true;
            return 0.0;
        }
        return x;
    }
    if (c >= 0 && (calc_is_digit((unsigned char)c) || c == '.')) {
        return calc_parse_number(p);
    }
    if (c >= 0 && calc_is_alpha((unsigned char)c)) {
        size_t start = p->i;
        size_t j = start;
        while (j < p->len && calc_is_alnum((unsigned char)p->s[j])) {
            j++;
        }
        size_t nlen = j - start;
        const char *name = p->s + start;
        p->i = j;

        if (nlen == 2U && memcmp(name, "pi", 2U) == 0) {
            return CALC_PI;
        }
        if (nlen == 1U && name[0] == 'e') {
            return CALC_E;
        }

        CalcFuncId fn = calc_lookup_func(name, nlen);
        if (fn != CALC_FN_NONE) {
            if (!calc_eat_char(p, '(')) {
                p->err = true;
                return 0.0;
            }
            double arg = calc_parse_expr(p);
            if (p->err) {
                return 0.0;
            }
            if (!calc_eat_char(p, ')')) {
                p->err = true;
                return 0.0;
            }
            return calc_apply_func(p, fn, arg);
        }
        p->err = true;
        return 0.0;
    }
    p->err = true;
    return 0.0;
}

static double calc_parse_number(CalcParser *p) {
    size_t start = p->i;
    size_t j = start;
    while (j < p->len && calc_is_digit((unsigned char)p->s[j])) {
        j++;
    }
    if (j < p->len && p->s[j] == '.') {
        j++;
        while (j < p->len && calc_is_digit((unsigned char)p->s[j])) {
            j++;
        }
    }
    size_t base_len = j - start;
    if (base_len == 0U || (base_len == 1U && p->s[start] == '.')) {
        p->err = true;
        return 0.0;
    }
    if (j < p->len && (p->s[j] == 'e' || p->s[j] == 'E')) {
        size_t k = j + 1U;
        if (k < p->len && (p->s[k] == '+' || p->s[k] == '-')) {
            k++;
        }
        if (k < p->len && calc_is_digit((unsigned char)p->s[k])) {
            while (k < p->len && calc_is_digit((unsigned char)p->s[k])) {
                k++;
            }
            j = k;
        }
    }

    size_t nlen = j - start;
    if (nlen == 0U || nlen > CALC_MAX_LEN) {
        p->err = true;
        return 0.0;
    }

    char buf[CALC_MAX_LEN + 1U];
    memcpy(buf, p->s + start, nlen);
    buf[nlen] = '\0';
    p->i = j;

    char *end = NULL;
    double val = strtod(buf, &end);
    if (end != buf + nlen) {
        p->err = true;
        return 0.0;
    }
    return calc_check(p, val);
}

static void calc_format_result(double x, char *out, size_t outsz) {
    if (x == floor(x) && fabs(x) < CALC_INT_FORMAT_LIMIT) {
        int64_t iv = (int64_t)x; /* turns -0.0 into 0 */
        snprintf(out, outsz, "%" PRId64, iv);
    } else {
        snprintf(out, outsz, "%.10g", x);
    }
}

static void calc_eval_len(const char *expr, size_t len, char *out, size_t outsz) {
    if (!out || outsz == 0U) {
        return;
    }
    if (!expr || len > CALC_MAX_LEN) {
        snprintf(out, outsz, "error");
        return;
    }
    for (size_t i = 0U; i < len; i++) {
        if ((unsigned char)expr[i] >= 0x80U) {
            snprintf(out, outsz, "error");
            return;
        }
    }

    CalcParser p = {.s = expr, .len = len, .i = 0U, .depth = 0U, .err = false};
    double x = calc_parse_expr(&p);
    if (!p.err && calc_peek(&p) != -1) {
        p.err = true;
    }
    if (!p.err) {
        x = calc_check(&p, x);
    }
    if (p.err) {
        snprintf(out, outsz, "error");
        return;
    }
    calc_format_result(x, out, outsz);
}

static void calc_eval(const char *expr, char *out, size_t outsz) {
    if (!out || outsz == 0U) {
        return;
    }
    if (!expr) {
        snprintf(out, outsz, "error");
        return;
    }
    size_t len = 0U;
    while (len <= CALC_MAX_LEN && expr[len] != '\0') {
        len++;
    }
    calc_eval_len(expr, len, out, outsz);
}

#endif /* XLM_CALC_H */

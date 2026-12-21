"""Generate sft_data/authored/calc_recovery.jsonl (contract A2, decision D40).

Each row shows the assistant making a calculator call that returns "error", saying why in plain words, and then
either re-forming the expression or answering without the tool. Failed calls carry "train": false, so fine-tuning
shows them as context but never trains the model to write them (train/sft/template.py).

Deterministic: python -m sft_data.authored.tools.gen_calc_recovery   (seed fixed below)
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from calc.calc import calc  # noqa: E402
from sft_data.authored.tools.common import write_jsonl  # noqa: E402

SEED = 20261221
OUT = ROOT / "sft_data" / "authored" / "calc_recovery.jsonl"


def fmt(x: float, sig: int = 4) -> str:
    """Round a calculator result for the closing "Answer:" line."""
    v = float(x)
    if v != 0 and (abs(v) >= 1e6 or abs(v) < 1e-3):
        return f"{v:.{sig - 1}e}"
    return f"{v:.{sig}g}"


def num(rng: random.Random, lo: float, hi: float, nd: int = 1) -> float:
    return round(rng.uniform(lo, hi), nd)


# ---------------------------------------------------------------------------------------------------------------
# Problems. Each returns (topic, prompt, lead-in text, correct expression, unit, closing phrase).
# The lead-in explains the formula; the correct expression is what a careful student would type.
# ---------------------------------------------------------------------------------------------------------------

def p_kinematics(r):
    v0, a, t = num(r, 2, 20), num(r, 0.5, 6), num(r, 2, 12)
    return ("kinematics", f"A cart starts at {v0} m/s and speeds up at {a} m/s^2 for {t} s. How far does it travel?",
            "Distance with constant acceleration is d = v0*t + (1/2)*a*t^2.", f"{v0}*{t} + 0.5*{a}*{t}^2", "m",
            "the distance")


def p_kinetic(r):
    m, v = num(r, 0.2, 90), num(r, 1, 40)
    return ("energy", f"What is the kinetic energy of a {m} kg object moving at {v} m/s?",
            "Kinetic energy is KE = (1/2)*m*v^2.", f"0.5*{m}*{v}^2", "J", "the kinetic energy")


def p_potential(r):
    m, h = num(r, 1, 80), num(r, 2, 300)
    return ("energy", f"Find the gravitational potential energy gained by lifting {m} kg through {h} m (g = 9.81 m/s^2).",
            "Potential energy is U = m*g*h.", f"{m}*9.81*{h}", "J", "the energy gained")


def p_power(r):
    v, res = num(r, 3, 240), num(r, 2, 500)
    return ("circuits", f"A {res} ohm resistor has {v} V across it. How much power does it dissipate?",
            "Power in a resistor is P = V^2/R.", f"{v}^2/{res}", "W", "the power")


def p_gas(r):
    n, t, v = num(r, 0.2, 5, 2), num(r, 250, 450), num(r, 0.005, 0.08, 3)
    return ("thermodynamics", f"{n} mol of an ideal gas at {t} K fills {v} m^3. What is its pressure? Use R = 8.314.",
            "The ideal gas law gives P = n*R*T/V.", f"{n}*8.314*{t}/{v}", "Pa", "the pressure")


def p_interest(r):
    p, rate, n = r.choice([1500, 2400, 5000, 8000, 12000]), num(r, 2, 9), r.randint(3, 25)
    return ("finance", f"${p} is invested at {rate}% per year, compounded annually. What is it worth after {n} years?",
            "Compound growth is A = P*(1 + r)^n with r as a decimal.", f"{p}*(1 + {rate}/100)^{n}", "dollars",
            "the final amount")


def p_range(r):
    v, th = num(r, 8, 45), r.randint(15, 75)
    return ("projectiles", f"A ball is launched at {v} m/s at {th} degrees above level ground. What is its range?",
            "On level ground, R = v^2*sin(2*theta)/g, with the angle in radians.", f"{v}^2*sin(2*{th}*pi/180)/9.81",
            "m", "the range")


def p_pendulum(r):
    length = num(r, 0.2, 4, 2)
    return ("oscillations", f"What is the period of a simple pendulum {length} m long?",
            "For small swings, T = 2*pi*sqrt(L/g).", f"2*pi*sqrt({length}/9.81)", "s", "the period")


def p_molarity(r):
    mass, mm, ml = num(r, 1, 40), r.choice([58.44, 40.0, 180.16, 98.08, 74.55]), r.randint(100, 900)
    return ("chemistry", f"{mass} g of a solute with molar mass {mm} g/mol is dissolved to make {ml} mL of solution. "
            "What is the molarity?", "Molarity is (mass/molar mass) divided by the volume in liters.",
            f"({mass}/{mm})/({ml}/1000)", "mol/L", "the molarity")


def p_ph(r):
    c = r.choice([0.002, 0.015, 0.03, 0.0005, 0.08, 0.0012])
    return ("chemistry", f"A strong acid solution has [H+] = {c} mol/L. What is its pH?", "pH = -log10([H+]).",
            f"-log10({c})", "", "the pH")


def p_spring(r):
    k, x = r.randint(40, 900), num(r, 0.02, 0.4, 2)
    return ("energy", f"A spring with k = {k} N/m is compressed {x} m. How much energy does it store?",
            "Spring energy is E = (1/2)*k*x^2.", f"0.5*{k}*{x}^2", "J", "the stored energy")


def p_centripetal(r):
    m, v, rad = num(r, 0.5, 1200), num(r, 2, 30), num(r, 1, 60)
    return ("circular motion", f"A {m} kg object moves at {v} m/s around a circle of radius {rad} m. "
            "What centripetal force does it need?", "Centripetal force is F = m*v^2/r.", f"{m}*{v}^2/{rad}", "N",
            "the force")


def p_capacitor(r):
    c, v = r.choice([47, 100, 220, 470, 1000]), num(r, 5, 400)
    return ("circuits", f"How much energy is stored in a {c} microfarad capacitor charged to {v} V?",
            "Capacitor energy is E = (1/2)*C*V^2, with C in farads.", f"0.5*{c}e-6*{v}^2", "J", "the energy")


def p_halflife(r):
    n0, half, t = r.choice([800, 2000, 5000, 12000]), r.randint(3, 30), r.randint(5, 90)
    return ("nuclear", f"A sample starts with {n0} nuclei and has a half-life of {half} days. "
            f"How many remain after {t} days?", "Remaining amount is N = N0*(1/2)^(t/T).", f"{n0}*0.5^({t}/{half})",
            "nuclei", "the number remaining")


def p_mean(r):
    xs = [num(r, 50, 99) for _ in range(5)]
    return ("statistics", f"Find the mean of these exam scores: {', '.join(map(str, xs))}.",
            "The mean is the sum divided by the count.", f"({' + '.join(map(str, xs))})/5", "", "the mean")


def p_density(r):
    m, v = num(r, 20, 900), num(r, 5, 400)
    return ("materials", f"A block has mass {m} g and volume {v} cm^3. What is its density?", "Density is m/V.",
            f"{m}/{v}", "g/cm^3", "the density")


def p_pctchange(r):
    old, new = r.randint(120, 900), r.randint(120, 900)
    return ("statistics", f"Enrollment went from {old} students to {new}. What is the percent change?",
            "Percent change is (new - old)/old*100.", f"({new} - {old})/{old}*100", "%", "the percent change")


def p_torque(r):
    f, d, th = num(r, 5, 300), num(r, 0.1, 2, 2), r.randint(20, 90)
    return ("rotation", f"A {f} N force acts {d} m from a pivot at {th} degrees to the lever. What is the torque?",
            "Torque is tau = r*F*sin(theta), with the angle in radians.", f"{d}*{f}*sin({th}*pi/180)", "N*m",
            "the torque")


def p_doppler(r):
    f, vs = r.randint(300, 1200), num(r, 5, 60)
    return ("waves", f"A {f} Hz siren approaches a still listener at {vs} m/s. What frequency is heard? "
            "Use 343 m/s for sound.", "For an approaching source, f' = f*v/(v - vs).", f"{f}*343/(343 - {vs})", "Hz",
            "the heard frequency")


def p_work(r):
    f, d, th = num(r, 5, 200), num(r, 1, 50), r.randint(0, 60)
    return ("energy", f"A {f} N pull at {th} degrees to the ground drags a crate {d} m. How much work is done?",
            "Work is W = F*d*cos(theta), with the angle in radians.", f"{f}*{d}*cos({th}*pi/180)", "J", "the work")


PROBLEMS = [p_kinematics, p_kinetic, p_potential, p_power, p_gas, p_interest, p_range, p_pendulum, p_molarity, p_ph,
            p_spring, p_centripetal, p_capacitor, p_halflife, p_mean, p_density, p_pctchange, p_torque, p_doppler,
            p_work]

# ---------------------------------------------------------------------------------------------------------------
# How a correct expression gets broken, and what the assistant says about it.
# ---------------------------------------------------------------------------------------------------------------

def break_syntax(r, e):
    options = []
    if ")" in e:
        i = e.rfind(")")
        options.append((e[:i] + e[i + 1:], "a closing bracket is missing"))
    if "*" in e:
        i = e.find("*")
        options.append((e[:i] + "* *" + e[i + 1:], "there is a doubled multiplication sign"))
    options.append((e + " +", "the expression ends with a dangling plus sign"))
    options.append(("(" + e, "there is an unmatched opening bracket"))
    if "/" in e:
        i = e.find("/")
        options.append((e[:i] + "//" + e[i + 1:], "there is a doubled division sign"))
    bad, why = r.choice(options)
    return bad, why


def break_notation(r, e, unit):
    options = []
    if "*" in e:
        options.append((e.replace("*", " × ", 1), "the calculator only understands * for multiplication, not ×"))
    if "/" in e:
        options.append((e.replace("/", " ÷ ", 1), "the calculator only understands / for division, not ÷"))
    if unit and unit.replace("/", "").replace("^", "").replace("*", "").replace("3", "").isalpha() \
            and unit not in ("dollars", "nuclei"):
        # The answer's unit typed after the expression: a real habit, and it labels the result, not an input.
        options.append((f"{e} {unit}", "units can't go inside the expression; the unit belongs in the answer"))
    for tok in e.replace("(", " ").replace(")", " ").replace("*", " ").replace("/", " ").split():
        try:
            v = float(tok)
        except ValueError:
            continue
        if v >= 1000 and float(tok).is_integer():
            options.append((e.replace(tok, f"{int(v):,}", 1), "thousands separators like the comma aren't allowed"))
            break
    options.append((e + " = x", "an equation with an unknown isn't an expression the calculator can evaluate"))
    return r.choice(options)


NOTICE = [
    "The calculator returned an error: {why}.",
    "That came back as an error, because {why}.",
    "Error. Looking at what I typed, {why}.",
    "The tool returned an error: {why}.",
]
FIX = ["Here is the corrected expression:", "Fixing it:", "Trying again with that fixed:", "Corrected:"]


def recover_row(r, prob_fn, error_type, n_fail=1):
    topic, prompt, lead, good, unit, what = prob_fn(r)
    content = [lead + " "]
    fails = []
    for k in range(n_fail):
        if error_type == "syntax" or (error_type == "repeated_failure" and k == 0):
            bad, why = break_syntax(r, good)
        else:
            bad, why = break_notation(r, good, unit)
        if calc(bad) != "error" or bad in fails:
            return None
        fails.append(bad)
        content += [{"calc": bad, "train": False}, " " + r.choice(NOTICE).format(why=why) + " "]
    content += [r.choice(FIX) + " ", {"calc": good}, "."]
    val = calc(good)
    if val == "error":
        return None
    u = f" {unit}" if unit and unit != "%" else ("%" if unit == "%" else "")
    content.append(f"\nAnswer: {what} is about {fmt(val)}{u}.")
    return dict(topic=topic, prompt=prompt, content=content, recovery="reformulate", answer_expr=good, unit=unit)


# ---- division by zero: a setup mistake, or a genuinely undefined quantity -------------------------------------

def div0_rows(r):
    rows = []
    for _ in range(18):
        kind = r.choice(["velocity", "slope", "rate"])
        if kind == "velocity":
            x1, x2, t1, t2 = num(r, 0, 50), num(r, 60, 400), num(r, 1, 10), num(r, 12, 60)
            prompt = (f"A runner is at {x1} m at t = {t1} s and at {x2} m at t = {t2} s. "
                      "What is the average velocity over that interval?")
            lead = "Average velocity is (x2 - x1)/(t2 - t1)."
            bad, good, unit, what = f"({x2} - {x1})/({t1} - {t1})", f"({x2} - {x1})/({t2} - {t1})", "m/s", \
                "the average velocity"
            why = f"I subtracted the start time from itself, so the time interval came out as zero; it should be {t2} - {t1}"
        elif kind == "slope":
            x1, y1, x2, y2 = r.randint(-9, 5), r.randint(-9, 9), r.randint(6, 20), r.randint(-9, 30)
            prompt = f"Find the slope of the line through ({x1}, {y1}) and ({x2}, {y2})."
            lead = "Slope is (y2 - y1)/(x2 - x1)."
            bad, good, unit, what = f"({y2} - ({y1}))/({x2} - {x2})", f"({y2} - ({y1}))/({x2} - ({x1}))", "", "the slope"
            why = f"I used x2 twice, which divides by zero; the denominator is {x2} - ({x1})"
        else:
            c1, c2, t = num(r, 0.5, 2, 2), num(r, 0.05, 0.4, 2), r.randint(20, 300)
            prompt = (f"A reactant's concentration falls from {c1} M to {c2} M over {t} s. "
                      "What is the average rate of consumption?")
            lead = "Average rate is the concentration change divided by the time interval."
            bad, good, unit, what = f"({c1} - {c2})/({t} - {t})", f"({c1} - {c2})/{t}", "M/s", "the average rate"
            why = f"I wrote the interval as {t} - {t}, which is zero; the interval is simply {t} s"
        if calc(bad) != "error" or calc(good) == "error":
            continue
        u = f" {unit}" if unit else ""
        content = [lead + " ", {"calc": bad, "train": False}, f" The calculator returned an error, a division by zero: {why}. ", {"calc": good},
                   f".\nAnswer: {what} is about {fmt(calc(good))}{u}."]
        rows.append(dict(topic="setup error", prompt=prompt, content=content, recovery="reformulate",
                         answer_expr=good, unit=unit, error_type="division_by_zero"))
    for _ in range(12):
        x, y1, y2 = r.randint(-8, 12), r.randint(-9, 4), r.randint(5, 20)
        prompt = f"What is the slope of the line through ({x}, {y1}) and ({x}, {y2})?"
        content = ["Slope is (y2 - y1)/(x2 - x1). ", {"calc": f"({y2} - ({y1}))/({x} - ({x}))", "train": False},
                   " The calculator returned an error because the denominator is zero: both points have "
                   f"x = {x}. That isn't a mistake in the arithmetic. The line is vertical, and a vertical line has "
                   f"no defined slope.\nAnswer: the slope is undefined; the line is x = {x}."]
        rows.append(dict(topic="analytic geometry", prompt=prompt, content=content, recovery="no_tool",
                         error_type="division_by_zero"))
    return rows


# ---- domain errors: a sign mistake to fix, or a physical meaning to explain -----------------------------------

def domain_rows(r):
    rows = []
    for _ in range(10):
        h = num(r, 2, 120)
        prompt = f"An object is dropped from rest {h} m above the ground. How long does it take to land?"
        bad, good = f"sqrt(2*{h}/(-9.81))", f"sqrt(2*{h}/9.81)"
        content = ["Falling from rest, h = (1/2)*g*t^2, so t = sqrt(2*h/g). ", {"calc": bad, "train": False},
                   " Error: I used g = -9.81, which puts a negative number under the square root. The fall "
                   "distance and g should both be magnitudes here. ", {"calc": good},
                   f".\nAnswer: about {fmt(calc(good))} s."]
        rows.append(dict(topic="free fall", prompt=prompt, content=content, recovery="reformulate", answer_expr=good,
                         unit="s", error_type="domain"))
    for _ in range(10):
        n1, n2, th = r.choice([1.5, 1.52, 1.33, 2.42, 1.46]), 1.0, r.randint(45, 80)
        if calc(f"asin({n1}*sin({th}*pi/180)/{n2})") != "error":
            continue
        prompt = (f"Light travels from glass (n = {n1}) into air (n = 1.00), hitting the surface at {th} degrees "
                  "from the normal. What is the angle of refraction?")
        content = ["Snell's law gives sin(theta2) = n1*sin(theta1)/n2. ",
                   {"calc": f"asin({n1}*sin({th}*pi/180)/{n2})", "train": False},
                   " The calculator returned an error because the value inside asin is greater than 1. That's "
                   "physics, not a typo: no refracted angle exists. Let me check the critical angle: ",
                   {"calc": f"asin({n2}/{n1})*180/pi"}, " degrees. The incidence angle is larger than that.\n"
                   "Answer: there is no refracted ray. The light undergoes total internal reflection."]
        rows.append(dict(topic="optics", prompt=prompt, content=content, recovery="no_tool", error_type="domain"))
    for _ in range(10):
        a, b = r.randint(1, 5), r.randint(-6, 6)
        c = (b * b) // (4 * a) + r.randint(1, 9)
        if b * b - 4 * a * c >= 0:
            continue
        prompt = f"Solve {a}x^2 + ({b})x + {c} = 0 for real x."
        content = ["The quadratic formula needs sqrt(b^2 - 4ac). ", {"calc": f"sqrt(({b})^2 - 4*{a}*{c})", "train": False},
                   " The calculator returned an error because the discriminant is negative: ",
                   {"calc": f"({b})^2 - 4*{a}*{c}"}, ". A negative discriminant means the parabola never "
                   "crosses the x-axis.\nAnswer: there are no real solutions (the two solutions are complex)."]
        rows.append(dict(topic="algebra", prompt=prompt, content=content, recovery="no_tool", error_type="domain"))
    return rows


# ---- overflow: rewrite with logarithms, or split a too-long input ---------------------------------------------

def overflow_rows(r):
    rows = []
    while sum(x['topic'] == 'growth' for x in rows) < 12:
        rate, n = num(r, 4, 15), r.randint(15, 45) * 1000
        prompt = (f"A quantity grows by {rate}% per step. By what factor has it grown after {n} steps? "
                  "Give the answer as a power of ten.")
        bad, good = f"(1 + {rate}/100)^{n}", f"{n}*log10(1 + {rate}/100)"
        if calc(bad) != "error":
            continue
        content = ["The growth factor is (1 + r)^n. ", {"calc": bad, "train": False},
                   " The calculator returned an error: the result overflowed, beyond what it can hold. Since the answer is wanted "
                   "as a power of ten, I'll compute the exponent instead, log10 of the factor = n*log10(1 + r): ",
                   {"calc": good}, f".\nAnswer: the factor is about 10^{fmt(calc(good), 5)}."]
        rows.append(dict(topic="growth", prompt=prompt, content=content, recovery="reformulate", answer_expr=good,
                         unit="", error_type="overflow"))
    while sum(x['topic'] == 'statistical physics' for x in rows) < 9:
        e_kt = r.randint(72, 300) * 10
        prompt = (f"In a model system the ratio of two state populations is exp(E/kT) with E/kT = {e_kt}. "
                  "How many orders of magnitude is that?")
        bad, good = f"exp({e_kt})", f"{e_kt}/ln(10)"
        if calc(bad) != "error":
            continue
        content = ["The ratio is exp(E/kT). ", {"calc": bad, "train": False},
                   " The calculator returned an error: exp of that size overflows. Orders of magnitude means log10 "
                   "of the ratio, and log10(exp(x)) = x/ln(10), so: ", {"calc": good},
                   f".\nAnswer: about {fmt(calc(good))} orders of magnitude."]
        rows.append(dict(topic="statistical physics", prompt=prompt, content=content, recovery="reformulate",
                         answer_expr=good, unit="", error_type="overflow"))
    while sum(x['topic'] == 'data handling' for x in rows) < 9:
        xs = [num(r, 10, 99, 2) for _ in range(32)]
        full = " + ".join(map(str, xs))
        if len(full) <= 200:
            continue
        h1, h2 = " + ".join(map(str, xs[:16])), " + ".join(map(str, xs[16:]))
        prompt = "Add up these 32 lab readings: " + ", ".join(map(str, xs)) + "."
        content = ["I'll sum them. ", {"calc": full, "train": False},
                   " The calculator returned an error because the expression is longer than its 200-character "
                   "limit. I'll add the readings in two halves. First 16: ", {"calc": h1}, ". Last 16: ",
                   {"calc": h2}, ". Total: ", {"calc": f"{calc(h1)} + {calc(h2)}"},
                   f".\nAnswer: the readings sum to {calc(f'{calc(h1)} + {calc(h2)}')}."]
        rows.append(dict(topic="data handling", prompt=prompt, content=content, recovery="reformulate",
                         answer_expr=f"{calc(h1)} + {calc(h2)}", unit="", error_type="overflow"))
    return rows


def build() -> list[dict]:
    r = random.Random(SEED)
    rows: list[dict] = []
    plan = [("syntax", 45, 1), ("notation", 40, 1), ("repeated_failure", 25, 2)]
    for etype, count, n_fail in plan:
        made = 0
        while made < count:
            row = recover_row(r, r.choice(PROBLEMS), etype, n_fail)
            if row:
                row["error_type"] = etype
                rows.append(row)
                made += 1
    rows += div0_rows(r) + domain_rows(r) + overflow_rows(r)

    seen, out = set(), []
    for row in rows:
        if row["prompt"] in seen:
            continue
        seen.add(row["prompt"])
        meta = {"error_type": row["error_type"], "recovery": row["recovery"], "topic": row["topic"]}
        if row["recovery"] == "reformulate":
            meta["answer_expr"] = row["answer_expr"]
            meta["answer_unit"] = row["unit"]
        out.append({"id": f"calcrec-{len(out) + 1:05d}",
                    "messages": [{"role": "user", "content": row["prompt"]},
                                 {"role": "assistant", "content": row["content"]}],
                    "kind": "normal", "source": "authored-a2", "meta": meta})
    return out


if __name__ == "__main__":
    rows = build()
    write_jsonl(OUT, rows)
    print(f"wrote {len(rows)} rows to {OUT.relative_to(ROOT)}")

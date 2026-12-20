"""45 distinct numeric physics problem generators across 5 areas (9 per area).

Every arithmetic step beyond single-digit mental math is emitted as a
{"calc": "<expr>"} piece matching calc/calc.py's grammar. Every answer ends
with `Answer: <value> <unit>` matching calc(meta["answer_expr"]) to 3 sig figs.
"""

from __future__ import annotations

import math
import random
from typing import Callable

from common import calc_checked, format_3sf, is_safe_3sf, round_3sf_float


def _pick_params(rng: random.Random, fn: Callable[[random.Random], dict], tries: int = 200) -> dict:
    """Sample problem parameters until calc(answer_expr) is valid and safe from 3sf boundaries."""
    for _ in range(tries):
        res = fn(rng)
        if res is None:
            continue
        raw = calc_checked(res["answer_expr"])
        val = float(raw)
        if not is_safe_3sf(val):
            continue
        if "t2_answer_expr" in res and res["t2_answer_expr"]:
            raw2 = calc_checked(res["t2_answer_expr"])
            val2 = float(raw2)
            if not is_safe_3sf(val2):
                continue
        return res
    raise RuntimeError(f"Failed to sample safe 3sf parameters for {fn.__name__}")


def _r1(rng: random.Random, lo: float, hi: float) -> float:
    return round(rng.uniform(lo, hi), 1)


def _r2(rng: random.Random, lo: float, hi: float) -> float:
    return round(rng.uniform(lo, hi), 2)


def _ri(rng: random.Random, lo: int, hi: int) -> int:
    return rng.randint(lo, hi)


def _fmt_num(x: float | int) -> str:
    if isinstance(x, int):
        return str(x)
    s = f"{x:.4f}".rstrip("0").rstrip(".")
    return s if s else "0"


def _indef(phrase: str, cap: bool = False) -> str:
    """Return 'an'/'a' (or capitalized) matching the English phonetic start of phrase."""
    w = phrase.strip().split()[0].lower() if phrase.strip() else ""
    vowel = bool(w) and w[0] in "aeiou" and not w.startswith(("uni", "use", "eu", "one", "uv"))
    if vowel:
        return "An" if cap else "an"
    return "A" if cap else "a"


def _make_turn_answer(steps: list, answer_expr: str, unit: str) -> tuple[list, str]:
    """Assemble assistant content list with calc pieces and final Answer line."""
    raw = calc_checked(answer_expr)
    val = float(raw)
    ans_str = format_3sf(val)
    # Verify exact 3sf parity before returning
    assert float(ans_str) == round_3sf_float(val), (ans_str, val)
    pieces = list(steps)
    if pieces and isinstance(pieces[-1], str) and not pieces[-1].endswith("\n"):
        pieces[-1] = pieces[-1] + "\n"
    pieces.append(f"Answer: {ans_str} {unit}")
    # Merge adjacent strings for clean output
    merged: list = []
    for p in pieces:
        if isinstance(p, str) and merged and isinstance(merged[-1], str):
            merged[-1] += p
        else:
            merged.append(p)
    return merged, ans_str


# =============================================================================
# AREA 1: MECHANICS (9 numeric types)
# =============================================================================

def _mech_kinematics_dist(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    use_kmh = rng.random() < 0.35
    obj = rng.choice(["car", "train", "cyclist", "sled", "delivery van", "electric scooter"])
    A_obj, a_obj = _indef(obj, True), _indef(obj, False)
    a = _r2(rng, 0.8, 5.5)
    t = _r1(rng, 3.2, 18.5)
    if use_kmh:
        v_kmh = _r1(rng, 18.0, 96.0)
        v_expr = f"{v_kmh} / 3.6"
        v_ms_str = calc_checked(v_expr)
        expr1 = f"({v_kmh} / 3.6) * {t} + 0.5 * {a} * {t}^2"
        q_templates = [
            f"{A_obj} {obj} moving at {v_kmh} km/h accelerates uniformly at {a} m/s^2 for {t} s. How far does it travel during this interval?",
            f"Starting from an initial speed of {v_kmh} km/h, {a_obj} {obj} undergoes constant acceleration of {a} m/s^2 for {t} s. Find the displacement in meters.",
            f"Calculate the distance covered by {a_obj} {obj} that speeds up at {a} m/s^2 over {t} s from an initial velocity of {v_kmh} km/h.",
            f"{A_obj} {obj} has initial speed {v_kmh} km/h and accelerates steadily at {a} m/s^2 for {t} s. What distance does it cover?",
        ]
        steps1 = [
            f"Convert the initial speed to m/s: v0 = ", {"calc": v_expr}, " m/s.\n",
            f"Using d = v0*t + 0.5*a*t^2 with t = {t} s and a = {a} m/s^2:\n",
            "d = ", {"calc": f"{v_ms_str} * {t} + 0.5 * {a} * {t}^2"}, " m.\n",
        ]
    else:
        v0 = _r1(rng, 2.5, 28.0)
        expr1 = f"{v0} * {t} + 0.5 * {a} * {t}^2"
        q_templates = [
            f"{A_obj} {obj} starts at {v0} m/s and accelerates uniformly at {a} m/s^2 for {t} s. How far does it travel?",
            f"With an initial velocity of {v0} m/s, {a_obj} {obj} maintains a constant acceleration of {a} m/s^2 over {t} s. Find its displacement.",
            f"Compute the distance traveled by {a_obj} {obj} moving initially at {v0} m/s while accelerating at {a} m/s^2 for {t} s.",
            f"Determine how many meters {a_obj} {obj} covers in {t} s if its starting speed is {v0} m/s and acceleration is {a} m/s^2.",
        ]
        steps1 = [
            f"Apply the kinematic equation d = v0*t + 0.5*a*t^2 with v0 = {v0} m/s, a = {a} m/s^2, and t = {t} s:\n",
            "d = ", {"calc": expr1}, " m.\n",
        ]
    t2 = None
    if two_turn:
        t_new = round(t + _r1(rng, 2.0, 7.5), 1)
        expr2 = f"({v_kmh} / 3.6) * {t_new} + 0.5 * {a} * {t_new}^2" if use_kmh else f"{v0} * {t_new} + 0.5 * {a} * {t_new}^2"
        q2 = f"If the same {obj} kept accelerating at {a} m/s^2 for {t_new} s instead of {t} s, what total distance would it cover?"
        s2 = [
            f"With the new time t = {t_new} s and the same initial speed and acceleration:\n",
            "d = ", {"calc": expr2}, " m.\n",
        ]
        t2 = (q2, s2, expr2, "m")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "m", "t2": t2}


def _mech_freefall_impact(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    obj = rng.choice(["stone", "metal ball", "wrench", "rubber sphere", "sensor capsule", "marble"])
    h = _r1(rng, 12.0, 145.0)
    v0 = _r1(rng, 1.5, 14.0) if rng.random() < 0.5 else 0.0
    if v0 == 0.0:
        expr1 = f"sqrt(2 * 9.81 * {h})"
        q_templates = [
            f"A {obj} is dropped from rest from a height of {h} m. Neglecting air resistance, what is its speed just before hitting the ground? Use g = 9.81 m/s^2.",
            f"Released from rest at an elevation of {h} m, a {obj} falls freely under gravity (g = 9.81 m/s^2). Find its impact speed.",
            f"Calculate the final speed of a {obj} that falls straight down from rest through {h} m with g = 9.81 m/s^2.",
            f"How fast is a {obj} moving upon reaching the ground after being dropped from {h} m above it? Take g = 9.81 m/s^2.",
        ]
        steps1 = [
            f"Use v^2 = v0^2 + 2*g*h with v0 = 0, g = 9.81 m/s^2, and h = {h} m:\n",
            "v = sqrt(2 * 9.81 * h) = ", {"calc": expr1}, " m/s.\n",
        ]
    else:
        expr1 = f"sqrt({v0}^2 + 2 * 9.81 * {h})"
        q_templates = [
            f"A {obj} is thrown straight downward at {v0} m/s from a height of {h} m. Ignoring air drag (g = 9.81 m/s^2), what is its speed at impact?",
            f"From {h} m above the ground, a {obj} is launched vertically downward at {v0} m/s. Find its speed right before impact using g = 9.81 m/s^2.",
            f"Compute the impact velocity magnitude of a {obj} projected downward at {v0} m/s from a {h} m ledge (g = 9.81 m/s^2).",
            f"A {obj} starts {h} m high with a downward speed of {v0} m/s. What speed does it reach at ground level with g = 9.81 m/s^2?",
        ]
        steps1 = [
            f"Using v = sqrt(v0^2 + 2*g*h) with v0 = {v0} m/s, g = 9.81 m/s^2, and h = {h} m:\n",
            "v = ", {"calc": expr1}, " m/s.\n",
        ]
    t2 = None
    if two_turn:
        h2 = round(h + _r1(rng, 10.0, 55.0), 1)
        expr2 = f"sqrt({v0}^2 + 2 * 9.81 * {h2})" if v0 > 0 else f"sqrt(2 * 9.81 * {h2})"
        q2 = f"What would the {obj}'s impact speed be if the drop height were increased from {h} m to {h2} m with the same starting speed?"
        s2 = [
            f"Substituting the increased height h = {h2} m into the same relation:\n",
            "v = ", {"calc": expr2}, " m/s.\n",
        ]
        t2 = (q2, s2, expr2, "m/s")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "m/s", "t2": t2}


def _mech_projectile_range(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    obj = rng.choice(["golf ball", "soccer ball", "water balloon", "launching puck", "tennis ball", "foam rocket"])
    v0 = _r1(rng, 12.0, 48.0)
    theta = _ri(rng, 18, 72)
    if theta == 45:
        theta = 42
    expr1 = f"{v0}^2 * sin(2 * {theta} * pi / 180) / 9.81"
    q_templates = [
        f"A {obj} is launched from level ground at {v0} m/s at an angle of {theta} degrees above the horizontal. Ignoring air resistance (g = 9.81 m/s^2), what is its horizontal range?",
        f"Find the level-ground range of a {obj} fired at {theta} degrees with initial speed {v0} m/s, taking g = 9.81 m/s^2.",
        f"Projected at {v0} m/s and {theta} degrees above flat terrain, how far horizontally does a {obj} land? Use g = 9.81 m/s^2.",
        f"Calculate the horizontal distance traveled by a {obj} launched on flat ground at {v0} m/s and elevation angle {theta} degrees (g = 9.81 m/s^2).",
    ]
    rad_expr = f"2 * {theta} * pi / 180"
    rad_val = calc_checked(rad_expr)
    steps1 = [
        f"Use the level-ground range formula R = v0^2 * sin(2*theta) / g.\n",
        f"Convert 2*{theta} degrees to radians: ", {"calc": rad_expr}, " rad.\n",
        f"Substitute v0 = {v0} m/s and g = 9.81 m/s^2: R = ", {"calc": f"{v0}^2 * sin({rad_val}) / 9.81"}, " m.\n",
    ]
    t2 = None
    if two_turn:
        v2 = round(v0 + _r1(rng, 4.0, 12.0), 1)
        expr2 = f"{v2}^2 * sin(2 * {theta} * pi / 180) / 9.81"
        q2 = f"If the {obj} is launched at the same {theta}-degree angle with a higher speed of {v2} m/s, what is the new horizontal range?"
        s2 = [
            f"Keeping theta = {theta} degrees and updating v0 = {v2} m/s:\n",
            "R = ", {"calc": expr2}, " m.\n",
        ]
        t2 = (q2, s2, expr2, "m")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "m", "t2": t2}


def _mech_incline_accel(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    obj = rng.choice(["wooden crate", "steel block", "toolbox", "shipping box", "aluminum sled"])
    A_obj, a_obj = _indef(obj, True), _indef(obj, False)
    theta = _ri(rng, 22, 58)
    max_mu = math.tan(math.radians(theta)) - 0.18
    if max_mu < 0.12:
        return None
    mu = _r2(rng, 0.08, min(0.45, max_mu))
    expr1 = f"9.81 * (sin({theta} * pi / 180) - {mu} * cos({theta} * pi / 180))"
    q_templates = [
        f"{A_obj} {obj} slides down a ramp inclined at {theta} degrees to the horizontal with kinetic friction coefficient {mu}. Find its acceleration down the slope (g = 9.81 m/s^2).",
        f"On a {theta}-degree incline where the coefficient of kinetic friction is {mu}, what is the downhill acceleration of a sliding {obj}? Use g = 9.81 m/s^2.",
        f"Calculate the acceleration of {a_obj} {obj} moving down a rough {theta}-degree incline with mu_k = {mu} and g = 9.81 m/s^2.",
        f"{A_obj} {obj} descends an inclined plane tilted at {theta} degrees. Given mu_k = {mu} and g = 9.81 m/s^2, determine its acceleration along the ramp.",
    ]
    rad_expr = f"{theta} * pi / 180"
    rad_val = calc_checked(rad_expr)
    steps1 = [
        "Along the ramp, a = g * (sin(theta) - mu_k * cos(theta)).\n",
        f"Convert {theta} degrees to radians: ", {"calc": rad_expr}, " rad.\n",
        f"Compute acceleration: a = ", {"calc": f"9.81 * (sin({rad_val}) - {mu} * cos({rad_val}))"}, " m/s^2.\n",
    ]
    t2 = None
    if two_turn:
        mu2 = round(max(0.04, mu - _r2(rng, 0.03, 0.07)), 2)
        if mu2 == mu:
            mu2 = round(mu * 0.5, 2)
        expr2 = f"9.81 * (sin({theta} * pi / 180) - {mu2} * cos({theta} * pi / 180))"
        q2 = f"If the {theta}-degree ramp surface is smoothed so kinetic friction drops from {mu} to {mu2}, what is the {obj}'s new acceleration?"
        s2 = [
            f"Replace mu_k = {mu2} at the same angle {theta} degrees:\n",
            "a = ", {"calc": expr2}, " m/s^2.\n",
        ]
        t2 = (q2, s2, expr2, "m/s^2")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "m/s^2", "t2": t2}


def _mech_kinetic_energy(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    use_kmh = rng.random() < 0.45
    obj = rng.choice(["sedan", "motorcycle", "delivery drone", "bobsled", "speed skater", "cart"])
    m = _r1(rng, 15.0, 1650.0) if use_kmh else _r2(rng, 1.5, 95.0)
    if use_kmh:
        v_kmh = _r1(rng, 24.0, 118.0)
        v_expr = f"{v_kmh} / 3.6"
        v_ms = calc_checked(v_expr)
        expr1 = f"0.5 * {m} * ({v_kmh} / 3.6)^2"
        q_templates = [
            f"A {m} kg {obj} travels at {v_kmh} km/h. What is its kinetic energy in joules?",
            f"Compute the translational kinetic energy of a {obj} with mass {m} kg moving at {v_kmh} km/h.",
            f"Find the kinetic energy (in J) of a {m} kg {obj} cruising along a straight track at {v_kmh} km/h.",
            f"What kinetic energy does a {obj} of mass {m} kg carry when its speed is {v_kmh} km/h?",
        ]
        steps1 = [
            f"Convert speed to m/s: v = ", {"calc": v_expr}, " m/s.\n",
            f"Use K = 0.5 * m * v^2: K = ", {"calc": f"0.5 * {m} * {v_ms}^2"}, " J.\n",
        ]
    else:
        v = _r1(rng, 3.2, 36.0)
        expr1 = f"0.5 * {m} * {v}^2"
        q_templates = [
            f"A {m} kg {obj} moves at {v} m/s. Calculate its kinetic energy.",
            f"What is the kinetic energy of a {obj} having mass {m} kg and speed {v} m/s?",
            f"Determine the translational kinetic energy in joules of a {m} kg {obj} traveling at {v} m/s.",
            f"Find K for a {obj} of mass {m} kg moving smoothly at {v} m/s.",
        ]
        steps1 = [
            f"Apply K = 0.5 * m * v^2 with m = {m} kg and v = {v} m/s:\n",
            "K = ", {"calc": expr1}, " J.\n",
        ]
    t2 = None
    if two_turn:
        factor = rng.choice([1.25, 1.5, 1.75])
        if use_kmh:
            v2 = round(v_kmh * factor, 1)
            expr2 = f"0.5 * {m} * ({v2} / 3.6)^2"
            q2 = f"What is the {m} kg {obj}'s kinetic energy if its speed rises to {v2} km/h?"
            v2_expr = f"{v2} / 3.6"
            v2_ms = calc_checked(v2_expr)
            s2 = [
                f"Convert {v2} km/h to m/s: v = ", {"calc": v2_expr}, " m/s.\n",
                "K = ", {"calc": f"0.5 * {m} * {v2_ms}^2"}, " J.\n",
            ]
        else:
            v2 = round(v * factor, 1)
            expr2 = f"0.5 * {m} * {v2}^2"
            q2 = f"What is the {m} kg {obj}'s kinetic energy if its speed increases from {v} m/s to {v2} m/s?"
            s2 = [
                f"Recompute K with v = {v2} m/s:\n",
                "K = ", {"calc": expr2}, " J.\n",
            ]
        t2 = (q2, s2, expr2, "J")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "J", "t2": t2}


def _mech_spring_energy(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    obj = rng.choice(["glider", "steel puck", "lab cart", "brass block", "toy car"])
    k = _ri(rng, 85, 1450)
    x_cm = _r1(rng, 4.5, 32.0)
    m = _r2(rng, 0.25, 4.8)
    x_expr = f"{x_cm} / 100"
    x_m = calc_checked(x_expr)
    expr1 = f"sqrt({k} * ({x_cm} / 100)^2 / {m})"
    q_templates = [
        f"A horizontal spring with constant k = {k} N/m is compressed by {x_cm} cm against a {m} kg {obj} on a frictionless table. What speed does the {obj} have when it leaves the spring?",
        f"Compressed {x_cm} cm from equilibrium, a spring (k = {k} N/m) launches a {m} kg {obj} along a frictionless track. Find the launch speed.",
        f"Calculate the release speed of a {m} kg {obj} pushed by a frictionless spring of stiffness {k} N/m that was compressed {x_cm} cm.",
        f"A {m} kg {obj} sits against a spring (k = {k} N/m) compressed by {x_cm} cm on a frictionless surface. Determine its speed once all spring potential energy converts to kinetic energy.",
    ]
    steps1 = [
        f"Convert compression to meters: x = ", {"calc": x_expr}, " m.\n",
        "By conservation of energy, 0.5*k*x^2 = 0.5*m*v^2, so v = sqrt(k*x^2 / m):\n",
        "v = ", {"calc": f"sqrt({k} * {x_m}^2 / {m})"}, " m/s.\n",
    ]
    t2 = None
    if two_turn:
        x2_cm = round(x_cm + _r1(rng, 3.0, 12.0), 1)
        expr2 = f"sqrt({k} * ({x2_cm} / 100)^2 / {m})"
        q2 = f"If the same {k} N/m spring is compressed {x2_cm} cm instead of {x_cm} cm for the {m} kg {obj}, what launch speed results?"
        s2 = [
            f"Convert {x2_cm} cm to m and recompute v:\n",
            "v = ", {"calc": expr2}, " m/s.\n",
        ]
        t2 = (q2, s2, expr2, "m/s")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "m/s", "t2": t2}


def _mech_momentum_inelastic(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    pair = rng.choice([("freight car", "stationary boxcar"), ("air-track glider", "second glider"),
                       ("hockey puck", "sliding block"), ("lab cart", "coupled cart")])
    m1 = _r1(rng, 1.5, 45.0)
    m2 = _r1(rng, 1.8, 52.0)
    v1 = _r1(rng, 3.5, 22.0)
    v2 = _r1(rng, 0.5, 8.5) if rng.random() < 0.5 else 0.0
    expr1 = f"({m1} * {v1} + {m2} * {v2}) / ({m1} + {m2})"
    if v2 == 0.0:
        q_templates = [
            f"A {m1} kg {pair[0]} moving at {v1} m/s collides and sticks to a {m2} kg {pair[1]} at rest. Find their common speed after the collision.",
            f"A {m1} kg {pair[0]} traveling at {v1} m/s couples with a stationary {m2} kg {pair[1]} in a completely inelastic collision. What is the combined velocity?",
            f"Determine the final speed when a {m1} kg {pair[0]} at {v1} m/s hits and merges with a {m2} kg {pair[1]} initially at rest.",
            f"In a perfectly inelastic collision on a frictionless track, a {m1} kg {pair[0]} at {v1} m/s latches onto a {m2} kg {pair[1]} at rest. Calculate their shared speed.",
        ]
        steps1 = [
            "Conserve linear momentum: m1*v1 = (m1 + m2)*vf.\n",
            f"vf = ({m1} * {v1}) / ({m1} + {m2}) = ", {"calc": expr1}, " m/s.\n",
        ]
    else:
        q_templates = [
            f"A {m1} kg {pair[0]} moving at {v1} m/s catches up to and sticks to a {m2} kg {pair[1]} moving in the same direction at {v2} m/s. What is their final common velocity?",
            f"Moving along the same line, a {m1} kg {pair[0]} at {v1} m/s collides inelastically with a {m2} kg {pair[1]} traveling at {v2} m/s. Find the speed of the locked pair.",
            f"Calculate the post-collision speed of a {m1} kg {pair[0]} ({v1} m/s) that sticks to a {m2} kg {pair[1]} ({v2} m/s) moving in the same direction.",
            f"Two objects travel in the same direction: a {m1} kg {pair[0]} at {v1} m/s and a {m2} kg {pair[1]} at {v2} m/s. If they stick together on impact, find their combined speed.",
        ]
        steps1 = [
            "Conserve momentum: m1*v1 + m2*v2 = (m1 + m2)*vf.\n",
            f"vf = ({m1}*{v1} + {m2}*{v2}) / ({m1} + {m2}) = ", {"calc": expr1}, " m/s.\n",
        ]
    t2 = None
    if two_turn:
        m2_new = round(m2 + _r1(rng, 2.5, 14.0), 1)
        expr2 = f"({m1} * {v1} + {m2_new} * {v2}) / ({m1} + {m2_new})"
        q2 = f"What would the combined speed be if the {pair[1]} had mass {m2_new} kg instead of {m2} kg?"
        s2 = [
            f"Substituting m2 = {m2_new} kg into momentum conservation:\n",
            "vf = ", {"calc": expr2}, " m/s.\n",
        ]
        t2 = (q2, s2, expr2, "m/s")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "m/s", "t2": t2}


def _mech_centripetal_force(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    obj = rng.choice(["race car", "tethered mass", "roller-coaster cart", "cyclist", "centrifuge sample"])
    m = _r1(rng, 1.2, 1400.0)
    r = _r1(rng, 1.5, 85.0)
    v = _r1(rng, 4.2, 34.0)
    expr1 = f"{m} * {v}^2 / {r}"
    q_templates = [
        f"A {m} kg {obj} travels in a circular path of radius {r} m at a constant speed of {v} m/s. What centripetal force acts on it?",
        f"Find the magnitude of the centripetal force needed to keep a {m} kg {obj} moving at {v} m/s around a circle of radius {r} m.",
        f"Calculate the inward net force on a {m} kg {obj} rounding a curve of radius {r} m at {v} m/s.",
        f"A {obj} of mass {m} kg moves at uniform speed {v} m/s along a circular track with radius {r} m. Determine the required centripetal force.",
    ]
    steps1 = [
        "Use Fc = m * v^2 / r:\n",
        f"Fc = {m} * {v}^2 / {r} = ", {"calc": expr1}, " N.\n",
    ]
    t2 = None
    if two_turn:
        r2 = round(r * rng.choice([0.75, 1.35, 1.6]), 1)
        expr2 = f"{m} * {v}^2 / {r2}"
        q2 = f"If the {m} kg {obj} maintains {v} m/s on a circle of radius {r2} m instead of {r} m, what centripetal force is needed?"
        s2 = [
            f"Substitute r = {r2} m into Fc = m*v^2 / r:\n",
            "Fc = ", {"calc": expr2}, " N.\n",
        ]
        t2 = (q2, s2, expr2, "N")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "N", "t2": t2}


def _mech_rotational_ke(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    obj = rng.choice(["flywheel", "turbine rotor", "grinding wheel", "potter's wheel", "spinning disk"])
    I = _r2(rng, 0.35, 18.5)
    rpm = _ri(rng, 120, 3600)
    w_expr = f"{rpm} * 2 * pi / 60"
    w_val = calc_checked(w_expr)
    expr1 = f"0.5 * {I} * ({rpm} * 2 * pi / 60)^2"
    q_templates = [
        f"A {obj} with moment of inertia {I} kg*m^2 spins at {rpm} rpm. What is its rotational kinetic energy?",
        f"Calculate the rotational kinetic energy in joules of a {obj} (I = {I} kg*m^2) turning at {rpm} revolutions per minute.",
        f"Find K_rot for a {obj} whose moment of inertia is {I} kg*m^2 when rotating steadily at {rpm} rpm.",
        f"A {obj} has I = {I} kg*m^2 and rotates at {rpm} rpm. How much rotational kinetic energy does it store?",
    ]
    steps1 = [
        f"Convert {rpm} rpm to rad/s: omega = ", {"calc": w_expr}, " rad/s.\n",
        "Use K_rot = 0.5 * I * omega^2:\n",
        "K_rot = ", {"calc": f"0.5 * {I} * {w_val}^2"}, " J.\n",
    ]
    t2 = None
    if two_turn:
        rpm2 = rpm + _ri(rng, 150, 900)
        expr2 = f"0.5 * {I} * ({rpm2} * 2 * pi / 60)^2"
        q2 = f"If the {obj} (I = {I} kg*m^2) speeds up from {rpm} rpm to {rpm2} rpm, what is its new rotational kinetic energy?"
        w2_expr = f"{rpm2} * 2 * pi / 60"
        w2_val = calc_checked(w2_expr)
        s2 = [
            f"Convert {rpm2} rpm to rad/s: omega = ", {"calc": w2_expr}, " rad/s.\n",
            "K_rot = ", {"calc": f"0.5 * {I} * {w2_val}^2"}, " J.\n",
        ]
        t2 = (q2, s2, expr2, "J")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "J", "t2": t2}


# =============================================================================
# AREA 2: ELECTRICITY & MAGNETISM (9 numeric types)
# =============================================================================

def _em_coulomb_force(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    q1_uC = _r1(rng, 1.2, 24.0)
    q2_uC = _r1(rng, 1.5, 28.0)
    r_cm = _r1(rng, 4.5, 65.0)
    r_expr = f"{r_cm} / 100"
    r_m = calc_checked(r_expr)
    expr1 = f"8.988e9 * ({q1_uC} * 1e-6) * ({q2_uC} * 1e-6) / ({r_cm} / 100)^2"
    q_templates = [
        f"Two point charges of {q1_uC} microC and {q2_uC} microC are separated by {r_cm} cm in vacuum. Find the magnitude of the electrostatic force between them (k_e = 8.988e9 N*m^2/C^2).",
        f"Calculate the Coulomb force magnitude between charges {q1_uC} microC and {q2_uC} microC placed {r_cm} cm apart, using k_e = 8.988e9 N*m^2/C^2.",
        f"What is the electrostatic force between a {q1_uC} microC charge and a {q2_uC} microC charge at a distance of {r_cm} cm? Take k_e = 8.988e9 N*m^2/C^2.",
        f"Two small spheres carry charges {q1_uC} microC and {q2_uC} microC and sit {r_cm} cm apart. Determine the force magnitude between them with k_e = 8.988e9 N*m^2/C^2.",
    ]
    steps1 = [
        f"Convert distance to meters: r = ", {"calc": r_expr}, " m.\n",
        "Apply Coulomb's law F = k_e * q1 * q2 / r^2 (converting microC to 1e-6 C):\n",
        "F = ", {"calc": f"8.988e9 * ({q1_uC}*1e-6) * ({q2_uC}*1e-6) / {r_m}^2"}, " N.\n",
    ]
    t2 = None
    if two_turn:
        r2_cm = round(r_cm + _r1(rng, 5.0, 25.0), 1)
        expr2 = f"8.988e9 * ({q1_uC} * 1e-6) * ({q2_uC} * 1e-6) / ({r2_cm} / 100)^2"
        q2 = f"If those same {q1_uC} microC and {q2_uC} microC charges are moved to {r2_cm} cm apart, what is the new electrostatic force?"
        s2 = [
            f"Recompute with r = {r2_cm} cm ({r2_cm}/100 m):\n",
            "F = ", {"calc": expr2}, " N.\n",
        ]
        t2 = (q2, s2, expr2, "N")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "N", "t2": t2}


def _em_ohms_power(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    dev = rng.choice(["heating element", "ceramic resistor", "wire-wound resistor", "load resistor", "lab resistor"])
    V = _r1(rng, 5.0, 240.0)
    R = _r1(rng, 12.0, 480.0)
    expr1 = f"{V}^2 / {R}"
    q_templates = [
        f"A {R} ohm {dev} is connected across a {V} V DC source. How much electrical power does it dissipate?",
        f"Find the power dissipated by a {dev} of resistance {R} ohm when a voltage of {V} V is applied across it.",
        f"Calculate the thermal power output in watts of a {R} ohm {dev} operating at {V} V.",
        f"Across a {R} ohm {dev}, the potential difference is {V} V. What power is converted to heat?",
    ]
    steps1 = [
        "Using Joule's law P = V^2 / R:\n",
        f"P = {V}^2 / {R} = ", {"calc": expr1}, " W.\n",
    ]
    t2 = None
    if two_turn:
        V2 = round(V * rng.choice([0.75, 1.25, 1.5]), 1)
        expr2 = f"{V2}^2 / {R}"
        q2 = f"What power does the same {R} ohm {dev} dissipate if the supply voltage changes from {V} V to {V2} V?"
        s2 = [
            f"Substitute V = {V2} V into P = V^2 / R:\n",
            "P = ", {"calc": expr2}, " W.\n",
        ]
        t2 = (q2, s2, expr2, "W")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "W", "t2": t2}


def _em_parallel_resistors(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    R1 = _r1(rng, 15.0, 680.0)
    R2 = _r1(rng, 18.0, 820.0)
    expr1 = f"({R1} * {R2}) / ({R1} + {R2})"
    q_templates = [
        f"Two resistors of {R1} ohm and {R2} ohm are wired in parallel. What is their equivalent resistance?",
        f"Find the combined resistance of a {R1} ohm resistor and a {R2} ohm resistor connected in parallel.",
        f"Calculate R_eq for two parallel branches containing resistances {R1} ohm and {R2} ohm.",
        f"A {R1} ohm resistor and a {R2} ohm resistor share the same two nodes in parallel. Determine the equivalent resistance.",
    ]
    steps1 = [
        "For two resistors in parallel, R_eq = (R1 * R2) / (R1 + R2):\n",
        f"R_eq = ({R1} * {R2}) / ({R1} + {R2}) = ", {"calc": expr1}, " ohm.\n",
    ]
    t2 = None
    if two_turn:
        R3 = _r1(rng, 25.0, 500.0)
        expr2 = f"1 / (1/{R1} + 1/{R2} + 1/{R3})"
        q2 = f"If a third resistor of {R3} ohm is added in parallel with the {R1} ohm and {R2} ohm pair, what is the new equivalent resistance?"
        s2 = [
            "For three parallel resistors, R_eq = 1 / (1/R1 + 1/R2 + 1/R3):\n",
            "R_eq = ", {"calc": expr2}, " ohm.\n",
        ]
        t2 = (q2, s2, expr2, "ohm")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "ohm", "t2": t2}


def _em_capacitor_energy(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    C_uF = _r1(rng, 12.0, 850.0)
    V = _r1(rng, 9.0, 220.0)
    expr1 = f"0.5 * ({C_uF} * 1e-6) * {V}^2"
    q_templates = [
        f"When a capacitor rated at {C_uF} microF is held at {V} V, compute its stored energy in joules.",
        f"Find the energy stored in a {C_uF} microF capacitor held at a potential difference of {V} V.",
        f"Calculate the electrical energy in joules stored by a capacitor of capacitance {C_uF} microF charged to {V} V.",
        f"When a {C_uF} microF capacitor carries a voltage of {V} V, what energy does it store?",
    ]
    steps1 = [
        f"Convert C = {C_uF} microF = {C_uF}e-6 F and use U = 0.5 * C * V^2:\n",
        "U = ", {"calc": expr1}, " J.\n",
    ]
    t2 = None
    if two_turn:
        V2 = round(V + _r1(rng, 15.0, 80.0), 1)
        expr2 = f"0.5 * ({C_uF} * 1e-6) * {V2}^2"
        q2 = f"How much energy does the {C_uF} microF capacitor store if it is charged to {V2} V instead of {V} V?"
        s2 = [
            f"Substitute V = {V2} V into U = 0.5 * C * V^2:\n",
            "U = ", {"calc": expr2}, " J.\n",
        ]
        t2 = (q2, s2, expr2, "J")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "J", "t2": t2}


def _em_rc_charging(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    R_k = _r1(rng, 1.5, 45.0)
    C_uF = _r1(rng, 10.0, 320.0)
    V0 = _r1(rng, 5.0, 36.0)
    tau = (R_k * 1e3) * (C_uF * 1e-6)
    t_ms = round(tau * rng.uniform(0.35, 2.4) * 1000.0, 1)
    tau_expr = f"({R_k} * 1e3) * ({C_uF} * 1e-6)"
    tau_val = calc_checked(tau_expr)
    t_expr = f"{t_ms} / 1000"
    t_s = calc_checked(t_expr)
    expr1 = f"{V0} * (1 - exp(-({t_ms} / 1000) / (({R_k} * 1e3) * ({C_uF} * 1e-6))))"
    q_templates = [
        f"An initially uncharged {C_uF} microF capacitor charges through a {R_k} kohm resistor from a {V0} V battery. What is the capacitor voltage after {t_ms} ms?",
        f"In a series RC circuit with R = {R_k} kohm, C = {C_uF} microF, and V0 = {V0} V, find the capacitor voltage {t_ms} ms after closing the switch.",
        f"Calculate V_C at t = {t_ms} ms for an uncharged {C_uF} microF capacitor charging from {V0} V through {R_k} kohm.",
        f"A {V0} V supply charges an empty {C_uF} microF capacitor via a {R_k} kohm resistor. Determine the voltage across the capacitor at {t_ms} ms.",
    ]
    steps1 = [
        f"Find the time constant tau = R*C = ", {"calc": tau_expr}, " s.\n",
        f"Convert time t = ", {"calc": t_expr}, " s.\n",
        "Using V_C(t) = V0 * (1 - exp(-t / tau)):\n",
        "V_C = ", {"calc": f"{V0} * (1 - exp(-{t_s} / {tau_val}))"}, " V.\n",
    ]
    t2 = None
    if two_turn:
        t2_ms = round(t_ms * rng.choice([1.6, 2.2]), 1)
        expr2 = f"{V0} * (1 - exp(-({t2_ms} / 1000) / (({R_k} * 1e3) * ({C_uF} * 1e-6))))"
        q2 = f"What voltage has the {C_uF} microF capacitor reached later at t = {t2_ms} ms in the same {R_k} kohm, {V0} V circuit?"
        s2 = [
            f"Evaluate V_C at t = {t2_ms} ms:\n",
            "V_C = ", {"calc": expr2}, " V.\n",
        ]
        t2 = (q2, s2, expr2, "V")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "V", "t2": t2}


def _em_lorentz_force(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    I = _r1(rng, 1.5, 22.0)
    L_cm = _r1(rng, 12.0, 95.0)
    B = _r2(rng, 0.15, 2.4)
    theta = _ri(rng, 20, 88)
    L_expr = f"{L_cm} / 100"
    L_m = calc_checked(L_expr)
    rad_expr = f"{theta} * pi / 180"
    rad_val = calc_checked(rad_expr)
    expr1 = f"{I} * ({L_cm} / 100) * {B} * sin({theta} * pi / 180)"
    q_templates = [
        f"A straight wire {L_cm} cm long carries a current of {I} A at an angle of {theta} degrees to a uniform {B} T magnetic field. Find the magnetic force on the wire.",
        f"Calculate the magnitude of the magnetic force acting on a {L_cm} cm conductor carrying {I} A in a {B} T field inclined at {theta} degrees to the current.",
        f"What force does a uniform {B} T magnetic field exert on a {L_cm} cm wire carrying {I} A at {theta} degrees to the field lines?",
        f"A {L_cm} cm segment of wire carries {I} A through a {B} T magnetic field at {theta} degrees. Determine the magnetic force magnitude.",
    ]
    steps1 = [
        f"Convert wire length to meters: L = ", {"calc": L_expr}, " m.\n",
        f"Convert {theta} degrees to radians: ", {"calc": rad_expr}, " rad.\n",
        "Apply F = I * L * B * sin(theta):\n",
        "F = ", {"calc": f"{I} * {L_m} * {B} * sin({rad_val})"}, " N.\n",
    ]
    t2 = None
    if two_turn:
        I2 = round(I + _r1(rng, 2.0, 9.0), 1)
        expr2 = f"{I2} * ({L_cm} / 100) * {B} * sin({theta} * pi / 180)"
        q2 = f"If the current in that {L_cm} cm wire increases from {I} A to {I2} A at the same {theta}-degree angle in the {B} T field, what is the new force?"
        s2 = [
            f"Substitute I = {I2} A into F = I*L*B*sin(theta):\n",
            "F = ", {"calc": expr2}, " N.\n",
        ]
        t2 = (q2, s2, expr2, "N")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "N", "t2": t2}


def _em_solenoid_field(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    N = _ri(rng, 250, 2400)
    L_cm = _r1(rng, 14.0, 75.0)
    I = _r2(rng, 0.8, 12.5)
    L_expr = f"{L_cm} / 100"
    L_m = calc_checked(L_expr)
    expr1 = f"4 * pi * 1e-7 * ({N} / ({L_cm} / 100)) * {I}"
    q_templates = [
        f"An air-core solenoid of length {L_cm} cm has {N} tightly wound turns and carries {I} A. Find the magnetic field strength inside its center (mu_0 = 4*pi*1e-7 T*m/A).",
        f"Calculate the interior magnetic field B of a {L_cm} cm long solenoid with {N} turns carrying a steady current of {I} A.",
        f"A {N}-turn solenoid measures {L_cm} cm long and conducts {I} A. What is the magnetic field in tesla near its midpoint?",
        f"Determine the uniform magnetic field inside a solenoid having {N} turns over a length of {L_cm} cm with current {I} A.",
    ]
    steps1 = [
        f"Convert length to meters: L = ", {"calc": L_expr}, " m.\n",
        "Use B = mu_0 * (N / L) * I with mu_0 = 4*pi*1e-7 T*m/A:\n",
        "B = ", {"calc": f"4 * pi * 1e-7 * ({N} / {L_m}) * {I}"}, " T.\n",
    ]
    t2 = None
    if two_turn:
        I2 = round(I * rng.choice([1.4, 1.8]), 2)
        expr2 = f"4 * pi * 1e-7 * ({N} / ({L_cm} / 100)) * {I2}"
        q2 = f"What magnetic field is produced inside the same {N}-turn, {L_cm} cm solenoid if the current is raised to {I2} A?"
        s2 = [
            f"Replace I with {I2} A:\n",
            "B = ", {"calc": expr2}, " T.\n",
        ]
        t2 = (q2, s2, expr2, "T")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "T", "t2": t2}


def _em_faraday_emf(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    N = _ri(rng, 25, 450)
    A_cm2 = _r1(rng, 12.0, 240.0)
    dB = _r2(rng, 0.15, 1.85)
    dt_ms = _r1(rng, 8.0, 120.0)
    A_expr = f"{A_cm2} * 1e-4"
    A_m2 = calc_checked(A_expr)
    dt_expr = f"{dt_ms} / 1000"
    dt_s = calc_checked(dt_expr)
    expr1 = f"{N} * ({A_cm2} * 1e-4) * {dB} / ({dt_ms} / 1000)"
    q_templates = [
        f"A flat coil with {N} turns and cross-sectional area {A_cm2} cm^2 lies perpendicular to a magnetic field that changes uniformly by {dB} T in {dt_ms} ms. What is the magnitude of the induced emf?",
        f"Through a {N}-turn coil of area {A_cm2} cm^2, a perpendicular magnetic field changes by {dB} T over {dt_ms} ms. Find the induced emf in volts.",
        f"Calculate the Faraday induced emf for a {N}-turn loop (area {A_cm2} cm^2) experiencing a perpendicular field change of {dB} T in {dt_ms} ms.",
        f"A perpendicular magnetic field through a {N}-turn coil of area {A_cm2} cm^2 ramps by {dB} T in {dt_ms} ms. Determine the magnitude of the induced voltage.",
    ]
    steps1 = [
        f"Convert area to m^2: A = ", {"calc": A_expr}, " m^2, and time to s: dt = ", {"calc": dt_expr}, " s.\n",
        "By Faraday's law, emf = N * A * dB / dt:\n",
        "emf = ", {"calc": f"{N} * {A_m2} * {dB} / {dt_s}"}, " V.\n",
    ]
    t2 = None
    if two_turn:
        dt2 = round(dt_ms * 0.5, 1)
        expr2 = f"{N} * ({A_cm2} * 1e-4) * {dB} / ({dt2} / 1000)"
        q2 = f"What induced emf appears in the {N}-turn, {A_cm2} cm^2 coil if the same {dB} T change happens faster, in {dt2} ms?"
        s2 = [
            f"Substitute dt = {dt2} ms:\n",
            "emf = ", {"calc": expr2}, " V.\n",
        ]
        t2 = (q2, s2, expr2, "V")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "V", "t2": t2}


def _em_cyclotron_radius(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    # Proton (m=1.673e-27 kg, q=1.602e-19 C) or alpha (m=6.645e-27 kg, q=3.204e-19 C)
    if rng.random() < 0.6:
        pname, m_str, q_str = "proton", "1.673e-27", "1.602e-19"
    else:
        pname, m_str, q_str = "alpha particle", "6.645e-27", "3.204e-19"
    A_p, a_p = _indef(pname, True), _indef(pname, False)
    v_exp = _r2(rng, 1.2, 8.8)
    v_str = f"{v_exp}e6"
    B = _r2(rng, 0.18, 2.2)
    expr1 = f"{m_str} * {v_str} / ({q_str} * {B})"
    q_templates = [
        f"{A_p} {pname} (m = {m_str} kg, q = {q_str} C) enters a uniform {B} T magnetic field perpendicularly at speed {v_str} m/s. Find the radius of its circular orbit.",
        f"Moving at {v_str} m/s perpendicular to a {B} T magnetic field, what is the cyclotron radius of {a_p} {pname} (m = {m_str} kg, q = {q_str} C)?",
        f"Calculate the orbital radius in meters of {a_p} {pname} (m = {m_str} kg, q = {q_str} C) traveling at {v_str} m/s perpendicular to a {B} T field.",
        f"Determine the circular path radius for {a_p} {pname} with m = {m_str} kg, q = {q_str} C, and speed {v_str} m/s in a perpendicular {B} T magnetic field.",
    ]
    steps1 = [
        "Equating magnetic force to centripetal force gives r = m * v / (q * B):\n",
        f"r = ({m_str} * {v_str}) / ({q_str} * {B}) = ", {"calc": expr1}, " m.\n",
    ]
    t2 = None
    if two_turn:
        B2 = round(B + _r2(rng, 0.25, 0.95), 2)
        expr2 = f"{m_str} * {v_str} / ({q_str} * {B2})"
        q2 = f"If the magnetic field strength is raised from {B} T to {B2} T for the same {v_str} m/s {pname}, what is the new orbit radius?"
        s2 = [
            f"Replace B with {B2} T:\n",
            "r = ", {"calc": expr2}, " m.\n",
        ]
        t2 = (q2, s2, expr2, "m")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "m", "t2": t2}


# =============================================================================
# AREA 3: THERMODYNAMICS (9 numeric types)
# =============================================================================

def _thermo_specific_heat(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    mat, c = rng.choice([("water", 4186), ("aluminum", 897), ("copper", 385), ("iron", 449), ("ethanol", 2440)])
    use_g = rng.random() < 0.45
    T1 = _r1(rng, 12.0, 35.0)
    T2 = round(T1 + _r1(rng, 18.0, 62.0), 1)
    dT_expr = f"{T2} - {T1}"
    dT_val = calc_checked(dT_expr)
    if use_g:
        m_g = _ri(rng, 180, 1850)
        m_expr = f"{m_g} / 1000"
        m_kg = calc_checked(m_expr)
        expr1 = f"({m_g} / 1000) * {c} * ({T2} - {T1})"
        q_templates = [
            f"How much heat is required to warm {m_g} g of {mat} (c = {c} J/(kg*K)) from {T1} C to {T2} C?",
            f"Calculate the thermal energy in joules needed to raise {m_g} g of {mat} from {T1} C to {T2} C, given c = {c} J/(kg*K).",
            f"Find Q for heating a {m_g} g sample of {mat} (specific heat {c} J/(kg*K)) from {T1} C up to {T2} C.",
            f"A {m_g} g mass of {mat} starts at {T1} C and is heated to {T2} C. With c = {c} J/(kg*K), how many joules of heat are absorbed?",
        ]
        steps1 = [
            f"Convert mass to kg: m = ", {"calc": m_expr}, " kg, and dT = ", {"calc": dT_expr}, " K.\n",
            "Use Q = m * c * dT:\n",
            "Q = ", {"calc": f"{m_kg} * {c} * {dT_val}"}, " J.\n",
        ]
    else:
        m_kg_val = _r2(rng, 0.45, 8.5)
        expr1 = f"{m_kg_val} * {c} * ({T2} - {T1})"
        q_templates = [
            f"How much heat is needed to raise {m_kg_val} kg of {mat} (c = {c} J/(kg*K)) from {T1} C to {T2} C?",
            f"Compute the heat transferred to {m_kg_val} kg of {mat} (specific heat {c} J/(kg*K)) as its temperature climbs from {T1} C to {T2} C.",
            f"Find the energy in joules required to heat {m_kg_val} kg of {mat} from {T1} C to {T2} C with c = {c} J/(kg*K).",
            f"A {m_kg_val} kg block of {mat} warms from {T1} C to {T2} C. Using c = {c} J/(kg*K), calculate the heat added.",
        ]
        steps1 = [
            f"Temperature change dT = ", {"calc": dT_expr}, " K.\n",
            "Apply Q = m * c * dT:\n",
            "Q = ", {"calc": f"{m_kg_val} * {c} * {dT_val}"}, " J.\n",
        ]
    t2 = None
    if two_turn:
        T3 = round(T2 + _r1(rng, 12.0, 35.0), 1)
        expr2 = f"({m_g} / 1000) * {c} * ({T3} - {T1})" if use_g else f"{m_kg_val} * {c} * ({T3} - {T1})"
        q2 = f"What total heat is needed if the same {mat} sample is warmed from {T1} C all the way to {T3} C instead of {T2} C?"
        s2 = [
            f"Recompute Q from {T1} C to {T3} C:\n",
            "Q = ", {"calc": expr2}, " J.\n",
        ]
        t2 = (q2, s2, expr2, "J")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "J", "t2": t2}


def _thermo_latent_heat(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    # Ice at -T_i melted to water at T_f: c_ice=2090, L_f=3.34e5, c_water=4186
    m = _r2(rng, 0.15, 3.8)
    Tf = _r1(rng, 14.0, 68.0)
    expr1 = f"{m} * 3.34e5 + {m} * 4186 * {Tf}"
    q_templates = [
        f"How much heat is required to melt {m} kg of ice at 0 C and warm the resulting liquid water to {Tf} C? Use L_f = 3.34e5 J/kg and c = 4186 J/(kg*K).",
        f"Calculate the total thermal energy needed to convert {m} kg of 0 C ice into water at {Tf} C (L_f = 3.34e5 J/kg, c = 4186 J/(kg*K)).",
        f"Starting with {m} kg of ice at its melting point of 0 C, find the heat in joules required to produce liquid water at {Tf} C (L_f = 3.34e5 J/kg, c = 4186 J/(kg*K)).",
        f"A {m} kg ice sample at 0 C is completely melted and heated to {Tf} C. Using L_f = 3.34e5 J/kg and c = 4186 J/(kg*K), find the total heat absorbed.",
    ]
    q_melt_expr = f"{m} * 3.34e5"
    q_melt = calc_checked(q_melt_expr)
    q_warm_expr = f"{m} * 4186 * {Tf}"
    q_warm = calc_checked(q_warm_expr)
    steps1 = [
        "Heat to melt the ice at 0 C: Q_melt = m * L_f = ", {"calc": q_melt_expr}, " J.\n",
        f"Heat to warm the melted water to {Tf} C: Q_warm = m * c * dT = ", {"calc": q_warm_expr}, " J.\n",
        "Total heat Q = Q_melt + Q_warm = ", {"calc": f"{q_melt} + {q_warm}"}, " J.\n",
    ]
    t2 = None
    if two_turn:
        Tf2 = round(Tf + _r1(rng, 10.0, 25.0), 1)
        expr2 = f"{m} * 3.34e5 + {m} * 4186 * {Tf2}"
        q2 = f"What total heat would be needed to melt the {m} kg of 0 C ice and warm the water to {Tf2} C instead?"
        s2 = [
            f"Recompute with final temperature {Tf2} C:\n",
            "Q = ", {"calc": expr2}, " J.\n",
        ]
        t2 = (q2, s2, expr2, "J")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "J", "t2": t2}


def _thermo_thermal_expansion(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    mat, alpha = rng.choice([("steel rail", "1.2e-5"), ("aluminum rod", "2.3e-5"),
                             ("copper pipe", "1.7e-5"), ("brass beam", "1.9e-5")])
    L0 = _r1(rng, 4.5, 45.0)
    dT = _r1(rng, 18.0, 85.0)
    expr1 = f"{alpha} * {L0} * {dT} * 1000"  # answer in mm
    q_templates = [
        f"A {L0} m {mat} (linear expansion coefficient alpha = {alpha} /K) undergoes a temperature increase of {dT} K. By how many millimeters does its length expand?",
        f"Calculate the linear expansion in mm of a {L0} m long {mat} (alpha = {alpha} /K) when heated by {dT} C.",
        f"When a {L0} m {mat} with alpha = {alpha} /K warms by {dT} K, find the increase in length in millimeters.",
        f"Determine dL in mm for a {L0} m {mat} (alpha = {alpha} /K) experiencing a {dT} C rise in temperature.",
    ]
    dL_m_expr = f"{alpha} * {L0} * {dT}"
    dL_m = calc_checked(dL_m_expr)
    steps1 = [
        "Use dL = alpha * L0 * dT:\n",
        "dL = ", {"calc": dL_m_expr}, " m.\n",
        "Convert to millimeters: dL = ", {"calc": f"{dL_m} * 1000"}, " mm.\n",
    ]
    t2 = None
    if two_turn:
        dT2 = round(dT + _r1(rng, 15.0, 45.0), 1)
        expr2 = f"{alpha} * {L0} * {dT2} * 1000"
        q2 = f"How many millimeters does the same {L0} m {mat} expand if the temperature rise is {dT2} K instead of {dT} K?"
        s2 = [
            f"Substitute dT = {dT2} K and convert to mm:\n",
            "dL = ", {"calc": expr2}, " mm.\n",
        ]
        t2 = (q2, s2, expr2, "mm")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "mm", "t2": t2}


def _thermo_ideal_gas_pressure(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    gas = rng.choice(["nitrogen", "helium", "argon", "oxygen", "neon"])
    n = _r2(rng, 0.45, 6.5)
    T_C = _r1(rng, 5.0, 145.0)
    V_L = _r1(rng, 4.0, 55.0)
    T_expr = f"{T_C} + 273.15"
    T_K = calc_checked(T_expr)
    V_expr = f"{V_L} / 1000"
    V_m3 = calc_checked(V_expr)
    expr1 = f"{n} * 8.314 * ({T_C} + 273.15) / ({V_L} / 1000)"
    q_templates = [
        f"A rigid {V_L} L cylinder holds {n} mol of {gas} gas at {T_C} C. Treating it as an ideal gas (R = 8.314 J/(mol*K)), find the pressure in pascals.",
        f"Calculate the pressure (in Pa) exerted by {n} mol of ideal {gas} gas confined to {V_L} L at {T_C} C, with R = 8.314 J/(mol*K).",
        f"Find the ideal gas pressure in pascals for {n} mol of {gas} occupying {V_L} L at a temperature of {T_C} C (R = 8.314 J/(mol*K)).",
        f"Inside a {V_L} L tank, {n} mol of {gas} is kept at {T_C} C. Using the ideal gas law with R = 8.314 J/(mol*K), determine the pressure in Pa.",
    ]
    steps1 = [
        f"Convert temperature to kelvin: T = ", {"calc": T_expr}, " K, and volume to m^3: V = ", {"calc": V_expr}, " m^3.\n",
        "From P = n * R * T / V:\n",
        "P = ", {"calc": f"{n} * 8.314 * {T_K} / {V_m3}"}, " Pa.\n",
    ]
    t2 = None
    if two_turn:
        T2_C = round(T_C + _r1(rng, 25.0, 90.0), 1)
        expr2 = f"{n} * 8.314 * ({T2_C} + 273.15) / ({V_L} / 1000)"
        q2 = f"What is the pressure in the {V_L} L tank if the {n} mol of {gas} is heated from {T_C} C to {T2_C} C?"
        s2 = [
            f"Convert {T2_C} C to K and evaluate P:\n",
            "P = ", {"calc": expr2}, " Pa.\n",
        ]
        t2 = (q2, s2, expr2, "Pa")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "Pa", "t2": t2}


def _thermo_isothermal_work(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    n = _r2(rng, 0.5, 5.2)
    T = _ri(rng, 280, 520)
    V1 = _r1(rng, 2.0, 15.0)
    V2 = round(V1 * _r2(rng, 1.6, 4.2), 1)
    expr1 = f"{n} * 8.314 * {T} * ln({V2} / {V1})"
    q_templates = [
        f"{n} mol of an ideal gas expands reversibly and isothermally at {T} K from {V1} L to {V2} L. How much work does the gas do? Use R = 8.314 J/(mol*K).",
        f"Calculate the work done by {n} mol of ideal gas during a reversible isothermal expansion at {T} K as its volume grows from {V1} L to {V2} L (R = 8.314 J/(mol*K)).",
        f"An ideal gas ({n} mol) expands isothermally at constant temperature {T} K from {V1} L to {V2} L. Find the work output in joules (R = 8.314 J/(mol*K)).",
        f"Determine the work performed by {n} mol of ideal gas held at {T} K when it expands reversibly from {V1} L to {V2} L (R = 8.314 J/(mol*K)).",
    ]
    steps1 = [
        "For reversible isothermal expansion, W = n * R * T * ln(V2 / V1):\n",
        f"W = {n} * 8.314 * {T} * ln({V2} / {V1}) = ", {"calc": expr1}, " J.\n",
    ]
    t2 = None
    if two_turn:
        V3 = round(V2 * _r2(rng, 1.3, 2.1), 1)
        expr2 = f"{n} * 8.314 * {T} * ln({V3} / {V1})"
        q2 = f"How much total work would the {n} mol of gas at {T} K do if it expanded from {V1} L to {V3} L instead of {V2} L?"
        s2 = [
            f"Replace V2 with {V3} L:\n",
            "W = ", {"calc": expr2}, " J.\n",
        ]
        t2 = (q2, s2, expr2, "J")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "J", "t2": t2}


def _thermo_carnot_efficiency(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    Tc_C = _ri(rng, 10, 120)
    Th_C = Tc_C + _ri(rng, 140, 560)
    Tc_expr = f"{Tc_C} + 273.15"
    Th_expr = f"{Th_C} + 273.15"
    Tc_K = calc_checked(Tc_expr)
    Th_K = calc_checked(Th_expr)
    expr1 = f"(1 - ({Tc_C} + 273.15) / ({Th_C} + 273.15)) * 100"
    q_templates = [
        f"A Carnot heat engine operates between a hot reservoir at {Th_C} C and a cold reservoir at {Tc_C} C. What is its maximum theoretical efficiency in percent?",
        f"Find the Carnot efficiency (in %) of a reversible engine running between {Th_C} C and {Tc_C} C.",
        f"Calculate the ideal thermal efficiency percentage of a heat engine whose hot and cold reservoirs are at {Th_C} C and {Tc_C} C.",
        f"What is the highest possible efficiency (%) for a heat engine taking heat at {Th_C} C and exhausting it at {Tc_C} C?",
    ]
    steps1 = [
        f"Convert both temperatures to kelvin: T_c = ", {"calc": Tc_expr}, " K and T_h = ", {"calc": Th_expr}, " K.\n",
        "Use eta = (1 - T_c / T_h) * 100%:\n",
        "eta = ", {"calc": f"(1 - {Tc_K} / {Th_K}) * 100"}, " %.\n",
    ]
    t2 = None
    if two_turn:
        Th2_C = Th_C + _ri(rng, 60, 180)
        expr2 = f"(1 - ({Tc_C} + 273.15) / ({Th2_C} + 273.15)) * 100"
        q2 = f"What is the Carnot efficiency if the hot reservoir is raised from {Th_C} C to {Th2_C} C while the cold reservoir remains at {Tc_C} C?"
        s2 = [
            f"Recompute with T_h = {Th2_C} + 273.15 K:\n",
            "eta = ", {"calc": expr2}, " %.\n",
        ]
        t2 = (q2, s2, expr2, "%")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "%", "t2": t2}


def _thermo_conduction_rate(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    mat, k = rng.choice([("glass window", 0.84), ("brick wall", 0.72), ("concrete slab", 1.4),
                         ("oak panel", 0.17), ("aluminum plate", 205.0)])
    A_m, a_m = _indef(mat, True), _indef(mat, False)
    A = _r2(rng, 0.25, 4.5)
    d_cm = _r1(rng, 0.6, 18.0) if k < 10 else _r1(rng, 2.0, 15.0)
    Th = _r1(rng, 22.0, 85.0)
    Tc = round(Th - _r1(rng, 10.0, 35.0), 1)
    d_expr = f"{d_cm} / 100"
    d_m = calc_checked(d_expr)
    dT_expr = f"{Th} - {Tc}"
    dT_val = calc_checked(dT_expr)
    expr1 = f"{k} * {A} * ({Th} - {Tc}) / ({d_cm} / 100)"
    q_templates = [
        f"{A_m} {mat} (thermal conductivity k = {k} W/(m*K)) has area {A} m^2 and thickness {d_cm} cm. Its faces are maintained at {Th} C and {Tc} C. Find the steady-state rate of heat conduction.",
        f"Calculate the conductive heat transfer rate in watts across a {A} m^2 {mat} of thickness {d_cm} cm (k = {k} W/(m*K)) between {Th} C and {Tc} C.",
        f"Steady heat flows through a {d_cm} cm thick {mat} with area {A} m^2 and k = {k} W/(m*K) separating temperatures {Th} C and {Tc} C. What is the heat flow rate in W?",
        f"Determine the thermal power conducted through {a_m} {mat} (k = {k} W/(m*K), A = {A} m^2, thickness {d_cm} cm) when the two sides are at {Th} C and {Tc} C.",
    ]
    steps1 = [
        f"Convert thickness to meters: d = ", {"calc": d_expr}, " m, and dT = ", {"calc": dT_expr}, " K.\n",
        "Apply Fourier's law P = k * A * dT / d:\n",
        "P = ", {"calc": f"{k} * {A} * {dT_val} / {d_m}"}, " W.\n",
    ]
    t2 = None
    if two_turn:
        d2_cm = round(d_cm * 2.0, 1)
        expr2 = f"{k} * {A} * ({Th} - {Tc}) / ({d2_cm} / 100)"
        q2 = f"What heat conduction rate results if the {mat} thickness is doubled from {d_cm} cm to {d2_cm} cm with the same area {A} m^2 and temperatures?"
        s2 = [
            f"Substitute d = {d2_cm} cm:\n",
            "P = ", {"calc": expr2}, " W.\n",
        ]
        t2 = (q2, s2, expr2, "W")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "W", "t2": t2}


def _thermo_stefan_boltzmann(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    obj = rng.choice(["metal sphere", "furnace door", "ceramic plate", "heating cylinder", "radiator panel"])
    eps = _r2(rng, 0.45, 0.96)
    A = _r2(rng, 0.08, 2.4)
    T = _ri(rng, 350, 1250)
    expr1 = f"{eps} * 5.670e-8 * {A} * {T}^4"
    q_templates = [
        f"A {obj} with surface area {A} m^2 and emissivity {eps} is at {T} K. Using sigma = 5.670e-8 W/(m^2*K^4), find the power it radiates.",
        f"Calculate the thermal radiation power in watts emitted by a {obj} (A = {A} m^2, e = {eps}) at temperature {T} K (sigma = 5.670e-8 W/(m^2*K^4)).",
        f"At {T} K, how much power does a {obj} of area {A} m^2 and emissivity {eps} radiate according to the Stefan-Boltzmann law?",
        f"Find the radiated power of a {obj} with emissivity {eps}, area {A} m^2, and temperature {T} K, taking sigma = 5.670e-8 W/(m^2*K^4).",
    ]
    steps1 = [
        "Apply the Stefan-Boltzmann law P = e * sigma * A * T^4:\n",
        f"P = {eps} * 5.670e-8 * {A} * {T}^4 = ", {"calc": expr1}, " W.\n",
    ]
    t2 = None
    if two_turn:
        T2 = T + _ri(rng, 60, 220)
        expr2 = f"{eps} * 5.670e-8 * {A} * {T2}^4"
        q2 = f"How much power does that {A} m^2 {obj} (e = {eps}) radiate if its temperature increases from {T} K to {T2} K?"
        s2 = [
            f"Evaluate P at T = {T2} K:\n",
            "P = ", {"calc": expr2}, " W.\n",
        ]
        t2 = (q2, s2, expr2, "W")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "W", "t2": t2}


def _thermo_rms_speed(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    gas, M_g = rng.choice([("nitrogen (N2)", 28.01), ("oxygen (O2)", 32.00), ("helium (He)", 4.003),
                           ("argon (Ar)", 39.95), ("carbon dioxide (CO2)", 44.01), ("neon (Ne)", 20.18)])
    T_C = _r1(rng, -20.0, 240.0)
    T_expr = f"{T_C} + 273.15"
    T_K = calc_checked(T_expr)
    M_expr = f"{M_g} / 1000"
    M_kg = calc_checked(M_expr)
    expr1 = f"sqrt(3 * 8.314 * ({T_C} + 273.15) / ({M_g} / 1000))"
    q_templates = [
        f"Find the root-mean-square speed of {gas} molecules (molar mass {M_g} g/mol) at {T_C} C. Use R = 8.314 J/(mol*K).",
        f"Calculate v_rms for {gas} (M = {M_g} g/mol) at a temperature of {T_C} C, taking R = 8.314 J/(mol*K).",
        f"At {T_C} C, what is the rms molecular speed of {gas} gas whose molar mass is {M_g} g/mol? Use R = 8.314 J/(mol*K).",
        f"Determine the root-mean-square speed in m/s of {gas} (M = {M_g} g/mol) held at {T_C} C (R = 8.314 J/(mol*K)).",
    ]
    steps1 = [
        f"Convert T to kelvin: T = ", {"calc": T_expr}, " K, and molar mass to kg/mol: M = ", {"calc": M_expr}, " kg/mol.\n",
        "Using v_rms = sqrt(3 * R * T / M):\n",
        "v_rms = ", {"calc": f"sqrt(3 * 8.314 * {T_K} / {M_kg})"}, " m/s.\n",
    ]
    t2 = None
    if two_turn:
        T2_C = round(T_C + _r1(rng, 40.0, 140.0), 1)
        expr2 = f"sqrt(3 * 8.314 * ({T2_C} + 273.15) / ({M_g} / 1000))"
        q2 = f"What is v_rms for the same {gas} gas if the temperature rises from {T_C} C to {T2_C} C?"
        s2 = [
            f"Substitute T = {T2_C} + 273.15 K:\n",
            "v_rms = ", {"calc": expr2}, " m/s.\n",
        ]
        t2 = (q2, s2, expr2, "m/s")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "m/s", "t2": t2}


# =============================================================================
# AREA 4: WAVES & OPTICS (9 numeric types)
# =============================================================================

def _wave_speed_freq(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    # Radio/ultrasonic/acoustic wavelength with kHz or MHz conversion
    mode = rng.choice(["sound", "radio"])
    if mode == "sound":
        v = _r1(rng, 332.0, 352.0)
        f_kHz = _r2(rng, 0.45, 18.5)
        f_expr = f"{f_kHz} * 1000"
        f_Hz = calc_checked(f_expr)
        expr1 = f"{v} / ({f_kHz} * 1000)"
        q_templates = [
            f"A sound wave of frequency {f_kHz} kHz travels through air at {v} m/s. What is its wavelength in meters?",
            f"Find the wavelength of a {f_kHz} kHz acoustic wave propagating at {v} m/s.",
            f"Calculate lambda (in m) for a sound wave moving at {v} m/s with frequency {f_kHz} kHz.",
            f"Traveling at {v} m/s, an acoustic signal oscillates at {f_kHz} kHz. Determine its wavelength.",
        ]
        steps1 = [
            f"Convert frequency to Hz: f = ", {"calc": f_expr}, " Hz.\n",
            "Use lambda = v / f:\n",
            "lambda = ", {"calc": f"{v} / {f_Hz}"}, " m.\n",
        ]
    else:
        f_MHz = _r1(rng, 42.0, 920.0)
        f_expr = f"{f_MHz} * 1e6"
        f_Hz = calc_checked(f_expr)
        expr1 = f"2.998e8 / ({f_MHz} * 1e6)"
        q_templates = [
            f"A radio station transmits electromagnetic waves at {f_MHz} MHz. Taking c = 2.998e8 m/s, find the wavelength in meters.",
            f"Calculate the vacuum wavelength of a {f_MHz} MHz radio signal (c = 2.998e8 m/s).",
            f"What is the wavelength (in m) of an electromagnetic wave whose frequency is {f_MHz} MHz? Use c = 2.998e8 m/s.",
            f"Determine lambda for a {f_MHz} MHz broadcast wave traveling at c = 2.998e8 m/s.",
        ]
        steps1 = [
            f"Convert frequency to Hz: f = ", {"calc": f_expr}, " Hz.\n",
            "Use lambda = c / f:\n",
            "lambda = ", {"calc": f"2.998e8 / {f_Hz}"}, " m.\n",
        ]
    t2 = None
    if two_turn:
        if mode == "sound":
            f2 = round(f_kHz * 1.5, 2)
            expr2 = f"{v} / ({f2} * 1000)"
            q2 = f"What is the wavelength in the same {v} m/s air if the sound frequency increases to {f2} kHz?"
            s2 = ["lambda = ", {"calc": expr2}, " m.\n"]
        else:
            f2 = round(f_MHz * 1.4, 1)
            expr2 = f"2.998e8 / ({f2} * 1e6)"
            q2 = f"What is the vacuum wavelength if the radio transmitter tunes to {f2} MHz instead of {f_MHz} MHz?"
            s2 = ["lambda = ", {"calc": expr2}, " m.\n"]
        t2 = (q2, s2, expr2, "m")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "m", "t2": t2}


def _wave_string_speed(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    inst = rng.choice(["guitar string", "violin string", "piano wire", "steel cable", "harp string"])
    T = _r1(rng, 25.0, 260.0)
    mu_g = _r2(rng, 0.65, 14.5)  # g/m
    mu_expr = f"{mu_g} / 1000"
    mu_kg = calc_checked(mu_expr)
    expr1 = f"sqrt({T} / ({mu_g} / 1000))"
    q_templates = [
        f"A {inst} with linear mass density {mu_g} g/m is stretched to a tension of {T} N. What is the speed of transverse waves along it?",
        f"Calculate the transverse wave speed on a {inst} under {T} N of tension if its linear density is {mu_g} g/m.",
        f"Find the speed of a pulse traveling along a {inst} having tension {T} N and mass per unit length {mu_g} g/m.",
        f"Under a tension of {T} N, a {inst} of linear density {mu_g} g/m vibrates transversely. Determine the wave speed.",
    ]
    steps1 = [
        f"Convert linear mass density to kg/m: mu = ", {"calc": mu_expr}, " kg/m.\n",
        "Use v = sqrt(T / mu):\n",
        "v = ", {"calc": f"sqrt({T} / {mu_kg})"}, " m/s.\n",
    ]
    t2 = None
    if two_turn:
        T2 = round(T + _r1(rng, 18.0, 75.0), 1)
        expr2 = f"sqrt({T2} / ({mu_g} / 1000))"
        q2 = f"What wave speed results on the same {mu_g} g/m {inst} if its tension is tightened from {T} N to {T2} N?"
        s2 = [
            f"Recompute with T = {T2} N:\n",
            "v = ", {"calc": expr2}, " m/s.\n",
        ]
        t2 = (q2, s2, expr2, "m/s")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "m/s", "t2": t2}


def _wave_pendulum_period(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    L_cm = _r1(rng, 25.0, 320.0)
    L_expr = f"{L_cm} / 100"
    L_m = calc_checked(L_expr)
    expr1 = f"2 * pi * sqrt(({L_cm} / 100) / 9.81)"
    q_templates = [
        f"A simple pendulum has a length of {L_cm} cm. For small oscillations with g = 9.81 m/s^2, what is its period?",
        f"Find the small-angle oscillation period of a simple pendulum measuring {L_cm} cm long (g = 9.81 m/s^2).",
        f"Calculate the period in seconds of a {L_cm} cm simple pendulum swinging gently where g = 9.81 m/s^2.",
        f"Determine how long one complete swing takes for a simple pendulum of length {L_cm} cm under g = 9.81 m/s^2.",
    ]
    steps1 = [
        f"Convert length to meters: L = ", {"calc": L_expr}, " m.\n",
        "Apply T = 2 * pi * sqrt(L / g):\n",
        "T = ", {"calc": f"2 * pi * sqrt({L_m} / 9.81)"}, " s.\n",
    ]
    t2 = None
    if two_turn:
        L2_cm = round(L_cm + _r1(rng, 25.0, 95.0), 1)
        expr2 = f"2 * pi * sqrt(({L2_cm} / 100) / 9.81)"
        q2 = f"What is the pendulum's new period if the string is lengthened from {L_cm} cm to {L2_cm} cm?"
        s2 = [
            f"Evaluate T for L = {L2_cm} cm:\n",
            "T = ", {"calc": expr2}, " s.\n",
        ]
        t2 = (q2, s2, expr2, "s")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "s", "t2": t2}


def _wave_doppler_approach(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    src = rng.choice(["ambulance siren", "train horn", "fire-truck siren", "police cruiser horn"])
    art = "An" if src[0] in "aeiou" else "A"
    f0 = _ri(rng, 320, 1450)
    v_src = _r1(rng, 14.0, 46.0)
    vs = 343.0
    expr1 = f"{f0} * 343 / (343 - {v_src})"
    q_templates = [
        f"{art} {src} broadcasting at {f0} Hz speeds toward a standing observer at {v_src} m/s. With sound speed 343 m/s, find the perceived pitch in Hz.",
        f"Moving straight toward a standing observer at {v_src} m/s, {art.lower()} {src} sounds at {f0} Hz. Find the Doppler-shifted frequency (v_sound = 343 m/s).",
        f"Calculate the observed frequency when {art.lower()} {src} of frequency {f0} Hz moves toward a stationary pedestrian at {v_src} m/s in air (v = 343 m/s).",
        f"{art} {src} produces {f0} Hz while heading toward a still observer at {v_src} m/s. With v_sound = 343 m/s, what pitch in Hz is heard?",
    ]
    steps1 = [
        "For a source approaching a stationary observer, f_obs = f0 * v / (v - v_s):\n",
        f"f_obs = {f0} * 343 / (343 - {v_src}) = ", {"calc": expr1}, " Hz.\n",
    ]
    t2 = None
    if two_turn:
        expr2 = f"{f0} * 343 / (343 + {v_src})"
        q2 = f"After the {src} ({f0} Hz) passes the listener and recedes at the same {v_src} m/s, what frequency does the listener hear?"
        s2 = [
            "For a receding source, f_obs = f0 * v / (v + v_s):\n",
            "f_obs = ", {"calc": expr2}, " Hz.\n",
        ]
        t2 = (q2, s2, expr2, "Hz")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "Hz", "t2": t2}


def _wave_sound_db(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    mant = _r2(rng, 1.15, 9.4)
    exp = _ri(rng, -9, -2)
    I_str = f"{mant}e{exp}"
    expr1 = f"10 * log10({I_str} / 1e-12)"
    q_templates = [
        f"A sound wave has intensity {I_str} W/m^2. Using reference intensity I_0 = 1e-12 W/m^2, what is its sound intensity level in decibels?",
        f"Convert an acoustic intensity of {I_str} W/m^2 into decibels (I_0 = 1e-12 W/m^2).",
        f"Find the decibel level beta corresponding to a sound intensity of {I_str} W/m^2 relative to 1e-12 W/m^2.",
        f"Calculate the sound level in dB when the measured intensity is {I_str} W/m^2 (threshold I_0 = 1e-12 W/m^2).",
    ]
    steps1 = [
        "Use beta = 10 * log10(I / I_0) with I_0 = 1e-12 W/m^2:\n",
        f"beta = 10 * log10({I_str} / 1e-12) = ", {"calc": expr1}, " dB.\n",
    ]
    t2 = None
    if two_turn:
        mult = rng.choice([2, 4, 5])
        expr2 = f"10 * log10(({mult} * {I_str}) / 1e-12)"
        q2 = f"What is the sound level in dB if {mult} identical independent sources of intensity {I_str} W/m^2 operate together?"
        s2 = [
            f"Multiply intensity by {mult} and recompute beta:\n",
            "beta = ", {"calc": expr2}, " dB.\n",
        ]
        t2 = (q2, s2, expr2, "dB")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "dB", "t2": t2}


def _opt_snell_refraction(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    med1, n1 = rng.choice([("air", 1.00), ("water", 1.33)])
    med2, n2 = rng.choice([("crown glass", 1.52), ("flint glass", 1.65), ("acrylic", 1.49), ("sapphire", 1.77)])
    theta1 = _ri(rng, 18, 68)
    ratio = n1 * math.sin(math.radians(theta1)) / n2
    if ratio >= 0.90:
        return None
    expr1 = f"asin({n1} * sin({theta1} * pi / 180) / {n2}) * 180 / pi"
    q_templates = [
        f"A light ray passes from {med1} (n1 = {n1}) into {med2} (n2 = {n2}) at an angle of incidence of {theta1} degrees. Find the angle of refraction in degrees.",
        f"Incident at {theta1} degrees from {med1} (n = {n1}) onto a flat {med2} (n = {n2}) surface, at what angle does the refracted ray travel?",
        f"Use Snell's law to compute the refraction angle (in deg) for light entering {med2} (n2 = {n2}) from {med1} (n1 = {n1}) at {theta1} degrees.",
        f"Light hits the boundary between {med1} (n1 = {n1}) and {med2} (n2 = {n2}) at {theta1} degrees to the normal. Determine theta_2 in degrees.",
    ]
    sin2_expr = f"{n1} * sin({theta1} * pi / 180) / {n2}"
    sin2_val = calc_checked(sin2_expr)
    steps1 = [
        "By Snell's law, sin(theta_2) = (n1 / n2) * sin(theta_1):\n",
        "sin(theta_2) = ", {"calc": sin2_expr}, ".\n",
        "Take arcsin and convert to degrees: theta_2 = ", {"calc": f"asin({sin2_val}) * 180 / pi"}, " deg.\n",
    ]
    t2 = None
    if two_turn:
        theta1_b = min(75, theta1 + _ri(rng, 6, 15))
        if theta1_b == theta1:
            theta1_b = theta1 - 8
        expr2 = f"asin({n1} * sin({theta1_b} * pi / 180) / {n2}) * 180 / pi"
        q2 = f"What is the angle of refraction at the same {med1} (n={n1}) to {med2} (n={n2}) interface if the incidence angle changes to {theta1_b} degrees?"
        s2 = [
            f"Evaluate Snell's law at theta_1 = {theta1_b} degrees:\n",
            "theta_2 = ", {"calc": expr2}, " deg.\n",
        ]
        t2 = (q2, s2, expr2, "deg")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "deg", "t2": t2}


def _opt_thin_lens(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    f = _r1(rng, 8.0, 28.0)
    do = round(f * _r2(rng, 1.35, 3.8), 1)
    expr1 = f"1 / (1 / {f} - 1 / {do})"
    q_templates = [
        f"An object is placed {do} cm in front of a converging thin lens of focal length {f} cm. How far from the lens is the real image formed (in cm)?",
        f"Using the thin-lens equation, find the image distance in cm for an object {do} cm from a convex lens with f = {f} cm.",
        f"A converging lens has focal length {f} cm. If a bright arrow sits {do} cm away, calculate the image distance d_i in cm.",
        f"Determine the distance from a convex lens (f = {f} cm) to the focused image of an object located {do} cm in front of it.",
    ]
    steps1 = [
        "From 1/f = 1/d_o + 1/d_i, we have d_i = 1 / (1/f - 1/d_o):\n",
        f"d_i = 1 / (1/{f} - 1/{do}) = ", {"calc": expr1}, " cm.\n",
    ]
    t2 = None
    if two_turn:
        do2 = round(do + _r1(rng, 6.0, 22.0), 1)
        expr2 = f"1 / (1 / {f} - 1 / {do2})"
        q2 = f"If the object is moved farther back from {do} cm to {do2} cm in front of the same {f} cm lens, where does the image form?"
        s2 = [
            f"Recompute d_i with d_o = {do2} cm:\n",
            "d_i = ", {"calc": expr2}, " cm.\n",
        ]
        t2 = (q2, s2, expr2, "cm")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "cm", "t2": t2}


def _opt_double_slit(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    lam_nm = _ri(rng, 410, 690)
    d_mm = _r2(rng, 0.12, 0.85)
    L = _r2(rng, 1.1, 4.2)
    expr1 = f"({lam_nm} * 1e-9) * {L} / ({d_mm} * 1e-3) * 1000"  # mm
    q_templates = [
        f"Monochromatic light of wavelength {lam_nm} nm illuminates two slits separated by {d_mm} mm. On a screen {L} m away, what is the spacing between adjacent bright fringes in millimeters?",
        f"In a Young's double-slit setup with lambda = {lam_nm} nm, slit separation d = {d_mm} mm, and screen distance L = {L} m, find the fringe spacing in mm.",
        f"Calculate the distance in mm between neighboring bright interference fringes when {lam_nm} nm laser light passes through slits {d_mm} mm apart onto a screen {L} m distant.",
        f"Find dy in millimeters for a double-slit experiment using {lam_nm} nm light, slit spacing {d_mm} mm, and a screen at L = {L} m.",
    ]
    dy_m_expr = f"({lam_nm} * 1e-9) * {L} / ({d_mm} * 1e-3)"
    dy_m = calc_checked(dy_m_expr)
    steps1 = [
        "Using the small-angle fringe spacing formula dy = lambda * L / d:\n",
        "dy = ", {"calc": dy_m_expr}, " m.\n",
        "Convert to millimeters: dy = ", {"calc": f"{dy_m} * 1000"}, " mm.\n",
    ]
    t2 = None
    if two_turn:
        L2 = round(L + _r2(rng, 0.5, 1.8), 2)
        expr2 = f"({lam_nm} * 1e-9) * {L2} / ({d_mm} * 1e-3) * 1000"
        q2 = f"What is the fringe spacing in mm if the screen is moved back from {L} m to {L2} m while keeping lambda = {lam_nm} nm and d = {d_mm} mm?"
        s2 = [
            f"Recompute dy with L = {L2} m:\n",
            "dy = ", {"calc": expr2}, " mm.\n",
        ]
        t2 = (q2, s2, expr2, "mm")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "mm", "t2": t2}


def _opt_critical_angle(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    n1 = _r2(rng, 1.46, 2.42)
    n2 = _r2(rng, 1.00, min(1.38, n1 - 0.16))
    expr1 = f"asin({n2} / {n1}) * 180 / pi"
    q_templates = [
        f"Light travels inside a medium of refractive index {n1} toward a boundary with a medium of index {n2}. What is the critical angle for total internal reflection in degrees?",
        f"Find the critical angle theta_c (in deg) at an interface going from n1 = {n1} to n2 = {n2}.",
        f"Calculate the minimum angle of incidence for total internal reflection when light moves from a material with n1 = {n1} into one with n2 = {n2}.",
        f"Determine the critical angle in degrees for a core-cladding boundary where n1 = {n1} and n2 = {n2}.",
    ]
    steps1 = [
        "Use sin(theta_c) = n2 / n1, so theta_c = asin(n2 / n1) in degrees:\n",
        f"theta_c = asin({n2} / {n1}) * 180 / pi = ", {"calc": expr1}, " deg.\n",
    ]
    t2 = None
    if two_turn:
        n2_new = round(max(1.00, n2 - 0.12), 2)
        if n2_new == n2:
            n2_new = round(min(n1 - 0.10, n2 + 0.12), 2)
        expr2 = f"asin({n2_new} / {n1}) * 180 / pi"
        q2 = f"If the outer medium index changes from {n2} to {n2_new} while the inner medium stays at n1 = {n1}, what is the new critical angle?"
        s2 = [
            f"Recompute theta_c with n2 = {n2_new}:\n",
            "theta_c = ", {"calc": expr2}, " deg.\n",
        ]
        t2 = (q2, s2, expr2, "deg")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "deg", "t2": t2}


# =============================================================================
# AREA 5: MODERN PHYSICS (9 numeric types)
# =============================================================================

def _mod_photon_energy(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    lam_nm = _ri(rng, 180, 1250)
    expr1 = f"6.626e-34 * 2.998e8 / ({lam_nm} * 1e-9 * 1.602e-19)"
    q_templates = [
        f"What is the energy in electronvolts (eV) of a photon with wavelength {lam_nm} nm? Use h = 6.626e-34 J*s, c = 2.998e8 m/s, and 1 eV = 1.602e-19 J.",
        f"Calculate the energy (in eV) carried by a single {lam_nm} nm photon (h = 6.626e-34 J*s, c = 2.998e8 m/s, e = 1.602e-19 J/eV).",
        f"Find the photon energy in eV corresponding to electromagnetic radiation of wavelength {lam_nm} nm.",
        f"A laser emits light at wavelength {lam_nm} nm. Determine the energy of one photon in eV using standard constants.",
    ]
    ej_expr = f"6.626e-34 * 2.998e8 / ({lam_nm} * 1e-9)"
    ej_val = calc_checked(ej_expr)
    steps1 = [
        "Compute photon energy in joules, E = h * c / lambda:\n",
        "E = ", {"calc": ej_expr}, " J.\n",
        "Convert joules to electronvolts: E = ", {"calc": f"{ej_val} / 1.602e-19"}, " eV.\n",
    ]
    t2 = None
    if two_turn:
        lam2 = lam_nm + _ri(rng, 45, 220)
        expr2 = f"6.626e-34 * 2.998e8 / ({lam2} * 1e-9 * 1.602e-19)"
        q2 = f"What is the photon energy in eV if the laser wavelength shifts from {lam_nm} nm to {lam2} nm?"
        s2 = [
            f"Evaluate E = h*c / (lambda*e) for lambda = {lam2} nm:\n",
            "E = ", {"calc": expr2}, " eV.\n",
        ]
        t2 = (q2, s2, expr2, "eV")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "eV", "t2": t2}


def _mod_photoelectric_kmax(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    metal, phi = rng.choice([("cesium", 2.14), ("potassium", 2.30), ("sodium", 2.75),
                             ("calcium", 2.87), ("zinc", 3.63), ("aluminum", 4.08)])
    a_met = _indef(metal, False)
    max_lam = int((1239.8 / (phi + 0.45)))
    lam_nm = _ri(rng, 165, max(180, min(420, max_lam)))
    ephot_expr = f"6.626e-34 * 2.998e8 / ({lam_nm} * 1e-9 * 1.602e-19)"
    ephot_val = calc_checked(ephot_expr)
    if float(ephot_val) - phi < 0.3:
        return None
    expr1 = f"(6.626e-34 * 2.998e8 / ({lam_nm} * 1e-9 * 1.602e-19)) - {phi}"
    q_templates = [
        f"Ultraviolet light of wavelength {lam_nm} nm strikes {a_met} {metal} surface whose work function is {phi} eV. Find the maximum kinetic energy of the emitted photoelectrons in eV.",
        f"Calculate K_max (in eV) for electrons ejected from {metal} (work function {phi} eV) by {lam_nm} nm radiation.",
        f"When {lam_nm} nm photons hit {a_met} {metal} target (phi = {phi} eV), what is the maximum kinetic energy of photoelectrons in eV?",
        f"Determine the maximum photoelectron kinetic energy in eV when {a_met} {metal} plate (phi = {phi} eV) is illuminated with {lam_nm} nm light.",
    ]
    steps1 = [
        "Find the incident photon energy in eV: E_photon = h*c / (lambda*e) = ", {"calc": ephot_expr}, " eV.\n",
        f"Apply Einstein's photoelectric equation K_max = E_photon - phi:\n",
        "K_max = ", {"calc": f"{ephot_val} - {phi}"}, " eV.\n",
    ]
    t2 = None
    if two_turn:
        lam2 = max(140, lam_nm - _ri(rng, 20, 45))
        if lam2 == lam_nm:
            lam2 = lam_nm - 15
        expr2 = f"(6.626e-34 * 2.998e8 / ({lam2} * 1e-9 * 1.602e-19)) - {phi}"
        q2 = f"What is K_max in eV on the same {metal} surface (phi = {phi} eV) if the incident wavelength is shortened to {lam2} nm?"
        s2 = [
            f"Recompute K_max for lambda = {lam2} nm:\n",
            "K_max = ", {"calc": expr2}, " eV.\n",
        ]
        t2 = (q2, s2, expr2, "eV")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "eV", "t2": t2}


def _mod_de_broglie(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    if rng.random() < 0.6:
        pname, m_str = "electron", "9.109e-31"
        v_mant = _r2(rng, 1.2, 8.9)
        v_str = f"{v_mant}e6"
    else:
        pname, m_str = "neutron", "1.675e-27"
        v_mant = _r2(rng, 1.5, 9.2)
        v_str = f"{v_mant}e3"
    a_p = _indef(pname, False)
    expr1 = f"6.626e-34 / ({m_str} * {v_str}) * 1e9"  # nm
    q_templates = [
        f"Calculate the de Broglie wavelength in nanometers of {a_p} {pname} (m = {m_str} kg) moving at {v_str} m/s (h = 6.626e-34 J*s).",
        f"Find the de Broglie wavelength (in nm) for {a_p} {pname} with mass {m_str} kg traveling at {v_str} m/s.",
        f"What is the matter wavelength in nm of {a_p} {pname} (m = {m_str} kg) whose speed is {v_str} m/s? Take h = 6.626e-34 J*s.",
        f"Determine lambda in nanometers for {a_p} {pname} (m = {m_str} kg) moving non-relativistically at {v_str} m/s.",
    ]
    lam_m_expr = f"6.626e-34 / ({m_str} * {v_str})"
    lam_m = calc_checked(lam_m_expr)
    steps1 = [
        "Use the de Broglie relation lambda = h / (m * v):\n",
        "lambda = ", {"calc": lam_m_expr}, " m.\n",
        "Convert to nanometers: lambda = ", {"calc": f"{lam_m} * 1e9"}, " nm.\n",
    ]
    t2 = None
    if two_turn:
        v2_mant = round(v_mant * 1.5, 2)
        v2_str = f"{v2_mant}e6" if pname == "electron" else f"{v2_mant}e3"
        expr2 = f"6.626e-34 / ({m_str} * {v2_str}) * 1e9"
        q2 = f"What is the {pname}'s de Broglie wavelength in nm if its speed increases from {v_str} m/s to {v2_str} m/s?"
        s2 = [
            f"Evaluate lambda = h / (m*v) at v = {v2_str} m/s and convert to nm:\n",
            "lambda = ", {"calc": expr2}, " nm.\n",
        ]
        t2 = (q2, s2, expr2, "nm")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "nm", "t2": t2}


def _mod_bohr_transition(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    # Hydrogen-like ion with nuclear charge Z in {1,2,3,4} and distinct (n_low, n_high)
    ion_name, Z = rng.choice([("hydrogen (Z = 1)", 1), ("singly ionized helium He+ (Z = 2)", 2),
                              ("doubly ionized lithium Li2+ (Z = 3)", 3), ("Be3+ (Z = 4)", 4)])
    n_low = _ri(rng, 1, 4)
    n_high = _ri(rng, n_low + 1, 8)
    expr1 = f"13.6 * {Z}^2 * (1 / {n_low}^2 - 1 / {n_high}^2)"
    q_templates = [
        f"In a Bohr model of {ion_name}, an electron drops from level n = {n_high} to n = {n_low}. What is the energy of the emitted photon in eV?",
        f"Calculate the photon energy (in eV) released when an electron in {ion_name} transitions from n = {n_high} down to n = {n_low} (E_n = -13.6*Z^2/n^2 eV).",
        f"Find the energy in eV of the photon emitted during the n = {n_high} to n = {n_low} transition in {ion_name}.",
        f"An electron in {ion_name} jumps from n = {n_high} to n = {n_low}. Using the Bohr formula with 13.6 eV, determine the emitted photon energy.",
    ]
    steps1 = [
        "Using the Bohr transition energy formula dE = 13.6 * Z^2 * (1/n_low^2 - 1/n_high^2):\n",
        f"dE = 13.6 * {Z}^2 * (1/{n_low}^2 - 1/{n_high}^2) = ", {"calc": expr1}, " eV.\n",
    ]
    t2 = None
    if two_turn:
        n_high2 = n_high + 1
        expr2 = f"13.6 * {Z}^2 * (1 / {n_low}^2 - 1 / {n_high2}^2)"
        q2 = f"What photon energy in eV is emitted if the electron in {ion_name} drops from n = {n_high2} to n = {n_low} instead?"
        s2 = [
            f"Recompute for n = {n_high2} to n = {n_low}:\n",
            "dE = ", {"calc": expr2}, " eV.\n",
        ]
        t2 = (q2, s2, expr2, "eV")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "eV", "t2": t2}


def _mod_radioactive_decay(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    iso = rng.choice(["cobalt-60", "iodine-131", "technetium-99m", "phosphorus-32", "strontium-90", "radon-222"])
    N0 = _r1(rng, 25.0, 480.0)
    t_half = _r1(rng, 2.4, 28.0)
    t = round(t_half * _r2(rng, 0.55, 3.6), 1)
    expr1 = f"{N0} * 2^(-{t} / {t_half})"
    q_templates = [
        f"A {N0} mg sample of a radioactive isotope ({iso} tracer model) has a half-life of {t_half} days. How many milligrams remain after {t} days?",
        f"Starting with {N0} mg of an isotope whose half-life is {t_half} days, calculate the remaining mass in mg after {t} days.",
        f"After {t} days, how much of an initial {N0} mg radioactive sample with half-life {t_half} days has not yet decayed (in mg)?",
        f"A medical lab stores {N0} mg of a radioisotope with a {t_half}-day half-life. Determine the mass remaining after {t} days.",
    ]
    steps1 = [
        "Apply the radioactive decay law m(t) = m0 * 2^(-t / t_half):\n",
        f"m = {N0} * 2^(-{t} / {t_half}) = ", {"calc": expr1}, " mg.\n",
    ]
    t2 = None
    if two_turn:
        t2_val = round(t + t_half * _r2(rng, 0.6, 1.5), 1)
        expr2 = f"{N0} * 2^(-{t2_val} / {t_half})"
        q2 = f"How many milligrams of that {N0} mg sample (half-life {t_half} days) remain after {t2_val} days?"
        s2 = [
            f"Evaluate m(t) at t = {t2_val} days:\n",
            "m = ", {"calc": expr2}, " mg.\n",
        ]
        t2 = (q2, s2, expr2, "mg")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "mg", "t2": t2}


def _mod_time_dilation(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    obj = rng.choice(["muon", "spacecraft clock", "unstable meson", "probe beacon"])
    A_obj, a_obj = _indef(obj, True), _indef(obj, False)
    dt0 = _r2(rng, 1.2, 48.0)
    beta = _r2(rng, 0.35, 0.96)
    expr1 = f"{dt0} / sqrt(1 - {beta}^2)"
    q_templates = [
        f"{A_obj} {obj} moving at {beta}c relative to a lab frame measures a proper time interval of {dt0} microseconds. What time interval does a lab observer record (in microseconds)?",
        f"Find the dilated time interval in microseconds measured by a stationary observer for {a_obj} {obj} traveling at v = {beta}c with proper duration {dt0} microseconds.",
        f"At speed {beta}c, {a_obj} {obj} experiences a proper interval of {dt0} microseconds. Calculate the corresponding lab-frame duration in microseconds.",
        f"Using special relativity, determine the lab-frame time (in microseconds) for a proper time of {dt0} microseconds on {a_obj} {obj} moving at {beta}c.",
    ]
    gamma_expr = f"1 / sqrt(1 - {beta}^2)"
    gamma_val = calc_checked(gamma_expr)
    steps1 = [
        f"Compute the Lorentz factor gamma = 1 / sqrt(1 - {beta}^2) = ", {"calc": gamma_expr}, ".\n",
        "Multiply by proper time: dt = gamma * dt0 = ", {"calc": f"{gamma_val} * {dt0}"}, " microseconds.\n",
    ]
    t2 = None
    if two_turn:
        beta2 = round(min(0.98, beta + 0.05) if beta < 0.92 else beta - 0.12, 2)
        expr2 = f"{dt0} / sqrt(1 - {beta2}^2)"
        q2 = f"What lab-frame time interval is recorded for the same {dt0} microsecond proper interval if the {obj}'s speed changes to {beta2}c?"
        s2 = [
            f"Evaluate dt = dt0 / sqrt(1 - beta^2) for beta = {beta2}:\n",
            "dt = ", {"calc": expr2}, " microseconds.\n",
        ]
        t2 = (q2, s2, expr2, "microseconds")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "microseconds", "t2": t2}


def _mod_length_contraction(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    obj = rng.choice(["starship", "sensor rod", "particle-beam tube", "research shuttle"])
    L0 = _r1(rng, 18.0, 260.0)
    beta = _r2(rng, 0.32, 0.95)
    expr1 = f"{L0} * sqrt(1 - {beta}^2)"
    q_templates = [
        f"A {obj} has a rest length of {L0} m and flies past an observer at {beta}c along its length. What contracted length does the observer measure?",
        f"Calculate the Lorentz-contracted length in meters of a {L0} m {obj} moving lengthwise at {beta}c.",
        f"At speed {beta}c, how long does a {obj} of proper length {L0} m appear to a stationary observer?",
        f"Determine the measured length of a {obj} (proper length {L0} m) traveling at v = {beta}c parallel to its axis.",
    ]
    steps1 = [
        "Apply length contraction L = L0 * sqrt(1 - beta^2):\n",
        f"L = {L0} * sqrt(1 - {beta}^2) = ", {"calc": expr1}, " m.\n",
    ]
    t2 = None
    if two_turn:
        beta2 = round(min(0.97, beta + 0.06) if beta < 0.90 else beta - 0.15, 2)
        expr2 = f"{L0} * sqrt(1 - {beta2}^2)"
        q2 = f"What contracted length is observed for the {L0} m {obj} if its speed becomes {beta2}c instead of {beta}c?"
        s2 = [
            f"Recompute L for beta = {beta2}:\n",
            "L = ", {"calc": expr2}, " m.\n",
        ]
        t2 = (q2, s2, expr2, "m")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "m", "t2": t2}


def _mod_mass_energy(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    m_mg = _r2(rng, 0.25, 85.0)
    m_expr = f"{m_mg} * 1e-6"
    m_kg = calc_checked(m_expr)
    expr1 = f"({m_mg} * 1e-6) * (2.998e8)^2"
    q_templates = [
        f"In a nuclear reaction, a mass defect of {m_mg} mg is converted completely into energy. Using c = 2.998e8 m/s, how many joules of energy are released?",
        f"Calculate the rest-energy equivalent in joules of {m_mg} mg of matter (c = 2.998e8 m/s).",
        f"Using E = m*c^2 with c = 2.998e8 m/s, find the energy corresponding to a mass of {m_mg} mg.",
        f"How much energy in joules equals a mass loss of {m_mg} mg according to Einstein's mass-energy equivalence (c = 2.998e8 m/s)?",
    ]
    steps1 = [
        f"Convert {m_mg} mg to kilograms: m = ", {"calc": m_expr}, " kg.\n",
        "Use E = m * c^2:\n",
        "E = ", {"calc": f"{m_kg} * (2.998e8)^2"}, " J.\n",
    ]
    t2 = None
    if two_turn:
        m2_mg = round(m_mg * rng.choice([1.5, 2.4]), 2)
        expr2 = f"({m2_mg} * 1e-6) * (2.998e8)^2"
        q2 = f"How many joules are released if the converted mass increases from {m_mg} mg to {m2_mg} mg?"
        s2 = [
            f"Evaluate E = m*c^2 for m = {m2_mg} mg:\n",
            "E = ", {"calc": expr2}, " J.\n",
        ]
        t2 = (q2, s2, expr2, "J")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "J", "t2": t2}


def _mod_compton_shift(rng: random.Random, phrasing: int, two_turn: bool) -> dict:
    theta = _ri(rng, 25, 168)
    expr1 = f"(6.626e-34 / (9.109e-31 * 2.998e8)) * (1 - cos({theta} * pi / 180)) * 1e12"  # pm
    q_templates = [
        f"An X-ray photon undergoes Compton scattering from a free electron at a scattering angle of {theta} degrees. Find the wavelength shift in picometers (h = 6.626e-34 J*s, m_e = 9.109e-31 kg, c = 2.998e8 m/s).",
        f"Calculate the Compton wavelength shift (in pm) for a photon scattered through {theta} degrees by a stationary electron.",
        f"By how many picometers does a photon's wavelength increase after Compton scattering at {theta} degrees from an electron?",
        f"Determine d_lambda in pm for Compton scattering at angle {theta} degrees using h = 6.626e-34 J*s, m_e = 9.109e-31 kg, and c = 2.998e8 m/s.",
    ]
    lc_expr = "6.626e-34 / (9.109e-31 * 2.998e8) * 1e12"
    lc_pm = calc_checked(lc_expr)
    steps1 = [
        "The electron Compton wavelength in pm is lambda_C = h / (m_e * c) * 1e12 = ", {"calc": lc_expr}, " pm.\n",
        f"Multiply by (1 - cos({theta} deg)):\n",
        "d_lambda = ", {"calc": f"{lc_pm} * (1 - cos({theta} * pi / 180))"}, " pm.\n",
    ]
    t2 = None
    if two_turn:
        theta2 = max(20, min(175, theta + (25 if theta < 140 else -30)))
        expr2 = f"(6.626e-34 / (9.109e-31 * 2.998e8)) * (1 - cos({theta2} * pi / 180)) * 1e12"
        q2 = f"What is the Compton wavelength shift in pm if the X-ray scatters at {theta2} degrees instead of {theta} degrees?"
        s2 = [
            f"Evaluate d_lambda at theta = {theta2} degrees:\n",
            "d_lambda = ", {"calc": expr2}, " pm.\n",
        ]
        t2 = (q2, s2, expr2, "pm")
    return {"q1": q_templates[phrasing % 4], "s1": steps1, "answer_expr": expr1, "unit": "pm", "t2": t2}


# Registry: 5 areas x 9 numeric types = 45 numeric problem types
NUMERIC_TYPES: list[tuple[str, str, Callable]] = [
    # Mechanics
    ("mechanics", "mech_kinematics_dist", _mech_kinematics_dist),
    ("mechanics", "mech_freefall_impact", _mech_freefall_impact),
    ("mechanics", "mech_projectile_range", _mech_projectile_range),
    ("mechanics", "mech_incline_accel", _mech_incline_accel),
    ("mechanics", "mech_kinetic_energy", _mech_kinetic_energy),
    ("mechanics", "mech_spring_energy", _mech_spring_energy),
    ("mechanics", "mech_momentum_inelastic", _mech_momentum_inelastic),
    ("mechanics", "mech_centripetal_force", _mech_centripetal_force),
    ("mechanics", "mech_rotational_ke", _mech_rotational_ke),
    # Electricity & Magnetism
    ("electricity_and_magnetism", "em_coulomb_force", _em_coulomb_force),
    ("electricity_and_magnetism", "em_ohms_power", _em_ohms_power),
    ("electricity_and_magnetism", "em_parallel_resistors", _em_parallel_resistors),
    ("electricity_and_magnetism", "em_capacitor_energy", _em_capacitor_energy),
    ("electricity_and_magnetism", "em_rc_charging", _em_rc_charging),
    ("electricity_and_magnetism", "em_lorentz_force", _em_lorentz_force),
    ("electricity_and_magnetism", "em_solenoid_field", _em_solenoid_field),
    ("electricity_and_magnetism", "em_faraday_emf", _em_faraday_emf),
    ("electricity_and_magnetism", "em_cyclotron_radius", _em_cyclotron_radius),
    # Thermodynamics
    ("thermodynamics", "thermo_specific_heat", _thermo_specific_heat),
    ("thermodynamics", "thermo_latent_heat", _thermo_latent_heat),
    ("thermodynamics", "thermo_thermal_expansion", _thermo_thermal_expansion),
    ("thermodynamics", "thermo_ideal_gas_pressure", _thermo_ideal_gas_pressure),
    ("thermodynamics", "thermo_isothermal_work", _thermo_isothermal_work),
    ("thermodynamics", "thermo_carnot_efficiency", _thermo_carnot_efficiency),
    ("thermodynamics", "thermo_conduction_rate", _thermo_conduction_rate),
    ("thermodynamics", "thermo_stefan_boltzmann", _thermo_stefan_boltzmann),
    ("thermodynamics", "thermo_rms_speed", _thermo_rms_speed),
    # Waves & Optics
    ("waves_and_optics", "wave_speed_freq", _wave_speed_freq),
    ("waves_and_optics", "wave_string_speed", _wave_string_speed),
    ("waves_and_optics", "wave_pendulum_period", _wave_pendulum_period),
    ("waves_and_optics", "wave_doppler_approach", _wave_doppler_approach),
    ("waves_and_optics", "wave_sound_db", _wave_sound_db),
    ("waves_and_optics", "opt_snell_refraction", _opt_snell_refraction),
    ("waves_and_optics", "opt_thin_lens", _opt_thin_lens),
    ("waves_and_optics", "opt_double_slit", _opt_double_slit),
    ("waves_and_optics", "opt_critical_angle", _opt_critical_angle),
    # Modern Physics
    ("modern_physics", "mod_photon_energy", _mod_photon_energy),
    ("modern_physics", "mod_photoelectric_kmax", _mod_photoelectric_kmax),
    ("modern_physics", "mod_de_broglie", _mod_de_broglie),
    ("modern_physics", "mod_bohr_transition", _mod_bohr_transition),
    ("modern_physics", "mod_radioactive_decay", _mod_radioactive_decay),
    ("modern_physics", "mod_time_dilation", _mod_time_dilation),
    ("modern_physics", "mod_length_contraction", _mod_length_contraction),
    ("modern_physics", "mod_mass_energy", _mod_mass_energy),
    ("modern_physics", "mod_compton_shift", _mod_compton_shift),
]


def sample_numeric_item(
    rng: random.Random,
    area: str,
    topic: str,
    fn: Callable,
    phrasing: int,
    two_turn: bool,
) -> dict:
    """Sample one validated numeric physics conversation."""
    for _ in range(300):
        res = fn(rng, phrasing, two_turn)
        if res is None:
            continue
        raw1 = calc_checked(res["answer_expr"])
        if not is_safe_3sf(float(raw1)):
            continue
        # Verify turn 1 answer and all calc steps
        try:
            a1_content, _ = _make_turn_answer(res["s1"], res["answer_expr"], res["unit"])
        except Exception:
            continue
        messages = [
            {"role": "user", "content": res["q1"]},
            {"role": "assistant", "content": a1_content},
        ]
        meta = {
            "area": area,
            "topic": topic,
            "template": f"{topic}_p{phrasing % 4}",
            "numeric": True,
            "answer_expr": res["answer_expr"],
            "answer_unit": res["unit"],
        }
        if two_turn and res["t2"] is not None:
            q2, s2, expr2, unit2 = res["t2"]
            raw2 = calc_checked(expr2)
            if not is_safe_3sf(float(raw2)):
                continue
            try:
                a2_content, _ = _make_turn_answer(s2, expr2, unit2)
            except Exception:
                continue
            messages.append({"role": "user", "content": q2})
            messages.append({"role": "assistant", "content": a2_content})
            meta["turn1_answer_expr"] = res["answer_expr"]
            meta["turn1_answer_unit"] = res["unit"]
            meta["answer_expr"] = expr2
            meta["answer_unit"] = unit2
            meta["template"] = f"{topic}_p{phrasing % 4}_2t"
        return {"messages": messages, "meta": meta}
    raise RuntimeError(f"Could not generate valid numeric item for {topic}")

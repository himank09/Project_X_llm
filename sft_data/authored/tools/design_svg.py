"""400 SVG design-rendering records across 14 student diagram types.

Uses compact 2-digit viewBox coordinates, named CSS colors, and grouped <g>
attributes so even two-exchange SVG conversations stay comfortably under 1,024
tokens while rendering crisp, labeled diagrams with valid safe XML.
"""

from __future__ import annotations

import math
import random

# (accent, soft_fill, dark_ink) — named CSS colors keep tokenization compact
PALETTES = [
    ("royalblue", "aliceblue", "navy"),
    ("crimson", "mistyrose", "darkred"),
    ("seagreen", "honeydew", "darkgreen"),
    ("blueviolet", "lavender", "indigo"),
    ("darkorange", "cornsilk", "saddlebrown"),
    ("teal", "azure", "darkslategray"),
]


def _arrow_defs(color: str) -> str:
    return f'<defs><marker id="a" markerWidth="5" markerHeight="5" refX="4" refY="2.5" orient="auto"><polygon points="0 0,5 2.5,0 5" fill="{color}"/></marker></defs>'


def _svg_wrap(w: int, h: int, body: str) -> str:
    return f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg">\n{body}\n</svg>'


def _resp(svg: str, expl: str) -> str:
    return f"```svg\n{svg}\n```\n\n{expl}"


def _fbd_flat(rng: random.Random, two_turn: bool) -> dict:
    stroke, fill, dark = rng.choice(PALETTES)
    mass = round(rng.uniform(2.0, 25.0), 1)
    f_app = round(rng.uniform(15.0, 120.0), 1)
    f_fric = round(f_app * rng.uniform(0.2, 0.65), 1)
    f_n = round(mass * 9.8, 1)
    obj = rng.choice(["crate", "wooden block", "steel box", "lab cart"])
    q1 = rng.choice([
        f"Draw an SVG free-body diagram of a {mass} kg {obj} on a horizontal floor pulled right with {f_app} N against {f_fric} N of friction.",
        f"Create a labeled SVG free-body diagram showing a {mass} kg {obj} on a flat surface under a {f_app} N rightward pull and {f_fric} N friction.",
        f"Generate a clean SVG diagram of the four forces on a {mass} kg {obj} (pull {f_app} N right, friction {f_fric} N left, weight {f_n} N).",
    ])
    body = (
        f'  {_arrow_defs(stroke)}\n'
        f'  <line x1="8" y1="44" x2="88" y2="44" stroke="gray"/>\n'
        f'  <rect x="36" y="26" width="24" height="18" fill="{fill}" stroke="{dark}"/>\n'
        f'  <g stroke="{stroke}" marker-end="url(#a)">\n'
        f'    <line x1="48" y1="26" x2="48" y2="8"/><line x1="48" y1="44" x2="48" y2="61"/>\n'
        f'    <line x1="60" y1="35" x2="86" y2="35"/><line x1="36" y1="35" x2="14" y2="35"/>\n'
        f'  </g>\n'
        f'  <g font-size="4" fill="{dark}">\n'
        f'    <text x="48" y="36" text-anchor="middle">{mass}kg</text>\n'
        f'    <text x="51" y="12">Fn={f_n}N</text><text x="51" y="60">Fg={f_n}N</text>\n'
        f'    <text x="64" y="32">F={f_app}N</text><text x="12" y="32">f={f_fric}N</text>\n'
        f'  </g>'
    )
    a1 = _resp(
        _svg_wrap(96, 66, body),
        f"This SVG displays the {mass} kg {obj} on a horizontal floor with balanced normal and weight vectors ({f_n} N) and horizontal pull ({f_app} N) opposing friction ({f_fric} N).",
    )
    t2 = None
    if two_turn:
        f_app2 = round(f_app + rng.uniform(10.0, 40.0), 1)
        q2 = f"Update that SVG for the {mass} kg {obj} so the applied rightward force increases to {f_app2} N and add a small title label at the top."
        body2 = body.replace(f"F={f_app}N", f"F={f_app2}N").replace('x2="86"', 'x2="92"') + f'\n  <text x="48" y="5" text-anchor="middle" font-size="4" fill="{dark}">FBD ({mass} kg)</text>'
        a2 = _resp(
            _svg_wrap(96, 66, body2),
            f"The updated SVG adds a header title and extends the rightward pull vector to F = {f_app2} N.",
        )
        t2 = (q2, a2)
    return {"topic": "svg_fbd_flat", "q1": q1, "a1": a1, "t2": t2}


def _fbd_incline(rng: random.Random, two_turn: bool) -> dict:
    stroke, fill, dark = rng.choice(PALETTES)
    angle = rng.randint(18, 42)
    mass = round(rng.uniform(1.5, 18.0), 1)
    q1 = rng.choice([
        f"Make an SVG free-body diagram of a {mass} kg block resting on a {angle}-degree inclined ramp with normal, friction, and gravity arrows.",
        f"Create a labeled SVG sketch of a {mass} kg mass on a {angle}-degree slope showing mg, Fn, and friction along the ramp.",
        f"Draw an SVG diagram illustrating a {mass} kg block on an incline angled at {angle} degrees with force vectors.",
    ])
    body = (
        f'  {_arrow_defs(stroke)}\n'
        f'  <polygon points="10,56 86,56 86,20" fill="whitesmoke" stroke="gray"/>\n'
        f'  <g transform="translate(52,36) rotate(-25)">\n'
        f'    <rect x="-8" y="-10" width="16" height="10" fill="{fill}" stroke="{dark}"/>\n'
        f'    <line x1="0" y1="-10" x2="0" y2="-24" stroke="{stroke}" marker-end="url(#a)"/>\n'
        f'    <line x1="8" y1="-5" x2="23" y2="-5" stroke="{stroke}" marker-end="url(#a)"/>\n'
        f'    <text x="0" y="-4" text-anchor="middle" font-size="3.5" fill="{dark}">{mass}kg</text>\n'
        f'    <text x="3" y="-20" font-size="3.8" fill="{dark}">Fn</text>\n'
        f'    <text x="16" y="-8" font-size="3.8" fill="{dark}">fs</text>\n'
        f'  </g>\n'
        f'  <line x1="52" y1="36" x2="52" y2="54" stroke="crimson" marker-end="url(#a)"/>\n'
        f'  <text x="55" y="53" font-size="4" fill="darkred">mg</text>\n'
        f'  <text x="26" y="53" font-size="4" fill="{dark}">{angle} deg</text>'
    )
    a1 = _resp(
        _svg_wrap(96, 62, body),
        f"This SVG shows the {mass} kg block on a {angle}-degree ramp with normal force Fn perpendicular to the slope, static friction fs up the incline, and vertical weight mg.",
    )
    t2 = None
    if two_turn:
        q2 = f"Modify the {mass} kg {angle}-degree incline SVG to include a dashed vertical reference line and label the block 'm={mass}kg'."
        body2 = body.replace(f">{mass}kg<", f">m={mass}kg<") + '\n  <line x1="52" y1="14" x2="52" y2="36" stroke="gray" stroke-dasharray="2 2"/>'
        a2 = _resp(
            _svg_wrap(96, 62, body2),
            f"A dashed vertical reference line is added above the block and its label now reads m={mass}kg.",
        )
        t2 = (q2, a2)
    return {"topic": "svg_fbd_incline", "q1": q1, "a1": a1, "t2": t2}


def _circuit_series(rng: random.Random, two_turn: bool) -> dict:
    stroke, _, dark = rng.choice(PALETTES)
    v = rng.choice([5, 9, 12, 15, 18, 24])
    r1 = rng.choice([100, 150, 220, 330, 470, 560, 680])
    r2 = rng.choice([120, 180, 270, 390, 510, 820, 1000])
    q1 = rng.choice([
        f"Draw an SVG schematic of a series DC circuit with a {v} V battery and two resistors R1 = {r1} ohm and R2 = {r2} ohm.",
        f"Generate a labeled SVG circuit diagram containing a {v} V voltage source in series with {r1} ohm and {r2} ohm resistors.",
        f"Create an SVG sketch showing a {v} V battery wired in series with R1 ({r1} ohm) and R2 ({r2} ohm).",
    ])
    body = (
        f'  <path d="M16 24V12H32M54 12H60M82 12H88V48H16V34" fill="none" stroke="{dark}"/>\n'
        f'  <g stroke="{dark}">\n'
        f'    <line x1="11" y1="24" x2="21" y2="24" stroke-width="1.5"/>\n'
        f'    <line x1="13" y1="29" x2="19" y2="29"/>\n'
        f'    <line x1="11" y1="34" x2="21" y2="34" stroke-width="1.5"/>\n'
        f'  </g>\n'
        f'  <g fill="cornsilk" stroke="{stroke}">\n'
        f'    <rect x="32" y="8" width="22" height="8"/><rect x="60" y="8" width="22" height="8"/>\n'
        f'  </g>\n'
        f'  <g font-size="3.8" fill="{dark}" text-anchor="middle">\n'
        f'    <text x="6" y="30">{v}V</text>\n'
        f'    <text x="43" y="13.5">R1 {r1}</text><text x="71" y="13.5">R2 {r2}</text>\n'
        f'    <text x="52" y="55">Series Circuit (ohm)</text>\n'
        f'  </g>'
    )
    a1 = _resp(
        _svg_wrap(96, 58, body),
        f"This schematic wires a {v} V battery in one series loop through R1 ({r1} ohm) and R2 ({r2} ohm), so identical current flows through both.",
    )
    t2 = None
    if two_turn:
        r2_new = r2 + 100
        q2 = f"Update that {v} V series circuit SVG so R2 is labeled {r2_new} ohm and add a '+' mark by the positive battery terminal."
        body2 = body.replace(f"R2 {r2}", f"R2 {r2_new}") + f'\n  <text x="23" y="24" font-size="4.5" fill="{stroke}">+</text>'
        a2 = _resp(
            _svg_wrap(96, 58, body2),
            f"The revised SVG updates R2 to {r2_new} ohm and marks the positive battery plate with '+'.",
        )
        t2 = (q2, a2)
    return {"topic": "svg_circuit_series", "q1": q1, "a1": a1, "t2": t2}


def _circuit_parallel(rng: random.Random, two_turn: bool) -> dict:
    stroke, fill, dark = rng.choice(PALETTES)
    v = rng.choice([6, 9, 12, 20, 24])
    r1 = rng.choice([100, 200, 250, 330, 470])
    r2 = rng.choice([150, 220, 300, 400, 680])
    q1 = rng.choice([
        f"Draw an SVG diagram of a {v} V source connected across two parallel resistors R1 = {r1} ohm and R2 = {r2} ohm.",
        f"Create a clean SVG parallel circuit schematic showing {v} V feeding branches R1 ({r1} ohm) and R2 ({r2} ohm).",
        f"Generate an SVG sketch of two parallel branches ({r1} ohm and {r2} ohm) powered by a {v} V supply.",
    ])
    body = (
        f'  <path d="M16 24V10H78V20M78 40V50H16V36M48 10V20M48 40V50" fill="none" stroke="{dark}"/>\n'
        f'  <circle cx="16" cy="30" r="6" fill="{fill}" stroke="{dark}"/>\n'
        f'  <g fill="cornsilk" stroke="{stroke}">\n'
        f'    <rect x="42" y="20" width="12" height="20"/><rect x="72" y="20" width="12" height="20"/>\n'
        f'  </g>\n'
        f'  <circle cx="48" cy="10" r="1.2" fill="{dark}"/><circle cx="48" cy="50" r="1.2" fill="{dark}"/>\n'
        f'  <g font-size="3.6" fill="{dark}" text-anchor="middle">\n'
        f'    <text x="16" y="31.5">{v}V</text>\n'
        f'    <text x="48" y="31">{r1}</text><text x="78" y="31">{r2}</text>\n'
        f'  </g>'
    )
    a1 = _resp(
        _svg_wrap(96, 58, body),
        f"This parallel circuit connects R1 ({r1} ohm) and R2 ({r2} ohm) across the same {v} V rails with node junction dots.",
    )
    t2 = None
    if two_turn:
        q2 = f"Add branch labels 'I1' and 'I2' next to the {r1} ohm and {r2} ohm branches in that {v} V parallel circuit SVG."
        body2 = body + f'\n  <text x="36" y="18" font-size="3.8" fill="{stroke}">I1</text><text x="86" y="18" font-size="3.8" fill="{stroke}">I2</text>'
        a2 = _resp(
            _svg_wrap(96, 58, body2),
            "Branch current labels I1 and I2 now appear beside the two parallel branches.",
        )
        t2 = (q2, a2)
    return {"topic": "svg_circuit_parallel", "q1": q1, "a1": a1, "t2": t2}


def _circuit_rc(rng: random.Random, two_turn: bool) -> dict:
    stroke, fill, dark = rng.choice(PALETTES)
    v = rng.choice([5, 9, 10, 12, 15])
    r_k = rng.choice([1, 2.2, 4.7, 10, 22, 47])
    c_u = rng.choice([10, 22, 47, 100, 220, 470])
    q1 = rng.choice([
        f"Create an SVG diagram of an RC low-pass circuit with V_in = {v} V, R = {r_k} kohm, and C = {c_u} microF.",
        f"Draw an SVG schematic of a series RC circuit featuring a {r_k} kohm resistor and {c_u} microF capacitor fed by {v} V.",
        f"Generate a labeled SVG RC network diagram showing {v} V input, R = {r_k} kohm, and C = {c_u} microF with V_out across C.",
    ])
    body = (
        f'  <path d="M16 24V12H32M54 12H72V27M72 33V48H16V36" fill="none" stroke="{dark}"/>\n'
        f'  <circle cx="16" cy="30" r="6" fill="{fill}" stroke="{dark}"/>\n'
        f'  <rect x="32" y="8" width="22" height="8" fill="cornsilk" stroke="{stroke}"/>\n'
        f'  <line x1="65" y1="27" x2="79" y2="27" stroke="{stroke}" stroke-width="1.4"/>\n'
        f'  <line x1="65" y1="33" x2="79" y2="33" stroke="{stroke}" stroke-width="1.4"/>\n'
        f'  <g font-size="3.6" fill="{dark}">\n'
        f'    <text x="16" y="31.5" text-anchor="middle">{v}V</text>\n'
        f'    <text x="43" y="13.5" text-anchor="middle">{r_k}k</text>\n'
        f'    <text x="81" y="32">{c_u}uF</text><text x="76" y="13" fill="{stroke}">Vout</text>\n'
        f'  </g>'
    )
    a1 = _resp(
        _svg_wrap(96, 56, body),
        f"This SVG draws a series RC low-pass network with a {v} V input, {r_k} kohm resistor, and {c_u} microF capacitor feeding Vout.",
    )
    t2 = None
    if two_turn:
        q2 = f"Update the {r_k} kohm / {c_u} microF RC circuit SVG to include a ground symbol on the bottom rail."
        body2 = body + f'\n  <path d="M44 48V52M39 52H49M41 54H47" fill="none" stroke="{dark}"/>'
        a2 = _resp(
            _svg_wrap(96, 56, body2),
            "A compact earth-ground symbol is now attached to the bottom return wire.",
        )
        t2 = (q2, a2)
    return {"topic": "svg_circuit_rc", "q1": q1, "a1": a1, "t2": t2}


def _optics_lens(rng: random.Random, two_turn: bool) -> dict:
    stroke, fill, dark = rng.choice(PALETTES)
    f_cm = rng.choice([6, 8, 10, 12, 14, 15, 16, 18, 20, 22, 24, 25, 30])
    d_o = round(f_cm * rng.choice([1.5, 2.0, 2.5, 3.0, 3.5]), 1)
    q1 = rng.choice([
        f"Draw an SVG ray diagram for a converging convex lens with focal length f = {f_cm} cm and an object at {d_o} cm.",
        f"Create a labeled SVG thin-lens diagram showing principal rays through a convex lens (f = {f_cm} cm, object at {d_o} cm).",
        f"Generate an SVG optical schematic of a converging lens (f = {f_cm} cm) forming a real inverted image for an object at {d_o} cm.",
    ])
    body = (
        f'  <line x1="4" y1="30" x2="92" y2="30" stroke="gray" stroke-dasharray="2 2"/>\n'
        f'  <ellipse cx="48" cy="30" rx="3" ry="20" fill="{fill}" stroke="{dark}"/>\n'
        f'  <circle cx="32" cy="30" r="1.2" fill="{dark}"/><circle cx="64" cy="30" r="1.2" fill="{dark}"/>\n'
        f'  <line x1="16" y1="30" x2="16" y2="14" stroke="{dark}" stroke-width="1.5"/>\n'
        f'  <polyline points="16,14 48,14 80,46" fill="none" stroke="{stroke}"/>\n'
        f'  <line x1="16" y1="14" x2="80" y2="46" stroke="crimson"/>\n'
        f'  <line x1="80" y1="30" x2="80" y2="46" stroke="seagreen" stroke-width="1.5"/>\n'
        f'  <g font-size="3.6" fill="{dark}">\n'
        f'    <text x="10" y="11">Obj {d_o}cm</text><text x="29" y="36">F {f_cm}</text>\n'
        f'    <text x="62" y="36">F\'</text><text x="72" y="52" fill="darkgreen">Image</text>\n'
        f'  </g>'
    )
    a1 = _resp(
        _svg_wrap(96, 56, body),
        f"This ray diagram traces parallel-to-focus and center rays through the convex lens (f = {f_cm} cm) for an object at {d_o} cm, forming an inverted real image.",
    )
    t2 = None
    if two_turn:
        q2 = f"In that f = {f_cm} cm lens SVG, add an 'Axis' label near the left edge of the dashed line."
        body2 = body + '\n  <text x="5" y="28" font-size="3.2" fill="gray">Axis</text>'
        a2 = _resp(
            _svg_wrap(96, 56, body2),
            "An 'Axis' label now marks the horizontal optical axis on the left.",
        )
        t2 = (q2, a2)
    return {"topic": "svg_optics_lens", "q1": q1, "a1": a1, "t2": t2}


def _optics_snell(rng: random.Random, two_turn: bool) -> dict:
    stroke, fill, dark = rng.choice(PALETTES)
    n1, med1 = rng.choice([(1.00, "Air"), (1.33, "Water")])
    n2, med2 = rng.choice([(1.50, "Glass"), (1.62, "Flint"), (1.49, "Acrylic")])
    ang1 = rng.randint(25, 62)
    ang2 = round(math.degrees(math.asin(n1 * math.sin(math.radians(ang1)) / n2)), 1)
    q1 = rng.choice([
        f"Draw an SVG refraction diagram for light entering {med2} (n={n2}) from {med1} (n={n1}) at {ang1} degrees (refracted at {ang2} degrees).",
        f"Create a labeled SVG sketch illustrating Snell's law from {med1} ({n1}) into {med2} ({n2}) with incidence {ang1} deg and refraction {ang2} deg.",
        f"Generate an SVG boundary diagram showing an incident ray at {ang1} deg in {med1} bending to {ang2} deg in {med2}.",
    ])
    body = (
        f'  <rect x="0" y="30" width="96" height="30" fill="{fill}"/>\n'
        f'  <line x1="0" y1="30" x2="96" y2="30" stroke="{dark}"/>\n'
        f'  <line x1="48" y1="4" x2="48" y2="56" stroke="gray" stroke-dasharray="2 2"/>\n'
        f'  <line x1="20" y1="6" x2="48" y2="30" stroke="{stroke}" stroke-width="1.3"/>\n'
        f'  <line x1="48" y1="30" x2="64" y2="56" stroke="crimson" stroke-width="1.3"/>\n'
        f'  <g font-size="3.8" fill="{dark}">\n'
        f'    <text x="4" y="10">{med1} n={n1}</text><text x="4" y="55">{med2} n={n2}</text>\n'
        f'    <text x="34" y="18" fill="{stroke}">{ang1}d</text><text x="51" y="48" fill="darkred">{ang2}d</text>\n'
        f'  </g>'
    )
    a1 = _resp(
        _svg_wrap(96, 60, body),
        f"This SVG shows the ray crossing from {med1} (n={n1}) into denser {med2} (n={n2}), bending toward the normal from {ang1} degrees to {ang2} degrees.",
    )
    t2 = None
    if two_turn:
        q2 = f"Update the {med1}-to-{med2} refraction SVG to add a dashed reflected ray at {ang1} degrees back into {med1}."
        body2 = body + '\n  <line x1="48" y1="30" x2="76" y2="6" stroke="gray" stroke-dasharray="2 2"/>'
        a2 = _resp(
            _svg_wrap(96, 60, body2),
            f"A symmetric dashed reflected ray at {ang1} degrees has been added in {med1}.",
        )
        t2 = (q2, a2)
    return {"topic": "svg_optics_snell", "q1": q1, "a1": a1, "t2": t2}


def _geometry_triangle(rng: random.Random, two_turn: bool) -> dict:
    stroke, fill, dark = rng.choice(PALETTES)
    a, b, c = rng.choice([(3, 4, 5), (5, 12, 13), (6, 8, 10), (8, 15, 17), (9, 12, 15), (7, 24, 25), (12, 16, 20), (10, 24, 26)])
    unit = rng.choice(["cm", "m", "mm"])
    q1 = rng.choice([
        f"Draw an SVG right triangle with legs {a} {unit} and {b} {unit}, hypotenuse {c} {unit}, and a right-angle square marker.",
        f"Create a labeled SVG diagram of a {a}-{b}-{c} {unit} right triangle showing the 90-degree corner.",
        f"Generate a clean SVG sketch of a right-angled triangle having sides {a} {unit}, {b} {unit}, and {c} {unit}.",
    ])
    body = (
        f'  <polygon points="18,50 78,50 18,12" fill="{fill}" stroke="{dark}"/>\n'
        f'  <rect x="18" y="44" width="6" height="6" fill="none" stroke="{stroke}"/>\n'
        f'  <g font-size="4" fill="{dark}">\n'
        f'    <text x="48" y="57" text-anchor="middle">b={b}{unit}</text>\n'
        f'    <text x="9" y="32" text-anchor="middle">a={a}{unit}</text>\n'
        f'    <text x="52" y="28" fill="{stroke}">c={c}{unit}</text>\n'
        f'  </g>'
    )
    a1 = _resp(
        _svg_wrap(96, 60, body),
        f"This SVG plots a right triangle with legs {a} {unit} and {b} {unit}, hypotenuse {c} {unit}, and a corner square marking 90 degrees.",
    )
    t2 = None
    if two_turn:
        q2 = f"Add vertex labels A, B, and C to the corners of that {a}-{b}-{c} {unit} triangle SVG."
        body2 = body + f'\n  <g font-size="4" fill="{dark}"><text x="13" y="53">C</text><text x="80" y="53">A</text><text x="13" y="11">B</text></g>'
        a2 = _resp(
            _svg_wrap(96, 60, body2),
            "Corner vertex labels C (right angle), A, and B have been placed around the triangle.",
        )
        t2 = (q2, a2)
    return {"topic": "svg_geometry_triangle", "q1": q1, "a1": a1, "t2": t2}


def _geometry_unit_circle(rng: random.Random, two_turn: bool) -> dict:
    stroke, fill, dark = rng.choice(PALETTES)
    ang = rng.choice([15, 20, 25, 30, 35, 37, 40, 45, 50, 53, 55, 60, 65, 70, 75, 110, 120, 130, 135, 145, 150, 160])
    rad = math.radians(ang)
    cx, cy, r = 48, 34, 24
    px = round(cx + r * math.cos(rad), 1)
    py = round(cy - r * math.sin(rad), 1)
    cval = round(math.cos(rad), 2)
    sval = round(math.sin(rad), 2)
    q1 = rng.choice([
        f"Create an SVG unit circle highlighting angle {ang} degrees with its cos({ang}) = {cval} and sin({ang}) = {sval} projections.",
        f"Draw an SVG diagram of the unit circle showing a radius at {ang} degrees and the point ({cval}, {sval}).",
        f"Generate a labeled SVG unit circle for theta = {ang} deg illustrating the horizontal cosine and vertical sine components.",
    ])
    body = (
        f'  <line x1="12" y1="34" x2="84" y2="34" stroke="gray"/><line x1="48" y1="4" x2="48" y2="64" stroke="gray"/>\n'
        f'  <circle cx="48" cy="34" r="24" fill="none" stroke="{dark}"/>\n'
        f'  <line x1="48" y1="34" x2="{px}" y2="{py}" stroke="{stroke}" stroke-width="1.3"/>\n'
        f'  <line x1="{px}" y1="{py}" x2="{px}" y2="34" stroke="crimson" stroke-dasharray="2 2"/>\n'
        f'  <circle cx="{px}" cy="{py}" r="1.6" fill="{stroke}"/>\n'
        f'  <text x="4" y="8" font-size="3.8" fill="{dark}">{ang} deg ({cval},{sval})</text>'
    )
    a1 = _resp(
        _svg_wrap(96, 68, body),
        f"This SVG renders the unit circle with a ray at {ang} degrees to ({cval}, {sval}) and a dashed vertical sine drop to the x-axis.",
    )
    t2 = None
    if two_turn:
        q2 = f"Update that {ang}-degree unit circle SVG to shade the right triangle formed with the x-axis."
        body2 = body + f'\n  <polygon points="48,34 {px},34 {px},{py}" fill="{fill}" opacity="0.6"/>'
        a2 = _resp(
            _svg_wrap(96, 68, body2),
            f"The reference right triangle connecting the origin to ({cval}, {sval}) is now lightly shaded.",
        )
        t2 = (q2, a2)
    return {"topic": "svg_geometry_unit_circle", "q1": q1, "a1": a1, "t2": t2}


def _venn_diagram(rng: random.Random, two_turn: bool) -> dict:
    set_a, set_b, inter = rng.choice([
        ("Physics", "Math", "Mechanics"),
        ("Python", "SQL", "Data"),
        ("Bio", "Chem", "Biochem"),
        ("Algebra", "Geom", "Vectors"),
        ("Design", "Code", "UI"),
        ("Acids", "Salts", "Buffers"),
        ("Metals", "Magnets", "Iron"),
        ("Birds", "Swimmers", "Penguins"),
    ])
    n_a = rng.randint(10, 45)
    n_b = rng.randint(10, 45)
    n_ab = rng.randint(3, 18)
    q1 = rng.choice([
        f"Draw a two-set SVG Venn diagram for '{set_a}' ({n_a} only) and '{set_b}' ({n_b} only) with overlap '{inter}' ({n_ab}).",
        f"Create an SVG Venn diagram comparing {set_a} and {set_b} with counts {n_a}, {n_ab} in the intersection ({inter}), and {n_b}.",
        f"Generate a labeled SVG Venn diagram showing sets {set_a} ({n_a}) and {set_b} ({n_b}) intersecting at {inter} ({n_ab}).",
    ])
    body = (
        f'  <circle cx="36" cy="30" r="20" fill="skyblue" fill-opacity="0.5" stroke="royalblue"/>\n'
        f'  <circle cx="60" cy="30" r="20" fill="khaki" fill-opacity="0.5" stroke="darkorange"/>\n'
        f'  <g font-size="3.8" fill="navy" text-anchor="middle">\n'
        f'    <text x="27" y="28">{set_a}</text><text x="27" y="34">{n_a}</text>\n'
        f'    <text x="69" y="28">{set_b}</text><text x="69" y="34">{n_b}</text>\n'
        f'    <text x="48" y="28">{inter}</text><text x="48" y="34">{n_ab}</text>\n'
        f'  </g>'
    )
    a1 = _resp(
        _svg_wrap(96, 60, body),
        f"This translucent SVG Venn diagram separates {set_a} ({n_a}) and {set_b} ({n_b}) while labeling their {inter} overlap ({n_ab}).",
    )
    t2 = None
    if two_turn:
        tot = n_a + n_b + n_ab
        q2 = f"Add a footer note showing the total count ({tot}) at the bottom of that {set_a}/{set_b} Venn diagram SVG."
        body2 = body + f'\n  <text x="48" y="56" text-anchor="middle" font-size="3.6" fill="gray">Total: {tot}</text>'
        a2 = _resp(
            _svg_wrap(96, 60, body2),
            f"A bottom caption now reports the combined union total of {tot}.",
        )
        t2 = (q2, a2)
    return {"topic": "svg_venn_diagram", "q1": q1, "a1": a1, "t2": t2}


def _cs_linked_list(rng: random.Random, two_turn: bool) -> dict:
    stroke, fill, dark = rng.choice(PALETTES)
    vals = [rng.randint(1, 99) for _ in range(4)]
    q1 = rng.choice([
        f"Draw an SVG diagram of a singly linked list storing values {vals[0]}, {vals[1]}, {vals[2]}, and {vals[3]} ending in NULL.",
        f"Create a labeled SVG sketch of a linked list with nodes {vals[0]} -> {vals[1]} -> {vals[2]} -> {vals[3]} -> NULL.",
        f"Generate an SVG data-structure diagram for a 4-node linked list holding [{vals[0]}, {vals[1]}, {vals[2]}, {vals[3]}].",
    ])
    xs = [6, 28, 50, 72]
    rects = "".join(f'<rect x="{x}" y="14" width="14" height="10"/>' for x in xs)
    lines = "".join(f'<line x1="{x+14}" y1="19" x2="{x+21}" y2="19"/>' for x in xs[:3])
    txts = "".join(f'<text x="{x+7}" y="20.5">{v}</text>' for x, v in zip(xs, vals))
    body = (
        f'  {_arrow_defs(stroke)}\n'
        f'  <g fill="{fill}" stroke="{dark}">{rects}</g>\n'
        f'  <g stroke="{stroke}" marker-end="url(#a)">{lines}</g>\n'
        f'  <g font-size="3.8" fill="{dark}" text-anchor="middle">\n'
        f'    <text x="13" y="10" fill="{stroke}">head</text>{txts}<text x="92" y="20.5" fill="gray">NULL</text>\n'
        f'  </g>'
    )
    a1 = _resp(
        _svg_wrap(98, 34, body),
        f"This SVG draws four linked-list nodes ({vals[0]}, {vals[1]}, {vals[2]}, {vals[3]}) connected by forward next arrows ending in NULL.",
    )
    t2 = None
    if two_turn:
        q2 = f"Update that [{vals[0]}, {vals[1]}, {vals[2]}, {vals[3]}] linked list SVG to also label the last node as 'tail'."
        body2 = body + f'\n  <text x="79" y="10" text-anchor="middle" font-size="3.8" fill="{stroke}">tail</text>'
        a2 = _resp(
            _svg_wrap(98, 34, body2),
            f"A 'tail' pointer label now sits above the final node ({vals[3]}).",
        )
        t2 = (q2, a2)
    return {"topic": "svg_cs_linked_list", "q1": q1, "a1": a1, "t2": t2}


def _cs_binary_tree(rng: random.Random, two_turn: bool) -> dict:
    stroke, fill, dark = rng.choice(PALETTES)
    root = rng.randint(40, 60)
    left = rng.randint(15, root - 10)
    right = rng.randint(root + 10, 90)
    ll = rng.randint(3, left - 4)
    lr = rng.randint(left + 4, root - 2)
    rr = rng.randint(right + 3, 99)
    q1 = rng.choice([
        f"Draw an SVG binary search tree with root {root}, children {left} and {right}, and leaves {ll}, {lr}, and {rr}.",
        f"Create a labeled SVG BST diagram containing root {root}, left subtree ({left} with {ll}, {lr}), and right subtree ({right} with right child {rr}).",
        f"Generate an SVG binary tree diagram showing nodes {root}, {left}, {right}, {ll}, {lr}, and {rr}.",
    ])
    body = (
        f'  <g stroke="{stroke}">\n'
        f'    <line x1="48" y1="12" x2="28" y2="30"/><line x1="48" y1="12" x2="68" y2="30"/>\n'
        f'    <line x1="28" y1="30" x2="16" y2="48"/><line x1="28" y1="30" x2="40" y2="48"/>\n'
        f'    <line x1="68" y1="30" x2="80" y2="48"/>\n'
        f'  </g>\n'
        f'  <g fill="{fill}" stroke="{dark}">\n'
        f'    <circle cx="48" cy="12" r="6"/><circle cx="28" cy="30" r="6"/><circle cx="68" cy="30" r="6"/>\n'
        f'    <circle cx="16" cy="48" r="5.5"/><circle cx="40" cy="48" r="5.5"/><circle cx="80" cy="48" r="5.5"/>\n'
        f'  </g>\n'
        f'  <g font-size="3.8" fill="{dark}" text-anchor="middle">\n'
        f'    <text x="48" y="13.5">{root}</text><text x="28" y="31.5">{left}</text><text x="68" y="31.5">{right}</text>\n'
        f'    <text x="16" y="49.5">{ll}</text><text x="40" y="49.5">{lr}</text><text x="80" y="49.5">{rr}</text>\n'
        f'  </g>'
    )
    a1 = _resp(
        _svg_wrap(96, 60, body),
        f"This SVG displays a valid binary search tree rooted at {root}, placing smaller values ({left}, {ll}, {lr}) left and larger values ({right}, {rr}) right.",
    )
    t2 = None
    if two_turn:
        q2 = f"Highlight the root node {root} in that binary search tree SVG with a 'Root' label and gold fill."
        body2 = body.replace('<circle cx="48" cy="12" r="6"/>', '<circle cx="48" cy="12" r="6" fill="gold"/>') + f'\n  <text x="60" y="13.5" font-size="3.6" fill="{dark}">Root</text>'
        a2 = _resp(
            _svg_wrap(96, 60, body2),
            f"The root node {root} is now filled in gold with an adjacent 'Root' label.",
        )
        t2 = (q2, a2)
    return {"topic": "svg_cs_binary_tree", "q1": q1, "a1": a1, "t2": t2}


def _svg_bar_chart(rng: random.Random, two_turn: bool) -> dict:
    stroke, fill, dark = rng.choice(PALETTES)
    topic, labels = rng.choice([
        ("Quiz Scores", ["Q1", "Q2", "Q3", "Q4"]),
        ("Lab Trials", ["T1", "T2", "T3", "T4"]),
        ("Quarterly Sales", ["Sp", "Su", "Fa", "Wi"]),
        ("CPU Speedup", ["v1", "v2", "v3", "v4"]),
        ("Battery Hours", ["A", "B", "C", "D"]),
    ])
    vals = [rng.randint(25, 95) for _ in range(4)]
    q1 = rng.choice([
        f"Build a simple SVG bar chart titled '{topic}' with values {labels[0]}={vals[0]}, {labels[1]}={vals[1]}, {labels[2]}={vals[2]}, {labels[3]}={vals[3]}.",
        f"Create a labeled SVG bar graph for {topic} displaying four bars: {labels[0]} ({vals[0]}), {labels[1]} ({vals[1]}), {labels[2]} ({vals[2]}), and {labels[3]} ({vals[3]}).",
        f"Generate an SVG column chart of {topic} with data {dict(zip(labels, vals))}.",
    ])
    xs = [18, 36, 54, 72]
    hs = [round(v * 0.38) for v in vals]
    rects = "".join(f'<rect x="{x}" y="{52-h}" width="11" height="{h}"/>' for x, h in zip(xs, hs))
    vtxts = "".join(f'<text x="{x+5.5}" y="{50-h}">{v}</text>' for x, h, v in zip(xs, hs, vals))
    ltxts = "".join(f'<text x="{x+5.5}" y="58">{lab}</text>' for x, lab in zip(xs, labels))
    body = (
        f'  <path d="M12 10V52H88" fill="none" stroke="gray"/>\n'
        f'  <g fill="{fill}" stroke="{stroke}">{rects}</g>\n'
        f'  <g font-size="3.6" fill="{dark}" text-anchor="middle">\n'
        f'    <text x="48" y="7">{topic}</text>{vtxts}{ltxts}\n'
        f'  </g>'
    )
    a1 = _resp(
        _svg_wrap(96, 62, body),
        f"This SVG column chart plots {topic} with heights scaled to each value and labels above and below every bar.",
    )
    t2 = None
    if two_turn:
        avg = round(sum(vals) / 4, 1)
        y_avg = round(52 - avg * 0.38)
        q2 = f"Add a dashed horizontal mean line at {avg} to that '{topic}' SVG bar chart."
        body2 = body + f'\n  <line x1="12" y1="{y_avg}" x2="88" y2="{y_avg}" stroke="crimson" stroke-dasharray="2 2"/>\n  <text x="87" y="{y_avg-1.5}" text-anchor="end" font-size="3.4" fill="darkred">Mean {avg}</text>'
        a2 = _resp(
            _svg_wrap(96, 62, body2),
            f"A dashed crimson reference line now spans the bars at the mean value of {avg}.",
        )
        t2 = (q2, a2)
    return {"topic": "svg_bar_chart", "q1": q1, "a1": a1, "t2": t2}


def _block_feedback_system(rng: random.Random, two_turn: bool) -> dict:
    stroke, fill, dark = rng.choice(PALETTES)
    ctrl, plant, sensor = rng.choice([
        ("PID Ctrl", "DC Motor", "Encoder"),
        ("Thermostat", "Furnace", "Sensor"),
        ("Autopilot", "Aircraft", "Gyro"),
        ("Regulator", "Buck", "Volt Tap"),
        ("Scheduler", "Workers", "Queue"),
        ("Cruise", "Engine", "Speedo"),
        ("Servo Amp", "Arm", "Pot"),
        ("Valve", "Mixer", "Flow"),
    ])
    gain = rng.choice(["K=0.8", "K=1.2", "K=1.5", "K=2.0", "K=2.5", "K=3.3", "K=4.0", "K=5.0", "K=6.5"])
    q1 = rng.choice([
        f"Draw an SVG block diagram of a closed-loop feedback system with '{ctrl}' ({gain}), '{plant}', and '{sensor}' in the feedback path.",
        f"Create a labeled SVG control-loop diagram connecting {ctrl} ({gain}) to {plant} with negative feedback via {sensor}.",
        f"Generate an SVG engineering schematic for a feedback loop using {ctrl} ({gain}), {plant}, and {sensor}.",
    ])
    body = (
        f'  {_arrow_defs(stroke)}\n'
        f'  <circle cx="16" cy="18" r="3.5" fill="whitesmoke" stroke="{dark}"/>\n'
        f'  <g fill="{fill}" stroke="{dark}">\n'
        f'    <rect x="28" y="11" width="24" height="14" rx="2"/>\n'
        f'    <rect x="60" y="11" width="22" height="14" rx="2"/>\n'
        f'    <rect x="40" y="36" width="24" height="12" rx="2"/>\n'
        f'  </g>\n'
        f'  <g fill="none" stroke="{stroke}" marker-end="url(#a)">\n'
        f'    <line x1="4" y1="18" x2="12" y2="18"/><line x1="20" y1="18" x2="27" y2="18"/>\n'
        f'    <line x1="52" y1="18" x2="59" y2="18"/><line x1="82" y1="18" x2="93" y2="18"/>\n'
        f'    <polyline points="86,18 86,42 65,42"/><polyline points="40,42 16,42 16,22"/>\n'
        f'  </g>\n'
        f'  <g font-size="3.4" fill="{dark}" text-anchor="middle">\n'
        f'    <text x="16" y="19">+</text><text x="12" y="26" fill="crimson">-</text>\n'
        f'    <text x="40" y="17">{ctrl}</text><text x="40" y="22">{gain}</text>\n'
        f'    <text x="71" y="19">{plant}</text><text x="52" y="43">{sensor}</text>\n'
        f'  </g>'
    )
    a1 = _resp(
        _svg_wrap(96, 54, body),
        f"This SVG outlines a negative-feedback loop feeding {ctrl} ({gain}) into {plant} and returning output measurements via {sensor}.",
    )
    t2 = None
    if two_turn:
        q2 = f"Label the input arrow 'Ref' and the output arrow 'Out' in that {ctrl}/{plant} ({gain}) feedback diagram SVG."
        body2 = body + f'\n  <text x="6" y="14" font-size="3.4" fill="{dark}">Ref</text><text x="88" y="14" font-size="3.4" fill="{dark}">Out</text>'
        a2 = _resp(
            _svg_wrap(96, 54, body2),
            "Input and output labels ('Ref' and 'Out') now mark the system entry and exit signals.",
        )
        t2 = (q2, a2)
    return {"topic": "svg_feedback_block", "q1": q1, "a1": a1, "t2": t2}


SVG_GENERATORS = [
    _fbd_flat,
    _fbd_incline,
    _circuit_series,
    _circuit_parallel,
    _circuit_rc,
    _optics_lens,
    _optics_snell,
    _geometry_triangle,
    _geometry_unit_circle,
    _venn_diagram,
    _cs_linked_list,
    _cs_binary_tree,
    _svg_bar_chart,
    _block_feedback_system,
]

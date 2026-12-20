"""400 matplotlib design-rendering records across 14 student plot types.

Every code block imports only matplotlib, numpy, and math, performs no file I/O
except saving to a local PNG via savefig("plot.png", ...), calls plt.close(),
and runs headless under MPLBACKEND=Agg in well under 20 s.
"""

from __future__ import annotations

import random

COLORS = ["#2563eb", "#dc2626", "#059669", "#7c3aed", "#d97706", "#0891b2", "#be185d"]


def _resp(code: str, expl: str) -> str:
    return f"```python\n{code.strip()}\n```\n\n{expl}"


def _mpl_polynomial(rng: random.Random, two_turn: bool) -> dict:
    a = round(rng.uniform(0.5, 3.5), 1) * rng.choice([-1, 1])
    b = round(rng.uniform(-6.0, 6.0), 1)
    c = round(rng.uniform(-8.0, 8.0), 1)
    xmin, xmax = rng.choice([(-5, 5), (-6, 6), (-8, 8), (-4, 6)])
    col = rng.choice(COLORS)
    q1 = rng.choice([
        f"Write a matplotlib script to plot the quadratic function y = {a}*x^2 + ({b})*x + ({c}) from x = {xmin} to {xmax} with gridlines and axis labels.",
        f"Plot y = {a}x^2 + ({b})x + ({c}) over [{xmin}, {xmax}] using matplotlib and save the figure to plot.png.",
        f"Create a Python matplotlib graph of the parabola y = {a}*x^2 + ({b})*x + ({c}) on x in [{xmin}, {xmax}].",
    ])
    code1 = f"""
from matplotlib import pyplot as plt
import numpy as np

x = np.linspace({xmin}, {xmax}, 300)
y = {a} * x**2 + ({b}) * x + ({c})

plt.figure(figsize=(6, 4))
plt.plot(x, y, color="{col}", linewidth=2, label=f"y = {a}x^2 + ({b})x + ({c})")
plt.axhline(0, color="gray", linewidth=0.8)
plt.axvline(0, color="gray", linewidth=0.8)
plt.xlabel("x")
plt.ylabel("y")
plt.title("Quadratic Function")
plt.grid(True, linestyle="--", alpha=0.5)
plt.legend()
plt.tight_layout()
plt.savefig("plot.png", dpi=120)
plt.close()
"""
    a1 = _resp(code1, f"This script samples 300 points across [{xmin}, {xmax}] to plot the parabola y = {a}x^2 + ({b})x + ({c}) with reference axes and saves it to plot.png.")
    t2 = None
    if two_turn:
        vx = round(-b / (2 * a), 2)
        vy = round(a * vx**2 + b * vx + c, 2)
        q2 = f"Update that matplotlib script for y = {a}*x^2 + ({b})*x + ({c}) to mark the vertex at ({vx}, {vy}) with a red dot."
        code2 = f"""
from matplotlib import pyplot as plt
import numpy as np

x = np.linspace({xmin}, {xmax}, 300)
y = {a} * x**2 + ({b}) * x + ({c})
vx = -({b}) / (2 * ({a}))
vy = {a} * vx**2 + ({b}) * vx + ({c})

plt.figure(figsize=(6, 4))
plt.plot(x, y, color="{col}", linewidth=2, label="Parabola")
plt.scatter([vx], [vy], color="red", zorder=5, label=f"Vertex ({{vx:.2f}}, {{vy:.2f}})")
plt.xlabel("x")
plt.ylabel("y")
plt.title("Quadratic Function with Vertex")
plt.grid(True, linestyle="--", alpha=0.5)
plt.legend()
plt.tight_layout()
plt.savefig("plot.png", dpi=120)
plt.close()
"""
        a2 = _resp(code2, f"The updated script computes the vertex ({vx}, {vy}) and highlights it on top of the curve with a red scatter marker.")
        t2 = (q2, a2)
    return {"topic": "mpl_polynomial", "q1": q1, "a1": a1, "t2": t2}


def _mpl_damped_wave(rng: random.Random, two_turn: bool) -> dict:
    amp = round(rng.uniform(1.5, 6.0), 1)
    gamma = round(rng.uniform(0.15, 0.85), 2)
    freq = round(rng.uniform(0.6, 2.5), 2)
    tmax = rng.choice([6, 8, 10, 12])
    col = rng.choice(COLORS)
    q1 = rng.choice([
        f"Plot a damped sinusoidal oscillation y(t) = {amp}*exp(-{gamma}*t)*cos(2*pi*{freq}*t) for t in [0, {tmax}] s using matplotlib.",
        f"Create a matplotlib figure of an underdamped oscillator with A={amp}, decay rate {gamma} /s, and frequency {freq} Hz over {tmax} s.",
        f"Generate Python matplotlib code showing y(t) = {amp}*e^(-{gamma}t)*cos(2*pi*{freq}*t) from 0 to {tmax} s.",
    ])
    code1 = f"""
import math
from matplotlib import pyplot as plt
import numpy as np

t = np.linspace(0, {tmax}, 500)
y = {amp} * np.exp(-{gamma} * t) * np.cos(2 * math.pi * {freq} * t)

plt.figure(figsize=(6, 4))
plt.plot(t, y, color="{col}", linewidth=2, label="Damped response")
plt.xlabel("Time (s)")
plt.ylabel("Displacement")
plt.title("Damped Harmonic Oscillation")
plt.grid(True, alpha=0.4)
plt.legend()
plt.tight_layout()
plt.savefig("plot.png", dpi=120)
plt.close()
"""
    a1 = _resp(code1, f"This code plots the exponentially decaying cosine wave (A={amp}, gamma={gamma} /s, f={freq} Hz) over {tmax} seconds.")
    t2 = None
    if two_turn:
        q2 = f"Overlay dashed +/- {amp}*exp(-{gamma}*t) decay envelopes on that {freq} Hz damped wave plot."
        code2 = f"""
import math
from matplotlib import pyplot as plt
import numpy as np

t = np.linspace(0, {tmax}, 500)
env = {amp} * np.exp(-{gamma} * t)
y = env * np.cos(2 * math.pi * {freq} * t)

plt.figure(figsize=(6, 4))
plt.plot(t, y, color="{col}", linewidth=2, label="y(t)")
plt.plot(t, env, "--", color="gray", label="+Envelope")
plt.plot(t, -env, "--", color="gray", label="-Envelope")
plt.xlabel("Time (s)")
plt.ylabel("Displacement")
plt.title("Damped Oscillation with Envelopes")
plt.grid(True, alpha=0.4)
plt.legend()
plt.tight_layout()
plt.savefig("plot.png", dpi=120)
plt.close()
"""
        a2 = _resp(code2, "Upper and lower dashed exponential envelopes have been overlaid to visualize the amplitude decay bound.")
        t2 = (q2, a2)
    return {"topic": "mpl_damped_wave", "q1": q1, "a1": a1, "t2": t2}


def _mpl_gaussian(rng: random.Random, two_turn: bool) -> dict:
    mu = round(rng.uniform(-4.0, 12.0), 1)
    sigma = round(rng.uniform(0.6, 3.5), 1)
    col = rng.choice(COLORS)
    q1 = rng.choice([
        f"Write matplotlib code to plot a normal distribution PDF with mean mu = {mu} and standard deviation sigma = {sigma}.",
        f"Plot the Gaussian probability density curve for N({mu}, {sigma}^2) using numpy and matplotlib.",
        f"Create a labeled matplotlib chart of a bell curve centered at {mu} with sigma = {sigma}.",
    ])
    code1 = f"""
import math
from matplotlib import pyplot as plt
import numpy as np

mu, sigma = {mu}, {sigma}
x = np.linspace(mu - 4 * sigma, mu + 4 * sigma, 400)
pdf = (1.0 / (sigma * math.sqrt(2 * math.pi))) * np.exp(-0.5 * ((x - mu) / sigma) ** 2)

plt.figure(figsize=(6, 4))
plt.plot(x, pdf, color="{col}", linewidth=2, label=f"N({mu}, {sigma}^2)")
plt.fill_between(x, pdf, alpha=0.2, color="{col}")
plt.xlabel("x")
plt.ylabel("Probability Density")
plt.title("Normal Distribution PDF")
plt.grid(True, alpha=0.4)
plt.legend()
plt.tight_layout()
plt.savefig("plot.png", dpi=120)
plt.close()
"""
    a1 = _resp(code1, f"This script evaluates the Gaussian PDF over mu +/- 4*sigma for N({mu}, {sigma}^2) and shades the area under the curve.")
    t2 = None
    if two_turn:
        q2 = f"Highlight the +/- 1 sigma region around mu = {mu} (sigma = {sigma}) with vertical dashed lines in that Gaussian plot."
        code2 = f"""
import math
from matplotlib import pyplot as plt
import numpy as np

mu, sigma = {mu}, {sigma}
x = np.linspace(mu - 4 * sigma, mu + 4 * sigma, 400)
pdf = (1.0 / (sigma * math.sqrt(2 * math.pi))) * np.exp(-0.5 * ((x - mu) / sigma) ** 2)

plt.figure(figsize=(6, 4))
plt.plot(x, pdf, color="{col}", linewidth=2)
mask = (x >= mu - sigma) & (x <= mu + sigma)
plt.fill_between(x[mask], pdf[mask], alpha=0.35, color="{col}", label="Within 1 sigma")
plt.axvline(mu - sigma, linestyle="--", color="black", linewidth=1)
plt.axvline(mu + sigma, linestyle="--", color="black", linewidth=1)
plt.xlabel("x")
plt.ylabel("Probability Density")
plt.title("Normal Distribution (+/- 1 sigma)")
plt.legend()
plt.tight_layout()
plt.savefig("plot.png", dpi=120)
plt.close()
"""
        a2 = _resp(code2, f"Vertical dashed markers and shaded fill now emphasize the central one-sigma interval [{round(mu-sigma,1)}, {round(mu+sigma,1)}].")
        t2 = (q2, a2)
    return {"topic": "mpl_gaussian", "q1": q1, "a1": a1, "t2": t2}


def _mpl_projectile(rng: random.Random, two_turn: bool) -> dict:
    v0 = rng.randint(18, 48)
    angles = rng.choice([[25, 45, 65], [20, 45, 70], [30, 45, 60], [35, 50, 75]])
    q1 = rng.choice([
        f"Use matplotlib to plot ideal projectile trajectories launched at {v0} m/s for launch angles {angles[0]}, {angles[1]}, and {angles[2]} degrees.",
        f"Create a multi-curve matplotlib graph comparing projectile arcs at v0 = {v0} m/s for angles {angles} degrees (g = 9.81 m/s^2).",
        f"Generate a Python matplotlib figure displaying level-ground trajectories for v0 = {v0} m/s at {angles[0]} deg, {angles[1]} deg, and {angles[2]} deg.",
    ])
    code1 = f"""
import math
from matplotlib import pyplot as plt
import numpy as np

v0, g = {v0}, 9.81
plt.figure(figsize=(6.5, 4))
for deg in {angles}:
    rad = math.radians(deg)
    t_flight = 2 * v0 * math.sin(rad) / g
    t = np.linspace(0, t_flight, 200)
    x = v0 * math.cos(rad) * t
    y = v0 * math.sin(rad) * t - 0.5 * g * t**2
    plt.plot(x, y, linewidth=2, label=f"{{deg}} deg")

plt.xlabel("Horizontal Distance (m)")
plt.ylabel("Height (m)")
plt.title("Projectile Trajectories (v0 = {v0} m/s)")
plt.ylim(bottom=0)
plt.grid(True, alpha=0.4)
plt.legend()
plt.tight_layout()
plt.savefig("plot.png", dpi=120)
plt.close()
"""
    a1 = _resp(code1, f"This script computes each trajectory up to landing time for v0 = {v0} m/s across angles {angles} degrees and plots them on shared axes.")
    t2 = None
    if two_turn:
        extra = 55 if 55 not in angles else 40
        q2 = f"Add a fourth trajectory curve at {extra} degrees for v0 = {v0} m/s to that projectile plot."
        new_angles = sorted(angles + [extra])
        code2 = code1.replace(f"for deg in {angles}:", f"for deg in {new_angles}:")
        a2 = _resp(code2, f"The updated script now loops over {new_angles} degrees, adding the {extra}-degree trajectory to the comparison.")
        t2 = (q2, a2)
    return {"topic": "mpl_projectile", "q1": q1, "a1": a1, "t2": t2}


def _mpl_rc_curve(rng: random.Random, two_turn: bool) -> dict:
    v0 = rng.choice([3.3, 5, 6, 9, 10, 12, 15, 18, 24, 30])
    tau = round(rng.uniform(0.4, 4.5), 2)
    col = rng.choice(COLORS)
    q1 = rng.choice([
        f"Plot the RC capacitor charging curve V(t) = {v0}*(1 - exp(-t/{tau})) over 5 time constants using matplotlib.",
        f"Create a matplotlib graph of capacitor voltage rising toward {v0} V with time constant tau = {tau} s.",
        f"Write Python matplotlib code to visualize RC charging for V0 = {v0} V and tau = {tau} s from t = 0 to {round(5*tau, 2)} s.",
    ])
    code1 = f"""
from matplotlib import pyplot as plt
import numpy as np

v0, tau = {v0}, {tau}
t = np.linspace(0, 5 * tau, 300)
vc = v0 * (1 - np.exp(-t / tau))

plt.figure(figsize=(6, 4))
plt.plot(t, vc, color="{col}", linewidth=2, label="V_C(t)")
plt.axhline(v0, color="gray", linestyle="--", label=f"Supply ({v0} V)")
plt.axvline(tau, color="orange", linestyle=":", label=f"tau = {tau} s")
plt.xlabel("Time (s)")
plt.ylabel("Capacitor Voltage (V)")
plt.title("RC Circuit Charging Curve")
plt.grid(True, alpha=0.4)
plt.legend()
plt.tight_layout()
plt.savefig("plot.png", dpi=120)
plt.close()
"""
    a1 = _resp(code1, f"This code plots the exponential rise of capacitor voltage toward {v0} V across 5*tau and marks the first time constant at {tau} s.")
    t2 = None
    if two_turn:
        q2 = f"Add the discharging curve V(t) = {v0}*exp(-t/{tau}) on the same axes for that {v0} V, tau = {tau} s RC plot."
        code2 = f"""
from matplotlib import pyplot as plt
import numpy as np

v0, tau = {v0}, {tau}
t = np.linspace(0, 5 * tau, 300)
v_charge = v0 * (1 - np.exp(-t / tau))
v_discharge = v0 * np.exp(-t / tau)

plt.figure(figsize=(6, 4))
plt.plot(t, v_charge, color="{col}", linewidth=2, label="Charging")
plt.plot(t, v_discharge, color="#dc2626", linestyle="--", linewidth=2, label="Discharging")
plt.xlabel("Time (s)")
plt.ylabel("Voltage (V)")
plt.title("RC Charging vs Discharging")
plt.grid(True, alpha=0.4)
plt.legend()
plt.tight_layout()
plt.savefig("plot.png", dpi=120)
plt.close()
"""
        a2 = _resp(code2, "A dashed red discharging curve has been added alongside the charging curve to show their symmetry.")
        t2 = (q2, a2)
    return {"topic": "mpl_rc_curve", "q1": q1, "a1": a1, "t2": t2}


def _mpl_pv_isotherms(rng: random.Random, two_turn: bool) -> dict:
    n = round(rng.uniform(0.5, 3.0), 1)
    t_low = rng.choice(list(range(220, 370, 10)))
    temps = [t_low, t_low + 100, t_low + 200]
    q1 = rng.choice([
        f"Plot ideal-gas PV isotherms for n = {n} mol at temperatures {temps[0]} K, {temps[1]} K, and {temps[2]} K using matplotlib.",
        f"Generate a matplotlib PV diagram showing three isotherms ({temps} K) for {n} mol of ideal gas from V = 0.01 to 0.06 m^3.",
        f"Create a Python matplotlib plot of P = nRT/V (in kPa) for n = {n} mol across temperatures {temps} K.",
    ])
    code1 = f"""
from matplotlib import pyplot as plt
import numpy as np

n, R = {n}, 8.314
V = np.linspace(0.01, 0.06, 250)

plt.figure(figsize=(6, 4))
for T in {temps}:
    P_kpa = (n * R * T / V) / 1000.0
    plt.plot(V * 1000, P_kpa, linewidth=2, label=f"T = {{T}} K")

plt.xlabel("Volume (L)")
plt.ylabel("Pressure (kPa)")
plt.title("Ideal Gas PV Isotherms (n = {n} mol)")
plt.grid(True, alpha=0.4)
plt.legend()
plt.tight_layout()
plt.savefig("plot.png", dpi=120)
plt.close()
"""
    a1 = _resp(code1, f"This script computes P = nRT/V in kilopascals for {n} mol across {temps} K and plots the hyperbolic isotherms against volume in liters.")
    t2 = None
    if two_turn:
        t_extra = temps[-1] + 100
        q2 = f"Add a fourth isotherm at {t_extra} K to that n = {n} mol PV diagram script."
        code2 = code1.replace(f"for T in {temps}:", f"for T in {temps + [t_extra]}:")
        a2 = _resp(code2, f"The temperature list now includes {t_extra} K, plotting a fourth higher-pressure isotherm.")
        t2 = (q2, a2)
    return {"topic": "mpl_pv_isotherms", "q1": q1, "a1": a1, "t2": t2}


def _mpl_bar_errorbars(rng: random.Random, two_turn: bool) -> dict:
    topic, cats = rng.choice([
        ("Reaction Yield (%)", ["Cat A", "Cat B", "Cat C", "Cat D"]),
        ("Lab Measured g (m/s^2)", ["Pendulum", "Drop", "Ramp", "Spring"]),
        ("Throughput (req/s)", ["Node1", "Node2", "Node3", "Node4"]),
        ("Exam Mean Score", ["Sec 1", "Sec 2", "Sec 3", "Sec 4"]),
        ("Battery Life (h)", ["Cell A", "Cell B", "Cell C", "Cell D"]),
    ])
    vals = [round(rng.uniform(40, 95), 1) for _ in range(4)]
    errs = [round(rng.uniform(2.0, 7.5), 1) for _ in range(4)]
    col = rng.choice(COLORS)
    q1 = rng.choice([
        f"Make a matplotlib bar chart for '{topic}' with categories {cats}, values {vals}, and error bars {errs}.",
        f"Plot a bar graph with error bars using matplotlib for {topic}: heights {vals} +/- {errs} across {cats}.",
        f"Write a matplotlib script showing {cats} with mean values {vals} and standard errors {errs} titled '{topic}'.",
    ])
    code1 = f"""
from matplotlib import pyplot as plt
import numpy as np

labels = {cats}
means = {vals}
errors = {errs}
x = np.arange(len(labels))

plt.figure(figsize=(6, 4))
plt.bar(x, means, yerr=errors, capsize=5, color="{col}", alpha=0.85, edgecolor="black")
plt.xticks(x, labels)
plt.ylabel("{topic}")
plt.title("{topic}")
plt.grid(axis="y", linestyle="--", alpha=0.4)
plt.tight_layout()
plt.savefig("plot.png", dpi=120)
plt.close()
"""
    a1 = _resp(code1, f"This script renders a vertical bar chart for {topic} with capped error bars showing the uncertainty on each measurement.")
    t2 = None
    if two_turn:
        q2 = f"Convert that '{topic}' error-bar chart ({vals}) into a horizontal bar chart using barh."
        code2 = f"""
from matplotlib import pyplot as plt
import numpy as np

labels = {cats}
means = {vals}
errors = {errs}
y = np.arange(len(labels))

plt.figure(figsize=(6, 4))
plt.barh(y, means, xerr=errors, capsize=5, color="{col}", alpha=0.85, edgecolor="black")
plt.yticks(y, labels)
plt.xlabel("{topic}")
plt.title("{topic} (Horizontal)")
plt.grid(axis="x", linestyle="--", alpha=0.4)
plt.tight_layout()
plt.savefig("plot.png", dpi=120)
plt.close()
"""
        a2 = _resp(code2, "Switching to plt.barh and xerr rotates the chart horizontally while preserving all values and error caps.")
        t2 = (q2, a2)
    return {"topic": "mpl_bar_errorbars", "q1": q1, "a1": a1, "t2": t2}


def _mpl_scatter_regression(rng: random.Random, two_turn: bool) -> dict:
    seed_val = rng.randint(1, 500)
    slope = round(rng.uniform(1.2, 4.8), 2)
    intercept = round(rng.uniform(-3.0, 8.0), 1)
    n_pts = rng.choice([25, 30, 40, 50])
    col = rng.choice(COLORS)
    q1 = rng.choice([
        f"Generate a matplotlib scatter plot of {n_pts} synthetic data points around y = {slope}*x + ({intercept}) (seed {seed_val}) with a numpy linear-fit line.",
        f"Write Python matplotlib code to plot {n_pts} noisy points following slope {slope} and intercept {intercept} (RNG seed {seed_val}) plus a least-squares trendline.",
        f"Create a scatter-plus-regression plot in matplotlib for {n_pts} observations near y = {slope}x + ({intercept}) using seed {seed_val}.",
    ])
    code1 = f"""
from matplotlib import pyplot as plt
import numpy as np

gen = np.random.default_rng({seed_val})
x = np.linspace(0, 10, {n_pts})
y = {slope} * x + ({intercept}) + gen.normal(0, 1.8, size={n_pts})
m, b = np.polyfit(x, y, 1)

plt.figure(figsize=(6, 4))
plt.scatter(x, y, color="{col}", alpha=0.8, label="Data")
plt.plot(x, m * x + b, color="#dc2626", linewidth=2, label=f"Fit: y={{m:.2f}}x+{{b:.2f}}")
plt.xlabel("x")
plt.ylabel("y")
plt.title("Scatter Plot with Linear Regression")
plt.grid(True, alpha=0.4)
plt.legend()
plt.tight_layout()
plt.savefig("plot.png", dpi=120)
plt.close()
"""
    a1 = _resp(code1, f"This code generates {n_pts} reproducible synthetic points using seed {seed_val}, fits a degree-1 polynomial via np.polyfit, and plots both together.")
    t2 = None
    if two_turn:
        q2 = f"Update that seed-{seed_val} regression script ({n_pts} points) to print R^2 in the plot title."
        code2 = f"""
from matplotlib import pyplot as plt
import numpy as np

gen = np.random.default_rng({seed_val})
x = np.linspace(0, 10, {n_pts})
y = {slope} * x + ({intercept}) + gen.normal(0, 1.8, size={n_pts})
m, b = np.polyfit(x, y, 1)
y_hat = m * x + b
r2 = 1.0 - np.sum((y - y_hat) ** 2) / np.sum((y - np.mean(y)) ** 2)

plt.figure(figsize=(6, 4))
plt.scatter(x, y, color="{col}", alpha=0.8, label="Data")
plt.plot(x, y_hat, color="#dc2626", linewidth=2, label=f"y={{m:.2f}}x+{{b:.2f}}")
plt.xlabel("x")
plt.ylabel("y")
plt.title(f"Linear Fit (R^2 = {{r2:.3f}})")
plt.grid(True, alpha=0.4)
plt.legend()
plt.tight_layout()
plt.savefig("plot.png", dpi=120)
plt.close()
"""
        a2 = _resp(code2, "The coefficient of determination R^2 is now computed from the residuals and displayed directly in the title.")
        t2 = (q2, a2)
    return {"topic": "mpl_scatter_regression", "q1": q1, "a1": a1, "t2": t2}


def _mpl_histogram(rng: random.Random, two_turn: bool) -> dict:
    seed_val = rng.randint(10, 999)
    mean = rng.choice([50, 65, 72, 80, 100, 120])
    sd = rng.choice([5, 8, 10, 12, 15])
    n = rng.choice([250, 400, 500, 800])
    bins = rng.choice([15, 20, 25, 30])
    col = rng.choice(COLORS)
    q1 = rng.choice([
        f"Plot a {bins}-bin matplotlib histogram of {n} normal samples (mean={mean}, sd={sd}, seed={seed_val}) with a vertical line at the sample mean.",
        f"Write Python matplotlib code to draw a histogram ({bins} bins) for {n} Gaussian draws centered at {mean} with sigma {sd} (seed {seed_val}).",
        f"Create a matplotlib distribution histogram of {n} points from N({mean}, {sd}^2) using {bins} bins and seed {seed_val}.",
    ])
    code1 = f"""
from matplotlib import pyplot as plt
import numpy as np

gen = np.random.default_rng({seed_val})
data = gen.normal({mean}, {sd}, size={n})
sample_mean = float(np.mean(data))

plt.figure(figsize=(6, 4))
plt.hist(data, bins={bins}, color="{col}", alpha=0.75, edgecolor="white")
plt.axvline(sample_mean, color="#dc2626", linestyle="--", linewidth=2, label=f"Mean = {{sample_mean:.1f}}")
plt.xlabel("Value")
plt.ylabel("Frequency")
plt.title("Sample Histogram (n = {n})")
plt.legend()
plt.tight_layout()
plt.savefig("plot.png", dpi=120)
plt.close()
"""
    a1 = _resp(code1, f"This script draws {n} reproducible normal samples with seed {seed_val}, bins them into {bins} histogram bars, and marks the empirical mean.")
    t2 = None
    if two_turn:
        q2 = f"Add a solid green vertical line for the sample median to that seed-{seed_val} ({bins}-bin) histogram."
        code2 = code1.replace(
            'plt.xlabel("Value")',
            'sample_med = float(np.median(data))\nplt.axvline(sample_med, color="#059669", linewidth=2, label=f"Median = {sample_med:.1f}")\nplt.xlabel("Value")',
        )
        a2 = _resp(code2, "A green vertical marker for the sample median has been added alongside the dashed mean line.")
        t2 = (q2, a2)
    return {"topic": "mpl_histogram", "q1": q1, "a1": a1, "t2": t2}


def _mpl_bigo(rng: random.Random, two_turn: bool) -> dict:
    nmax = rng.choice(list(range(15, 125, 5)))
    q1 = rng.choice([
        f"Plot Big-O growth curves O(log n), O(n), O(n log n), and O(n^2) for n from 1 to {nmax} using matplotlib.",
        f"Create a matplotlib comparison chart of time complexities log2(n), n, n*log2(n), and n^2 up to n = {nmax}.",
        f"Write Python matplotlib code comparing O(log n), O(n), O(n log n), and O(n^2) over n in [1, {nmax}].",
    ])
    code1 = f"""
from matplotlib import pyplot as plt
import numpy as np

n = np.linspace(1, {nmax}, 200)
plt.figure(figsize=(6, 4))
plt.plot(n, np.log2(n), label="O(log n)", linewidth=2)
plt.plot(n, n, label="O(n)", linewidth=2)
plt.plot(n, n * np.log2(n), label="O(n log n)", linewidth=2)
plt.plot(n, n**2, label="O(n^2)", linewidth=2)
plt.xlabel("Input size n")
plt.ylabel("Operations")
plt.title("Algorithm Growth Rates (n <= {nmax})")
plt.ylim(0, {nmax * 6})
plt.grid(True, alpha=0.4)
plt.legend()
plt.tight_layout()
plt.savefig("plot.png", dpi=120)
plt.close()
"""
    a1 = _resp(code1, f"This figure compares four common asymptotic growth rates over n in [1, {nmax}] with a capped y-axis so slower curves stay readable.")
    t2 = None
    if two_turn:
        q2 = f"Switch that n <= {nmax} Big-O comparison plot to a logarithmic y-axis using plt.yscale('log')."
        code2 = code1.replace(f"plt.ylim(0, {nmax * 6})", 'plt.yscale("log")')
        a2 = _resp(code2, "Replacing the linear y-limit with a logarithmic y-scale lets all four growth orders appear across their full range.")
        t2 = (q2, a2)
    return {"topic": "mpl_bigo", "q1": q1, "a1": a1, "t2": t2}


def _mpl_contour(rng: random.Random, two_turn: bool) -> dict:
    kx = round(rng.uniform(0.6, 2.0), 1)
    ky = round(rng.uniform(0.6, 2.0), 1)
    cmap = rng.choice(["viridis", "plasma", "coolwarm", "cividis"])
    q1 = rng.choice([
        f"Create a 2D matplotlib filled contour plot of z = sin({kx}*x)*cos({ky}*y) on [-3, 3] x [-3, 3] with the '{cmap}' colormap and a colorbar.",
        f"Write Python matplotlib code to visualize the 2D wave field z(x, y) = sin({kx}x)cos({ky}y) over [-3, 3] using colormap '{cmap}'.",
        f"Generate a matplotlib heatmap/contourf figure for f(x, y) = sin({kx}*x)*cos({ky}*y) on [-3, 3]^2 with '{cmap}' shading.",
    ])
    code1 = f"""
from matplotlib import pyplot as plt
import numpy as np

x = np.linspace(-3, 3, 120)
y = np.linspace(-3, 3, 120)
X, Y = np.meshgrid(x, y)
Z = np.sin({kx} * X) * np.cos({ky} * Y)

plt.figure(figsize=(6, 4.5))
cf = plt.contourf(X, Y, Z, levels=20, cmap="{cmap}")
plt.colorbar(cf, label="z")
plt.xlabel("x")
plt.ylabel("y")
plt.title("z = sin({kx}x) cos({ky}y)")
plt.tight_layout()
plt.savefig("plot.png", dpi=120)
plt.close()
"""
    a1 = _resp(code1, f"This script builds a 120x120 meshgrid over [-3, 3]^2, plots 20 filled contours of sin({kx}x)cos({ky}y) with the {cmap} colormap, and attaches a colorbar.")
    t2 = None
    if two_turn:
        q2 = f"Overlay thin black contour lines on that sin({kx}x)cos({ky}y) ({cmap}) filled contour plot."
        code2 = code1.replace(
            'plt.colorbar(cf, label="z")',
            'plt.contour(X, Y, Z, levels=10, colors="black", linewidths=0.5, alpha=0.6)\nplt.colorbar(cf, label="z")',
        )
        a2 = _resp(code2, "Ten semi-transparent black iso-contour lines have been layered over the filled heatmap.")
        t2 = (q2, a2)
    return {"topic": "mpl_contour", "q1": q1, "a1": a1, "t2": t2}


def _mpl_polar(rng: random.Random, two_turn: bool) -> dict:
    k = rng.choice([2, 3, 4, 5, 6, 7])
    a = round(rng.uniform(1.0, 5.0), 1)
    col = rng.choice(COLORS)
    petals = k if k % 2 == 1 else 2 * k
    q1 = rng.choice([
        f"Draw a polar rose curve r = {a}*cos({k}*theta) for theta in [0, 2*pi] using matplotlib, handling negative r properly.",
        f"Write Python matplotlib code to plot the rose curve r(theta) = {a}*cos({k}*theta) in Cartesian (x, y) coordinates so negative r values render accurately.",
        f"Create a matplotlib plot of the polar rose r = {a} cos({k} theta) with correct negative-r reflections saved to plot.png.",
    ])
    code1 = f"""
import math
from matplotlib import pyplot as plt
import numpy as np

theta = np.linspace(0, 2 * math.pi, 1200)
r = {a} * np.cos({k} * theta)
x = r * np.cos(theta)
y = r * np.sin(theta)

fig, ax = plt.subplots(figsize=(5, 5))
ax.plot(x, y, color="{col}", linewidth=2)
ax.axhline(0, color="gray", linewidth=0.7, alpha=0.6)
ax.axvline(0, color="gray", linewidth=0.7, alpha=0.6)
ax.set_aspect("equal", adjustable="box")
ax.set(xlabel="x", ylabel="y", title="Polar Rose: r = {a} cos({k} theta)")
ax.grid(True, linestyle="--", alpha=0.4)
plt.tight_layout()
plt.savefig("plot.png", dpi=120)
plt.close()
"""
    a1 = _resp(
        code1,
        f"Converting (r, theta) to Cartesian coordinates x = r*cos(theta) and y = r*sin(theta) maps negative r values accurately to the opposite direction, drawing all {petals} petals of r = {a}*cos({k}*theta).",
    )
    t2 = None
    if two_turn:
        q2 = f"Change that r = {a}*cos({k}*theta) rose script to plot r = {a}*sin({k}*theta) instead and shade the {petals} petals lightly."
        code2 = f"""
import math
from matplotlib import pyplot as plt
import numpy as np

theta = np.linspace(0, 2 * math.pi, 1200)
r = {a} * np.sin({k} * theta)
x = r * np.cos(theta)
y = r * np.sin(theta)

fig, ax = plt.subplots(figsize=(5, 5))
ax.plot(x, y, color="{col}", linewidth=2)
ax.fill(x, y, color="{col}", alpha=0.2)
ax.axhline(0, color="gray", linewidth=0.7, alpha=0.6)
ax.axvline(0, color="gray", linewidth=0.7, alpha=0.6)
ax.set_aspect("equal", adjustable="box")
ax.set(xlabel="x", ylabel="y", title="Polar Rose: r = {a} sin({k} theta)")
ax.grid(True, linestyle="--", alpha=0.4)
plt.tight_layout()
plt.savefig("plot.png", dpi=120)
plt.close()
"""
        a2 = _resp(
            code2,
            f"The rose now plots r = {a}*sin({k}*theta) in Cartesian coordinates so all {petals} rotated petals render and fill cleanly.",
        )
        t2 = (q2, a2)
    return {"topic": "mpl_polar", "q1": q1, "a1": a1, "t2": t2}


def _mpl_subplots_kinematics(rng: random.Random, two_turn: bool) -> dict:
    v0 = round(rng.uniform(2.0, 12.0), 1)
    acc = round(rng.uniform(0.8, 4.2), 1)
    tmax = rng.choice([6, 8, 10, 12])
    col = rng.choice(COLORS)
    q1 = rng.choice([
        f"Create a two-panel matplotlib figure showing position x(t) and velocity v(t) for constant acceleration a = {acc} m/s^2, v0 = {v0} m/s over {tmax} s.",
        f"Write matplotlib subplot code plotting x(t) = {v0}t + 0.5*{acc}t^2 above v(t) = {v0} + {acc}t from 0 to {tmax} s.",
        f"Make stacked position-time and velocity-time plots in matplotlib for v0 = {v0} m/s and a = {acc} m/s^2 up to {tmax} s.",
    ])
    code1 = f"""
from matplotlib import pyplot as plt
import numpy as np

t = np.linspace(0, {tmax}, 200)
x = {v0} * t + 0.5 * {acc} * t**2
v = {v0} + {acc} * t

fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(6, 5), sharex=True)
ax1.plot(t, x, color="{col}", linewidth=2)
ax1.set_ylabel("Position (m)")
ax1.set_title("Constant-Acceleration Kinematics")
ax1.grid(True, alpha=0.4)

ax2.plot(t, v, color="#dc2626", linewidth=2)
ax2.set_xlabel("Time (s)")
ax2.set_ylabel("Velocity (m/s)")
ax2.grid(True, alpha=0.4)

plt.tight_layout()
plt.savefig("plot.png", dpi=120)
plt.close()
"""
    a1 = _resp(code1, f"This script stacks position and velocity subplots with a shared time axis for v0 = {v0} m/s and a = {acc} m/s^2.")
    t2 = None
    if two_turn:
        q2 = f"Add a third subplot at the bottom showing constant acceleration a(t) = {acc} m/s^2 to that v0 = {v0} m/s kinematics figure."
        code2 = f"""
from matplotlib import pyplot as plt
import numpy as np

t = np.linspace(0, {tmax}, 200)
x = {v0} * t + 0.5 * {acc} * t**2
v = {v0} + {acc} * t
a = np.full_like(t, {acc})

fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(6, 6), sharex=True)
ax1.plot(t, x, color="{col}", linewidth=2); ax1.set_ylabel("x (m)"); ax1.grid(True, alpha=0.4)
ax2.plot(t, v, color="#dc2626", linewidth=2); ax2.set_ylabel("v (m/s)"); ax2.grid(True, alpha=0.4)
ax3.plot(t, a, color="#059669", linewidth=2); ax3.set_ylabel("a (m/s^2)"); ax3.set_xlabel("Time (s)"); ax3.grid(True, alpha=0.4)
ax1.set_title("x(t), v(t), and a(t)")

plt.tight_layout()
plt.savefig("plot.png", dpi=120)
plt.close()
"""
        a2 = _resp(code2, f"A third shared-x panel now displays the constant acceleration line a(t) = {acc} m/s^2.")
        t2 = (q2, a2)
    return {"topic": "mpl_subplots_kinematics", "q1": q1, "a1": a1, "t2": t2}


def _mpl_training_loss(rng: random.Random, two_turn: bool) -> dict:
    epochs = rng.choice([20, 25, 30, 40, 50])
    rate = round(rng.uniform(0.08, 0.22), 2)
    gap = round(rng.uniform(0.06, 0.20), 2)
    q1 = rng.choice([
        f"Plot synthetic training and validation loss curves over {epochs} epochs (decay rate {rate}, val offset {gap}) using matplotlib.",
        f"Write matplotlib code to draw smooth train vs. val loss curves for {epochs} epochs with decay {rate} and validation gap {gap}.",
        f"Create a learning-curve chart in matplotlib showing training and validation loss across {epochs} epochs (rate {rate}, offset {gap}).",
    ])
    code1 = f"""
from matplotlib import pyplot as plt
import numpy as np

ep = np.arange(1, {epochs} + 1)
train_loss = 1.6 * np.exp(-{rate} * ep) + 0.18
val_loss = 1.6 * np.exp(-{rate} * 0.85 * ep) + 0.18 + {gap}

plt.figure(figsize=(6, 4))
plt.plot(ep, train_loss, color="#2563eb", linewidth=2, label="Train loss")
plt.plot(ep, val_loss, color="#dc2626", linestyle="--", linewidth=2, label="Val loss")
plt.xlabel("Epoch")
plt.ylabel("Cross-Entropy Loss")
plt.title("Training vs Validation Loss")
plt.grid(True, alpha=0.4)
plt.legend()
plt.tight_layout()
plt.savefig("plot.png", dpi=120)
plt.close()
"""
    a1 = _resp(code1, f"This code plots exponential training and validation loss curves across {epochs} epochs with distinct line styles and a legend.")
    t2 = None
    if two_turn:
        q2 = f"Mark the minimum validation loss epoch on that {epochs}-epoch (rate {rate}) learning-curve plot."
        code2 = code1.replace(
            'plt.xlabel("Epoch")',
            'best_i = int(np.argmin(val_loss))\nplt.scatter([ep[best_i]], [val_loss[best_i]], color="black", zorder=5, label=f"Best val (ep {ep[best_i]})")\nplt.xlabel("Epoch")',
        )
        a2 = _resp(code2, "A black marker now pinpoints the epoch achieving the lowest validation loss.")
        t2 = (q2, a2)
    return {"topic": "mpl_training_loss", "q1": q1, "a1": a1, "t2": t2}


def _mpl_standing_wave(rng: random.Random, two_turn: bool) -> dict:
    n_harm = rng.choice([2, 3, 4, 5])
    length = round(rng.uniform(1.0, 4.0), 1)
    amp = round(rng.uniform(0.5, 2.5), 1)
    col = rng.choice(COLORS)
    q1 = rng.choice([
        f"Plot the n = {n_harm} standing-wave harmonic on a {length} m string with amplitude {amp} cm using matplotlib, marking the nodes.",
        f"Write matplotlib code to draw the {n_harm}th harmonic standing wave (L = {length} m, A = {amp} cm) along with its opposite-phase envelope.",
        f"Create a matplotlib diagram of a string of length {length} m vibrating in harmonic n = {n_harm} with amplitude {amp} cm.",
    ])
    code1 = f"""
import math
from matplotlib import pyplot as plt
import numpy as np

L, n, A = {length}, {n_harm}, {amp}
x = np.linspace(0, L, 400)
y = A * np.sin(n * math.pi * x / L)
nodes = np.linspace(0, L, n + 1)

plt.figure(figsize=(6.5, 3.5))
plt.plot(x, y, color="{col}", linewidth=2, label="t = 0")
plt.plot(x, -y, color="{col}", linestyle="--", linewidth=1.8, label="t = T/2")
plt.scatter(nodes, np.zeros_like(nodes), color="#dc2626", zorder=5, label="Nodes")
plt.axhline(0, color="gray", linewidth=0.8)
plt.xlabel("Position x (m)")
plt.ylabel("Displacement (cm)")
plt.title("Standing Wave Harmonic n = {n_harm}")
plt.grid(True, alpha=0.4)
plt.legend()
plt.tight_layout()
plt.savefig("plot.png", dpi=120)
plt.close()
"""
    a1 = _resp(code1, f"This plot displays the n = {n_harm} standing wave on a {length} m fixed-end string at two opposite half-cycle snapshots and marks all {n_harm + 1} nodes.")
    t2 = None
    if two_turn:
        q2 = f"Also mark the antinodes with green triangles on that n = {n_harm}, L = {length} m standing wave plot."
        code2 = code1.replace(
            'plt.axhline(0, color="gray", linewidth=0.8)',
            'anti = np.array([(k + 0.5) * L / n for k in range(n)])\nplt.scatter(anti, A * np.sin(n * math.pi * anti / L), marker="^", color="#059669", s=55, zorder=5, label="Antinodes")\nplt.axhline(0, color="gray", linewidth=0.8)',
        )
        a2 = _resp(code2, f"Green triangle markers now highlight all {n_harm} antinode peaks along the string.")
        t2 = (q2, a2)
    return {"topic": "mpl_standing_wave", "q1": q1, "a1": a1, "t2": t2}


MPL_GENERATORS = [
    _mpl_polynomial,
    _mpl_damped_wave,
    _mpl_gaussian,
    _mpl_projectile,
    _mpl_rc_curve,
    _mpl_pv_isotherms,
    _mpl_bar_errorbars,
    _mpl_scatter_regression,
    _mpl_histogram,
    _mpl_bigo,
    _mpl_contour,
    _mpl_polar,
    _mpl_subplots_kinematics,
    _mpl_training_loss,
    _mpl_standing_wave,
]


def generate_matplotlib_items(rng: random.Random, count: int = 400, n_two_turn: int = 64) -> list[dict]:
    items: list[dict] = []
    two_positions = set(rng.sample(range(count), n_two_turn))
    for i in range(count):
        fn = MPL_GENERATORS[i % len(MPL_GENERATORS)]
        two_turn = i in two_positions
        res = fn(rng, two_turn)
        msgs = [
            {"role": "user", "content": res["q1"]},
            {"role": "assistant", "content": res["a1"]},
        ]
        tpl = res["topic"]
        if two_turn and res["t2"] is not None:
            msgs.append({"role": "user", "content": res["t2"][0]})
            msgs.append({"role": "assistant", "content": res["t2"][1]})
            tpl += "_2t"
        items.append({
            "messages": msgs,
            "meta": {"format": "matplotlib", "topic": res["topic"], "template": tpl},
        })
    return items

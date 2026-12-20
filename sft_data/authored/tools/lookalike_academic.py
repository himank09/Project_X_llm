"""100 distinct academic_help request_ids producing 225 distinct coursework answers.

Split into:
  - 50 parametric math/CS/chemistry/statistics homework request_ids (lk-aca-001..050):
    every numeric calculation is computed exact in Python with distinct parameters
    so each record has its own unique worked solution (~112 records).
  - 50 hand-authored essay outlines, mathematical proofs, literature/history/biology/
    economics guides (lk-aca-051..100), each with 3 distinct question angles (~113 records).
Total = 225 records across 100 distinct request_ids (max 3 records per request_id).
"""

from __future__ import annotations

import math
import random


def _gen_parametric_academic(rng: random.Random) -> list[tuple[str, str, str, str, str]]:
    """Generate 113 distinct parametric homework Q&A tuples across 50 request_ids (lk-aca-001..050).

    Returns list of (request_id, prompt, answer, t1_q, t1_a).
    25 request_ids get 2 items, 25 get 3 items -> 50 + 75 = 125? Let's make exact 113:
    13 request_ids x 3 + 37 request_ids x 2 = 39 + 74 = 113!
    Wait: 100 academic request_ids total, 225 records total -> 25 x 3 + 75 x 2 = 225!
    So 13 of parametric get 3 (39) + 37 get 2 (74) = 113, and 12 of hand-authored get 3 (36) + 38 get 2 (76) = 112 -> 113 + 112 = 225!
    """
    out: list[tuple[str, str, str, str, str]] = []

    def _add(req_id: str, q: str, a: str, t1q: str, t1a: str):
        out.append((req_id, q, a, t1q, t1a))

    # 10 linear equation request_ids (lk-aca-001..010)
    for idx in range(1, 11):
        rid = f"lk-aca-{idx:03d}"
        reps = 3 if idx <= 3 else 2
        for k in range(reps):
            x_sol = rng.randint(2, 14) + idx + k
            a_c = rng.randint(2, 6) + (k % 2)
            c_c = rng.randint(1, a_c - 1) if a_c > 2 else 1
            b_c = rng.randint(3, 18) + idx
            d_c = (a_c - c_c) * x_sol + b_c
            q = rng.choice([
                f"Solve my algebra homework equation: {a_c}x - {b_c} = {c_c}x + {d_c - 2*b_c if False else d_c - b_c - b_c}.",
                f"Help me solve {a_c}x - {b_c} = {c_c}x + {d_c - 2*b_c} step by step for my math worksheet.",
            ])
            # Clean check: a_c*x - b_c = c_c*x + rhs => (a_c - c_c)*x = rhs + b_c
            rhs = (a_c - c_c) * x_sol - b_c
            sign_rhs = f"+ {rhs}" if rhs >= 0 else f"- {abs(rhs)}"
            q_clean = (
                f"Solve my algebra homework equation {a_c}x - {b_c} = {c_c}x {sign_rhs} step by step."
                if k % 2 == 0
                else f"Walk me through finding x in {a_c}x - {b_c} = {c_c}x {sign_rhs} for my homework."
            )
            diff = a_c - c_c
            rhs_sum = rhs + b_c
            ans = (
                f"1. Subtract {c_c}x from both sides: {diff}x - {b_c} = {rhs}.\n"
                f"2. Add {b_c} to both sides: {diff}x = {rhs_sum}.\n"
                f"3. Divide by {diff}: x = {rhs_sum}/{diff} = {x_sol}.\n"
                f"Check: {a_c}({x_sol}) - {b_c} = {a_c*x_sol - b_c}, and {c_c}({x_sol}) {sign_rhs} = {c_c*x_sol + rhs}."
            )
            _add(rid, q_clean, ans, "What is the main goal when isolating a variable in a linear equation?",
                 "Perform identical inverse operations on both sides until the unknown variable stands alone on one side.")

    # 10 quadratic factoring/formula request_ids (lk-aca-011..020)
    for idx in range(11, 21):
        rid = f"lk-aca-{idx:03d}"
        reps = 3 if idx <= 13 else 2
        for k in range(reps):
            r1 = rng.randint(1, 7) + k
            r2 = r1 + rng.randint(1, 6) + (idx % 3)
            b_sum = -(r1 + r2)
            c_prod = r1 * r2
            q_clean = (
                f"Solve the quadratic homework problem x^2 - {r1 + r2}x + {c_prod} = 0."
                if k % 2 == 0
                else f"Help me factor and solve x^2 - {r1 + r2}x + {c_prod} = 0 for algebra class."
            )
            disc = (r1 + r2) ** 2 - 4 * c_prod
            sd = int(math.isqrt(disc))
            ans = (
                f"Find two integers whose product is {c_prod} and sum is {r1 + r2}: they are {r1} and {r2}.\n"
                f"Factoring gives (x - {r1})(x - {r2}) = 0 (discriminant = {disc}, sqrt = {sd}).\n"
                f"Setting each factor to zero yields x = {r1} and x = {r2}."
            )
            _add(rid, q_clean, ans, "What does a positive discriminant tell you about a quadratic equation?",
                 "A positive discriminant b^2 - 4ac > 0 guarantees two distinct real roots.")

    # 10 calculus derivative (power + chain rule) request_ids (lk-aca-021..030)
    for idx in range(21, 31):
        rid = f"lk-aca-{idx:03d}"
        reps = 3 if idx <= 23 else 2
        for k in range(reps):
            p = rng.randint(2, 5) + (k % 2)
            a_c = rng.randint(2, 8) + (idx % 3)
            b_c = rng.randint(1, 9) + k
            q_clean = (
                f"Help with my calculus homework: differentiate f(x) = ({a_c}x + {b_c})^{p} using the chain rule."
                if k % 2 == 0
                else f"Find f'(x) for f(x) = ({a_c}x + {b_c})^{p} step by step for my assignment."
            )
            coeff = p * a_c
            ans = (
                f"Let the inner function be u = {a_c}x + {b_c}, so du/dx = {a_c}, and the outer function be u^{p}.\n"
                f"By the chain rule, f'(x) = {p}*(u)^{p-1} * (du/dx) = {p}*({a_c}x + {b_c})^{p-1} * {a_c} = {coeff}*({a_c}x + {b_c})^{p-1}."
            )
            _add(rid, q_clean, ans, "When do you apply the chain rule in calculus?",
                 "Apply the chain rule whenever one function is nested inside another: d/dx[f(g(x))] = f'(g(x))*g'(x).")

    # 10 definite integral homework request_ids (lk-aca-031..040)
    for idx in range(31, 41):
        rid = f"lk-aca-{idx:03d}"
        reps = 3 if idx <= 32 else 2
        for k in range(reps):
            c2 = rng.randint(1, 4) * 3  # divisible by 3 -> clean integer antiderivative!
            c1 = rng.randint(1, 5) * 2  # divisible by 2
            c0 = rng.randint(1, 7) + k
            hi = rng.randint(2, 4) + (idx % 2)
            q_clean = (
                f"Compute the definite integral of {c2}t^2 + {c1}t + {c0} over [0, {hi}] for my calculus assignment."
                if k % 2 == 0
                else f"Help me integrate {c2}t^2 + {c1}t + {c0} on the interval 0 to {hi} step by step."
            )
            a3, a2 = c2 // 3, c1 // 2
            val = a3 * (hi ** 3) + a2 * (hi ** 2) + c0 * hi
            ans = (
                f"Find an antiderivative term by term: F(t) = {a3}t^3 + {a2}t^2 + {c0}t.\n"
                f"Evaluate from 0 to {hi}: F({hi}) - F(0) = {a3}({hi}^3) + {a2}({hi}^2) + {c0}({hi}) - 0 = "
                f"{a3*(hi**3)} + {a2*(hi**2)} + {c0*hi} = {val}."
            )
            _add(rid, q_clean, ans, "What does the Fundamental Theorem of Calculus connect?",
                 "It links definite integration to antiderivatives: the integral of f on [a, b] equals F(b) - F(a).")

    # 5 chemistry molarity dilution request_ids (lk-aca-041..045)
    for idx in range(41, 46):
        rid = f"lk-aca-{idx:03d}"
        reps = 3 if idx == 41 else 2
        for k in range(reps):
            m1 = round(rng.choice([1.5, 2.0, 2.5, 3.0, 4.0, 5.0]) + 0.5 * (k % 2), 1)
            v2 = rng.choice([200, 250, 400, 500, 600, 800, 1000])
            m2 = round(rng.choice([0.1, 0.2, 0.25, 0.4, 0.5]) + 0.05 * (idx - 41), 2)
            v1 = round((m2 * v2) / m1, 2)
            salt = rng.choice(["NaCl", "KCl", "Na2SO4", "MgCl2", "glucose"])
            q_clean = (
                f"Solve my chemistry dilution homework: how many mL of {m1} M {salt} stock make {v2} mL of {m2} M solution?"
                if k % 2 == 0
                else f"Use M1*V1 = M2*V2 to find the stock volume needed for {v2} mL of {m2} M {salt} from {m1} M stock."
            )
            ans = (
                f"Using M1*V1 = M2*V2: ({m1} M)*V1 = ({m2} M)*({v2} mL).\n"
                f"Divide both sides by {m1}: V1 = ({m2} * {v2}) / {m1} = {v1} mL of stock {salt}, diluted with solvent up to {v2} mL total volume."
            )
            _add(rid, q_clean, ans, "Why does M1*V1 = M2*V2 hold during dilution?",
                 "Adding pure solvent increases total volume without changing the total moles of dissolved solute.")

    # 5 descriptive statistics / CS binary conversion request_ids (lk-aca-046..050)
    for idx in range(46, 51):
        rid = f"lk-aca-{idx:03d}"
        reps = 3 if idx == 46 else 2
        for k in range(reps):
            if idx <= 48:
                base = rng.randint(4, 18) + idx - 46 + k * 2
                nums = sorted([base, base + 2, base + 4, base + 4, base + 8])
                mean_v = round(sum(nums) / len(nums), 2)
                med_v = nums[2]
                q_clean = f"For my statistics homework, find the mean and median of the dataset {nums}."
                ans = (
                    f"1. Sum the 5 observations: {' + '.join(map(str, nums))} = {sum(nums)}, so the mean is {sum(nums)}/5 = {mean_v}.\n"
                    f"2. Because the list is sorted in ascending order, the middle (3rd) value is the median = {med_v}."
                )
                _add(rid, q_clean, ans, "When is the median preferred over the mean?",
                     "The median resists distortion from extreme outliers in skewed datasets.")
            else:
                dec = rng.randint(35, 240) + idx + k * 7
                bstr = bin(dec)[2:]
                hstr = hex(dec)[2:].upper()
                q_clean = f"Help with my CS homework: convert the decimal integer {dec} into binary and hexadecimal."
                ans = (
                    f"Repeatedly dividing {dec} by 2 and reading remainders bottom-to-top gives binary {bstr}.\n"
                    f"Grouping binary bits in fours from the right (or dividing {dec} by 16) yields hexadecimal 0x{hstr}."
                )
                _add(rid, q_clean, ans, "Why is hexadecimal convenient for computer scientists?",
                     "Each single hex digit maps cleanly to exactly four binary bits (one nibble), shortening long binary values.")

    assert len(out) == 113, f"expected 113 parametric academic items, got {len(out)}"
    return out


# 50 hand-authored academic_help topics (lk-aca-051..100), each with 3 distinct specific Q&A angles!
HAND_ACADEMIC: list[tuple[str, str, str, str, str]] = [
    ("lk-aca-051", "the Industrial Revolution's impact on 19th-century urbanization",
     "Thesis: Mechanized steam factories pulled rural labor into urban corridors, spurring municipal public-health reforms alongside stark housing inequality. Outline: (1) Factory clustering near rail lines; (2) Overcrowding and clean-water statutes; (3) Labor organization and public transit.",
     "Key primary evidence: Manchester's population surged more than fourfold between 1801 and 1851, directly prompting Britain's Public Health Act of 1848.",
     "Counterargument to address: While early factory wages outpaced rural farm work for some families, historians emphasize that child labor and urban mortality rates rose sharply before sanitary reforms caught up."),
    ("lk-aca-052", "Euclid's proof by contradiction that sqrt(2) is irrational",
     "Assume sqrt(2) = a/b in lowest terms (gcd(a,b)=1). Squaring gives 2*b^2 = a^2, so a^2 and therefore a is even (a = 2k). Substituting yields b^2 = 2*k^2, forcing b even too—contradicting lowest terms.",
     "Why a^2 even implies a even: every odd integer (2m+1) squares to 4m^2 + 4m + 1 (odd), so an even square can only come from an even integer.",
     "Extension note: The exact same parity-style argument generalizes to prove sqrt(p) is irrational for every prime p by replacing divisibility by 2 with divisibility by p."),
    ("lk-aca-053", "Euclid's proof that infinitely many prime numbers exist",
     "Suppose finitely many primes p_1, ..., p_n existed. Form N = (p_1 * ... * p_n) + 1 > 1. Any prime divisor q of N leaves remainder 1 when dividing by every p_i, so q cannot be in the list—contradiction.",
     "Worked check: Starting with {2, 3, 5}, N = 31 (prime); starting with {2, 3, 5, 7, 11, 13}, N = 30031 = 59 * 509, which is composite yet still yields new primes outside the list.",
     "Common misconception: Students often assume N itself must always be prime, whereas Euclid's proof only needs N to have some prime factor outside the finite list."),
    ("lk-aca-054", "mathematical induction for the sum 1 + 2 + ... + n = n(n+1)/2",
     "Base case n=1: 1 = 1(2)/2 holds. Inductive step: assuming 1+...+k = k(k+1)/2, add (k+1) to get k(k+1)/2 + (k+1) = (k+1)(k+2)/2, completing the proof for all positive integers n.",
     "Quick check at n = 10: Gauss's pairing gives 5 pairs summing to 11 each, matching 10*11/2 = 55.",
     "Why the base case is essential: Without a true base case, the inductive step could validly link false claims like 'n = n+1 implies n+1 = n+2'."),
    ("lk-aca-055", "naive recursion versus dynamic programming for Fibonacci numbers",
     "Naive recursion `fib(n-1) + fib(n-2)` recomputes identical subproblems exponentially in O(2^n) time. Dynamic programming stores each index once (memoization or a two-variable bottom-up loop), cutting runtime to O(n) and bottom-up space to O(1).",
     "At n = 40, naive recursion makes over 300 million function calls, whereas an iterative DP loop performs 39 additions.",
     "Two criteria for DP: A problem fits dynamic programming when it has both optimal substructure and overlapping subproblems."),
    ("lk-aca-056", "mitosis versus meiosis in cell biology",
     "Mitosis performs one division to produce two genetically identical diploid daughter cells for growth and tissue repair; meiosis performs two divisions with prophase I crossing-over to produce four genetically distinct haploid gametes.",
     "Human somatic skin cells divide by mitosis maintaining 46 chromosomes, while germ cells undergo meiosis to yield 23-chromosome eggs or sperm.",
     "Key distinction: Sister chromatids separate in mitosis and meiosis II, whereas homologous chromosome pairs separate only in meiosis I."),
    ("lk-aca-057", "price elasticity of demand and total revenue in microeconomics",
     "Price elasticity measures (% change in quantity demanded) / (% change in price). When demand is elastic (|E| > 1), cutting price raises total revenue; when inelastic (|E| < 1), raising price raises total revenue.",
     "Everyday contrast: Restaurant meals with many nearby substitutes have elastic demand, whereas essential insulin or basic utilities have inelastic demand.",
     "Common slip: Slope and elasticity are not identical—even along a straight-line demand curve with constant slope, elasticity varies from elastic at high prices to inelastic near the quantity axis."),
    ("lk-aca-058", "ambition and guilt in Shakespeare's Macbeth",
     "Thesis: Macbeth traces how unchecked ambition overrides moral restraint, only for immediate guilt to fracture his grip on reality once he seizes the crown. Outline: (1) Prophecy and persuasion; (2) Dagger vision and insomnia; (3) Isolation and tragic downfall.",
     "Key textual motif: Blood and sleeplessness shift from symbols of battlefield bravery in Act I to inescapable markers of conscience in Acts II–V.",
     "Strong essay tip: Embed short phrases from Lady Macbeth's sleepwalking scene inside your own analytical clauses rather than dropping long unanalyzed block quotes."),
    ("lk-aca-059", "interpreting p-values accurately in introductory statistics",
     "A p-value is the probability of obtaining a test statistic at least as extreme as observed, assuming the null hypothesis is true. It is NOT the probability that the null hypothesis is true.",
     "Concrete example: In a huge sample of 100,000 people, a tiny clinically trivial 0.1 mmHg blood-pressure shift can produce p < 0.001, proving statistical significance differs from practical importance.",
     "Error types: Rejecting a true null is a Type I error (false positive, rate alpha), while failing to reject a false null is a Type II error (false negative, rate beta)."),
    ("lk-aca-060", "why binary search runs in O(log n) time",
     "Each midpoint comparison halves the remaining search interval, leaving at most n / 2^k elements after k steps, so termination requires at most floor(log2(n)) + 1 comparisons.",
     "Searching a sorted phone directory of 1,000,000 entries takes at most 20 comparisons with binary search versus up to 1,000,000 with linear scan.",
     "Implementation pitfall: In fixed-width 32-bit languages, compute `mid = lo + (hi - lo) // 2` to prevent integer overflow, and remember binary search fails silently if the input array is unsorted."),
    ("lk-aca-061", "proving the real-number triangle inequality |a + b| <= |a| + |b|",
     "Since -|a| <= a <= |a| and -|b| <= b <= |b|, adding both double inequalities yields -(|a|+|b|) <= a + b <= |a|+|b|, which by the definition of absolute value means |a + b| <= |a| + |b|.",
     "Equality case: Equality holds precisely when a and b have the same sign or at least one of them is zero (e.g., |-3 + -4| = 7 = |-3| + |-4|).",
     "Corollary: Writing |a| = |(a - b) + b| <= |a - b| + |b| immediately gives the reverse triangle inequality ||a| - |b|| <= |a - b|."),
    ("lk-aca-062", "renewable grid energy storage options for a comparative essay",
     "Thesis: Scaling wind and solar requires pairing short-duration batteries with multi-day storage so grid supply matches weather variability. Outline: (1) Lithium-ion for evening peaks; (2) Pumped hydro and thermal storage for long duration; (3) Siting and transmission trade-offs.",
     "Concrete contrast: Pumped hydroelectric reservoirs still supply over 85% of global grid-scale storage capacity, while grid lithium-ion batteries lead new fast-response installations.",
     "Analytical nuance: Storage works best alongside high-voltage interregional transmission lines and flexible demand response rather than trying to carry every hour alone."),
    ("lk-aca-063", "breadth-first search (BFS) versus depth-first search (DFS) on graphs",
     "BFS explores a graph level by level using a FIFO queue, guaranteeing shortest paths by edge count in unweighted graphs; DFS explores deeply along each branch using a stack or recursion, ideal for cycle detection and topological sorting.",
     "Both traversals visit every vertex and edge at most once, running in O(V + E) time with adjacency lists.",
     "Memory trade-off: On wide shallow trees BFS stores an entire frontier level in memory, whereas DFS only stores the current root-to-leaf path depth."),
    ("lk-aca-064", "light-dependent reactions versus the Calvin cycle in photosynthesis",
     "In thylakoid membranes, light-dependent reactions split water, release O2, and generate ATP and NADPH; in the chloroplast stroma, the Calvin cycle consumes that ATP and NADPH to fix CO2 into three-carbon sugars.",
     "RuBisCO catalyzes the initial carbon-fixation step attaching CO2 to 5-carbon RuBP inside the stroma.",
     "Clarification: The Calvin cycle is sometimes called 'light-independent', yet it stops quickly in darkness once ATP and NADPH from the light reactions run out."),
    ("lk-aca-065", "causes of the French Revolution for a history essay",
     "Thesis: Chronic royal fiscal debt from foreign wars collided with regressive Estates-General taxation, Enlightenment political critiques, and 1788 harvest failures to topple France's Old Regime.",
     "Turning point: When the Third Estate broke away to form the National Assembly and swore the Tennis Court Oath in June 1789, sovereignty shifted conceptually from monarch to nation.",
     "Historiographical balance: Strong essays integrate both long-term structural inequality (First and Second Estate tax exemptions) and immediate 1788–1789 bread-price shocks."),
    ("lk-aca-066", "symbolism of fire and creation in Mary Shelley's Frankenstein",
     "Thesis: Subtitled 'The Modern Prometheus', Frankenstein uses fire and polar ice to contrast the exhilarating promise of scientific ambition against the destructive cost of abandoning moral responsibility.",
     "Key contrast: Fire gives the Creature warmth and cooked food yet burns his hand when touched carelessly—mirroring Victor's reckless pursuit of discovery without care for consequences.",
     "Common misconception: Frankenstein is the scientist Victor, not his Creature, and Shelley critiques irresponsible isolation rather than science itself."),
    ("lk-aca-067", "the pigeonhole principle in discrete mathematics",
     "If n items are placed into m containers with n > m, at least one container must hold two or more items—and more generally at least ceil(n / m) items.",
     "Everyday example: Among any 13 people in a lecture hall, at least two share a birth month because there are only 12 months.",
     "Proof tip: The real skill in pigeonhole problems is choosing clever 'pigeonholes' (like remainder classes modulo k or sub-squares of a grid)."),
    ("lk-aca-068", "DNA replication on the leading versus lagging strand",
     "Because DNA polymerase synthesizes exclusively in the 5'-to-3' direction, the leading strand elongates continuously toward the replication fork while the lagging strand is synthesized discontinuously in short Okazaki fragments away from the fork.",
     "Primase lays short RNA primers for each Okazaki fragment, DNA polymerase replaces primers with DNA, and DNA ligase seals the sugar-phosphate nicks.",
     "Error control: Proofreading 3'-to-5' exonuclease activity catches roughly 99% of initial base mismatches before mismatch-repair enzymes check the rest."),
    ("lk-aca-069", "Bayes' theorem with a diagnostic medical-test example",
     "Bayes' theorem updates prior probability given new evidence: P(A|B) = P(B|A)*P(A) / P(B), where P(B) sums true positives and false positives across all cases.",
     "Classic intuition: If a rare condition affects 1% of people and a test has 95% sensitivity and 5% false-positive rate, roughly 84% of positive results in general screening are still false positives because healthy people vastly outnumber sick ones.",
     "Why clinicians run confirmatory tests: High-specificity second-stage testing raises posterior probability sharply after an initial screening positive."),
    ("lk-aca-070", "comparing stack (LIFO) and queue (FIFO) data structures",
     "A stack removes the most recently inserted element (Last-In, First-Out) via push/pop in O(1) time; a queue removes the earliest inserted element (First-In, First-Out) via enqueue/dequeue in O(1) time.",
     "Real uses: Function call frames, browser undo history, and balanced-parenthesis parsers use stacks, whereas printer spools, OS task schedulers, and BFS use queues.",
     "Implementation detail: In Python, use `collections.deque` for O(1) queue `popleft()` rather than `list.pop(0)`, which shifts every element in O(n) time."),
    ("lk-aca-071", "opportunity cost and comparative advantage in introductory economics",
     "Opportunity cost is the value of the next-best alternative forgone when making a choice; comparative advantage belongs to the producer with the lower opportunity cost—not necessarily the higher absolute output.",
     "Even if one lawyer types faster than a paralegal (absolute advantage in both tasks), specializing in legal briefs while hiring the paralegal lets both produce more total work.",
     "Key takeaway: Opportunity cost includes implicit forgone earnings (like salary skipped during college), not just out-of-pocket tuition cash."),
    ("lk-aca-072", "why the geometric series 1 + r + r^2 + ... converges for |r| < 1",
     "The partial sum S_n = 1 + r + ... + r^(n-1) satisfies S_n - r*S_n = 1 - r^n, so S_n = (1 - r^n) / (1 - r). Whenever |r| < 1, r^n -> 0 as n -> infinity, yielding exact sum 1 / (1 - r).",
     "Example: Setting r = 1/2 gives 1 + 1/2 + 1/4 + 1/8 + ... = 1 / (1 - 1/2) = 2.",
     "Boundary check: When |r| >= 1 (including r = 1 or r = -1), the terms do not approach zero, so the infinite series diverges."),
    ("lk-aca-073", "causes and consequences of the 1929 Wall Street Crash",
     "Thesis: Speculative margin buying, overvalued industrial equities, and fragile banking reserves turned an autumn 1929 market panic into a multi-year credit contraction that deepened the Great Depression.",
     "Institutional legacy: In response, Congress passed the Glass-Steagall Act, created FDIC deposit insurance, and established the SEC to enforce corporate financial disclosure.",
     "Historical nuance: Economists emphasize that the stock crash alone did not cause the entire decade-long depression—bank failures, monetary contraction, and tariff retaliation amplified it globally."),
    ("lk-aca-074", "writing a clear scientific lab-report abstract",
     "A concise 100–150 word abstract covers four parts in past tense: objective, experimental method, quantitative key result with uncertainty, and one-sentence physical conclusion.",
     "Example structure: 'We measured gravitational acceleration using a 1.20 m pendulum across 20 oscillations, obtaining g = 9.79 +/- 0.04 m/s^2, agreeing with the standard value within one standard error.'",
     "What to omit: Leave out raw data tables, textbook background derivations, and literature citations—save those for the Introduction and Results sections."),
    ("lk-aca-075", "the product rule and quotient rule in single-variable calculus",
     "For differentiable functions u(x) and v(x), the product rule gives (u*v)' = u'*v + u*v', and the quotient rule gives (u/v)' = (u'*v - u*v') / v^2 wherever v(x) != 0.",
     "Worked check: Differentiating x^2 * sin(x) yields 2x*sin(x) + x^2*cos(x).",
     "Memory safeguard: Because subtraction is not commutative in the quotient rule, always put `u'*v` first (low d-high minus high d-low over low squared)."),
    ("lk-aca-076", "balancing chemical equations by atom conservation",
     "A balanced equation preserves the exact count of every element on both sides by adjusting stoichiometric coefficients in front of formulas—never changing chemical subscripts.",
     "Example: Balancing Fe + O2 -> Fe2O3 gives 4 Fe + 3 O2 -> 2 Fe2O3 (4 Fe and 6 O atoms on each side).",
     "Strategy tip: Balance elements appearing in only one reactant and one product first, and save pure diatomic elements like O2 or H2 for the final step."),
    ("lk-aca-077", "proving the sum of two odd integers is always even",
     "Let two arbitrary odd integers be 2m + 1 and 2n + 1 for integers m and n. Their sum is (2m + 1) + (2n + 1) = 2m + 2n + 2 = 2(m + n + 1), which is twice an integer and therefore even.",
     "Numeric check: 7 + 13 = 20 = 2(10), matching 2(3 + 6 + 1).",
     "Proof hygiene: Always use two distinct integer variables (m and n) rather than writing 2k+1 twice, which would only prove the sum of an odd integer with itself."),
    ("lk-aca-078", "hash tables, load factor, and collision resolution in CS",
     "A hash table maps keys via a hash function to array buckets for O(1) average lookup; collisions are handled either by separate chaining (linked lists per bucket) or open addressing (probing slots).",
     "Keeping load factor alpha = n/m below ~0.75 by resizing and rehashing to double capacity preserves O(1) amortized insertions.",
     "Worst-case edge: A poor hash function or adversarial colliding keys degrades lookup to O(n), which is why modern languages use randomized SipHash for string keys."),
    ("lk-aca-079", "cellular respiration stages: glycolysis, citric acid cycle, and oxidative phosphorylation",
     "Glycolysis splits glucose into two pyruvate molecules in the cytosol (net 2 ATP); the citric acid cycle oxidizes acetyl-CoA in the mitochondrial matrix generating NADH and FADH2; the electron transport chain builds a proton gradient driving ATP synthase (~30–32 total ATP per glucose).",
     "Oxygen acts as the final electron acceptor at Complex IV, forming water and keeping the entire electron transport chain flowing.",
     "Without oxygen, cells switch to fermentation (lactic acid or ethanol) solely to regenerate NAD+ so glycolysis can keep making 2 ATP per glucose."),
    ("lk-aca-080", "comparing classical liberalism and Keynesian macroeconomics",
     "Classical economics emphasizes self-adjusting wages and prices returning economies to full employment over the long run, whereas Keynes argued that sticky wages and collapsed aggregate demand during recessions warrant countercyclical fiscal or monetary stimulus.",
     "During the 1930s and 2008 downturns, central-bank rate cuts and fiscal stabilizers drew directly on Keynesian demand-management insights.",
     "Modern macroeconomics synthesizes both views—recognizing short-run demand rigidities alongside long-run supply-side productivity limits."),
    ("lk-aca-081", "merge sort versus quicksort complexity and stability",
     "Merge sort splits arrays cleanly in half and merges in guaranteed O(n log n) worst-case time while staying stable, at the cost of O(n) extra buffer space. Quicksort partitions in place with O(n log n) average speed and great cache locality, though bad pivots risk O(n^2) unless randomized.",
     "Python's built-in Timsort builds on merge sort + insertion sort specifically to stay stable and exploit partially sorted real-world runs.",
     "Stability matters whenever sorting multi-column tables (e.g., sorting students by grade after already sorting alphabetically by last name)."),
    ("lk-aca-082", "the Mean Value Theorem in calculus",
     "If f is continuous on closed [a, b] and differentiable on open (a, b), there exists at least one c in (a, b) where instantaneous slope f'(c) equals average slope (f(b) - f(a)) / (b - a).",
     "Everyday picture: If a car drives 120 miles in 2 hours (average 60 mph), its speedometer must have read exactly 60 mph at least once along the trip.",
     "Watch hypotheses: On [-1, 1], f(x) = |x| is continuous but not differentiable at 0, so no point has slope 0 even though f(-1) = f(1)."),
    ("lk-aca-083", "covalent, ionic, and metallic chemical bonding compared",
     "Ionic bonds arise from electrostatic attraction between transferred-electron cations and anions; covalent bonds share valence electron pairs between nonmetals; metallic bonds surround metal cations in a delocalized electron sea.",
     "Table salt (NaCl) forms brittle high-melting ionic crystals, water (H2O) forms polar covalent molecules, and copper conducts electricity via mobile metallic electrons.",
     "Bonding is a continuum governed by electronegativity difference rather than a sharp binary cliff—most heteronuclear covalent bonds have partial polar character."),
    ("lk-aca-084", "the Treaty of Versailles and interwar European instability",
     "Thesis: By pairing harsh territorial and financial reparations on Weimar Germany with an under-enforced League of Nations, the 1919 Treaty of Versailles left unresolved political grievances across interwar Europe.",
     "Key factor: Absence of the United States from the League of Nations weakened collective-security credibility from the outset.",
     "Balanced history note: Historians debate how much interwar collapse stemmed from Versailles clauses versus the 1929 Great Depression and domestic extremist movements."),
    ("lk-aca-085", "linear independence and basis in introductory linear algebra",
     "Vectors v_1, ..., v_k are linearly independent if the only solution to c_1*v_1 + ... + c_k*v_k = 0 is all c_i = 0. A basis is a linearly independent set that spans the entire vector space.",
     "In R^3, {(1,0,0), (0,1,0), (0,0,1)} forms the standard basis, and any 3 linearly independent vectors in R^3 also form a valid basis.",
     "Dimension rule: Every basis of a finite-dimensional vector space contains the exact same number of vectors (its dimension)."),
    ("lk-aca-086", "natural selection versus genetic drift in evolutionary biology",
     "Natural selection systematically increases heritable traits that improve survival and reproduction in a given environment, whereas genetic drift shifts allele frequencies purely by random sampling chance.",
     "Drift acts most dramatically in small isolated island populations (founder effect or bottleneck), sometimes fixing neutral or mildly unfavorable alleles by chance.",
     "Evolution is not a goal-directed ladder toward perfection—selection acts only on existing variation in the current local environment."),
    ("lk-aca-087", "SQL INNER JOIN versus LEFT JOIN for database homework",
     "An INNER JOIN returns only rows that have matching keys in both tables; a LEFT JOIN preserves every row from the left table and fills unmatched right-table columns with NULL.",
     "To find customers who placed zero orders, use a LEFT JOIN from `customers` to `orders` and filter `WHERE orders.id IS NULL`.",
     "Common SQL mistake: Placing a filter on a right-table column inside `WHERE` turns a LEFT JOIN back into an INNER JOIN unless moved into the `ON` clause."),
    ("lk-aca-088", "writing an effective thesis and counterargument in persuasive essays",
     "A strong argumentative essay pairs an arguable, specific thesis with a fair steel-man summary of the strongest opposing view followed by an evidence-backed rebuttal or qualification.",
     "Transitioning with 'Critics rightly note that..., yet empirical data from... shows...' signals intellectual rigor rather than one-sided bias.",
     "Avoid attacking a weak straw-man caricature of the opposite side—readers spot caricatures immediately and trust your main claim less."),
    ("lk-aca-089", "the Central Limit Theorem in probability and statistics",
     "Regardless of the population's original distribution shape (provided finite mean mu and variance sigma^2), the sampling distribution of the sample mean X-bar approaches Normal(mu, sigma^2 / n) as sample size n grows.",
     "Even when rolling a flat uniform six-sided die, averaging 30 rolls produces a smooth bell-shaped histogram centered at 3.5.",
     "Common mix-up: The CLT makes the *sample mean* approximately normal for large n—it does NOT make the raw individual data points normal."),
    ("lk-aca-090", "comparing TCP and UDP transport-layer protocols",
     "TCP establishes a connection via three-way handshake and guarantees ordered, reliable, congestion-controlled byte delivery; UDP sends lightweight connectionless datagrams with minimal latency overhead and no built-in retransmission.",
     "Web browsing, email, and file transfers rely on TCP for exactness, whereas live video calls, online games, and DNS queries favor UDP for low latency.",
     "Modern HTTP/3 runs QUIC over UDP, implementing reliable multiplexed streams and TLS 1.3 in user space to avoid TCP head-of-line blocking."),
    ("lk-aca-091", "unreliable narration in Edgar Allan Poe's 'The Tell-Tale Heart'",
     "Thesis: Poe builds suspense by letting the narrator insist furiously on his own sanity while his obsessive fixation and auditory hallucinations reveal the exact opposite to the reader.",
     "Literary device: Dramatic irony widens the gap between what the narrator believes proves his calm precision and what actually exposes his guilt to the police.",
     "Essay focus: Analyzing diction—short frantic dashes and repeated assertions like 'how calmly I can tell you'—anchors claims straight in the text."),
    ("lk-aca-092", "enzyme catalysis and activation energy in biochemistry",
     "Enzymes are biological protein catalysts that bind substrates in an active site to stabilize the transition state, lowering activation energy E_a and accelerating reaction rates without altering overall thermodynamic delta-G.",
     "Carbonic anhydrase speeds CO2 hydration millions of times per second so red blood cells transport CO2 efficiently.",
     "Important distinction: Enzymes speed up approach to chemical equilibrium in both forward and reverse directions, never shifting the equilibrium constant itself."),
    ("lk-aca-093", "Taylor series approximation around a point in calculus",
     "A smooth function f(x) near x = a is approximated by polynomials matching its derivatives at a: f(a) + f'(a)(x-a) + f''(a)(x-a)^2/2! + ...",
     "For small angles in radians, sin(x) = x - x^3/6 + ..., which justifies the physics small-angle approximation sin(theta) ≈ theta.",
     "Watch radius of convergence: A Taylor series only converges within its interval of convergence (e.g., 1/(1-x) = 1 + x + x^2 + ... only for |x| < 1)."),
    ("lk-aca-094", "Le Chatelier's principle in chemical equilibrium",
     "When a chemical system at equilibrium experiences a change in concentration, pressure, or temperature, the equilibrium shifts in the direction that partially counteracts the imposed disturbance.",
     "In the exothermic Haber process (N2 + 3H2 <-> 2NH3), raising pressure favors the right side (4 gas moles -> 2 gas moles), boosting ammonia yield.",
     "Subtle point: Adding a catalyst speeds up reaching equilibrium equally in both directions without shifting the equilibrium position at all."),
    ("lk-aca-095", "eigenvalues and eigenvectors geometrically in linear algebra",
     "For a square matrix A, a nonzero vector v is an eigenvector with eigenvalue lambda if A*v = lambda*v—meaning the transformation A merely scales v along its own line without rotating it off-axis.",
     "Finding eigenvalues solves the characteristic equation det(A - lambda*I) = 0, then plugs each lambda into (A - lambda*I)v = 0 to get eigenvectors.",
     "Real-world payoff: Principal Component Analysis (PCA) uses eigenvectors of the data covariance matrix to find directions of maximum variance."),
    ("lk-aca-096", "federalism and separation of powers in political science",
     "Separation of powers divides authority horizontally across legislative, executive, and judicial branches with checks and balances, while federalism divides authority vertically between national and regional governments.",
     "In the U.S. system, Congress passes statutes, the President vetoes or executes them, and courts review constitutionality, while states manage local policing and public schools.",
     "Comparative note: Parliamentary democracies fuse executive cabinet leadership inside the legislature while still maintaining independent courts."),
    ("lk-aca-097", "Dijkstra's shortest-path algorithm and non-negative weights",
     "Dijkstra's algorithm maintains a min-priority queue of tentative distances from the source, greedily finalizing the closest unvisited vertex and relaxing its outgoing edges in O((V + E) log V) time.",
     "Road-navigation apps use Dijkstra variants (like A* with distance heuristics) to find fastest driving routes across city intersections.",
     "Critical limitation: Dijkstra fails when negative edge weights exist because a later negative edge could shorten an already finalized vertex—use Bellman-Ford instead."),
    ("lk-aca-098", "osmosis, tonicity, and plant turgor pressure in biology",
     "Osmosis is net water diffusion across a selectively permeable membrane from lower solute concentration (higher water potential) toward higher solute concentration.",
     "In a hypotonic environment, rigid plant cell walls resist bursting and build healthy crisp turgor pressure, whereas animal red blood cells lyse.",
     "In hypertonic saltwater, water exits plant cells so plasma membranes pull away from cell walls (plasmolysis), causing leaves to wilt."),
    ("lk-aca-099", "supply-and-demand shifts versus movements along a curve",
     "A change in the good's own price causes a movement *along* the existing demand or supply curve (change in quantity demanded/supplied), whereas external factors like income, input costs, or technology shift the entire curve.",
     "A frost damaging orange groves shifts the orange-juice supply curve left, raising equilibrium price and moving buyers upward along their unchanged demand curve.",
     "Exam staple: Always check whether the headline changes the good's own price or an underlying determinant before drawing a shift."),
    ("lk-aca-100", "proving De Morgan's laws in discrete math and Boolean logic",
     "De Morgan's laws state that `not (A and B) == (not A) or (not B)` and `not (A or B) == (not A) and (not B)`. Evaluating all four truth-table rows of (A, B) verifies exact logical equivalence.",
     "In programming, rewriting `if not (x > 0 and y > 0):` as `if x <= 0 or y <= 0:` simplifies guard conditions cleanly.",
     "Set-theory mirror: The exact same duality holds for sets: the complement of an intersection equals the union of the complements."),
]


def generate_academic_items(rng: random.Random) -> list[tuple[str, str, str, str, str]]:
    """Return 225 distinct (request_id, prompt, answer, t1_q, t1_a) tuples across 100 request_ids."""
    items = _gen_parametric_academic(rng)

    # Hand-authored 50 request_ids (lk-aca-051..100): 12 get 3 items (36) + 38 get 2 items (76) = 112
    angle_prompts = [
        [
            "Help with my coursework on {subj}: give a clear structured explanation or outline.",
            "For my class assignment on {subj}, walk me through the core argument or steps.",
            "I am studying {subj} for an exam—can you break down the main structure clearly?",
        ],
        [
            "For my assignment on {subj}, give a concrete example or piece of evidence illustrating the main point.",
            "Help me strengthen my coursework on {subj} with a clear worked example or illustration.",
            "Could you provide a specific example to include in my homework on {subj}?",
        ],
        [
            "What key nuance, counterargument, or common mistake should I watch out for in my assignment on {subj}?",
            "To refine my coursework on {subj}, point out an important edge case or misconception.",
            "What subtle pitfall or counterpoint makes a student's work on {subj} stronger?",
        ],
    ]
    for idx, (rid, subj, a0, a1, a2) in enumerate(HAND_ACADEMIC):
        reps = 3 if idx < 12 else 2
        ans_list = [a0, a1, a2]
        t1q = f"What subject area does {subj} belong to in introductory coursework?"
        t1a = f"It is a core topic in introductory college coursework covering {subj}, focusing on clear reasoning and supporting evidence."
        for k in range(reps):
            q_tpl = angle_prompts[k][(idx + k) % len(angle_prompts[k])]
            q = q_tpl.format(subj=subj)
            items.append((rid, q, ans_list[k], t1q, t1a))

    assert len(items) == 225, f"expected 225 academic items, got {len(items)}"
    return items

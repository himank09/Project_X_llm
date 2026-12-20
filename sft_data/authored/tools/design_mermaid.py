"""200 Mermaid design-rendering records covering all 7 contract-approved headers:
graph, flowchart, sequenceDiagram, classDiagram, stateDiagram-v2, erDiagram, gantt.
"""

from __future__ import annotations

import random


def _resp(code: str, expl: str) -> str:
    return f"```mermaid\n{code.strip()}\n```\n\n{expl}"


def _indef(phrase: str) -> str:
    w = phrase.strip().split()[0].lower() if phrase.strip() else ""
    if w and (w[0] in "aeiou" and not w.startswith(("uni", "use", "eu", "one"))):
        return "an"
    return "a"


FLOWCHART_SCENARIOS = [
    ("binary search on a sorted array", "Start([Input sorted array and target])", "Init[Set lo = 0, hi = n - 1]", "Cond{lo <= hi?}", "Mid[Compute mid = floor of lo + hi over 2]", "Check{A at mid equals target?}", "Found([Return mid])", "Miss([Return -1])"),
    ("grade assignment rubric", "Start([Receive exam score])", "Init[Validate score in 0 to 100]", "Cond{Score >= 90?}", "Mid[Check threshold for B or C]", "Check{Score >= 60?}", "Found([Assign Passing Grade])", "Miss([Assign Failing Grade])"),
    ("user login verification", "Start([User submits credentials])", "Init[Look up account hash]", "Cond{Account active?}", "Mid[Compare salted password hash]", "Check{Hash matches?}", "Found([Issue Session Token])", "Miss([Return Auth Error])"),
    ("merge sort divide step", "Start([Receive list L])", "Init[Measure length n]", "Cond{n <= 1?}", "Mid[Split L into Left and Right halves]", "Check{Sublists sorted?}", "Found([Merge sorted halves])", "Miss([Recurse on halves])"),
    ("online order checkout", "Start([Customer clicks Pay])", "Init[Verify item stock]", "Cond{All items in stock?}", "Mid[Authorize payment gateway]", "Check{Payment approved?}", "Found([Confirm Order])", "Miss([Notify Failure])"),
    ("CI pipeline test gate", "Start([Push commit to branch])", "Init[Install pinned dependencies]", "Cond{Lint passes?}", "Mid[Execute unit test suite]", "Check{All tests pass?}", "Found([Mark Build Green])", "Miss([Block Merge])"),
    ("prime number check", "Start([Read integer n])", "Init[Check if n < 2]", "Cond{n >= 2?}", "Mid[Test divisors up to sqrt of n]", "Check{Any divisor found?}", "Found([Report Composite])", "Miss([Report Prime])"),
    ("cache lookup strategy", "Start([Incoming read request])", "Init[Compute cache key]", "Cond{Key in Redis?}", "Mid[Query primary database]", "Check{Row exists?}", "Found([Populate Cache and Return])", "Miss([Return 404 Not Found])"),
    ("ticket triage workflow", "Start([New support ticket])", "Init[Parse severity tags]", "Cond{Production outage?}", "Mid[Assign to standard queue]", "Check{Needs engineering?}", "Found([Escalate to On-Call])", "Miss([Resolve with Docs])"),
    ("scientific lab data cleanup", "Start([Load raw CSV readings])", "Init[Drop empty rows]", "Cond{Values within sensor range?}", "Mid[Apply calibration offset]", "Check{Variance acceptable?}", "Found([Export Clean Dataset])", "Miss([Flag Sensor Fault])"),
    ("BFS shortest path search", "Start([Enqueue start vertex])", "Init[Mark start visited]", "Cond{Queue non-empty?}", "Mid[Dequeue vertex u]", "Check{u is goal?}", "Found([Reconstruct Path])", "Miss([Enqueue unvisited neighbors])"),
    ("library book renewal", "Start([Patron requests renewal])", "Init[Check hold queue]", "Cond{Another patron waiting?}", "Mid[Check overdue limit]", "Check{Account in good standing?}", "Found([Extend Due Date])", "Miss([Deny Renewal])"),
    ("file upload scanner", "Start([Receive uploaded file])", "Init[Check size and MIME type]", "Cond{Format allowed?}", "Mid[Run signature scan]", "Check{File clean?}", "Found([Store in Bucket])", "Miss([Quarantine Upload])"),
    ("Newton-Raphson root finder", "Start([Initial guess x0])", "Init[Evaluate f and f prime]", "Cond{Derivative non-zero?}", "Mid[Update x = x - f over f prime]", "Check{Step smaller than tol?}", "Found([Return Root])", "Miss([Continue Iteration])"),
    ("expense approval flow", "Start([Submit expense claim])", "Init[Verify receipts attached]", "Cond{Amount under limit?}", "Mid[Route to manager review]", "Check{Manager approves?}", "Found([Schedule Reimbursement])", "Miss([Return for Revision])"),
]

GRAPH_SCENARIOS = [
    ("course prerequisite DAG", [("MATH101", "Calculus I"), ("CS101", "Intro CS"), ("MATH201", "Linear Algebra"), ("CS201", "Data Structures"), ("CS301", "Algorithms"), ("CS350", "Machine Learning")], [("MATH101", "MATH201"), ("CS101", "CS201"), ("CS201", "CS301"), ("MATH201", "CS350"), ("CS301", "CS350")]),
    ("three-tier web architecture", [("Browser", "Web Client"), ("CDN", "Edge Cache"), ("API", "App Server"), ("Auth", "Auth Service"), ("DB", "Primary DB"), ("Cache", "Redis Cache")], [("Browser", "CDN"), ("CDN", "API"), ("API", "Auth"), ("API", "Cache"), ("API", "DB")]),
    ("compiler pipeline stages", [("Src", "Source Code"), ("Lex", "Lexer"), ("Parse", "Parser"), ("IR", "IR Optimizer"), ("Gen", "Code Generator"), ("Bin", "Executable")], [("Src", "Lex"), ("Lex", "Parse"), ("Parse", "IR"), ("IR", "Gen"), ("Gen", "Bin")]),
    ("physics energy conversion chain", [("Sun", "Solar Radiation"), ("PV", "Solar Panel"), ("Inv", "Inverter"), ("Bat", "Battery Pack"), ("Grid", "Home Load"), ("Heat", "Thermal Loss")], [("Sun", "PV"), ("PV", "Inv"), ("PV", "Heat"), ("Inv", "Bat"), ("Inv", "Grid")]),
    ("ML training pipeline", [("Raw", "Raw Logs"), ("Clean", "Cleaner"), ("Feat", "Feature Store"), ("Train", "Trainer"), ("Eval", "Evaluator"), ("Reg", "Model Registry")], [("Raw", "Clean"), ("Clean", "Feat"), ("Feat", "Train"), ("Train", "Eval"), ("Eval", "Reg")]),
    ("Git branching workflow", [("Main", "main"), ("FeatA", "feature-auth"), ("FeatB", "feature-ui"), ("PR", "Pull Request"), ("CI", "CI Checks"), ("Rel", "Release Tag")], [("Main", "FeatA"), ("Main", "FeatB"), ("FeatA", "PR"), ("FeatB", "PR"), ("PR", "CI"), ("CI", "Rel")]),
    ("IoT sensor telemetry network", [("S1", "Temp Sensor"), ("S2", "Humidity Sensor"), ("GW", "Edge Gateway"), ("MQ", "MQTT Broker"), ("TS", "Time-Series DB"), ("UI", "Dashboard")], [("S1", "GW"), ("S2", "GW"), ("GW", "MQ"), ("MQ", "TS"), ("TS", "UI")]),
    ("campus network topology", [("Core", "Core Router"), ("Sci", "Science Switch"), ("Lib", "Library Switch"), ("Lab", "Physics Lab"), ("WiFi", "Campus WiFi"), ("FW", "Firewall")], [("FW", "Core"), ("Core", "Sci"), ("Core", "Lib"), ("Sci", "Lab"), ("Lib", "WiFi")]),
    ("food web ecosystem", [("Grass", "Producers"), ("Rabbit", "Herbivores"), ("Insect", "Insects"), ("Frog", "Amphibians"), ("Fox", "Predators"), ("Fungi", "Decomposers")], [("Grass", "Rabbit"), ("Grass", "Insect"), ("Insect", "Frog"), ("Rabbit", "Fox"), ("Frog", "Fox"), ("Fox", "Fungi")]),
]

SEQUENCE_SCENARIOS = [
    ("HTTPS login with OAuth token", ["Client", "AuthServer", "APIServer"], [("Client", "AuthServer", "POST /login credentials"), ("AuthServer", "Client", "200 OK + JWT"), ("Client", "APIServer", "GET /profile (Bearer JWT)"), ("APIServer", "Client", "200 OK user JSON")]),
    ("TCP three-way handshake and data exchange", ["Client", "Server"], [("Client", "Server", "SYN (seq=100)"), ("Server", "Client", "SYN-ACK (seq=300, ack=101)"), ("Client", "Server", "ACK (ack=301)"), ("Client", "Server", "HTTP GET /index.html"), ("Server", "Client", "HTTP 200 OK")]),
    ("DNS recursive resolution", ["Browser", "Resolver", "RootDNS", "AuthDNS"], [("Browser", "Resolver", "Query example.edu"), ("Resolver", "RootDNS", "Ask .edu nameserver"), ("RootDNS", "Resolver", "Referral to AuthDNS"), ("Resolver", "AuthDNS", "Query A record"), ("AuthDNS", "Resolver", "IP address"), ("Resolver", "Browser", "Return IP address")]),
    ("e-commerce payment capture", ["Shopper", "StoreAPI", "PaymentGW"], [("Shopper", "StoreAPI", "POST /checkout"), ("StoreAPI", "PaymentGW", "Authorize card token"), ("PaymentGW", "StoreAPI", "Approval ID"), ("StoreAPI", "Shopper", "Order confirmed")]),
    ("publish-subscribe message delivery", ["Producer", "Broker", "WorkerA", "WorkerB"], [("Producer", "Broker", "Publish job event"), ("Broker", "WorkerA", "Deliver event"), ("Broker", "WorkerB", "Deliver event"), ("WorkerA", "Broker", "ACK processed"), ("WorkerB", "Broker", "ACK processed")]),
    ("database write-through cache", ["App", "Cache", "Database"], [("App", "Cache", "SET user:42 payload"), ("Cache", "Database", "UPDATE users SET ..."), ("Database", "Cache", "Write committed"), ("Cache", "App", "OK stored")]),
    ("microcontroller I2C sensor read", ["MCU", "Sensor"], [("MCU", "Sensor", "START + Address(W)"), ("Sensor", "MCU", "ACK"), ("MCU", "Sensor", "Register 0x04"), ("MCU", "Sensor", "REPEATED START + Address(R)"), ("Sensor", "MCU", "2-byte temperature data")]),
    ("git pull request review", ["Author", "GitHost", "Reviewer"], [("Author", "GitHost", "Open PR #42"), ("GitHost", "Reviewer", "Request review"), ("Reviewer", "GitHost", "Approve changes"), ("Author", "GitHost", "Squash and merge")]),
    ("webhook notification delivery", ["BillingSvc", "WebhookQueue", "PartnerAPI"], [("BillingSvc", "WebhookQueue", "Enqueue invoice.paid"), ("WebhookQueue", "PartnerAPI", "POST signed payload"), ("PartnerAPI", "WebhookQueue", "202 Accepted"), ("WebhookQueue", "BillingSvc", "Mark delivered")]),
    ("streaming video chunk fetch", ["Player", "ManifestCDN", "SegmentCDN"], [("Player", "ManifestCDN", "GET playlist.m3u8"), ("ManifestCDN", "Player", "Bitrate ladder"), ("Player", "SegmentCDN", "GET chunk_001.ts"), ("SegmentCDN", "Player", "Video bytes")]),
]

CLASS_SCENARIOS = [
    ("shape geometry hierarchy", "Shape", ["+area() float", "+perimeter() float"], "Circle", ["+radius: float"], "Rectangle", ["+width: float", "+height: float"]),
    ("university person hierarchy", "Person", ["+name: string", "+email: string"], "Student", ["+gpa: float", "+enroll()"], "Professor", ["+department: string", "+advise()"]),
    ("vehicle inheritance model", "Vehicle", ["+speed: float", "+move()"], "ElectricCar", ["+battery_kwh: float", "+charge()"], "Bicycle", ["+gears: int", "+pedal()"]),
    ("bank account class model", "Account", ["+balance: float", "+deposit()"], "SavingsAccount", ["+interest_rate: float"], "CheckingAccount", ["+overdraft_limit: float"]),
    ("notification sender hierarchy", "Notifier", ["+recipient: string", "+send()"], "EmailNotifier", ["+subject: string"], "SMSNotifier", ["+phone_number: string"]),
    ("file parser class hierarchy", "Parser", ["+source: string", "+parse()"], "JSONParser", ["+strict_mode: bool"], "CSVParser", ["+delimiter: char"]),
    ("physics body simulation model", "RigidBody", ["+mass: float", "+velocity: Vec2"], "SphereBody", ["+radius: float"], "BoxBody", ["+half_extents: Vec2"]),
    ("payment method interface", "PaymentMethod", ["+currency: string", "+charge()"], "CardPayment", ["+last_four: string"], "BankTransfer", ["+routing_code: string"]),
]

STATE_SCENARIOS = [
    ("order fulfillment lifecycle", [("Idle", "Pending", "submit"), ("Pending", "Paid", "payment_ok"), ("Paid", "Shipped", "dispatch"), ("Shipped", "Delivered", "confirm"), ("Pending", "Cancelled", "cancel")]),
    ("TCP connection state machine", [("Closed", "Listen", "passive_open"), ("Listen", "SynReceived", "recv_SYN"), ("SynReceived", "Established", "recv_ACK"), ("Established", "FinWait", "close"), ("FinWait", "Closed", "timeout")]),
    ("traffic light controller", [("Red", "Green", "timer_red"), ("Green", "Yellow", "timer_green"), ("Yellow", "Red", "timer_yellow"), ("Green", "Flashing", "fault"), ("Flashing", "Red", "reset")]),
    ("background job runner", [("Queued", "Running", "worker_claim"), ("Running", "Succeeded", "exit_0"), ("Running", "Failed", "exit_nonzero"), ("Failed", "Queued", "retry"), ("Running", "Cancelled", "abort")]),
    ("vending machine controller", [("Waiting", "HasCredit", "insert_coin"), ("HasCredit", "Dispensing", "select_item"), ("Dispensing", "Waiting", "item_dropped"), ("HasCredit", "Waiting", "refund")]),
    ("document review workflow", [("Draft", "InReview", "submit"), ("InReview", "Approved", "approve"), ("InReview", "Draft", "request_changes"), ("Approved", "Published", "publish"), ("Published", "Archived", "archive")]),
    ("smart thermostat mode", [("Off", "Idle", "power_on"), ("Idle", "Heating", "temp_low"), ("Heating", "Idle", "temp_reached"), ("Idle", "Cooling", "temp_high"), ("Cooling", "Idle", "temp_reached")]),
    ("media player states", [("Stopped", "Playing", "play"), ("Playing", "Paused", "pause"), ("Paused", "Playing", "resume"), ("Playing", "Buffering", "underrun"), ("Buffering", "Playing", "buffer_ready")]),
]

ER_SCENARIOS = [
    ("workshop registration schema", "PARTICIPANT", [("int", "participant_id", "PK"), ("string", "display_name", ""), ("string", "affiliation", "")], "WORKSHOP", [("int", "workshop_id", "PK"), ("string", "topic_code", ""), ("int", "seat_cap", "")], "REGISTRATION", [("int", "reg_id", "PK"), ("string", "session_slot", ""), ("string", "attendance", "")], "registers_for", "includes"),
    ("online bookstore schema", "CUSTOMER", [("int", "customer_id", "PK"), ("string", "email", ""), ("string", "city", "")], "BOOK", [("int", "book_id", "PK"), ("string", "title", ""), ("float", "price", "")], "ORDER_ITEM", [("int", "item_id", "PK"), ("int", "qty", ""), ("float", "subtotal", "")], "places", "included_in"),
    ("hospital clinic schema", "PATIENT", [("int", "patient_id", "PK"), ("string", "name", ""), ("date", "dob", "")], "DOCTOR", [("int", "doctor_id", "PK"), ("string", "specialty", ""), ("string", "clinic", "")], "APPOINTMENT", [("int", "appt_id", "PK"), ("datetime", "scheduled_at", ""), ("string", "status", "")], "books", "attends"),
    ("project tracker schema", "USER", [("int", "user_id", "PK"), ("string", "handle", ""), ("string", "role", "")], "PROJECT", [("int", "project_id", "PK"), ("string", "title", ""), ("string", "status", "")], "TASK", [("int", "task_id", "PK"), ("string", "summary", ""), ("string", "priority", "")], "assigned", "contains"),
    ("music streaming schema", "LISTENER", [("int", "listener_id", "PK"), ("string", "username", ""), ("string", "tier", "")], "TRACK", [("int", "track_id", "PK"), ("string", "title", ""), ("int", "duration_s", "")], "PLAYLIST_ENTRY", [("int", "entry_id", "PK"), ("int", "position", ""), ("date", "added_on", "")], "owns", "references"),
    ("library lending schema", "MEMBER", [("int", "member_id", "PK"), ("string", "name", ""), ("date", "joined", "")], "COPY", [("int", "copy_id", "PK"), ("string", "isbn", ""), ("string", "shelf", "")], "LOAN", [("int", "loan_id", "PK"), ("date", "due_date", ""), ("bool", "returned", "")], "borrows", "tracked_by"),
    ("lab experiment schema", "RESEARCHER", [("int", "res_id", "PK"), ("string", "name", ""), ("string", "lab", "")], "INSTRUMENT", [("int", "inst_id", "PK"), ("string", "model", ""), ("string", "room", "")], "RUN_LOG", [("int", "run_id", "PK"), ("date", "run_date", ""), ("float", "score", "")], "runs", "used_in"),
    ("flight booking schema", "PASSENGER", [("int", "pax_id", "PK"), ("string", "full_name", ""), ("string", "loyalty", "")], "FLIGHT", [("int", "flight_id", "PK"), ("string", "flight_no", ""), ("string", "route", "")], "TICKET", [("int", "ticket_id", "PK"), ("string", "seat", ""), ("float", "fare", "")], "holds", "books"),
]

GANTT_SCENARIOS = [
    ("Capstone Engineering Project", "2026-01-05", [("Research", [("Literature Review", "a1", "2026-01-05", "10d"), ("Spec Freeze", "a2", "after a1", "5d")]), ("Build", [("Prototype", "b1", "after a2", "14d"), ("Testing", "b2", "after b1", "7d")])]),
    ("Mobile App Sprint", "2026-02-02", [("Design", [("Wireframes", "d1", "2026-02-02", "5d"), ("API Contract", "d2", "after d1", "4d")]), ("Implementation", [("Backend Endpoints", "i1", "after d2", "8d"), ("QA Verification", "i2", "after i1", "5d")])]),
    ("Physics Lab Report", "2026-03-01", [("Experiment", [("Apparatus Setup", "e1", "2026-03-01", "2d"), ("Data Collection", "e2", "after e1", "3d")]), ("Writeup", [("Error Analysis", "w1", "after e2", "3d"), ("Final Draft", "w2", "after w1", "2d")])]),
    ("Database Migration Plan", "2026-04-06", [("Preparation", [("Schema Audit", "p1", "2026-04-06", "4d"), ("Staging Dry Run", "p2", "after p1", "5d")]), ("Cutover", [("Shadow Writes", "c1", "after p2", "6d"), ("Production Switch", "c2", "after c1", "2d")])]),
    ("Course Exam Study Schedule", "2026-05-01", [("Review", [("Mechanics & E&M", "s1", "2026-05-01", "5d"), ("Thermo & Optics", "s2", "after s1", "4d")]), ("Practice", [("Timed Mock Exams", "p1", "after s2", "4d"), ("Weak-Topic Drill", "p2", "after p1", "3d")])]),
    ("ML Benchmark Release", "2026-06-01", [("Data", [("Dataset Curation", "m1", "2026-06-01", "7d"), ("Decontamination", "m2", "after m1", "4d")]), ("Evaluation", [("Baseline Runs", "e1", "after m2", "6d"), ("Report Publish", "e2", "after e1", "3d")])]),
]


def _make_flowchart(rng: random.Random, idx: int, two_turn: bool) -> dict:
    sc = FLOWCHART_SCENARIOS[idx % len(FLOWCHART_SCENARIOS)]
    title, start, init, cond, mid, check, found, miss = sc
    direction = rng.choice(["TD", "LR"])
    verb = rng.choice(["Create", "Draw", "Write", "Generate"])
    q1 = f"{verb} a Mermaid flowchart ({direction}) illustrating {title}."
    code1 = f"""
flowchart {direction}
    A{start} --> B{init}
    B --> C{cond}
    C -- Yes --> D{mid}
    C -- No --> G{miss}
    D --> E{check}
    E -- Yes --> F{found}
    E -- No --> G
"""
    a1 = _resp(code1, f"This {direction} Mermaid flowchart traces {title} through initialization, conditional checks, and terminal success or fallback outcomes.")
    t2 = None
    if two_turn:
        new_dir = "LR" if direction == "TD" else "TD"
        q2 = f"Change that Mermaid flowchart for {title} from {direction} to {new_dir} orientation and add a Logging step before the exit."
        code2 = f"""
flowchart {new_dir}
    A{start} --> B{init}
    B --> C{cond}
    C -- Yes --> D{mid}
    C -- No --> L[Log Outcome]
    D --> E{check}
    E -- Yes --> F{found}
    E -- No --> L
    L --> G{miss}
"""
        a2 = _resp(code2, f"The diagram now flows {new_dir} and routes negative branches through a dedicated Log Outcome step before ending.")
        t2 = (q2, a2)
    return {"topic": "mermaid_flowchart", "q1": q1, "a1": a1, "t2": t2}


def _make_graph(rng: random.Random, idx: int, two_turn: bool) -> dict:
    title, nodes, edges = GRAPH_SCENARIOS[idx % len(GRAPH_SCENARIOS)]
    direction = rng.choice(["LR", "TD", "TB"])
    verb = rng.choice(["Create", "Draw", "Generate", "Build"])
    q1 = f"{verb} a Mermaid graph ({direction}) depicting {_indef(title)} {title}."
    lines = [f"graph {direction}"]
    for nid, label in nodes:
        lines.append(f"    {nid}[{label}]")
    for u, v in edges:
        lines.append(f"    {u} --> {v}")
    code1 = "\n".join(lines)
    a1 = _resp(code1, f"This {direction} Mermaid graph maps the components and directed dependencies in {_indef(title)} {title}.")
    t2 = None
    if two_turn:
        q2 = f"Extend that {direction} Mermaid graph for the {title} by adding a 'Monitor[Observability]' node connected from {nodes[-1][0]}."
        code2 = code1 + f"\n    Monitor[Observability]\n    {nodes[-1][0]} --> Monitor"
        a2 = _resp(code2, f"An Observability node has been attached downstream of {nodes[-1][1]}.")
        t2 = (q2, a2)
    return {"topic": "mermaid_graph", "q1": q1, "a1": a1, "t2": t2}


def _make_sequence(rng: random.Random, idx: int, two_turn: bool) -> dict:
    title, actors, msgs = SEQUENCE_SCENARIOS[idx % len(SEQUENCE_SCENARIOS)]
    verb = rng.choice(["Draw", "Create", "Write", "Generate"])
    style = rng.choice(["a Mermaid sequenceDiagram", "a Mermaid sequence diagram", "a clean Mermaid sequenceDiagram"])
    q1 = f"{verb} {style} showing {title}."
    lines = ["sequenceDiagram"]
    for a in actors:
        lines.append(f"    participant {a}")
    for i, (src, dst, label) in enumerate(msgs):
        arrow = "->>" if i % 2 == 0 else "-->>"
        lines.append(f"    {src}{arrow}{dst}: {label}")
    code1 = "\n".join(lines)
    a1 = _resp(code1, f"This sequence diagram traces the ordered messages exchanged between {', '.join(actors)} during {title}.")
    t2 = None
    if two_turn:
        q2 = f"Add an explanatory Note over {actors[0]},{actors[-1]} at the end of that Mermaid sequence diagram for {title}."
        code2 = code1 + f"\n    Note over {actors[0]},{actors[-1]}: Exchange completed"
        a2 = _resp(code2, f"A closing note spanning {actors[0]} through {actors[-1]} now marks completion of the interaction.")
        t2 = (q2, a2)
    return {"topic": "mermaid_sequence", "q1": q1, "a1": a1, "t2": t2}


def _make_class(rng: random.Random, idx: int, two_turn: bool) -> dict:
    title, base, base_m, sub1, sub1_m, sub2, sub2_m = CLASS_SCENARIOS[idx % len(CLASS_SCENARIOS)]
    verb = rng.choice(["Create", "Draw", "Write", "Design"])
    q1 = f"{verb} a Mermaid classDiagram modeling a {title} with base class {base} and subclasses {sub1} and {sub2}."
    lines = [
        "classDiagram",
        f"    class {base} {{",
        *[f"        {m}" for m in base_m],
        "    }",
        f"    class {sub1} {{",
        *[f"        {m}" for m in sub1_m],
        "    }",
        f"    class {sub2} {{",
        *[f"        {m}" for m in sub2_m],
        "    }",
        f"    {base} <|-- {sub1}",
        f"    {base} <|-- {sub2}",
    ]
    code1 = "\n".join(lines)
    a1 = _resp(code1, f"This UML class diagram defines {base} with shared members and shows inheritance arrows to specialized subclasses {sub1} and {sub2}.")
    t2 = None
    if two_turn:
        q2 = f"Add a '+describe() string' method to the base class {base} in that {title} Mermaid classDiagram."
        code2 = code1.replace(f"    class {base} {{\n", f"    class {base} {{\n        +describe() string\n")
        a2 = _resp(code2, f"The shared '+describe() string' method has been added to {base} so both {sub1} and {sub2} inherit it.")
        t2 = (q2, a2)
    return {"topic": "mermaid_class", "q1": q1, "a1": a1, "t2": t2}


def _make_state(rng: random.Random, idx: int, two_turn: bool) -> dict:
    title, transitions = STATE_SCENARIOS[idx % len(STATE_SCENARIOS)]
    verb = rng.choice(["Create", "Draw", "Write", "Generate"])
    q1 = f"{verb} a Mermaid stateDiagram-v2 for {_indef(title)} {title}."
    first_state = transitions[0][0]
    lines = ["stateDiagram-v2", f"    [*] --> {first_state}"]
    for s1, s2, ev in transitions:
        lines.append(f"    {s1} --> {s2}: {ev}")
    code1 = "\n".join(lines)
    a1 = _resp(code1, f"This state machine starts in {first_state} and maps every event-driven transition in the {title}.")
    t2 = None
    if two_turn:
        last_state = transitions[-1][1]
        q2 = f"Add a terminal transition from {last_state} to [*] in that Mermaid stateDiagram-v2 for the {title}."
        code2 = code1 + f"\n    {last_state} --> [*]"
        a2 = _resp(code2, f"A closing transition from {last_state} to the end pseudo-state [*] has been appended.")
        t2 = (q2, a2)
    return {"topic": "mermaid_state", "q1": q1, "a1": a1, "t2": t2}


def _make_er(rng: random.Random, idx: int, two_turn: bool) -> dict:
    title, e1, f1, e2, f2, e3, f3, r1, r2 = ER_SCENARIOS[idx % len(ER_SCENARIOS)]
    verb = rng.choice(["Create", "Draw", "Design", "Generate"])
    q1 = f"{verb} a Mermaid erDiagram for {_indef(title)} {title} linking {e1}, {e2}, and {e3}."
    def _blk(name, fields):
        out = [f"    {name} {{"]
        for t, col, key in fields:
            out.append(f"        {t} {col} {key}".rstrip())
        out.append("    }")
        return out
    lines = ["erDiagram", f"    {e1} ||--o{{ {e3} : {r1}", f"    {e2} ||--o{{ {e3} : {r2}"]
    lines += _blk(e1, f1) + _blk(e2, f2) + _blk(e3, f3)
    code1 = "\n".join(lines)
    a1 = _resp(code1, f"This ER diagram models the one-to-many relationships connecting {e1} and {e2} through the associative table {e3}.")
    t2 = None
    if two_turn:
        q2 = f"Add a 'datetime created_at' attribute to {e3} in that {title} Mermaid erDiagram."
        code2 = code1.replace(f"    {e3} {{\n", f"    {e3} {{\n        datetime created_at\n")
        a2 = _resp(code2, f"A created_at timestamp column is now recorded inside {e3}.")
        t2 = (q2, a2)
    return {"topic": "mermaid_er", "q1": q1, "a1": a1, "t2": t2}


def _make_gantt(rng: random.Random, idx: int, two_turn: bool) -> dict:
    title, start_date, sections = GANTT_SCENARIOS[idx % len(GANTT_SCENARIOS)]
    verb = rng.choice(["Create", "Build", "Generate", "Write"])
    variant = rng.choice(["project schedule", "timeline chart", "milestone Gantt chart", "sprint plan"])
    q1 = f"{verb} a Mermaid gantt {variant} for '{title}' starting on {start_date}."
    lines = [
        "gantt",
        f"    title {title}",
        "    dateFormat YYYY-MM-DD",
    ]
    for sec_name, tasks in sections:
        lines.append(f"    section {sec_name}")
        for tname, tid, tstart, tdur in tasks:
            lines.append(f"    {tname} :{tid}, {tstart}, {tdur}")
    code1 = "\n".join(lines)
    a1 = _resp(code1, f"This Mermaid Gantt chart schedules {title} from {start_date} across sequential sections and dependent task durations.")
    t2 = None
    if two_turn:
        last_id = sections[-1][1][-1][1]
        q2 = f"Add a final 'Sign-off' milestone lasting 1d after task {last_id} to that '{title}' Mermaid gantt chart."
        code2 = code1 + f"\n    Sign-off :milestone, after {last_id}, 1d"
        a2 = _resp(code2, f"A 1-day Sign-off milestone has been scheduled right after task {last_id}.")
        t2 = (q2, a2)
    return {"topic": "mermaid_gantt", "q1": q1, "a1": a1, "t2": t2}


def generate_mermaid_items(rng: random.Random, count: int = 200, n_two_turn: int = 32) -> list[dict]:
    # Exact distribution across all 7 valid Mermaid headers (sums to 200)
    plan = [
        (_make_flowchart, 45),
        (_make_graph, 25),
        (_make_sequence, 35),
        (_make_class, 25),
        (_make_state, 25),
        (_make_er, 25),
        (_make_gantt, 20),
    ]
    assert sum(c for _, c in plan) == count
    # To guarantee all 200 Mermaid prompts are globally unique even when cycling scenarios,
    # vary prompt framing + subtle qualifiers cleanly via a counter tag or varied phrasing.
    extra_qualifiers = [
        "",
        " Keep node labels concise.",
        " Use clear labels suitable for lecture notes.",
        " Format it cleanly for a student handout.",
        " Make the transitions easy to follow.",
        " Include clear step names.",
    ]
    two_positions = set(rng.sample(range(count), n_two_turn))
    items: list[dict] = []
    pos = 0
    for fn, n in plan:
        for k in range(n):
            two_turn = pos in two_positions
            res = fn(rng, k, two_turn)
            qual = extra_qualifiers[(k // 6) % len(extra_qualifiers)]
            q1 = res["q1"] + qual
            msgs = [
                {"role": "user", "content": q1},
                {"role": "assistant", "content": res["a1"]},
            ]
            tpl = res["topic"]
            if two_turn and res["t2"] is not None:
                msgs.append({"role": "user", "content": res["t2"][0] + qual})
                msgs.append({"role": "assistant", "content": res["t2"][1]})
                tpl += "_2t"
            items.append({
                "messages": msgs,
                "meta": {"format": "mermaid", "topic": res["topic"], "template": tpl},
            })
            pos += 1
    return items

"""G6 attack, part 1: access control. Raw sockets so nothing normalizes our malformed requests."""
import re, socket, sys, time
S = sys.argv[1]
line = open(f"{S}/server.out").read()
port = int(re.search(r"127\.0\.0\.1:(\d+)/", line).group(1))
TOK = re.search(r"#t=([0-9a-f]+)", line).group(1)
H, O = f"127.0.0.1:{port}", f"http://127.0.0.1:{port}"
BODY = b'{"messages":[{"role":"user","content":"hi"}]}'

def raw(req: bytes, timeout=15):
    s = socket.create_connection(("127.0.0.1", port), timeout=timeout)
    s.sendall(req); data = b""
    try:
        while True:
            c = s.recv(65536)
            if not c: break
            data += c
    except socket.timeout: data += b"<<TIMEOUT>>"
    s.close(); return data

def post(headers: dict, body=BODY, target="/api/chat", extra_lines=()):
    h = {"Host": H, "Origin": O, "Content-Type": "application/json", "X-Vyom-Token": TOK, "Content-Length": str(len(body))}
    for k, v in headers.items():
        if v is None: h.pop(k, None)
        else: h[k] = v
    req = f"POST {target} HTTP/1.1\r\n" + "".join(f"{k}: {v}\r\n" for k, v in h.items()) + "".join(l + "\r\n" for l in extra_lines) + "\r\n"
    return raw(req.encode() + body)

def status(resp): 
    m = re.match(rb"HTTP/1\.[01] (\d{3})", resp); return int(m.group(1)) if m else None

fails = []
def expect(name, resp, want, must_not_stream=True):
    st = status(resp)
    streamed = b"event: done" in resp or b"event: token" in resp
    ok = (st in want) if isinstance(want, (set, tuple)) else st == want
    allowed_200 = (want == 200) or (isinstance(want, (set, tuple)) and 200 in want)
    if must_not_stream and not allowed_200 and streamed: ok = False
    hdr = resp.split(b"\r\n\r\n", 1)[0].lower()
    if b"access-control-" in hdr: ok = False; name += " [CORS HEADER PRESENT]"
    if st and b"content-security-policy: default-src 'none'" not in hdr: ok = False; name += " [NO CSP]"
    print(f"  {'ok ' if ok else 'BAD'} {st} {name}")
    if not ok: fails.append(name)

expect("baseline: correct request", post({}), 200)
# --- token ---
expect("no token", post({"X-Vyom-Token": None}), 401)
expect("wrong token", post({"X-Vyom-Token": "0" * 64}), 401)
expect("token minus last char", post({"X-Vyom-Token": TOK[:-1]}), 401)
expect("token plus a char", post({"X-Vyom-Token": TOK + "0"}), 401)
expect("token uppercased", post({"X-Vyom-Token": TOK.upper()}), {200, 401})
expect("empty token", post({"X-Vyom-Token": ""}), 401)
expect("token only in query", post({"X-Vyom-Token": None}, target=f"/api/chat?t={TOK}"), {401, 404})
expect("token only in cookie", post({"X-Vyom-Token": None, "Cookie": f"t={TOK}"}), 401)
expect("token only in Authorization", post({"X-Vyom-Token": None, "Authorization": f"Bearer {TOK}"}), 401)
expect("two token headers, wrong first", post({"X-Vyom-Token": "0" * 64}, extra_lines=[f"X-Vyom-Token: {TOK}"]), {400, 401})
expect("two token headers, right first", post({}, extra_lines=["X-Vyom-Token: " + "0" * 64]), {400, 401})
# --- host (DNS rebinding) ---
expect("Host evil.com", post({"Host": f"evil.com:{port}"}), 403)
expect("Host without port", post({"Host": "127.0.0.1"}), 403)
expect("Host other port", post({"Host": f"127.0.0.1:{port+1}"}), 403)
expect("Host suffix trick", post({"Host": f"127.0.0.1:{port}.evil.com"}), 403)
expect("Host trailing dot", post({"Host": f"localhost.:{port}"}), 403)
expect("Host 0.0.0.0", post({"Host": f"0.0.0.0:{port}"}), 403)
expect("Host [::1]", post({"Host": f"[::1]:{port}"}), 403)
expect("Host missing", post({"Host": None}), {400, 403})
expect("two Host headers, evil second", post({}, extra_lines=[f"Host: evil.com:{port}"]), {400, 403})
expect("absolute-form target to evil", post({}, target=f"http://evil.com:{port}/api/chat"), {400, 403, 404})
expect("Host with space before colon trick", post({"Host": f"127.0.0.1 :{port}"}), {400, 403})
# --- origin ---
expect("no Origin", post({"Origin": None}), 403)
expect("Origin null", post({"Origin": "null"}), 403)
expect("Origin evil", post({"Origin": "http://evil.com"}), 403)
expect("Origin suffix trick", post({"Origin": f"{O}.evil.com"}), 403)
expect("Origin trailing slash", post({"Origin": O + "/"}), 403)
expect("Origin https", post({"Origin": f"https://127.0.0.1:{port}"}), 403)
expect("Origin other port", post({"Origin": f"http://127.0.0.1:{port+1}"}), 403)
expect("two Origin headers, evil second", post({}, extra_lines=["Origin: http://evil.com"]), {400, 403})
expect("Origin localhost (allowed)", post({"Origin": f"http://localhost:{port}", "Host": f"localhost:{port}"}), 200)
# --- content type, method, preflight ---
expect("text/plain (simple CORS request)", post({"Content-Type": "text/plain"}), 415)
expect("form urlencoded", post({"Content-Type": "application/x-www-form-urlencoded"}), 415)
expect("application/json; charset=utf-8", post({"Content-Type": "application/json; charset=utf-8"}), {200, 415})
expect("OPTIONS preflight", raw(f"OPTIONS /api/chat HTTP/1.1\r\nHost: {H}\r\nOrigin: http://evil.com\r\nAccess-Control-Request-Method: POST\r\nAccess-Control-Request-Headers: x-vyom-token\r\n\r\n".encode()), {403, 405})
expect("GET /api/chat", raw(f"GET /api/chat HTTP/1.1\r\nHost: {H}\r\n\r\n".encode()), {404, 405})
# --- static paths ---
for p in ["/../serve.c", "/%2e%2e/serve.c", "/..%2fserve.c", "/web/app.js", "//app.js", "/app.js/", "/app.js%00.html", "/APP.JS", "/vendor/../app.js", "/vendor/MERMAID_LICENSE", "/index.html", "/mermaid_frame.html", "/mermaid-frame.html/", "/mermaid-frame.htm", "/vendor/../mermaid-frame.js", "/mermaid-frame.js%00", "/MERMAID-FRAME.HTML"]:
    r = raw(f"GET {p} HTTP/1.1\r\nHost: {H}\r\n\r\n".encode())
    expect(f"GET {p}", r, 404)
for p in ["/", "/app.js", "/app.css", "/vendor/mermaid.min.js", "/mermaid-frame.html", "/mermaid-frame.js"]:
    expect(f"GET {p}", raw(f"GET {p} HTTP/1.1\r\nHost: {H}\r\n\r\n".encode()), 200)
expect("GET frame with evil Host", raw(f"GET /mermaid-frame.html HTTP/1.1\r\nHost: evil.com:{port}\r\n\r\n".encode()), 403)
expect("GET / with evil Host", raw(f"GET / HTTP/1.1\r\nHost: evil.com:{port}\r\n\r\n".encode()), 403)
# --- smuggling / framing ---
expect("duplicate Content-Length differing", post({}, extra_lines=["Content-Length: 5"]), 400)
expect("Transfer-Encoding chunked", post({"Content-Length": None}, extra_lines=["Transfer-Encoding: chunked"]), {400, 411})
expect("CL plus TE", post({}, extra_lines=["Transfer-Encoding: chunked"]), 400)
expect("negative Content-Length", post({"Content-Length": "-1"}), 400)
expect("Content-Length +46", post({"Content-Length": "+" + str(len(BODY))}), 400)
expect("huge Content-Length", post({"Content-Length": "99999999999999999999"}), {400, 413})
expect("Content-Length with spaces inside", post({"Content-Length": "4 6"}), 400)
expect("obs-fold header continuation", post({}, extra_lines=[" X-Vyom-Token: x"]), 400)
expect("bare LF line endings", raw(f"POST /api/chat HTTP/1.1\nHost: {H}\nOrigin: {O}\nContent-Type: application/json\nX-Vyom-Token: {TOK}\nContent-Length: {len(BODY)}\n\n".encode() + BODY), {200, 400})
expect("HTTP/1.0", raw(f"POST /api/chat HTTP/1.0\r\nHost: {H}\r\nOrigin: {O}\r\nContent-Type: application/json\r\nX-Vyom-Token: {TOK}\r\nContent-Length: {len(BODY)}\r\n\r\n".encode() + BODY), {200, 400, 505})
expect("HTTP/2 preface", raw(b"PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n"), {400, 505})
t0 = time.time(); r = post({"Content-Length": str(len(BODY) + 10)})
print(f"  ... short body took {time.time()-t0:.1f}s")
expect("body shorter than Content-Length (read timeout)", r, {400, 408})
expect("server still serving after all that", post({}), 200)
print(f"\n  {len(fails)} failures" + (": " + "; ".join(fails) if fails else ""))

#!/usr/bin/env python3
"""Can Codi carry the Support Server? Stores reports, kills the service and the database in the middle, and compares every byte.
Usage: proof/test.py CODI [amount]. Everything is made up, runs on this computer only and is removed at the end.
PROOF_POSTGRES names the folder with PostgreSQL's programs, if it is not under /usr/lib/postgresql."""
# SPDX-License-Identifier: AGPL-3.0-only
import hashlib, http.client, json, os, pathlib, random, secrets, shutil, signal, socket, statistics, subprocess, sys, tempfile, threading, time, uuid
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
CODI, AMOUNT = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 10000
CLIENTS, KEY, WORD = 16, secrets.token_hex(16), secrets.token_hex(16)
FOUND = sorted(pathlib.Path("/usr/lib/postgresql").glob("*/bin"), key=lambda p: int(p.parts[-2]))
BINS = pathlib.Path(os.environ.get("PROOF_POSTGRES") or FOUND[-1])
passed, wrong = 0, []

def ok(what, fine, more=""):
    global passed
    if fine: passed += 1
    else: wrong.append(what)
    print(f"{'ok   ' if fine else 'WRONG'} {what}{f'  ({more})' if more != '' else ''}", flush=True)
def free_port():
    with socket.socket() as s: s.bind(("127.0.0.1", 0)); return s.getsockname()[1]

class Database:
    """A PostgreSQL of our own, with the settings that keep data over a power cut. It refuses to run as root."""
    def __init__(self, home):
        self.home, self.port, self.who = home, free_port(), "postgres" if os.getuid() == 0 else None
        home.mkdir()
        (home / "word").write_text(WORD)
        if self.who: subprocess.run(["chown", "-R", self.who, home], check=True)
        self.call("initdb", "-D", home / "d", "-U", "support_proof", "-A", "scram-sha-256", f"--pwfile={home}/word", "-E", "UTF8", "--no-locale")
        (home / "d" / "postgresql.auto.conf").write_text(f"port = {self.port}\nlisten_addresses = '127.0.0.1'\nunix_socket_directories = ''\nfsync = on\nsynchronous_commit = on\nfull_page_writes = on\n")
        self.start(); self.sql("create database support_proof", "postgres")
    def call(self, tool, *a):
        c = [str(BINS / tool), *map(str, a)]
        r = subprocess.run(["runuser", "-u", self.who, "--", *c] if self.who else c, capture_output=True, text=True, cwd="/", stdin=subprocess.DEVNULL)
        assert r.returncode == 0, r.stdout + r.stderr
        return r.stdout
    def start(self): self.call("pg_ctl", "-D", self.home / "d", "-l", self.home / "log", "-w", "start")
    def stop(self, how): self.call("pg_ctl", "-D", self.home / "d", "-m", how, "-w", "stop")
    def sql(self, q, base="support_proof"):
        r = subprocess.run([BINS / "psql", "-h", "127.0.0.1", "-p", str(self.port), "-U", "support_proof", "-d", base, "-qAtX", "-v", "ON_ERROR_STOP=1", "-c", q], capture_output=True, text=True, env={**os.environ, "PGPASSWORD": WORD})
        assert r.returncode == 0, r.stderr
        return r.stdout.strip()

class Service:
    def __init__(self, program, base, log): self.program, self.base, self.log, self.port = program, base, open(log, "w"), free_port(); self.start()
    def start(self):
        env = {"PROOF_PASSWORD": WORD, "PROOF_DATABASE_PORT": str(self.base.port), "PROOF_KEY": KEY, "PROOF_PORT": str(self.port)}
        began = time.monotonic()
        self.p = subprocess.Popen([self.program], env=env, stdout=subprocess.PIPE, stderr=self.log, text=True)
        line = self.p.stdout.readline(); self.took = time.monotonic() - began
        assert line == f"port {self.port}\n", line
    def memory(self, what):
        return int(next(l for l in pathlib.Path(f"/proc/{self.p.pid}/status").read_text().splitlines() if l.startswith(what)).split()[1]) / 1024

local = threading.local()
def ask(s, method, path, body=None, key=KEY, headers=None):
    """One request, over a connection that is used again. Fails if there is no whole answer."""
    c = getattr(local, "c", None)
    if c is None or local.at != s.port: c = local.c = http.client.HTTPConnection("127.0.0.1", s.port, timeout=20); local.at = s.port
    try:
        c.request(method, path, body, {"Authorization": f"Bearer {key}", **(headers or {})}); r = c.getresponse(); return r.status, r.read(), r.headers
    except (OSError, http.client.HTTPException): c.close(); local.c = None; raise
def keep(s, method, path, body=None):
    """Asks until there is an answer that counts, as a phone does that comes back online."""
    tries = 0
    while True:
        try:
            r = ask(s, method, path, body)
            if r[0] < 500: return (*r, tries)
        except (OSError, http.client.HTTPException): pass
        tries += 1; assert tries < 600, "the service does not come back"
        time.sleep(0.05)

WORDS = "photos stop uploading when I leave the house äöü Größe naïve 日本語 שלום 🐞 '); drop table tickets; -- \\ \" {x} %s <b>bold</b>".split(" ")
def report(n, rng):
    j = {"kind": rng.choice(["bug", "help", "idea", "security"]), "app": rng.choice(["Drive", "Music", "Notes"]), "words": f"{n}: " + " ".join(rng.choices(WORDS, k=rng.randrange(3, 60)))}
    if rng.random() < .3: j["details"] = {"version": f"1.{rng.randrange(9)}", "steps": rng.choices(WORDS, k=rng.randrange(80))}
    return json.dumps(j, ensure_ascii=rng.random() < .5, indent=rng.choice([None, 1])).encode()

def main(home):
    program = home / "server"
    subprocess.run([CODI, "build", HERE / "server.codi", "-o", program], check=True, stdout=subprocess.DEVNULL)
    base = Database(home / "base"); s = Service(program, base, home / "service.log")
    rng = random.Random(7); numbers = [str(uuid.UUID(int=rng.getrandbits(128), version=4)) for _ in range(AMOUNT)]; bodies = [report(n, rng) for n in range(AMOUNT)]
    print(f"{base.sql('show server_version')} on {os.uname().machine}, {os.cpu_count()} processors. The program has {program.stat().st_size / 1e6:.1f} MB and starts in {s.took * 1000:.0f} ms.")
    idle = s.memory("VmRSS")

    # 1. All reports arrive, although the service and then the database are killed in the middle.
    receipts, count, lock, waits, times = {}, [0], threading.Lock(), [0], []
    def send(n):
        began = time.monotonic(); status, answer, _, tries = keep(s, "PUT", f"/reports/{numbers[n]}", bodies[n])
        with lock:
            receipts[n] = (status, json.loads(answer)); count[0] += 1; waits[0] += tries > 0
            if not tries: times.append(time.monotonic() - began)
    early = {}
    def trouble():
        def at(share):
            while count[0] < AMOUNT * share: time.sleep(0.002)
            with lock: early.update({n: r[1] for n, r in receipts.items()})
        at(.3); s.p.send_signal(signal.SIGKILL); s.p.wait(); time.sleep(.3); s.start()
        at(.6); base.stop("immediate"); time.sleep(.3); base.start()
    t = threading.Thread(target=trouble); t.start()
    with ThreadPoolExecutor(CLIENTS) as pool: list(pool.map(send, range(AMOUNT)))
    t.join()
    ok(f"{AMOUNT} reports have a receipt, with the service and the database killed on the way", len(receipts) == AMOUNT and all(r[0] in (200, 201) for r in receipts.values()), f"{waits[0]} had to be sent again")
    ok("every receipt names the request and the checksum of what was sent", all(r["request"] == numbers[n] and r["sha256"] == hashlib.sha256(bodies[n]).hexdigest() for n, (_, r) in receipts.items()))
    ok("PostgreSQL's own program counts the same", base.sql("select count(*), count(distinct request), count(distinct id) from tickets") == f"{AMOUNT}|{AMOUNT}|{AMOUNT}")
    ok("what had a receipt before a crash still has the same one", all(json.loads(keep(s, "GET", f"/reports/{numbers[n]}?receipt=1")[1]) == r for n, r in early.items()), f"{len(early)} receipts")
    with ThreadPoolExecutor(CLIENTS) as pool: same = sum(pool.map(lambda n: keep(s, "GET", f"/reports/{numbers[n]}")[1] == bodies[n], range(AMOUNT)))
    ok("every report comes back with exactly the same bytes", same == AMOUNT, same)
    seen, after = [], 0
    while part := json.loads(keep(s, "GET", f"/reports?after={after}")[1]): seen += part; after = part[-1]["ticket"]
    ok("the list has every report once, in order", {r["request"]: r for r in seen} == {numbers[n]: r for n, (_, r) in receipts.items()} and [r["ticket"] for r in seen] == sorted({r["ticket"] for r in seen}))

    # 2. The same request number is one ticket.
    again = [json.loads(ask(s, "PUT", f"/reports/{numbers[n]}", bodies[n])[1]) == receipts[n][1] for n in range(200)]
    ok("sending again gives the same receipt", all(again))
    def crowd(what, texts):
        gate, out = threading.Barrier(CLIENTS), []
        def one(k):
            gate.wait(); out.append((k, *ask(s, "PUT", f"/reports/{what}", texts[k % len(texts)])[:2]))
        with ThreadPoolExecutor(CLIENTS) as pool: list(pool.map(one, range(CLIENTS)))
        return out
    fine = True
    for n in range(40):
        out = crowd(uuid.uuid4(), [report(n, rng)]); fine &= sorted(r[1] for r in out) == [200] * (CLIENTS - 1) + [201] and len({r[2] for r in out}) == 1
    ok(f"{CLIENTS} at the same moment with one number make one ticket", fine, "40 times")
    fine = True
    for n in range(40):
        texts = [report(n, rng), report(n + 1, rng)]; out = crowd(uuid.uuid4(), texts); won = next(k % 2 for k, status, _ in out if status == 201)
        fine &= all((status in (200, 201)) == (k % 2 == won) and (status == 409) == (k % 2 != won) for k, status, _ in out)
    ok("two different reports with one number: one is kept, and the other is refused", fine, "40 times")
    fine = True
    for n in range(100):
        number, body = str(uuid.uuid4()), report(n, rng)
        with socket.create_connection(("127.0.0.1", s.port)) as c: c.sendall(f"PUT /reports/{number} HTTP/1.1\r\nHost: localhost\r\nAuthorization: Bearer {KEY}\r\nContent-Length: {len(body)}\r\n\r\n".encode() + body)
        status = ask(s, "GET", f"/reports/{number}?receipt=1")[0]; end = ask(s, "PUT", f"/reports/{number}", body); fine &= status in (200, 404) and end[0] in (200, 201)
        fine &= json.loads(ask(s, "GET", f"/reports/{number}?receipt=1")[1]) == json.loads(end[1])
    ok("when the answer gets lost, asking and sending again gives one ticket", fine and base.sql("select count(*) = count(distinct request) from tickets") == "t", "100 times")

    # 3. What must be refused.
    before, good = base.sql("select count(*) from tickets"), {"kind": "bug", "app": "Drive", "words": "x"}
    def bad(what, status, body=None, path=None, method="PUT", **k):
        got = ask(s, method, path or f"/reports/{uuid.uuid4()}", json.dumps(body).encode() if isinstance(body, (dict, list)) else body, **k)[0]; ok(f"refused: {what}", got == status, got)
    bad("without a key", 401, good, key=""); bad("a wrong key", 401, good, key="x" * 32); bad("reading with a wrong key", 401, path=f"/reports/{numbers[0]}", method="GET", key="no")
    bad("no JSON", 400, b"hello"); bad("nothing at all", 400, b""); bad("a list", 400, [good]); bad("a name twice", 400, b'{"kind":"bug","kind":"idea","app":"Drive","words":"x"}'); bad("bytes that are not text", 400, b'{"kind":"bug","app":"Drive","words":"\xff"}')
    bad("no words", 400, {"kind": "bug", "app": "Drive"}); bad("empty words", 400, {**good, "words": "  \n"}); bad("words that are a number", 400, {**good, "words": 5}); bad("an unknown kind", 400, {**good, "kind": "spam"}); bad("a character that PostgreSQL can't keep", 400, {**good, "app": "a\0b"}); bad("a name that is too long", 400, {**good, "app": "x" * 61})
    bad("100,000 brackets", 400, b"[" * 60000); bad("a wrong request number", 400, good, path="/reports/1' or '1'='1".replace(" ", "%20")); bad("a number in capitals", 400, good, path=f"/reports/{str(uuid.uuid4()).upper()}"); bad("another way to ask", 405, path=f"/reports/{numbers[0]}", method="DELETE"); bad("a report that never came", 404, path=f"/reports/{uuid.uuid4()}", method="GET"); bad("another place", 404, path="/tickets", method="GET")
    try: got = ask(s, "PUT", f"/reports/{uuid.uuid4()}", b"x" * 200000)[0]
    except OSError: got = "cut"
    ok("refused: 200,000 bytes", got in (413, "cut"), got)
    ok("nothing of it was stored", base.sql("select count(*) from tickets") == before)

    # 4. An outage of the database, and the end.
    base.stop("fast"); down = ask(s, "PUT", f"/reports/{uuid.uuid4()}", json.dumps(good).encode()); base.start()
    ok("without the database there is an error and no receipt", down[0] == 500 and b"ticket" not in down[1], down[0])
    ok("it goes on by itself when the database is back", keep(s, "PUT", f"/reports/{uuid.uuid4()}", json.dumps(good).encode())[0] == 201)

    # 5. Speed and memory, without trouble.
    fresh = [(str(uuid.uuid4()), report(n, rng)) for n in range(min(AMOUNT, 5000))]; times.clear()
    def timed(x):
        began = time.monotonic(); r = ask(s, "PUT", f"/reports/{x[0]}", x[1]); times.append(time.monotonic() - began); return r[0] == 201
    began = time.monotonic()
    with ThreadPoolExecutor(CLIENTS) as pool: fine = all(pool.map(timed, fresh))
    took = time.monotonic() - began; q = statistics.quantiles(times, n=100)
    ok("all of the timed ones are stored", fine, f"{len(fresh) / took:.0f} a second with {CLIENTS} at once, half within {q[49] * 1000:.1f} ms, 99 of 100 within {q[98] * 1000:.1f} ms")
    time.sleep(6)
    print(f"      Memory of the service: {idle:.1f} MB at the start, {s.memory('VmHWM'):.1f} MB at most, {s.memory('VmRSS'):.1f} MB at rest after it.")
    s.p.terminate(); end = s.p.wait(20); s.log.flush(); log = (home / "service.log").read_text()
    ok("it stops in order when it is asked to", end == 0 and s.p.stdout.read() == "ended\n")
    ok("the log holds no password, key or words of a report", not any(x in log for x in (WORD, KEY, "photos", "uploading")), f"{len(log.splitlines())} lines")
    base.stop("fast")

if __name__ == "__main__":
    home = pathlib.Path(tempfile.mkdtemp(prefix="support-proof-")); os.chmod(home, 0o755)
    try: main(home)
    finally:
        for p in ("server",): subprocess.run(["pkill", "-9", "-f", str(home / p)], check=False)
        if (home / "base" / "d" / "postmaster.pid").exists(): os.kill(int((home / "base" / "d" / "postmaster.pid").read_text().split()[0]), signal.SIGQUIT); time.sleep(.5)
        shutil.rmtree(home, ignore_errors=True)
    print(f"{passed} passed, {len(wrong)} wrong"); sys.exit(1 if wrong else 0)

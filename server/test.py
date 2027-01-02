#!/usr/bin/env python3
"""Tests the server: what has to work, and what has to be refused. The numbers in brackets are those of docs/THREAT-MODEL.md.
Usage: server/test.py CODI. Everything is made up, runs on this computer only and is removed at the end. Identity is a stand-in here."""
# SPDX-License-Identifier: AGPL-3.0-only
import base64, collections, hashlib, http.client, http.server, json, os, pathlib, random, re, secrets, shutil, signal, socket, subprocess, sys, tempfile, threading, time, urllib.parse, uuid, zlib
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
CODI = sys.argv[1]
FOUND = sorted(pathlib.Path("/usr/lib/postgresql").glob("*/bin"), key=lambda p: int(p.parts[-2]))
BINS = pathlib.Path(os.environ.get("PROOF_POSTGRES") or FOUND[-1])
# Without these, the memory of large files is kept for later. Use them wherever the server runs.
TIDY = {"MALLOC_ARENA_MAX": "2", "MALLOC_TRIM_THRESHOLD_": "1048576", "MALLOC_MMAP_THRESHOLD_": "262144"}
passed, wrong = 0, []

def ok(what, fine, more=""):
    global passed
    if fine: passed += 1
    else: wrong.append(what)
    print(f"{'ok   ' if fine else 'WRONG'} {what}{f'  ({str(more).strip()})' if more != '' else ''}", flush=True)
def free_port():
    with socket.socket() as s: s.bind(("127.0.0.1", 0)); return s.getsockname()[1]
def run(*a, **k):
    r = subprocess.run([str(x) for x in a], capture_output=True, **k)
    assert r.returncode == 0, (a[:3], r.stdout[-500:], r.stderr[-900:])
    return r.stdout
def private(path, text): path.write_text(text); path.chmod(0o600); return str(path)
sha = lambda b: hashlib.sha256(b).hexdigest()
b64 = lambda b: base64.urlsafe_b64encode(b).decode().rstrip("=")
new = lambda: str(uuid.uuid4())

class Database:
    def __init__(self, home, more=(), conf=""):
        self.home, self.port, self.who = home, free_port(), "postgres" if os.getuid() == 0 else None
        self.words = {"root": secrets.token_hex(12), "support_owner": secrets.token_hex(12), "support_server": secrets.token_hex(12), "support_keeper": secrets.token_hex(12)}
        home.mkdir(); (home / "word").write_text(self.words["root"])
        if self.who: run("chown", "-R", self.who, home)
        self.call("initdb", "-D", home / "d", "-U", "root", "-A", "scram-sha-256", f"--pwfile={home}/word", "-E", "UTF8", "--no-locale", *more)
        (home / "d" / "postgresql.auto.conf").write_text(f"port = {self.port}\nlisten_addresses = '127.0.0.1'\nunix_socket_directories = ''\n{conf}")
        self.start()
        for name in ("support_owner", "support_server", "support_keeper"): self.sql(f"create role {name} login password '{self.words[name]}'", base="postgres")
        self.sql("create database support owner support_owner", base="postgres")
    def call(self, tool, *a): run(*(["runuser", "-u", self.who, "--"] if self.who else []), BINS / tool, *a, cwd="/", stdin=subprocess.DEVNULL)
    def start(self): self.call("pg_ctl", "-D", self.home / "d", "-l", self.home / "log", "-w", "start")
    def stop(self, how="fast"): self.call("pg_ctl", "-D", self.home / "d", "-m", how, "-w", "stop")
    def sql(self, q, who="root", base="support", fine=True):
        r = subprocess.run([BINS / "psql", "-h", "127.0.0.1", "-p", str(self.port), "-U", who, "-d", base, "-qAtX", "-v", "ON_ERROR_STOP=1", "-c", q], capture_output=True, text=True, env={**os.environ, "PGPASSWORD": self.words[who]})
        assert not fine or r.returncode == 0, r.stderr
        return r.stdout.strip() if fine else r.returncode

class Key:
    """An RSA key that signs by itself. Good enough for a test, and for nothing else."""
    def __init__(self, home, name):
        run("openssl", "genrsa", "-out", home / name, "2048"); t = run("openssl", "rsa", "-in", home / name, "-noout", "-text").decode()
        part = lambda a, b: int(re.sub(r"[\s:]", "", t.split(a)[1].split(b)[0]), 16)
        self.n, self.d, self.id = part("modulus:", "publicExponent"), part("privateExponent:", "prime1"), name
    def public(self): return {"kty": "RSA", "use": "sig", "alg": "RS256", "kid": self.id, "n": b64(self.n.to_bytes(256, "big")), "e": "AQAB"}
    def token(self, claims, head=None):
        head = {"alg": "RS256", "typ": "at+jwt", "kid": self.id, **(head or {})}
        t = b64(json.dumps({k: v for k, v in head.items() if v is not None}).encode()) + "." + b64(json.dumps(claims).encode())
        m = b"\0\1" + b"\xff" * 202 + b"\0" + bytes.fromhex("3031300d060960864801650304020105000420") + hashlib.sha256(t.encode()).digest()
        return t + "." + b64(pow(int.from_bytes(m, "big"), self.d, self.n).to_bytes(256, "big"))

class Identity:
    def __init__(self, home):
        self.home, self.key, self.other = home, Key(home, "one"), Key(home, "two")
        self.published, self.ended, self.down, self.lies, self.asked, self.fetched, self.proofs = [self.key], set(), False, {}, 0, 0, set()
        me = self
        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            def log_message(self, *a): pass
            def say(self, status, j):
                b = json.dumps(j).encode(); self.send_response(status); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
            def do_GET(self):
                if me.down: return self.say(503, {})
                if self.path.endswith("openid-configuration"): return self.say(200, {"issuer": me.issuer, "jwks_uri": me.issuer + "/keys", "introspection_endpoint": me.issuer + "/ask", **me.lies})
                me.fetched += 1; self.say(200, {"keys": [k.public() for k in me.published]})
            def do_POST(self):
                form = dict(urllib.parse.parse_qsl(self.rfile.read(int(self.headers["Content-Length"])).decode())); me.asked += 1
                if me.down: return self.say(503, {})
                if not me.proven(form): return self.say(401, {"error": "invalid_client"})
                claims = json.loads(base64.urlsafe_b64decode(form["token"].split(".")[1] + "=="))
                if form["token"] in me.ended or claims["sub"] in me.ended: return self.say(200, {"active": False})
                self.say(200, {"active": True, "sub": claims["sub"], "client_id": claims["client_id"], "username": claims["sub"].split("-")[0].title(), **me.lies})
        class Many(http.server.ThreadingHTTPServer): request_queue_size = 128
        self.server = Many(("127.0.0.1", 0), H); self.server.daemon_threads = True; self.server.handle_error = lambda *a: None
        self.issuer = f"http://127.0.0.1:{self.server.server_port}/realms/family"; threading.Thread(target=self.server.serve_forever, daemon=True).start()
        run("openssl", "genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256", "-out", home / "support.key"); (home / "support.key").chmod(0o600)
        run("openssl", "pkey", "-in", home / "support.key", "-pubout", "-out", home / "support.pub")
    def proven(self, form):
        """Support has to prove who it is with its key, for a minute and once."""
        try:
            head, body, sig = form["client_assertion"].split("."); c = json.loads(base64.urlsafe_b64decode(body + "==")); raw = base64.urlsafe_b64decode(sig + "==")
            whole = lambda n: (lambda b: b"\x02" + bytes([len(b)]) + b)(n.to_bytes(n.bit_length() // 8 + 1, "big")); der = whole(int.from_bytes(raw[:32], "big")) + whole(int.from_bytes(raw[32:], "big"))
            f = self.home / f"sig-{threading.get_ident()}"; f.write_bytes(b"\x30" + bytes([len(der)]) + der)
            good = subprocess.run(["openssl", "dgst", "-sha256", "-verify", self.home / "support.pub", "-signature", f], input=f"{head}.{body}".encode(), capture_output=True).returncode == 0; f.unlink()
            fine = good and c["iss"] == c["sub"] == "support-api" and c["aud"] == self.issuer and 0 < c["exp"] - time.time() <= 61 and c["jti"] not in self.proofs and "client_secret" not in form
            self.proofs.add(c["jti"]); return fine
        except Exception: return False
    def claims(self, who, scope, client="support-web", **k):
        now = int(time.time()); c = {"iss": self.issuer, "aud": "support-api", "sub": who, "client_id": client, "azp": client, "scope": scope, "iat": now, "exp": now + 300, "auth_time": now - 10, "jti": new(), **k}
        return {n: v for n, v in c.items() if v is not None}

ALL = "support.tickets.read support.tickets.write"
DESK = "support.desk.read support.desk.write"
class Person:
    def __init__(self, i, name, scope=ALL, client="support-web", **k): self.i, self.sub, self.scope, self.client, self.k, self.t = i, f"{name}-{uuid.uuid4()}", scope, client, k, None
    def token(self, **k):
        if k: return self.i.key.token(self.i.claims(self.sub, k.pop("scope", self.scope), self.client, **{**self.k, **k}))
        if not self.t: self.t = self.i.key.token(self.i.claims(self.sub, self.scope, self.client, **self.k))
        return self.t

local = threading.local()
class Server:
    def __init__(self, program, settings, log): self.program, self.settings, self.log = program, settings, open(log, "w+"); self.start()
    def start(self):
        self.p = subprocess.Popen([self.program, "serve", self.settings], stdout=subprocess.PIPE, stderr=self.log, text=True, env=TIDY); line = self.p.stdout.readline()
        if not line.startswith("port "): self.log.seek(0); raise SystemExit("no start: " + line + self.log.read())
        self.port = int(line.split()[1])
    def ask(self, method, path, body=None, who=None, headers=None):
        c = getattr(local, "c", None)
        if c is None or local.at != self.port or time.monotonic() - local.used > 3: c = local.c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30); local.at = self.port; local.used = time.monotonic()
        h = {"Authorization": "Bearer " + (who if isinstance(who, str) else who.token())} if who else {}
        if isinstance(body, (dict, list)): body = json.dumps(body).encode()
        try:
            try: c.request(method, path, body, {**h, **(headers or {})})
            except (BrokenPipeError, ConnectionResetError): pass  # It may have said no before everything was sent.
            r = c.getresponse(); data = r.read()
        except (OSError, http.client.HTTPException): c.close(); local.c = None; raise
        local.used = time.monotonic()
        if r.will_close: c.close(); local.c = None
        self.last = r.headers
        try: return r.status, json.loads(data)
        except ValueError: return r.status, data
    def memory(self, what): return int(next(l for l in pathlib.Path(f"/proc/{self.p.pid}/status").read_text().splitlines() if l.startswith(what)).split()[1]) / 1024

def begin(home, program, where, i, base):
    """A new server: only whoever has it in hand becomes its first administrator [43]."""
    first = home / "first.json"; first.write_text(json.dumps({**where, "address": "0.0.0.0", "plain": True})); log = open(home / "log-setup", "w+")
    p = subprocess.Popen([program, "serve", first], stdout=subprocess.PIPE, stderr=log, text=True, env=TIDY)
    port, code = int(p.stdout.readline().split()[2]), p.stdout.readline().removeprefix("setup code ").strip(); s = Server.__new__(Server); s.port = port
    here = [l.split()[1].split(":")[0] for l in pathlib.Path("/proc/net/tcp").read_text().splitlines()[1:] if l.split()[3] == "0A" and int(l.split()[1].split(":")[1], 16) == port]
    ok("a new server can be reached from its own computer only, whatever the settings say [43]", here == ["0100007F"], here); ok("the setup code is long and new", re.fullmatch(r"([2-9A-HJ-NP-Z]{4} ){3}[2-9A-HJ-NP-Z]{4}", code) is not None)
    boss, sam, robot = Person(i, "boss", ALL + " " + DESK), Person(i, "sam"), Person(i, "robot", DESK, "backup-worker", auth_time=None); give = lambda who, c, **k: s.ask("PUT", "/v1/setup", {"code": c}, who, **k)[0]
    ok("it answers nothing else before that [43]", [s.ask(m, q, b"{}" if m == "PUT" else None, boss)[0] for m, q in (("GET", "/v1/tickets"), ("PUT", f"/v1/reports/{new()}"), ("GET", "/v1/desk/people"), ("GET", "/v1/setup"), ("PUT", f"/v1/outside/messages/{new()}"))] == [503] * 5 and s.ask("GET", "/health")[0] == 200)
    ok("the code alone is not enough", [give(None, code), give(sam, code), give(robot, code), give(boss.token(auth_time=int(time.time()) - 900), code)] == [401, 403, 403, 403]); evil = Person(i, "evil", DESK); res = [give(evil, "ABCD EFGH JKLM NPQR") for _ in range(7)]
    ok("guessing is refused and slowed down [43]", res == [403] * 6 + [429], res); ok("a wrong code leaves nothing behind", base.sql("select count(*) from people where role <> 'outside'") == "0")
    two = Person(i, "two", DESK)
    with ThreadPoolExecutor(2) as pool: res = sorted(pool.map(lambda w: give(w, code.lower().replace(" ", "")), (boss, two)))
    ok("the code makes one administrator, also if two use it at once [43]", res == [200, 409] and base.sql("select count(*) from people where role = 'administrator'") == "1", res); boss = next(w for w in (boss, two) if base.sql("select subject from people where role = 'administrator'") == w.sub)
    ok("then the server starts by itself, and the code is worth nothing", (line := p.stdout.readline()).startswith("port ")); s.port = int(line.split()[1]); ok("it is an ordinary server now", s.ask("GET", "/v1/desk/me", who=Person.token(boss)) == (200, {"role": "administrator"}) and give(two, code) in (403, 404))
    p.terminate(); ok("it stops in order after setup", p.wait(30) == 0); log.seek(0); ok("setup leaves no code in the log of errors", code not in log.read()); base.sql("truncate people, changes restart identity cascade"); base.sql("insert into people (issuer, subject, role) values ('', '', 'outside')")

# Everything that has to be the same after an export came back. The files get new keys and numbers of their own.
SAME = {"people": "select * from people order by id", "helps": "select * from helps order by 1, 2", "tickets": "select * from tickets order by id", "messages": "select * from messages order by id", "notes": "select * from notes order by id",
    "evidence": "select e.ticket, e.place, e.kind, e.mime, e.size, e.sha256, e.label, e.removed, f.owner, f.sha256, f.mime, f.size from evidence e left join files f on f.id = e.file order by 1, 2", "changes": "select * from changes where what not in ('exported', 'imported') order by id"}
def carried(home, base, program, where, i, s, people, kept):
    """Export and import, backup and restore."""
    alex, boss = people
    def at(name, **change):
        f = home / f"{name}.json"; f.write_text(json.dumps({**where, "database": {**where["database"], "name": name}, **change})); return f
    def empty(name): base.sql(f"create database {name} owner support_owner", base="postgres"); f = at(name); run(program, "prepare", f); return f
    do = lambda *a: subprocess.run([str(x) for x in (program, *a)], capture_output=True, text=True, env=TIDY, timeout=120)
    counts = lambda name: base.sql("select (select count(*) from people), (select count(*) from tickets), (select count(*) from files), (select count(*) from changes)", base=name)

    # A ticket with everything that could be dangerous on a page.
    pic, log = png(seed=901), b"started\nfailed\n"; [s.ask("PUT", "/v1/files/" + sha(d), d, alex, {"Content-Type": m}) for d, m in ((pic, "image/png"), (log, "text/plain"))]
    T = int(s.ask("PUT", f"/v1/reports/{new()}", report("![x](https://evil.example/a.png)\n<img src=x>\n# Größe 🐞", evidence=[named(pic, label="A [line](x)"), named(log, "text/plain")]), alex)[1]["reference"])
    s.ask("PUT", f"/v1/tickets/{T}/messages/{new()}", {"text": "One\nTwo"}, alex); s.ask("PUT", f"/v1/desk/tickets/{T}/notes/{new()}", {"text": "Only for us"}, boss)
    here, box = at("support"), home / "export"; start = time.monotonic(); r = do("export", here, box); took = time.monotonic() - start; n = int(base.sql("select count(*) from tickets"))
    ok("an export takes everything out", r.returncode == 0 and r.stdout.startswith(f"exported {n} tickets, "), (r.stdout + r.stderr).strip() + f", {took:.1f} s"); ok("nobody else on the computer can open it", (box.stat().st_mode & 0o777, (box / "people.json").stat().st_mode & 0o777) == (0o700, 0o600))
    ok("it never writes into a folder that is there", "a new one" in do("export", here, box).stderr); page = (box / "tickets" / f"{T}.md").read_text(); told = json.loads((box / "tickets" / f"{T}.json").read_text())
    ok("a page has all words, and loads nothing when it is opened [39]", "Größe 🐞" in page and "Only for us" in page and "> One  \n> Two" in page and "\\!\\[x\\]" in page and "\\<img" in page and "![" not in page.replace("\\!\\[", "") and f"](../files/{sha(pic)}.png)" in page)
    ok("pictures and reports are the same bytes", (box / "files" / f"{sha(pic)}.png").read_bytes() == pic and sha(told["report"].encode()) == told["digest"])
    there = empty("again"); r = do("import", there, box); ok("an import brings it all back", r.returncode == 0 and r.stdout.startswith(f"imported {n} tickets, "), (r.stdout + r.stderr).strip())
    ok("every table has the same rows, with the same numbers and times", [k for k, q in SAME.items() if base.sql(q) != base.sql(q, base="again")] == [], ", ".join(SAME)); ok("only into an empty Support", "an empty one only" in do("import", there, box).stderr)
    ok("the choices come back too, and who was chosen", base.sql("select who, outside, evidence_days, words_days, turn from choices", base="again") == "everyone|t|90||1" and json.loads((box / "complete.json").read_text())["choices"]["words_days"] is None and base.sql("select count(*) from people where may_report", base="again") == "1"); r = do("export", there, home / "export2"); same = lambda d: {str(p.relative_to(d)): sha(p.read_bytes()) for p in sorted(d.rglob("*")) if p.is_file() and p.parts[-2] in ("tickets", "files") or p.name == "people.json"}; ok("a second export is the same, byte for byte", same(box) == same(home / "export2") and len(same(box)) > 2 * n, len(same(box)))
    other = Server(program, at("again", files_key_file=where["files_key_file"]), home / "log-again"); ok("people go on where they were", other.ask("GET", f"/v1/tickets/{T}/files/1", who=alex) == (200, pic) and other.ask("GET", f"/v1/tickets/{T}", who=alex)[1] == s.ask("GET", f"/v1/tickets/{T}", who=alex)[1] and all(other.ask("GET", f"/v1/reports/{k}", who=w)[1] == x for k, (w, x, _) in list(kept.items())[:50]))
    st, x = other.ask("PUT", f"/v1/reports/{new()}", report("After the move"), alex); ok("the next ticket gets the next number", (st, x["reference"]) == (201, str(int(base.sql("select max(id) from tickets")) + 1))); other.p.terminate(); other.p.wait(30)

    # Folders that somebody made up or changed.
    none = empty("none"); was = counts("none"); let = []
    def bad(name, change, seal=True):
        d = home / "bad"; shutil.rmtree(d, ignore_errors=True); shutil.copytree(box, d, symlinks=True); change(d)
        if seal and (d / "complete.json").exists():  # Whoever changes something can write the right checksum too.
            j = json.loads((d / "complete.json").read_text()); [q.update(sha256=sha((d / q["path"]).read_bytes())) for q in j["parts"] if (d / q["path"]).is_file()]; (d / "complete.json").write_text(json.dumps(j))
        r = do("import", none, d)
        if r.returncode != 1 or not r.stderr.strip() or counts("none") != was: let.append((name, r.stdout, r.stderr[-200:]))
    def in_file(path, f):
        def change(d): j = json.loads((d / path).read_text()); f(j); (d / path).write_text(json.dumps(j))
        return change
    here_ = f"tickets/{T}.json"; outside_id = next(p["id"] for p in told_people(box) if p["role"] == "outside")
    def link(d): (d / "secret").write_bytes(pic); (d / "files" / f"{sha(pic)}.png").unlink(); (d / "files" / f"{sha(pic)}.png").symlink_to(d / "secret")
    def folder(d): (d / "files").rename(d / "elsewhere"); (d / "files").symlink_to(d / "elsewhere")
    def page_as_picture(d): b = b"<svg/>"; (d / "files" / f"{sha(b)}.png").write_bytes(b); in_file(here_, lambda j: (j["evidence"][0].update(sha256=sha(b), size=len(b)), j.update(report=j["report"].replace(sha(pic), sha(b)).replace(f'"size":{len(pic)}', f'"size":{len(b)}')), j.update(digest=sha(j["report"].encode()))))(d)
    tricks = {"without its last file": lambda d: (d / "complete.json").unlink(), "a missing ticket": lambda d: (d / here_).unlink(), "a missing picture": lambda d: (d / "files" / f"{sha(pic)}.png").unlink(), "another picture": lambda d: (d / "files" / f"{sha(pic)}.png").write_bytes(png(seed=5)), "a link to a file": link, "a link to a folder": folder, "a page in place of a picture": page_as_picture,
        "a path that leaves the folder": lambda d: ((d.parent / "outside.json").write_text(json.dumps([{"id": 10 ** 7, "at": "2026-12-27 10:00:00+00", "what": "reported"}])), in_file("complete.json", lambda j: (j["parts"].append({"path": "../outside.json", "sha256": ""}), j.update(changes=j["changes"] + 1)))(d)), "a whole path": in_file("complete.json", lambda j: j["parts"].append({"path": "/etc/passwd", "sha256": "a" * 64})), "a ticket twice": in_file("complete.json", lambda j: j["parts"].append(j["parts"][1])), "a ticket less": in_file("complete.json", lambda j: j["parts"].pop(1)), "another version": in_file("complete.json", lambda j: j.update(version=3)), "no choices": in_file("complete.json", lambda j: j.pop("choices")), "a choice that is none": in_file("complete.json", lambda j: j["choices"].update(evidence_days=3650)), "a deletion of an open ticket": in_file(here_, lambda j: j.update(delete_asked="2026-12-27 10:00:00+00")), "a permission in words": in_file("people.json", lambda j: j[-1].update(may_report="yes")), "something else": in_file("complete.json", lambda j: j.update(format="zip")),
        "other words in a report": in_file(here_, lambda j: j.update(report=j["report"].replace("Größe", "Small"))), "a report of another kind": in_file(here_, lambda j: j.update(kind="feedback")), "another owner who is nobody": in_file(here_, lambda j: j.update(owner=10 ** 9)), "a state that is none": in_file(here_, lambda j: j.update(state="gone")), "a time without end": in_file(here_, lambda j: j.update(received="infinity")), "a time in words": in_file(here_, lambda j: j.update(changed="now")), "a message with a zero byte": in_file(here_, lambda j: j["messages"][0].update(text="a\0b")), "a very long message": in_file(here_, lambda j: j["messages"][0].update(text="x" * 8001)), "a message for another ticket's number": in_file(here_, lambda j: j.update(id=T + 1)), "SQL as a number": in_file(here_, lambda j: j.update(turn="1; drop table people")),
        "a role that is none": in_file("people.json", lambda j: j[-1].update(role="king")), "two forms without sign-in": lambda d: (in_file("people.json", lambda j: j.append({**j[-1], "id": 10 ** 6, "subject": "x", "role": "outside"}))(d), in_file("complete.json", lambda j: j.update(people=j["people"] + 1))(d)), "a number that is not right": in_file("complete.json", lambda j: j.update(files=j["files"] + 1)), "a person twice": in_file("people.json", lambda j: j.append(j[-1])), "no list of people": lambda d: (d / "people.json").write_text("{}"), "very deep": lambda d: (d / here_).write_text("[" * 100000)}
    for k, f in tricks.items(): bad(k, f)
    bad("a change without a new checksum", in_file(here_, lambda j: j["messages"][0].update(text="Something else")), seal=False); ok("a changed or made-up folder brings back nothing at all [39]", not let, let or len(tricks) + 1)
    r = do("import", none, box); ok("and the honest one still works after all that", r.returncode == 0, r.stderr.strip()); base.sql("drop database none", base="postgres")
    before = home / "before"; shutil.copytree(box, before); j = json.loads((before / "complete.json").read_text()); j.pop("choices"); j["version"] = 1; folk = [{k: v for k, v in p.items() if k != "may_report"} for p in told_people(box)]; (before / "people.json").write_text(json.dumps(folk))
    for q in j["parts"]:
        if q["path"].startswith("tickets/"): x = json.loads((before / q["path"]).read_text()); del x["delete_asked"]; (before / q["path"]).write_text(json.dumps(x))
        q["sha256"] = sha((before / q["path"]).read_bytes())
    (before / "complete.json").write_text(json.dumps(j)); none = empty("older"); r = do("import", none, before); ok("an export from before the choices gets the first ones", r.returncode == 0 and base.sql("select who, outside, evidence_days, words_days from choices", base="older") == "everyone|f|30|365", r.stderr.strip()); base.sql("drop database older", base="postgres")

    # An older backup, a deletion after it, and the restore.
    kept_file = home / "backup"; env = {**os.environ, "PGPASSWORD": base.words["support_owner"]}; pg = lambda tool, *a: subprocess.run([str(x) for x in (BINS / tool, "-h", "127.0.0.1", "-p", base.port, "-U", "support_owner", *a)], capture_output=True, env=env)
    code_of = lambda: base.sql(f"insert into tickets (owner, request, kind, title, digest, report, code) select id, gen_random_uuid(), 'help-request', 'x', '{'a' * 64}', '', '{secrets.token_hex(32)}' from people where role = 'outside' returning id"); K = int(code_of()); gone_ = int(base.sql("select min(id) from tickets where emptied is null and state <> 'closed'")); sent, going = [], threading.Event()
    def busy():
        w = Person(i, "busy")
        while not going.is_set(): n = new(); st, x = s.ask("PUT", f"/v1/reports/{n}", report("while it is saved"), w); sent.append((time.monotonic(), n, st)); time.sleep(.02)
    th = threading.Thread(target=busy); th.start(); time.sleep(.3); start = time.monotonic(); r = pg("pg_dump", "-Fc", "-d", "support", "-f", kept_file); going.set(); th.join(); ok("a backup is made while the server works", r.returncode == 0 and all(x[2] == 201 for x in sent[:59]), r.stderr.decode()[-200:])
    plain = pg("pg_restore", "-f", "-", kept_file).stdout; key = pathlib.Path(where["files_key_file"]).read_bytes(); ok("a stolen backup has no picture that can be opened, and no key [33]", pic[30:200].hex().encode() not in plain and log.hex().encode() not in plain and key not in plain and b"while it is saved".hex().encode() in plain)
    s.ask("DELETE", f"/v1/tickets/{T}/files", who=alex); s.ask("DELETE", f"/v1/desk/tickets/{K}/code", who=boss); turn = s.ask("GET", f"/v1/desk/tickets/{gone_}", who=boss)[1]["turn"]; s.ask("PUT", f"/v1/desk/tickets/{gone_}/state", {"turn": turn, "state": "closed", "reason": "will-not-change"}, boss); s.ask("PUT", f"/v1/desk/tickets/{gone_}/deletion", {"turn": turn + 1, "delete": True}, boss); run(program, "keep", here); base.sql("create database restored owner support_owner", base="postgres"); r = pg("pg_restore", "--exit-on-error", "-d", "restored", kept_file); back = at("restored")
    ok("the backup comes back", r.returncode == 0, r.stderr.decode()[-300:]); wrong_key = at("restored", files_key_file=private(home / "wrong.key", b64(secrets.token_bytes(32)))); r = do("serve", wrong_key); ok("the wrong key is noticed at the start, not at the first picture", "does not open the files" in r.stderr and r.returncode == 1, r.stderr.strip()); at("restored")
    old = Server(program, back, home / "log-restored"); ok("the restored server works, with every receipt from before the backup", old.ask("GET", f"/v1/tickets/{T}/files/1", who=alex) == (200, pic) and all(old.ask("GET", f"/v1/reports/{k}", who=w)[1] == x for k, (w, x, _) in kept.items()) and all(base.sql(f"select count(*) from tickets where request = '{n}'", base="restored") == "1" for at_, n, st in sent if at_ < start and st == 201), len(kept))
    ok("a person who was blocked is still blocked, because Identity decides", (i.ended.add(alex.sub), old.ask("GET", "/v1/tickets", who=alex)[0], i.ended.discard(alex.sub))[1] == 401)
    r = do("deletions", here); listed = home / "deletions"; listed.write_text(r.stdout); ok("what people deleted is listed, without a word of it", {f"files {T}", f"code {K}", f"words {gone_} will-not-change"} <= set(r.stdout.split("\n")) and re.fullmatch(r"((files|code) \d+\n|words \d+ [a-z-]+\n)+", r.stdout) is not None, len(r.stdout.splitlines()))
    r = do("delete-again", back, listed); ok("and deleted again in the restored one [34]", r.returncode == 0 and old.ask("GET", f"/v1/tickets/{T}/files/1", who=alex)[0] == 404 and base.sql(f"select code is null from tickets where id = {K}", base="restored") == "t" and base.sql("select count(*) from files where sha256 = '" + sha(pic) + "'", base="restored") == "0", (r.stdout + r.stderr).strip()); ok("also the words of a ticket that was still open then", base.sql(f"select state, reason, title = '' and report = '' and emptied is not null from tickets where id = {gone_}", base="restored") == "closed|will-not-change|t" and base.sql(f"select count(*) from messages where ticket = {gone_}", base="restored") == "0"); ok("doing it twice changes nothing", do("delete-again", back, listed).stdout == "deleted 0 again\n")
    ok("a list that is none is refused", all((listed.write_text(x), do("delete-again", back, listed).returncode)[1] == 1 for x in ("files 1; drop\n", "words 1\n", "words 1 because\n", "files 1 fixed\n", "words x fixed\n")) and do("delete-again", back, here).returncode == 1); r = do("keep", back); ok("the daily deleting works in the restored one", r.returncode == 0, (r.stdout + r.stderr).strip()); old.p.terminate(); old.p.wait(30)
def told_people(box): return json.loads((box / "people.json").read_text())

def long(v):
    if isinstance(v, dict): return v["repeat"] * v["times"] if "repeat" in v else {k: long(x) for k, x in v.items()}
    return [long(x) for x in v] if isinstance(v, list) else v
def compact(j): return json.dumps(j, ensure_ascii=False, separators=(",", ":")).encode("utf-8", "surrogatepass")
def report(text="Photos stop uploading", kind="bug-report", product="drive", evidence=(), **fields):
    return compact({"schemaVersion": 3, "kind": kind, "product": product, "fields": {**({"summary": fields.pop("summary")} if "summary" in fields else {}), "description": text, **fields}, "context": {}, "device": None, "steps": [], "evidence": list(evidence)})
def chunk(name, data): return len(data).to_bytes(4, "big") + name + data + zlib.crc32(name + data).to_bytes(4, "big")
def png(w=8, h=8, extra=b"", seed=0): return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", w.to_bytes(4, "big") + h.to_bytes(4, "big") + b"\x08\x02\0\0\0") + extra + chunk(b"IDAT", zlib.compress(random.Random(seed).randbytes(200))) + chunk(b"IEND", b"")
def named(data, mime="image/png", **k): return {"kind": "log" if mime == "text/plain" else "picture", "type": mime, "size": len(data), "sha256": sha(data), **k}

# Small made-up pictures. The second list says where it was taken.
GOOD = {
    "jpeg": ("image/jpeg", "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDABQODxIPDRQSEBIXFRQYHjIhHhwcHj0sLiQySUBMS0dARkVQWnNiUFVtVkVGZIhlbXd7gYKBTmCNl4x9lnN+gXz/2wBDARUXFx4aHjshITt8U0ZTfHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHz/wAARCAAQABgDASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwDAjtParUdp7Vpx2ntVmO09qmeIMcPijNjtPaityO09qK5niNT2qeK0P//Z"),
    "jpeg progressive": ("image/jpeg", "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDABQODxIPDRQSEBIXFRQYHjIhHhwcHj0sLiQySUBMS0dARkVQWnNiUFVtVkVGZIhlbXd7gYKBTmCNl4x9lnN+gXz/2wBDARUXFx4aHjshITt8U0ZTfHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHz/wgARCAAQABgDASIAAhEBAxEB/8QAFwAAAwEAAAAAAAAAAAAAAAAAAAMEBf/EABcBAAMBAAAAAAAAAAAAAAAAAAECAwT/2gAMAwEAAhADEAAAAc9tTAkxcS2//8QAFhAAAwAAAAAAAAAAAAAAAAAAAAEC/9oACAEBAAEFAlIpFIpFIpP/xAAWEQEBAQAAAAAAAAAAAAAAAAADAAL/2gAIAQMBAT8BNbK3/8QAFxEBAAMAAAAAAAAAAAAAAAAAAAEDE//aAAgBAgEBPwGbGj//xAAUEAEAAAAAAAAAAAAAAAAAAAAg/9oACAEBAAY/Al//xAAUEAEAAAAAAAAAAAAAAAAAAAAg/9oACAEBAAE/IUqr/9oADAMBAAIAAwAAABDT7//EABURAQEAAAAAAAAAAAAAAAAAAAAh/9oACAEDAQE/EBB//8QAFhEBAQEAAAAAAAAAAAAAAAAAAAEh/9oACAECAQE/EFdP/8QAFRABAQAAAAAAAAAAAAAAAAAAAGH/2gAIAQEAAT8Qiiiiii//2Q=="),
    "webp": ("image/webp", "UklGRmIAAABXRUJQVlA4IFYAAACQAwCdASoYABAAPu1orU2ppqSiMAgBMB2JbACdMoR3ACm74GyIAP7u2WKKkAXck06LhuJyMvt2isQxvm+SvSrbzkdGxUq6qzFCEPJjaGaPcoyu/ZQAAA=="),
    "webp lossless": ("image/webp", "UklGRi4AAABXRUJQVlA4TCIAAAAvF8ADALkyRPQ/dhHR/wCRtk0d3L/jwcNRGK2YAKoeqP8E"),
    "webp see-through": ("image/webp", "UklGRnAAAABXRUJQVlA4WAoAAAAQAAAABwAABwAAQUxQSBMAAAABD/CU/4iIIJBNvvytk4jof8gAAFZQOCA2AAAA0AEAnQEqCAAIAAQAaCWwAnQA9K7Gz9AA/uoAZAS5oM1FjOrW2Yj/yq0J/7up46qZ6HUeAAAA"),
}
BAD = {
    "jpeg with a place": ("image/jpeg", "/9j/4AAQSkZJRgABAQAAAQABAAD/4QBIRXhpZgAATU0AKgAAAAgAAgEOAAIAAAAIAAAAJoglAAQAAAABAAAALgAAAABhdCBob21lAAABAAEAAgAAAAJOAAAAAAAAAP/bAEMAFA4PEg8NFBIQEhcVFBgeMiEeHBwePSwuJDJJQExLR0BGRVBac2JQVW1WRUZkiGVtd3uBgoFOYI2XjH2Wc36BfP/bAEMBFRcXHhoeOyEhO3xTRlN8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fP/AABEIABAAGAMBIgACEQEDEQH/xAAfAAABBQEBAQEBAQAAAAAAAAAAAQIDBAUGBwgJCgv/xAC1EAACAQMDAgQDBQUEBAAAAX0BAgMABBEFEiExQQYTUWEHInEUMoGRoQgjQrHBFVLR8CQzYnKCCQoWFxgZGiUmJygpKjQ1Njc4OTpDREVGR0hJSlNUVVZXWFlaY2RlZmdoaWpzdHV2d3h5eoOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4eLj5OXm5+jp6vHy8/T19vf4+fr/xAAfAQADAQEBAQEBAQEBAAAAAAAAAQIDBAUGBwgJCgv/xAC1EQACAQIEBAMEBwUEBAABAncAAQIDEQQFITEGEkFRB2FxEyIygQgUQpGhscEJIzNS8BVictEKFiQ04SXxFxgZGiYnKCkqNTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqCg4SFhoeIiYqSk5SVlpeYmZqio6Slpqeoqaqys7S1tre4ubrCw8TFxsfIycrS09TV1tfY2dri4+Tl5ufo6ery8/T19vf4+fr/2gAMAwEAAhEDEQA/AMCO09qtR2ntWnHae1WY7T2qZ4gxw+KM2O09qK3I7T2ormeI1Pap4rQ//9k="),
    "webp with a place": ("image/webp", "UklGRrwAAABXRUJQVlA4WAoAAAAIAAAAFwAADwAAVlA4IFYAAACQAwCdASoYABAAPu1orU2ppqSiMAgBMB2JbACdMoR3ACm74GyIAP7u2WKKkAXck06LhuJyMvt2isQxvm+SvSrbzkdGxUq6qzFCEPJjaGaPcoyu/ZQAAEVYSUZAAAAATU0AKgAAAAgAAgEOAAIAAAAIAAAAJoglAAQAAAABAAAALgAAAABhdCBob21lAAABAAEAAgAAAAJOAAAAAAAAAA=="),
}

def formats(home):
    look = home / "look"; run(CODI, "build", HERE / "look.codi", "-o", look); folder = home / "files"; folder.mkdir()
    def seen(how, items):
        paths = []
        for n, data in enumerate(items): paths.append(folder / str(n)); paths[-1].write_bytes(data)
        return run(look, how, *paths).decode("utf-8", "replace").splitlines()
    e = long(json.loads((HERE / "examples.json").read_text()))
    # What an app writes, and the same with other spaces, order and ways to write a letter.
    order = lambda r: {k: r[k] for k in ("schemaVersion", "kind", "product", "fields", "context", "device", "steps", "evidence")}
    bodies = [a.get("body", "").encode() or compact(a["report"]) for a in e["accepted"]]
    ok("the shared examples have the agreed checksums", all(sha(b) == a["sha256"] for a, b in zip(e["accepted"], bodies)), len(bodies))
    out = seen("report", bodies); ok("every right example is accepted", len(out) == len(bodies) and all(l.startswith("ok ") for l in out), [l for l in out if not l.startswith("ok ")] or "")
    out = seen("report", [compact(r["report"]) for r in e["refused"]] + [json.dumps(r["report"], separators=(",", ":")).encode() for r in e["refused"]])
    names = [r["name"] for r in e["refused"]] * 2; ok("every wrong example is refused, written in two ways", len(out) == len(names) and all(l.startswith("no: ") for l in out), [n for n, l in zip(names, out) if not l.startswith("no: ")] or len(names))
    b = bodies[1]; other = [b + b" ", b" " + b, b.replace(b'":', b'": '), b.replace(b"drive", b"\\u0064rive"), json.dumps(json.loads(b)).encode(), b.replace(b'"product":"drive"', b'"product":"drive","product":"drive"'), b.replace(b'"schemaVersion":3', b'"schemaVersion":3.0'), b.replace(b'"schemaVersion":3', b'"schemaVersion":3e0'), b.replace(b'"kind":"bug-report","product":"drive"', b'"product":"drive","kind":"bug-report"'), b"\xef\xbb\xbf" + b, b + b"\0", b[:-1], b"", b"[" * 60000, b"x" * 70000]
    out = seen("report", other); ok("the same report in other bytes is refused", len(out) == len(other) and all(l.startswith("no: ") for l in out), [n for n, l in enumerate(out) if not l.startswith("no: ")] or len(other))
    # Damaged at random: it has to say yes or no, and may never stop.
    rng, damaged = random.Random(5), []
    for n in range(3000):
        d = bytearray(rng.choice(bodies[:7]))
        for _ in range(rng.randrange(1, 4)):
            at = rng.randrange(len(d)); how = rng.randrange(3)
            if how == 0: d[at] = rng.randrange(256)
            elif how == 1: del d[at:at + rng.randrange(1, 9)]
            else: d[at:at] = rng.randbytes(rng.randrange(1, 5))
            if not d: d = bytearray(b"{")
        damaged.append(bytes(d))
    out = seen("report", damaged); yes = sum(l.startswith("ok ") for l in out); ok("3,000 damaged reports get a yes or no, and never a crash [31]", len(out) == 3000, f"{yes} were still right")
    good = {n: (m, base64.b64decode(d)) for n, (m, d) in GOOD.items()}; good["png"] = ("image/png", png()); good["png with colors"] = ("image/png", png(extra=chunk(b"sRGB", b"\0") + chunk(b"gAMA", b"\0\0\xb1\x8f"))); good["log"] = ("text/plain", "one\ntwo\tthree é\n".encode())
    ok("honest pictures and logs are accepted", all(seen(m, [d]) == ["ok"] for m, d in good.values()), [n for n, (m, d) in good.items() if seen(m, [d]) != ["ok"]] or len(good))
    p, j, w = png(), good["jpeg"][1], good["webp"][1]; bad = {n: (m, base64.b64decode(d)) for n, (m, d) in BAD.items()}
    bad |= {"png with a note": ("image/png", png(extra=chunk(b"tEXt", b"Comment\0at home"))), "png with a place": ("image/png", png(extra=chunk(b"eXIf", b"MM\0*"))), "png that moves": ("image/png", png(extra=chunk(b"acTL", b"\0" * 8))), "png with an archive behind it": ("image/png", p + b"PK\3\4"), "png of 100,000 by 100,000": ("image/png", png(100000, 100000)), "png of 12,000 by 12,000": ("image/png", png(12000, 12000)), "png without a side": ("image/png", png(0, 8)), "png cut off": ("image/png", p[:-9]), "png that is a jpeg": ("image/png", j),
            "jpeg with a note": ("image/jpeg", j[:2] + b"\xff\xfe\0\7hello" + j[2:]), "jpeg with a page behind it": ("image/jpeg", j + b"<html>"), "jpeg with a small preview": ("image/jpeg", j[:20] + b"\xff\xe0\0\x0dJFXX\0\x13\1\1\0\0\0" + j[20:]), "jpeg cut off": ("image/jpeg", j[:-2]), "jpeg that is huge": ("image/jpeg", re.sub(rb"(\xff\xc0\0.\x08)....", lambda x: x[1] + b"\xff" * 4, j, flags=re.S)), "webp with something behind it": ("image/webp", w + b"xx"), "webp cut off": ("image/webp", w[:-3]), "webp that is huge": ("image/webp", (lambda x: x[:4] + (len(x) - 8).to_bytes(4, "little") + x[8:])(w[:12] + b"VP8X\x0a\0\0\0\0\0\0\0\xff\xff\xff\xff\xff\xff" + w[12:])),
            "a drawing with a program": ("image/png", b'<svg xmlns="http://www.w3.org/2000/svg"><script>1</script></svg>'), "a page": ("image/jpeg", b"<html><script>1</script>"), "a program": ("image/png", b"\x7fELF" + b"\0" * 60), "a log with bytes": ("text/plain", b"a\0b"), "a log in another code": ("text/plain", b"\xff\xfea\0"), "nothing": ("image/png", b""), "svg by name": ("image/svg+xml", b"<svg/>")}
    through = [n for n, (m, d) in bad.items() if not seen(m, [d])[0].startswith("no: ")]; ok("disguised, oversized, talkative and double files are refused [15][16][17]", not through, through or len(bad))
    count = 0
    for m, d in good.values():
        if m == "text/plain": continue
        many = []
        for n in range(400): x = bytearray(d); x[rng.randrange(len(x))] = rng.randrange(256); many.append(bytes(x[:rng.randrange(1, len(x) + 1)] if n % 4 == 0 else x))
        count += len(seen(m, many)) == 400
    ok("thousands of damaged pictures never stop the check", count == len(good) - 1)

def main(home):
    formats(home)
    base, i = Database(home / "base"), Identity(home); program = home / "support"; run(CODI, "build", HERE / "main.codi", "-o", program)
    where = {"id": "support", "address": "127.0.0.1", "port": 0, "names": ["127.0.0.1"], "proxy": True, "files_key_file": private(home / "files.key", b64(secrets.token_bytes(32))),
        "identity": {"issuer": i.issuer, "key_file": str(home / "support.key"), "people": ["support-web", "drive-android"], "programs": {"backup-worker": "backup"}},
        "database": {"host": "127.0.0.1", "port": base.port, "name": "support", "owner": {"name": "support_owner", "password_file": private(home / "owner.word", base.words["support_owner"])}, "server": {"name": "support_server", "password_file": private(home / "server.word", base.words["support_server"])}, "keeper": {"name": "support_keeper", "password_file": private(home / "keeper.word", base.words["support_keeper"])}}}
    settings = home / "settings.json"; settings.write_text(json.dumps(where))
    fails = lambda *a, change=None: (settings.write_text(json.dumps({**where, **(change or {})})), subprocess.run([program, *a], capture_output=True, text=True, env={}, timeout=20), settings.write_text(json.dumps(where)))[1]
    ok("it does not start before the database is prepared", "not prepared" in fails("serve", settings).stderr)
    ok("preparing makes the tables once", run(program, "prepare", settings) == b"4 new steps\n" and run(program, "prepare", settings) == b"0 new steps\n")
    (home / "files.key").chmod(0o644); r = fails("serve", settings); (home / "files.key").chmod(0o600); ok("a key that others can read is refused [33]", "others can read" in r.stderr and r.returncode == 1)
    ok("the account that could rewrite the record is refused [32]", "could change the record" in fails("serve", settings, change={"database": {**where["database"], "server": where["database"]["owner"]}}).stderr)
    ok("an Identity without encryption elsewhere is refused", "https" in fails("serve", settings, change={"identity": {**where["identity"], "issuer": "http://identity.example"}}).stderr)
    begin(home, program, where, i, base); boss = Person(i, "boss", ALL + " " + DESK); run(program, "administrator", settings, boss.sub); ok("whoever has the server in hand can do it with a command too", base.sql("select count(*) from people where role = 'administrator'") == "1")
    s = Server(program, settings, home / "log"); alex, kim, sam, robin = (Person(i, n) for n in ("alex", "kim", "sam", "robin"))
    helper = Person(i, "helper", ALL + " " + DESK); robot = Person(i, "robot", "support.reports.create", "backup-worker", auth_time=None)

    # ---- who is asking (borders 1 and 4) ----
    places = [("GET", "/v1/tickets"), ("GET", "/v1/tickets/1"), ("GET", f"/v1/reports/{new()}"), ("PUT", f"/v1/reports/{new()}"), ("PUT", "/v1/files/" + "a" * 64), ("GET", "/v1/tickets/1/files/1"), ("DELETE", "/v1/tickets/1/files"), ("PUT", f"/v1/tickets/1/messages/{new()}"), ("PUT", "/v1/tickets/1/state"), ("GET", "/v1/desk/me"), ("GET", "/v1/desk/tickets"), ("GET", "/v1/desk/tickets/1"), ("PUT", "/v1/desk/tickets/1/state"), ("PUT", f"/v1/desk/tickets/1/notes/{new()}"), ("GET", "/v1/desk/people"), ("PUT", "/v1/desk/people/1"), ("GET", "/v1/desk/changes"), ("GET", "/v1/desk/choices"), ("PUT", "/v1/desk/choices"), ("PUT", "/v1/desk/people/1/reports"), ("PUT", "/v1/desk/tickets/1/deletion"), ("GET", "/v1/me"), ("GET", "/v1/nothing")]
    ok("a stranger is refused everywhere [1]", all(s.ask(m, p, b"{}" if m == "PUT" else None)[0] == 401 for m, p in places), len(places)); ok("the health check says nothing else", s.ask("GET", "/health") == (200, b"ok\n") and s.ask("GET", "/")[0] == 404)
    ok("a right sign-in gets in", s.ask("GET", "/v1/tickets", who=alex) == (200, []), i.asked); c = i.claims(alex.sub, ALL); now = int(time.time()); good = alex.token()
    cut = lambda t, n, f: ".".join(f(x) if k == n else x for k, x in enumerate(t.split(".")))
    tokens = {"no token at all": "", "nonsense": "abc", "two parts": "a.b", "changed": cut(good, 1, lambda x: b64(json.dumps({**c, "sub": boss.sub}).encode())), "without a signature": cut(good, 2, lambda x: ""), "signed by nobody": b64(b'{"alg":"none","typ":"at+jwt"}') + "." + b64(json.dumps(c).encode()) + ".", "signed with an unknown key": i.other.token(c), "unknown key under the known name": i.other.token(c, {"kid": "one"}),
        "an ID token": i.key.token(c, {"typ": "JWT"}), "no type": i.key.token(c, {"typ": None}), "another way to sign": i.key.token(c, {"alg": "HS256"}), "for another service": i.key.token({**c, "aud": "drive-api"}), "for two services": i.key.token({**c, "aud": ["support-api", "drive-api"]}), "for nobody": i.key.token({k: v for k, v in c.items() if k != "aud"}), "from another Identity": i.key.token({**c, "iss": i.issuer + "x"}),
        "expired": i.key.token({**c, "iat": now - 400, "exp": now - 100}), "good for an hour": i.key.token({**c, "exp": now + 3600}), "from the future": i.key.token({**c, "iat": now + 100, "exp": now + 200}), "no end": i.key.token({k: v for k, v in c.items() if k != "exp"}), "no beginning": i.key.token({k: v for k, v in c.items() if k != "iat"}), "an app that is not listed": i.key.token({**c, "client_id": "evil", "azp": "evil"}), "two apps": i.key.token({**c, "azp": "drive-android"}), "nobody": i.key.token({**c, "sub": ""}),
        "bound to a device": i.key.token({**c, "cnf": {"jkt": "x"}}), "passed on": i.key.token({**c, "act": {"sub": "x"}}), "a person without a sign-in time": i.key.token({k: v for k, v in c.items() if k != "auth_time"}), "a program with a sign-in time": i.key.token({**c, "client_id": "backup-worker", "azp": "backup-worker"}), "very long": good + "a" * 20000, "with a second line": good + "&token=x"}
    asked = i.asked; let = [n for n, t in tokens.items() if s.ask("GET", "/v1/tickets", who=t or None)[0] not in (401, 431)]; ok("wrong tokens are refused, without asking Identity about them [1]", not let and i.asked == asked, let or len(tokens))
    ok("a password in place of a token is refused", s.ask("GET", "/v1/tickets", headers={"Authorization": "Basic " + base64.b64encode(b"alex:x").decode()})[0] == 401)
    t = kim.token(jti=new()); a = s.ask("GET", "/v1/tickets", who=t)[0]; i.ended.add(t); b = s.ask("GET", "/v1/tickets", who=t)[0]; ok("a sign-out counts at the next request [4]", (a, b) == (200, 401)); i.ended.add(kim.sub); ok("a blocked account counts at the next request [4]", s.ask("GET", "/v1/tickets", who=kim)[0] == 401); i.ended.discard(kim.sub)
    i.down = True; ok("without Identity nobody gets in, and it is no error of the person [1]", s.ask("GET", "/v1/tickets", who=alex)[0] == 503 and s.last["Retry-After"] == "10"); i.down = False
    for lie, name in (({"active": "yes"}, "an unclear yes"), ({"sub": "someone"}, "an answer about somebody else")): i.lies = lie; ok(f"{name} from Identity is no yes", s.ask("GET", "/v1/tickets", who=alex)[0] == 503)
    i.lies = {}; fetched = i.fetched; [s.ask("GET", "/v1/tickets", who=tokens["signed with an unknown key"]) for _ in range(30)]; ok("nonsense can't make it fetch keys all the time", i.fetched <= fetched + 1, i.fetched - fetched)
    ok("reading and writing are separate permissions", s.ask("PUT", f"/v1/reports/{new()}", report(), Person(i, "r", "support.tickets.read"))[0] == 403 and s.ask("GET", "/v1/tickets", who=Person(i, "w", "support.tickets.write"))[0] == 403 and s.ask("GET", "/v1/tickets", who=Person(i, "x", "support.tickets support.*"))[0] == 403)

    # ---- reports and receipts (borders 1 and 7) ----
    n1, body = new(), report("The folder \"Größe\" 🐞 stays empty", summary="Folder is empty"); st, r = s.ask("PUT", f"/v1/reports/{n1}", body, alex)
    ok("a report gets a receipt with its checksum", st == 201 and {k: r[k] for k in ("requestId", "destinationId", "status", "sha256")} == {"requestId": n1, "destinationId": "support", "status": "accepted", "sha256": sha(body)} and re.fullmatch(r"\d+", r["reference"]) and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?Z", r["receivedAt"]) and len(r) == 6)
    A = int(r["reference"]); ok("sending it again gives the same receipt", s.ask("PUT", f"/v1/reports/{n1}", body, alex) == (200, r)); ok("asking gives the same receipt", s.ask("GET", f"/v1/reports/{n1}", who=alex) == (200, r)); ok("other words under the same number are refused", s.ask("PUT", f"/v1/reports/{n1}", report("other"), alex)[0] == 409)
    q = new(); ok("a number that never arrived is named as unknown", s.ask("GET", f"/v1/reports/{q}", who=alex) == (200, {"requestId": q, "destinationId": "support", "status": "unknown"}))
    ok("somebody else's number is as unknown as any [3]", s.ask("GET", f"/v1/reports/{n1}", who=sam) == (200, {"requestId": n1, "destinationId": "support", "status": "unknown"})); st, r2 = s.ask("PUT", f"/v1/reports/{n1}", report("Sam's own"), sam); ok("two people can use the same number, and neither notices [3]", st == 201 and r2["reference"] != r["reference"] and s.ask("GET", f"/v1/reports/{n1}", who=alex)[1] == r); S = int(r2["reference"])
    gate, out = threading.Barrier(12), []
    def one(k): gate.wait(); out.append(s.ask("PUT", f"/v1/reports/{q}", report("at once"), alex))
    with ThreadPoolExecutor(12) as pool: list(pool.map(one, range(12)))
    ok("12 at the same moment make one ticket", sorted(x[0] for x in out) == [200] * 11 + [201] and len({x[1]["reference"] for x in out}) == 1, sorted({x[0] for x in out}))
    for name, b in {"nothing": b"", "no report": b"hello", "an older version": body.replace(b'"schemaVersion":3', b'"schemaVersion":2')}.items(): ok(f"refused: {name}", s.ask("PUT", f"/v1/reports/{new()}", b, alex)[0] == 400)
    ok("refused: a report that is too long", s.ask("PUT", f"/v1/reports/{new()}", b"x" * 70000, alex)[0] == 413); ok("refused: a wrong request number", s.ask("PUT", "/v1/reports/1", body, alex)[0] == 400 and s.ask("PUT", f"/v1/reports/{n1.upper()}", body, alex)[0] == 400)

    # ---- files (border 3) ----
    pic, log = png(seed=1), "line one\nline two\n".encode(); put = lambda who, d, m, name=None: s.ask("PUT", "/v1/files/" + (name or sha(d)), d, who, {"Content-Type": m})
    rf = new(); bf = report("With a picture", evidence=[named(pic, label="One line shows"), named(log, "text/plain")]); st, x = s.ask("PUT", f"/v1/reports/{rf}", bf, alex); ok("no receipt before the files are there", st == 409 and x["missing"] == [sha(pic), sha(log)] and s.ask("GET", f"/v1/reports/{rf}", who=alex)[1]["status"] == "unknown")
    ok("files are kept", put(alex, pic, "image/png") == (200, {"sha256": sha(pic), "size": len(pic)}) and put(alex, pic, "image/png")[0] == 200 and put(alex, log, "text/plain")[0] == 200); st, x = s.ask("PUT", f"/v1/reports/{rf}", bf, alex); F = int(x["reference"]); ok("then there is a receipt", st == 201)
    ok("the picture comes back with the same bytes, and never as a page", s.ask("GET", f"/v1/tickets/{F}/files/1", who=alex) == (200, pic) and s.last["Content-Disposition"] == "attachment" and "sandbox" in s.last["Content-Security-Policy"] and s.last["X-Content-Type-Options"] == "nosniff"); ok("nobody else gets it [18]", all(s.ask("GET", f"/v1/tickets/{F}/files/{k}", who=w)[0] in (401, 404) for w in (sam, None) for k in (1, 2)))
    ok("somebody else's file can't be borrowed", s.ask("PUT", f"/v1/reports/{new()}", bf, sam)[1].get("missing") == [sha(pic), sha(log)]); ok("refused: a wrong checksum", put(alex, pic, "image/png", "a" * 64)[0] == 400); ok("refused: another kind than it says", put(alex, pic, "image/jpeg")[0] == 415 and put(alex, b"<svg/>", "image/svg+xml")[0] == 415); ok("refused: a file that is too big", put(alex, b"a" * 100001, "text/plain")[0] == 413)
    ok("the size in the report has to be right", s.ask("PUT", f"/v1/reports/{new()}", report(evidence=[{**named(pic), "size": 5}]), alex)[0] == 409)
    big = png(extra=b"", seed=2); big = big[:-12] + chunk(b"IDAT", random.Random(3).randbytes(9_900_000)) + big[-12:]
    with ThreadPoolExecutor(10) as pool: res = list(pool.map(lambda k: put(Person(i, f"p{k}"), big, "image/png")[0], range(10)))
    ok("many large files at once wait for their turn, and all arrive", res == [200] * 10, f"{s.memory('VmHWM'):.0f} MB at most"); hoard = Person(i, "hoard"); res = []
    for k in range(8): res.append(put(hoard, big[:-12] + chunk(b"IDAT", bytes([k])) + big[-12:], "image/png")[0])
    ok("nobody can fill the disk with files that no report names [40]", res == [200] * 6 + [429] * 2, res)
    bg = report("Large", evidence=[named(big)]); w = Person(i, "wide"); put(w, big, "image/png"); G = int(s.ask("PUT", f"/v1/reports/{new()}", bg, w)[1]["reference"])
    with ThreadPoolExecutor(12) as pool: res = list(pool.map(lambda k: s.ask("GET", f"/v1/tickets/{G}/files/1", who=w) == (200, big), range(12)))
    ok("a large file comes back the same to 12 who ask at once", all(res)); ok("22 large files later it still needs little memory", s.memory("VmHWM") < 100 and s.memory("VmRSS") < 50, f"{s.memory('VmHWM'):.0f} MB at most, {s.memory('VmRSS'):.0f} MB after it")
    raw = b"".join(p.read_bytes() for p in (home / "base" / "d" / "base").rglob("*") if p.is_file()) if base.sql("checkpoint") == "" else b""; ok("files are locked where they are stored [33]", pic[30:200] not in raw and b"line one\nline two" not in raw and b"With a picture" in raw)

    # ---- one person and another (borders 1 and 4) ----
    ok("everybody sees only their own [2]", {t["number"] for t in s.ask("GET", "/v1/tickets", who=sam)[1]} == {S} and A in {t["number"] for t in s.ask("GET", "/v1/tickets", who=alex)[1]}); m = {"text": "Any news?"}
    tries = lambda n: [("GET", f"/v1/tickets/{n}", None), ("GET", f"/v1/tickets/{n}/files/1", None), ("DELETE", f"/v1/tickets/{n}/files", None), ("PUT", f"/v1/tickets/{n}/messages/{new()}", m), ("PUT", f"/v1/tickets/{n}/state", {"turn": 1, "state": "closed", "reason": "withdrawn"})]
    mine, none = [s.ask(*t, sam) for t in tries(A)], [s.ask(*t, sam) for t in tries(999999)]; ok("the ticket of another is like one that does not exist [2]", mine == none and all(x[0] == 404 for x in mine)); ok("nothing of it was changed", base.sql(f"select state, turn from tickets where id = {A}") == "new|1" and base.sql(f"select count(*) from messages where ticket = {A}") == "0")
    ok("a person is nobody in the desk, whatever the app may do [5]", all(s.ask(meth, p, b"{}" if meth == "PUT" else None, Person(i, "p", ALL + " " + DESK))[0] == 403 for meth, p in places if "/desk/" in p) and s.ask("GET", "/v1/desk/tickets", who=alex)[0] == 403)

    # ---- the desk ----
    st, r = s.ask("PUT", f"/v1/reports/{new()}", report("A folder of somebody else opens", "security-report"), alex); X = int(r["reference"]); M = int(s.ask("PUT", f"/v1/reports/{new()}", report("Songs skip", product="music"), sam)[1]["reference"]); N = int(s.ask("PUT", f"/v1/reports/{new()}", report("Where is it?", "help-request", None), sam)[1]["reference"])
    seen = lambda w: {t["number"] for t in s.ask("GET", "/v1/desk/tickets", who=w)[1]}; ok("the administrator sees all", {A, S, F, X, M, N} <= seen(boss) and s.ask("GET", "/v1/desk/me", who=boss)[1] == {"role": "administrator"})
    s.ask("GET", "/v1/tickets", who=helper); folk = {p["name"]: p for p in s.ask("GET", "/v1/desk/people", who=boss)[1]}; H, B = folk["Helper"]["id"], folk["Boss"]["id"]; ok("names come from Identity", {"Alex", "Sam", "Boss", "Helper"} <= set(folk))
    make = lambda w, p, role, products=(): s.ask("PUT", f"/v1/desk/people/{p}", {"role": role, "products": list(products)}, w)[0]
    ok("only an administrator makes helpers", make(alex, H, "helper", ["drive"]) == 403 and make(helper, H, "administrator") == 403); ok("and has to have signed in just now", make(boss.token(auth_time=int(time.time()) - 900), H, "helper", ["drive"]) == 403); ok("nobody changes their own role", make(boss, B, "person") == 403); ok("refused: roles that make no sense", [make(boss, H, "king"), make(boss, H, "person", ["drive"]), make(boss, H, "helper", ["../x"]), make(boss, 99999, "helper")] == [400, 400, 400, 404])
    ok("a helper is made", make(boss, H, "helper", ["drive"]) == 200); v = seen(helper); ok("a helper sees their products, and never a security report [5]", {A, S, F} <= v and not v & {X, M, N}, sorted(v & {A, S, F, X, M, N}))
    desk = lambda n: [("GET", f"/v1/desk/tickets/{n}", None), ("GET", f"/v1/desk/tickets/{n}/files/1", None), ("PUT", f"/v1/desk/tickets/{n}/messages/{new()}", m), ("PUT", f"/v1/desk/tickets/{n}/notes/{new()}", m), ("PUT", f"/v1/desk/tickets/{n}/state", {"turn": 1, "state": "looking"})]
    ok("what a helper may not see is like nothing, in every function [5]", all([s.ask(*t, helper) for t in desk(n)] == [s.ask(*t, helper) for t in desk(999999)] for n in (X, M, N)) and base.sql(f"select count(*) from tickets where id in ({X},{M},{N}) and turn > 1") == "0"); ok("people and changes are for the administrator only", s.ask("GET", "/v1/desk/people", who=helper)[0] == 403 and s.ask("GET", "/v1/desk/changes", who=helper)[0] == 403)
    ok("reading in the desk does not allow writing", s.ask("PUT", f"/v1/desk/tickets/{A}/state", {"turn": 1, "state": "looking"}, boss.token(scope="support.desk.read"))[0] == 403)
    secret, k = "NOTE-" + secrets.token_hex(8), new(); ok("a note is kept, once", [s.ask("PUT", f"/v1/desk/tickets/{A}/notes/{k}", {"text": secret}, helper)[0] for _ in range(2)] == [201, 200] and [n["text"] for n in s.ask("GET", f"/v1/desk/tickets/{A}", who=boss)[1]["notes"]] == [secret])
    k = new(); ok("an answer arrives, once", [s.ask("PUT", f"/v1/desk/tickets/{A}/messages/{k}", {"text": "Which version?"}, helper)[0] for _ in range(2)] == [201, 200]); ok("an answer number is not used twice", s.ask("PUT", f"/v1/desk/tickets/{A}/messages/{k}", {"text": "Other"}, helper)[0] == 409)
    t = s.ask("GET", f"/v1/tickets/{A}", who=alex)[1]; ok("the person reads it, with a name", [(x["support"], x["name"], x["text"]) for x in t["messages"]] == [(True, "Helper", "Which version?")] and t["report"]["fields"]["summary"] == "Folder is empty" and "notes" not in t); ok("no note reaches the person anywhere [6]", not any(secret in json.dumps(s.ask("GET", p, who=alex)[1]) for p in ("/v1/tickets", f"/v1/tickets/{A}", f"/v1/reports/{n1}")))
    state = lambda w, n, turn, st, reason=None, d="desk/": s.ask("PUT", f"/v1/{d}tickets/{n}/state", {"turn": turn, "state": st, **({"reason": reason} if reason else {})}, w)
    ok("the desk moves a ticket on", state(helper, A, 1, "waiting") == (200, {"turn": 2})); ok("two at once don't overwrite each other", state(boss, A, 1, "fixing")[0] == 409); ok("refused: states that make no sense", [state(boss, A, 2, "gone")[0], state(boss, A, 2, "closed")[0], state(boss, A, 2, "closed", "because")[0], state(boss, A, 2, "new", "fixed")[0]] == [400] * 4)
    s.ask("PUT", f"/v1/tickets/{A}/messages/{new()}", {"text": "1.4.0"}, alex); t = s.ask("GET", f"/v1/tickets/{A}", who=alex)[1]; ok("an answer moves on what waited for it", (t["state"], t["turn"]) == ("looking", 3)); ok("a person can't say that it works before there is a fix", state(alex, A, 3, "closed", "fixed", "")[0] == 404 and state(alex, A, 3, "fixing", None, "")[0] == 403)
    state(boss, A, 3, "check"); ok("the person says whether a fix works", state(alex, A, 4, "looking", None, "")[0] == 200 and state(boss, A, 5, "check")[0] == 200 and state(alex, A, 6, "closed", "fixed", "")[0] == 200); s.ask("PUT", f"/v1/tickets/{A}/messages/{new()}", {"text": "It is back"}, alex); ok("writing again opens it again", s.ask("GET", f"/v1/tickets/{A}", who=alex)[1]["state"] == "new"); ok("a person can take a ticket back", state(alex, A, 8, "closed", "withdrawn", "") == (200, {"turn": 9}))
    ok("refused: empty, long and strange messages", [s.ask("PUT", f"/v1/tickets/{A}/messages/{new()}", b, alex)[0] for b in ({"text": " "}, {"text": "x" * 8001}, {"text": "a\0"}, {}, b"no", {"text": 5})] == [400] * 6)
    ok("a person deletes their pictures, and they are gone [34]", s.ask("DELETE", f"/v1/tickets/{F}/files", who=alex)[0] == 200 and s.ask("GET", f"/v1/tickets/{F}/files/1", who=alex)[0] == 404 and s.ask("GET", f"/v1/desk/tickets/{F}/files/1", who=boss)[0] == 404 and base.sql(f"select count(*) from files where sha256 in ('{sha(pic)}', '{sha(log)}')") == "0" and all(f["removed"] for f in s.ask("GET", f"/v1/tickets/{F}", who=alex)[1]["files"])); ok("the receipt is still true after that", s.ask("PUT", f"/v1/reports/{rf}", bf, alex)[0] == 200)
    make(boss, H, "person"); ok("a helper who is one no more is out at once", s.ask("GET", "/v1/desk/tickets", who=helper)[0] == 403)

    # ---- programs without a person (border 8) ----
    ok("a program reports a problem of its own product [29]", s.ask("PUT", f"/v1/reports/{new()}", report("Disk is full", product="backup"), robot)[0] == 201); ok("and nothing else [29]", [s.ask("PUT", f"/v1/reports/{new()}", report(), robot)[0], s.ask("PUT", f"/v1/reports/{new()}", report("x", "help-request", "backup"), robot)[0], s.ask("GET", "/v1/tickets", who=robot)[0], s.ask("GET", "/v1/desk/tickets", who=robot)[0]] == [403] * 4)
    greedy = Person(i, "robot2", ALL + " " + DESK, "backup-worker", auth_time=None); ok("more permissions don't help it", [s.ask(meth, p, b"{}" if meth == "PUT" else None, greedy)[0] for meth, p in places] == [403] * len(places)); robot.t = None
    res = [s.ask("PUT", f"/v1/reports/{new()}", report(f"Again {n}", product="backup"), robot)[0] for n in range(70)]; ok("a program that crashes without end is slowed down, and others still get through [40]", res[:59] == [201] * 59 and set(res[59:]) == {429} and s.ask("PUT", f"/v1/reports/{new()}", report("Me too"), alex)[0] == 201, res.count(201))

    rush = Person(i, "rush"); rush.token()
    with ThreadPoolExecutor(12) as pool: res = list(pool.map(lambda n: s.ask("PUT", f"/v1/reports/{new()}", report(f"Quick {n}"), rush)[0], range(72)))
    ok("the limit holds also for many at the same moment [40]", res.count(201) == 60 and res.count(429) == 12, (res.count(201), res.count(429)))
    crowd = [Person(i, f"crowd{n}") for n in range(12)]; [s.ask("GET", "/v1/tickets", who=w) for w in crowd]; lost = lambda: (time.sleep(1.5), int(base.sql("select xact_rollback from pg_stat_database where datname = 'support'")))[1]; before = lost()
    with ThreadPoolExecutor(12) as pool: res = list(pool.map(lambda n: s.ask("PUT", f"/v1/reports/{new()}", report(f"Crowd {n}"), crowd[n % 12])[0], range(480)))
    ok("strangers' reports never get in each other's way", res == [201] * 480 and lost() == before, lost() - before)

    hold = threading.Thread(target=lambda: base.sql(f"begin; select 1 from people where subject = '{crowd[0].sub}' for no key update; select pg_sleep(2); commit")); hold.start(); time.sleep(.5); start = time.monotonic(); a = s.ask("PUT", f"/v1/reports/{new()}", report("Beside"), crowd[1])[0]; beside = time.monotonic() - start; b = s.ask("PUT", f"/v1/reports/{new()}", report("In turn"), crowd[0])[0]; turn = time.monotonic() - start; hold.join()
    ok("one person's reports come one after another, and nobody else waits for them", (a, b) == (201, 201) and beside < .5 and turn > 1, f"{beside:.2f} s and {turn:.2f} s")

    # ---- what is kept (border 7) ----
    log_ = s.ask("GET", "/v1/desk/changes", who=boss)[1]; what = [c["what"] for c in log_]; ok("every change is written down, with who, and old and new [32]", {"administrator", "reported", "message", "note", "state", "role", "evidence deleted"} <= set(what) and next(c for c in log_ if c["what"] == "role") | {"id": 0, "at": 0} == {"id": 0, "at": 0, "who": "Boss", "address": "127.0.0.1", "about": "Helper", "what": "role", "old": "person", "new": "helper drive", "ticket": None})
    ok("the server's own account can't change the record [32]", all(base.sql(q, "support_server", fine=False) != 0 for q in ("update changes set what = 'x'", "delete from changes", "truncate changes", "drop table changes", "alter table changes add x int", "delete from tickets", "update tickets set report = ''", "delete from messages", "update messages set text = ''", "delete from notes", "create table x (y int)", "update codi_upgrade set done = 0")) and base.sql("select 1", "support_server") == "1")
    before = base.sql(f"select state, turn from tickets where id = {S}"); base.sql("revoke insert on changes from support_server"); st = state(boss, S, 1, "looking")[0]; up = s.ask("PUT", f"/v1/reports/{new()}", report(), sam)[0]; count = base.sql("select count(*) from tickets"); base.sql("grant insert on changes to support_server"); ok("a change that can't be recorded is not made [32]", (st, up) == (503, 503) and base.sql(f"select state, turn from tickets where id = {S}") == before and base.sql("select count(*) from tickets") == count)
    s.ask("GET", "/v1/tickets", who=alex, headers={"X-Forwarded-For": "10.9.9.9, 192.0.2.7"}); s.ask("PUT", f"/v1/tickets/{A}/messages/{new()}", {"text": "from afar"}, alex, {"X-Forwarded-For": "10.9.9.9, 192.0.2.7"}); ok("the address is the one that the program in front saw", base.sql("select address from changes order by id desc limit 1") == "192.0.2.7")
    ok("another website can't make a browser change something [8]", s.ask("PUT", f"/v1/tickets/{A}/messages/{new()}", m, alex, {"Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"})[0] == 403); ok("another name for this server is refused", s.ask("GET", "/v1/tickets", who=alex, headers={"Host": "evil.example"})[0] >= 400)
    ok("other ways to ask are refused", [s.ask(x, "/v1/tickets", None, alex)[0] for x in ("POST", "PATCH")] == [405, 405])

    # ---- what has been kept long enough [34] ----
    keep = lambda **days: fails("keep", settings, change={"keep_days": days} if days else None)
    old, kept_pic, words = Person(i, "old"), png(seed=77), "OLD-" + secrets.token_hex(8); put(old, kept_pic, "image/png"); ko = new(); kb = report(words, evidence=[named(kept_pic, label="LABEL-" + words)]); rec = s.ask("PUT", f"/v1/reports/{ko}", kb, old)[1]; O = int(rec["reference"])
    put(old, kept_pic, "image/png"); P = int(s.ask("PUT", f"/v1/reports/{new()}", report("Still open", evidence=[named(kept_pic)]), old)[1]["reference"]); s.ask("PUT", f"/v1/tickets/{O}/messages/{new()}", {"text": "SAID-" + words}, old); s.ask("PUT", f"/v1/desk/tickets/{O}/notes/{new()}", {"text": "NOTED-" + words}, boss); state(boss, O, 1, "closed", "answered")
    base.sql(f"update changes set at = now()"); r = keep(); ok("nothing is deleted before its time", r.stdout == "deleted 0 files, 0 conversations and 0 addresses\n" and s.ask("GET", f"/v1/tickets/{O}/files/1", who=old) == (200, kept_pic), r.stdout + r.stderr)
    age = lambda n, d: base.sql(f"update tickets set changed = now() - interval '{d} days' where id = {n}"); age(O, 31); age(P, 900); r = keep(); ok("pictures of a closed ticket go after 30 days, and only those", r.stdout.startswith("deleted 1 files, 0 conv") and s.ask("GET", f"/v1/tickets/{O}/files/1", who=old)[0] == 404 and s.ask("GET", f"/v1/tickets/{P}/files/1", who=old) == (200, kept_pic) and s.ask("GET", f"/v1/tickets/{O}", who=old)[1]["messages"][0]["text"] == "SAID-" + words, r.stdout + r.stderr)
    age(O, 366); r = keep(); t = s.ask("GET", f"/v1/tickets/{O}", who=old)[1]; ok("the conversation goes after a year, and the open ticket stays", "1 conversations" in r.stdout and t["report"] is None and t["title"] == "" and t["messages"] == [] and t["emptied"] and s.ask("GET", f"/v1/desk/tickets/{O}", who=boss)[1]["notes"] == [] and s.ask("GET", f"/v1/tickets/{P}", who=old)[1]["report"]["fields"]["description"] == "Still open", r.stdout + r.stderr)
    ok("no word of it is left in any table", all(base.sql(f"select count(*) from {n} x where to_jsonb(x)::text like '%{words}%' or to_jsonb(x)::text like '%{words.encode().hex()}%'") == "0" for n in ("tickets", "messages", "notes", "evidence", "changes", "files")) and base.sql("select count(*) from tickets where convert_from(report, 'UTF8') like '%Still open%'") == "1"); ok("its receipt is still true", s.ask("PUT", f"/v1/reports/{ko}", kb, old) == (200, rec) and s.ask("GET", f"/v1/reports/{ko}", who=old) == (200, rec))
    ok("nobody writes into what is over", s.ask("PUT", f"/v1/tickets/{O}/messages/{new()}", {"text": "Hello?"}, old)[0] == 409 and s.ask("PUT", f"/v1/desk/tickets/{O}/notes/{new()}", {"text": "x"}, boss)[0] == 409 and state(boss, O, 2, "new")[0] == 409); ok("a second run finds nothing more", keep().stdout == "deleted 0 files, 0 conversations and 0 addresses\n")
    had = base.sql("select count(*) from changes"); base.sql("update changes set at = now() - interval '31 days'"); r = keep(); ok("old addresses go, and the record itself stays", base.sql("select count(*) from changes where address is not null") == "0" and int(base.sql("select count(*) from changes")) == int(had) + 1 and "0 addresses" not in r.stdout, r.stdout.strip()); ok("what was deleted is written down", base.sql("select string_agg(distinct what, ',' order by what) from changes where who is null") == "addresses deleted,administrator,conversation deleted,evidence deleted")
    ok("times that make no sense delete nothing", all("1 to 3650" in keep(**d).stderr for d in ({"addresses": 0}, {"addresses": 99999}, {"addresses": "soon"}))); ok("choices that stand in the settings are refused, not passed over", all("in Support Desk now" in x.stderr and x.returncode == 1 for x in (keep(evidence=30), keep(conversations=365), fails("serve", settings, change={"outside": True}))))
    ok("the keeper can delete, and nothing else [32]", all(base.sql(q, "support_keeper", fine=False) != 0 for q in ("update changes set what = 'x'", "delete from changes", "select * from messages", "select text from notes", "select sealed from pieces", "select * from people", "insert into tickets (owner, request, kind, title, digest, report) values (1, gen_random_uuid(), 'feedback', '', '', '')", "update tickets set state = 'new'", "delete from tickets", "update people set role = 'administrator'", "update choices set evidence_days = 7", "update tickets set delete_asked = now(), state = 'closed'")) and base.sql("update tickets set emptied = now()", "support_server", fine=False) != 0)
    again = Person(i, "again"); G2 = int(s.ask("PUT", f"/v1/reports/{new()}", report("Back again"), again)[1]["reference"]); state(boss, G2, 1, "closed", "answered"); age(G2, 400); s.ask("PUT", f"/v1/tickets/{G2}/messages/{new()}", {"text": "It is back"}, again); ok("a ticket that was opened again starts anew", keep().stdout.startswith("deleted 0 files, 0 conv") and s.ask("GET", f"/v1/tickets/{G2}", who=again)[1]["state"] == "new")

    # ---- the form without sign-in (border 2) ----
    form = lambda text="I cannot sign in", name="Kim", num=None, frm="198.51.100.1", **k: s.ask("PUT", f"/v1/outside/messages/{num or new()}", {"text": text, **({"name": name} if name else {}), **k}, None, {"X-Forwarded-For": frm})
    ok("the form is off until somebody turns it on", form()[0] == 404 and s.ask("GET", "/v1/outside/answer", headers={"X-Support-Code": "A" * 16})[0] == 404 and base.sql("select count(*) from tickets where outside_name is not null") == "0")
    FIRST = {"who": "everyone", "outside": False, "evidence_days": 30, "words_days": 365}; chosen = lambda w=boss: s.ask("GET", "/v1/desk/choices", who=w)
    def choose(w=boss, turn=None, **new_): now = chosen()[1]; return s.ask("PUT", "/v1/desk/choices", {**now, "turn": turn or now["turn"], **new_}, w)
    ok("the first choices are those that were approved", chosen() == (200, {**FIRST, "turn": 1}), chosen()[1]); st = choose(outside=True); ok("turning it on counts at once", st == (200, {**FIRST, "outside": True, "turn": 2})); q = new(); st, r = form(num=q); code = r.get("code", ""); ok("a message gets a private code", st == 201 and re.fullmatch(r"([2-9A-HJ-NP-Z]{4} ){3}[2-9A-HJ-NP-Z]{4}", code) and list(r) == ["code"], r)
    see = lambda c, frm="198.51.100.1": s.ask("GET", "/v1/outside/answer", headers={"X-Support-Code": c, "X-Forwarded-For": frm})
    ok("the code opens it, however it is typed", [see(c)[0] for c in (code, code.lower(), code.replace(" ", ""), code.replace(" ", "-"))] == [200] * 4 and see(code)[1]["text"] == "I cannot sign in"); ok("only a checksum of the code is kept [12]", all(base.sql(f"select count(*) from {n} x where to_jsonb(x)::text ilike '%{code.replace(' ', '')}%' or to_jsonb(x)::text ilike '%{code}%'") == "0" for n in ("tickets", "changes", "people")))
    known, unknown = form("x", "Alex", frm="198.51.100.2"), form("x", "Nobody at all", frm="198.51.100.3"); ok("names of people with and without an account get the same answer [11]", known[0] == unknown[0] == 201 and list(known[1]) == list(unknown[1]))
    st, r2 = form(num=q); ok("when the answer got lost, sending again gives a new code for the same message", st == 201 and see(code)[0] == 404 and see(r2["code"])[1]["text"] == "I cannot sign in" and base.sql(f"select count(*) from tickets where request = '{q}'") == "1"); code = r2["code"]; ok("other words under that number are refused", form("other", num=q)[0] == 409 and form(name="Sam", num=q)[0] == 409 and see(code)[0] == 200)
    line = next(t for t in s.ask("GET", "/v1/desk/tickets?after=" + str(int(base.sql("select min(id) from tickets where outside_name is not null")) - 1), who=boss)[1] if t["written_name"] == "Kim"); K = line["number"]; ok("the desk is told that nobody knows who this is [10]", line["outside"] is True and line["from"] is None and all(t["outside"] is (t["from"] is None) and (t["outside"] or t["written_name"] is None) for t in s.ask("GET", "/v1/desk/tickets", who=boss)[1]))
    make(boss, H, "helper", ["drive"]); ok("a helper does not see it, and nobody is made of it", K not in seen(helper) and s.ask("GET", f"/v1/desk/tickets/{K}", who=helper)[0] == 404 and None not in [p["name"] for p in s.ask("GET", "/v1/desk/people", who=boss)[1]] and make(boss, int(base.sql("select id from people where role = 'outside'")), "administrator") == 404)
    s.ask("PUT", f"/v1/desk/tickets/{K}/notes/{new()}", {"text": secret}, boss); s.ask("PUT", f"/v1/desk/tickets/{K}/messages/{new()}", {"text": "I will call you on the number that I have."}, boss); v = see(code)[1]; ok("the answer is there, and no note [6]", [(m["support"], m["name"], m["text"]) for m in v["messages"]] == [(True, "Boss", "I will call you on the number that I have.")] and secret not in json.dumps(v) and set(v) == {"text", "at", "state", "turn", "messages"})
    say = lambda c, text, frm="198.51.100.1": s.ask("PUT", f"/v1/outside/answer/messages/{new()}", {"text": text}, None, {"X-Support-Code": c, "X-Forwarded-For": frm}); ok("its owner can answer, and what they write has no name", say(code, "Thank you")[0] == 201 and see(code)[1]["messages"][1] | {"at": 0} == {"support": False, "name": None, "text": "Thank you", "at": 0})
    ok("a code opens one conversation and nothing else [13]", all(s.ask(m, p, b"{}" if m == "PUT" else None, headers={"X-Support-Code": code})[0] == 401 for m, p in places) and all(s.ask("GET", "/v1/tickets", headers={"Authorization": "Bearer " + c})[0] == 401 for c in (code, code.replace(" ", ""))) and see(known[1]["code"])[1]["text"] == "x")
    ok("refused: empty, long and strange messages without sign-in", [form(" ")[0], form("x" * 2001)[0], form("a\0")[0], form(name=" ")[0], form(name="x" * 81)[0], form(name="a\nb")[0], form(num="1")[0], s.ask("PUT", f"/v1/outside/messages/{new()}", b"no")[0], s.ask("PUT", f"/v1/outside/messages/{new()}", b"x" * 70000)[0], form(text=5)[0]] == [400] * 10); ok("there are no files without sign-in", s.ask("PUT", "/v1/files/" + sha(pic), pic, None, {"Content-Type": "image/png"})[0] == 401)
    res = [see("".join(random.choices("23456789ABCDEFGHJKLMNPQRSTUVWXYZ", k=16)), "203.0.113.9") for _ in range(40)]; ok("guessing codes is slowed down [12]", [x[0] for x in res[:20]] == [404] * 20 and {x[0] for x in res[25:]} == {429}); ok("and the right code still works for its owner [12]", see(code)[0] == 200 and see(code, "203.0.113.10")[0] == 200)
    turn = see(code)[1]["turn"]; ok("\"Yes, it works\" closes it", s.ask("PUT", "/v1/outside/answer/done", {"turn": turn}, None, {"X-Support-Code": code})[0] == 200 and see(code)[1]["state"] == "closed"); age(K, 29); a = see(code)[0]; age(K, 31); ok("a code ends 30 days after that [13]", (a, see(code)[0]) == (200, 404) and say(code, "Hello?")[0] == 404)
    c2 = form("Second", frm="198.51.100.4")[1]["code"]; K2 = int(base.sql("select max(id) from tickets")); a = see(c2)[0]; ok("the desk can end a code at once [13]", a == 200 and s.ask("DELETE", f"/v1/desk/tickets/{K2}/code", who=helper)[0] == 404 and s.ask("DELETE", f"/v1/desk/tickets/{K2}/code", who=boss)[0] == 200 and see(c2)[0] == 404 and base.sql("select count(*) from changes where what = 'private code ended'") == "1")
    age(K, 400); keep(); ok("after a year the written name goes too [34]", base.sql(f"select outside_name is null and code is null and title = '' from tickets where id = {K}") == "t")
    ok("one address can't fill the form [14]", [form(f"m{n}", frm="198.51.100.77")[0] for n in range(7)] == [201] * 5 + [429] * 2); stop, fine = threading.Event(), []
    def calm():
        w = Person(i, "calm")
        while not stop.is_set() and len(fine) < 50: fine.append(s.ask("PUT", f"/v1/reports/{new()}", report("Me too"), w)[0]); time.sleep(.2)
    th = threading.Thread(target=calm); th.start()
    with ThreadPoolExecutor(16) as pool: res = list(pool.map(lambda n: form(f"flood {n}", frm=f"10.{n // 65536}.{n // 256 % 256}.{n % 256}")[0], range(10000)))
    stop.set(); th.join(); ok("10,000 messages from everywhere fill nothing, and signed-in people still get through [14]", res.count(201) <= 60 and set(res) == {201, 429} and fine and set(fine) == {201}, f"{res.count(201)} kept, {len(fine)} reports in the meantime")

    # ---- the choices of the administrator ----
    ok("only an administrator sees and changes the choices", [chosen(w)[0] for w in (alex, helper, robot, None)] == [403, 403, 403, 401] and [s.ask("PUT", "/v1/desk/choices", {**FIRST, "turn": 2}, w)[0] for w in (alex, helper, robot, None)] == [403, 403, 403, 401]); ok("and has to have signed in just now for that", choose(boss.token(auth_time=int(time.time()) - 900), who="chosen")[0] == 403 and choose(boss.token(scope="support.desk.read"), who="chosen")[0] == 403)
    was, had = chosen()[1], base.sql("select count(*) from changes"); bad = [dict(who="nobody"), dict(who=None), dict(outside="yes"), dict(outside=1), dict(evidence_days=0), dict(evidence_days=3650), dict(evidence_days="30"), dict(words_days=30), dict(words_days="never"), dict(words_days=False)]
    ok("refused: choices that make no sense", [choose(**b)[0] for b in bad] == [400] * len(bad) and [s.ask("PUT", "/v1/desk/choices", {k: v for k, v in was.items() if k != n}, boss)[0] for n in ("who", "outside", "evidence_days", "words_days", "turn")] == [400] * 4 + [409]); ok("two at once don't overwrite each other's choices", choose(turn=1, who="chosen")[0] == 409)
    ok("choosing the same again is no change", choose() == (200, was)); ok("nothing of that was kept or written down", chosen()[1] == was and base.sql("select count(*) from changes") == had)
    with ThreadPoolExecutor(6) as pool: res = sorted(x[0] for x in pool.map(lambda n: s.ask("PUT", "/v1/desk/choices", {**was, "evidence_days": 90, "words_days": 183}, boss), range(6)))
    ok("of six at the same moment one counts", res == [200] + [409] * 5, res); ok("every choice stands in the record, with who, and old and new [32]", base.sql(f"select string_agg(old || ' > ' || new, ', ' order by c.id) from changes c join people p on p.id = c.who where what = 'choice' and c.id > {had} and p.subject = '{boss.sub}'").endswith("evidence_days: 30 > evidence_days: 90, words_days: 365 > words_days: 183"))

    # Who may report.
    may = lambda w: s.ask("GET", "/v1/me", who=w); let_ = lambda w, p, v: s.ask("PUT", f"/v1/desk/people/{p}/reports", {"may": v}, w)[0]; lee, mia = Person(i, "lee"), Person(i, "mia"); num, words = new(), report("Before the change", evidence=[named(pic)]); put(lee, pic, "image/png"); st, rec = s.ask("PUT", f"/v1/reports/{num}", words, lee); L = int(rec["reference"])
    may(mia); folk = {p["name"]: p for p in sum((s.ask("GET", f"/v1/desk/people?after={a}", who=boss)[1] for a in (0, int(base.sql(f"select id - 1 from people where subject = '{lee.sub}'")))), [])}; ok("at first everybody with an account may report", may(lee) == may(mia) == (200, {"may_report": True})); choose(who="chosen"); ok("then only chosen people may, and an app can say so before they write", may(lee) == may(mia) == (200, {"may_report": False}))
    count = base.sql("select count(*) from tickets"), base.sql("select count(*) from files"); ok("a new report and a new file are refused", [s.ask("PUT", f"/v1/reports/{new()}", report(), lee)[0], put(lee, png(seed=9), "image/png")[0]] == [403, 403] and (base.sql("select count(*) from tickets"), base.sql("select count(*) from files")) == count)
    ok("a receipt from before is still given", s.ask("PUT", f"/v1/reports/{num}", words, lee) == (200, rec) and s.ask("GET", f"/v1/reports/{num}", who=lee) == (200, rec)); ok("their old tickets stay open to them", s.ask("GET", f"/v1/tickets/{L}", who=lee)[0] == 200 and s.ask("GET", f"/v1/tickets/{L}/files/1", who=lee) == (200, pic) and s.ask("PUT", f"/v1/tickets/{L}/messages/{new()}", {"text": "Still me"}, lee)[0] == 201 and s.ask("PUT", f"/v1/tickets/{L}/state", {"turn": 1, "state": "closed", "reason": "withdrawn"}, lee)[0] == 200)
    ok("helpers, administrators and programs are not affected", [s.ask("PUT", f"/v1/reports/{new()}", report(), w)[0] for w in (helper, boss)] == [201, 201] and s.ask("PUT", f"/v1/reports/{new()}", report("x", product="backup"), robot)[0] in (201, 429)); M_ = folk["Mia"]["id"]
    ok("only an administrator chooses people, having signed in just now", [let_(w, M_, True) for w in (mia, helper, boss.token(auth_time=int(time.time()) - 900))] == [403] * 3 and not may(mia)[1]["may_report"]); ok("refused: nobody, and no clear yes or no", let_(boss, 99999, True) == 404 and let_(boss, int(base.sql("select id from people where role = 'program' limit 1")), True) == 404 and let_(boss, M_, "yes") == 400 and let_(boss, M_, None) == 400)
    ok("a chosen person may report at once, and nobody else", [let_(boss, M_, True), let_(boss, M_, True)] == [200, 200] and may(mia)[1]["may_report"] and s.ask("PUT", f"/v1/reports/{new()}", report("Chosen"), mia)[0] == 201 and s.ask("PUT", f"/v1/reports/{new()}", report(), lee)[0] == 403 and next(p for p in s.ask("GET", f"/v1/desk/people?after={M_ - 1}", who=boss)[1] if p["id"] == M_)["may_report"] is True)
    make(boss, M_, "helper", ["drive"]); make(boss, M_, "person"); ok("another role takes nothing of that away", may(mia)[1]["may_report"]); let_(boss, M_, False); ok("and it can be taken back, which is written down once", s.ask("PUT", f"/v1/reports/{new()}", report(), mia)[0] == 403 and base.sql(f"select string_agg(old || '>' || new, ',' order by id) from changes where what = 'may report' and about = {M_}") == "false>true,true>false"); let_(boss, M_, True)

    # How long things are kept.
    choose(who="everyone"); ok("everybody may report again", may(lee)[1]["may_report"])
    def closed(text, w=boss): put(w, kept_pic, "image/png"); n = int(s.ask("PUT", f"/v1/reports/{new()}", report(text, evidence=[named(kept_pic, label=text)]), w)[1]["reference"]); state(boss, n, 1, "closed", "fixed"); return n
    there = lambda n: (base.sql(f"select emptied is null from tickets where id = {n}") == "t", base.sql(f"select count(*) from evidence where ticket = {n} and file is not null") == "1"); keep(); a, b = closed("Young"), closed("Old"); age(a, 89); age(b, 184); keep(); ok("90 days for pictures and half a year for words count as chosen", (there(a), there(b)) == ((True, True), (False, False)), (there(a), there(b)))
    choose(evidence_days=7); keep(); ok("a shorter time counts at the next run", there(a) == (True, False)); choose(words_days=None); c = closed("Forever"); age(c, 3000); keep(); ok("words can stay until they are deleted", there(c) == (True, False) and chosen()[1]["words_days"] is None)
    gone = lambda w, n, turn, v=True: s.ask("PUT", f"/v1/desk/tickets/{n}/deletion", {"turn": turn, "delete": v}, w)[0]; asked_ = lambda n: s.ask("GET", f"/v1/desk/tickets/{n}", who=boss)[1]["delete_asked"]; word = "GONE-" + secrets.token_hex(8); d = closed(word, sam); s.ask("PUT", f"/v1/desk/tickets/{d}/notes/{new()}", {"text": word}, boss); opened = int(s.ask("PUT", f"/v1/reports/{new()}", report("Open"), boss)[1]["reference"])
    ok("only an administrator can have a ticket deleted, having signed in just now", [gone(w, d, 2) for w in (sam, helper, robot, boss.token(auth_time=int(time.time()) - 900))] == [403] * 4); ok("refused: an open one, an older view, one that is not there, and no clear yes", [gone(boss, opened, 1), gone(boss, d, 1), gone(boss, 999999, 1), s.ask("PUT", f"/v1/desk/tickets/{d}/deletion", {"turn": 2}, boss)[0]] == [409, 409, 404, 400] and asked_(d) is None)
    ok("the desk sees that it was asked for, and the words are still there", gone(boss, d, 2) == 200 and asked_(d) and "delete_asked" not in s.ask("GET", f"/v1/tickets/{d}", who=sam)[1] and there(d) == (True, True)); gone(boss, d, 2, False); keep(); ok("it can be taken back until the next run", asked_(d) is None and there(d)[0]); gone(boss, d, 2); s.ask("PUT", f"/v1/tickets/{d}/messages/{new()}", {"text": "Wait, it is back"}, sam); keep(); ok("whoever writes again keeps the conversation", asked_(d) is None and there(d) == (True, True))
    state(boss, d, 3, "closed", "answered"); gone(boss, d, 4); state(boss, d, 4, "closed", "duplicate"); ok("another reason for closing leaves the wish as it is", asked_(d) is not None); r = keep(); ok("then every word of it goes, and nothing else", r.stdout.startswith("deleted 0 files, 1 conv") and there(d) == (False, False) and there(c)[0] and all(base.sql(f"select count(*) from {n} x where to_jsonb(x)::text like '%{word}%' or to_jsonb(x)::text like '%{word.encode().hex()}%'") == "0" for n in ("tickets", "messages", "notes", "evidence", "changes")), r.stdout + r.stderr)
    ok("who asked and when it happened is written down", base.sql(f"select string_agg(what || ':' || (who is not null), ',' order by id) from changes where ticket = {d} and what like '%delet%'") == "deletion asked:true,deletion taken back:true,deletion asked:true,deletion asked:true,conversation deleted as asked:false"); ok("what is gone can't be deleted again", gone(boss, d, 5) == 409)
    ok("the server itself still can't delete a word [32]", all(base.sql(q, "support_server", fine=False) != 0 for q in ("update tickets set title = ''", "delete from messages", "delete from choices", "insert into choices default values")))
    choose(outside=False); ok("turning the form off counts at once too", form(frm="198.51.100.200")[0] == 404 and see(known[1]["code"])[0] == 404); choose(outside=True); ok("and its codes work again when it is back on", see(known[1]["code"])[0] == 200)

    # ---- requests that are broken, and whose fault it is ----
    def raw(b):
        with socket.create_connection(("127.0.0.1", s.port), timeout=20) as c: c.sendall(b); c.shutdown(socket.SHUT_WR); return b"".join(iter(lambda: c.recv(65536), b""))
    s.log.flush(); lines = len((home / "log").read_text().splitlines()); res = [raw(f"PUT {p} HTTP/1.1\r\nHost: 127.0.0.1\r\n{h}Content-Type: image/png\r\nContent-Length: 500\r\n\r\n{{".encode())[:12] for p, h in ((f"/v1/outside/messages/{new()}", ""), (f"/v1/reports/{new()}", f"Authorization: Bearer {sam.token()}\r\n"), ("/v1/files/" + "a" * 64, f"Authorization: Bearer {boss.token()}\r\n"))]
    ok("half a request is the fault of its sender, and can't fill the log", res == [b"HTTP/1.1 400"] * 3 and len((home / "log").read_text().splitlines()) == lines, res); ok("a state that is none is refused, whatever it holds", [s.ask("GET", f"/v1/desk/tickets?state={x}", who=boss)[0] for x in ("gone", "", "a%00b", "%ff", "new'--")] == [400] * 5 and s.ask("GET", "/v1/desk/tickets?state=new", who=boss)[0] == 200)
    strange = ["198.51.236.nt-Type: applicatContent-Length: 11", "198.51d-For: 198.51.204.11m:v0R2", "a:b", ":::", "1.2.3.-4", "%", "x" * 300, "1.2.3.4, ", "::1.2.3.n"]; s.log.flush(); lines = len((home / "log").read_text().splitlines())
    ok("an address that is none gets an ordinary answer, and no line in the log", [see("ABCD EFGH JKLM NPQR", x)[0] in (404, 429) for x in strange] == [True] * len(strange) and len((home / "log").read_text().splitlines()) == lines)
    shared = {base.sql("select address from changes order by id desc limit 1") for x in strange if form(frm=x)[0] in (201, 429)}; ok("and nobody can look like somebody new with it", len(shared) == 1 and not shared & set(strange), shared)
    base.sql("update changes set at = at - interval '61 minutes'"); gate = threading.Barrier(20); given_up = lambda: (time.sleep(1.2), int(base.sql("select xact_rollback from pg_stat_database where datname = 'support'")))[1]; before = given_up()
    with ThreadPoolExecutor(20) as pool: res = list(pool.map(lambda n: (gate.wait(), form(frm=f"198.51.{n}.9")[0])[1], range(60)))
    ok("60 messages, 20 at a time, take turns, and none has to be done again", res == [201] * 60 and given_up() == before, (collections.Counter(res), given_up() - before)); choose(evidence_days=90)

    # ---- outages, and the end ----
    base.stop(); st = s.ask("PUT", f"/v1/reports/{(o := new())}", body, sam); base.start(); ok("without the database there is no receipt, and it says to come back", st[0] == 503 and "reference" not in st[1]); time.sleep(.5); ok("it goes on by itself", s.ask("PUT", f"/v1/reports/{o}", body, sam)[0] == 201)
    kept, lock = {}, threading.Lock()
    crowd = [Person(i, f"crowd{n}") for n in range(12)]
    def send(n):
        who, number, text = crowd[n % 12], new(), report(f"Report {n} {'ä' * (n % 300)}")
        for _ in range(400):
            try:
                st, r = s.ask("PUT", f"/v1/reports/{number}", text, who)
                if st in (200, 201):
                    with lock: kept[number] = (who, r, text)
                    return
            except (OSError, http.client.HTTPException): pass
            time.sleep(.05)
    def trouble():
        while len(kept) < 150: time.sleep(.01)
        s.p.send_signal(signal.SIGKILL); s.p.wait(); s.start()
        while len(kept) < 350: time.sleep(.01)
        base.stop("immediate"); base.start()
    th = threading.Thread(target=trouble); th.start()
    with ThreadPoolExecutor(12) as pool: list(pool.map(send, range(600)))
    th.join(); ok("600 reports survive a killed server and a killed database, with true receipts [30]", len(kept) == 600 and all(s.ask("GET", f"/v1/reports/{n}", who=w)[1] == r and r["sha256"] == sha(t) for n, (w, r, t) in kept.items()) and base.sql("select count(*) = count(distinct (owner, request)) from tickets") == "t")
    carried(home, base, program, where, i, s, (alex, boss), kept)
    i.published = [i.other]; i.key = i.other; fresh = Person(i, "fresh"); time.sleep(31); ok("new keys of Identity are noticed", s.ask("GET", "/v1/tickets", who=fresh)[0] == 200); ok("and old ones are worth nothing any more", s.ask("GET", "/v1/tickets", who=good)[0] == 401)
    print(f"      Memory of the server: {s.memory('VmHWM'):.0f} MB at most, {s.memory('VmRSS'):.0f} MB now.")
    s.p.terminate(); end = s.p.wait(30); s.log.flush(); text = (home / "log").read_text(); ok("it stops in order when it is asked to", end == 0 and s.p.stdout.read() == "ended\n")
    ok("the log holds no words, names, tokens or keys [35]", not any(x in text for x in ("Photos", "folder", "Größe", secret, "alex", "Alex", alex.sub, good[:40], n1, *base.words.values(), "Bearer")), f"{len(text.splitlines())} lines"); base.stop()

if __name__ == "__main__":
    home = pathlib.Path(tempfile.mkdtemp(prefix="support-test-")); os.chmod(home, 0o755)
    try: main(home)
    finally:
        subprocess.run(["pkill", "-9", "-f", str(home / "support")], check=False)
        pid = home / "base" / "d" / "postmaster.pid"
        if pid.exists(): os.kill(int(pid.read_text().split()[0]), signal.SIGQUIT); time.sleep(.5)
        shutil.rmtree(home, ignore_errors=True)
    print(f"{passed} passed, {len(wrong)} wrong"); sys.exit(1 if wrong else 0)

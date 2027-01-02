#!/usr/bin/env python3
"""Sends random, damaged and senseless requests to the running server, from everybody at once, for as long as you like.
Usage: server/storm.py PROGRAM [MINUTES] [SEED]. PROGRAM is the built server. Everything is made up and stays on this computer.

What has to hold, whatever is sent:
- Every whole request gets a whole answer, and never "try again later": that would mean that something unexpected went wrong inside.
- Marked words in a ticket, a security report, a private note and a message from the form reach only those who may read them.
- At the end every receipt is still true, and every ticket, message, note and change of state stands in the record of changes.
- The server never stops, needs little memory, and its log holds no words and no tokens."""
# SPDX-License-Identifier: AGPL-3.0-only
import collections, http.client, json, os, pathlib, random, secrets, shutil, socket, sys, tempfile, threading, time, urllib.parse
os.environ.setdefault("PROOF_POSTGRES", "" if list(pathlib.Path("/usr/lib/postgresql").glob("*/bin")) else "/none")
import test as t

PROGRAM, MINUTES, SEED = os.path.abspath(sys.argv[1]), float(sys.argv[2]) if len(sys.argv) > 2 else 2, int(sys.argv[3]) if len(sys.argv) > 3 else secrets.randbits(32)
WORKERS = 8
# 408 and 431 are about the request itself: too slow, or too long at its head.
FINE = {200, 201, 400, 401, 403, 404, 405, 408, 409, 411, 413, 414, 415, 417, 429, 431}
NASTY = ["", " ", "0", "-1", "1", "2", "01", "+1", "1e3", "999999999999999", "9223372036854775807", "9223372036854775808", "99999999999999999999", "..", ".", "%2e%2e", "%00", "%", "%zz", "%ff", "%c3%28", "%ed%a0%80", "a%00b", "é", "日本", "🐞", "'", "';--", "\\", "\"", "*", "null", "true", "NaN", "{}", "[]", "tickets", "desk", "outside", "me", "new", "closed", "a" * 300, "x" * 5000, "%0d%0aX: y", "//", "?", "#", ";", "a b", "%20"]
WORDS = ["", " ", "a", "fixed", "answered", "closed", "check", "looking", "waiting", "helper", "drive", "music", "\0", "a\0b", "\x7f", "\x1b[31m", "\u0085", "\u202e", "\ufeff", "\ud800", "\udfff", "🐞" * 9, "'; drop table people; --", "${x}", "{text}", "%s", "\\u0000", "<img src=x>", "é" * 8001, "x" * 8000, "x" * 8001, "1970-01-01", "00000000-0000-0000-0000-000000000000"]
VALUES = [None, True, False, 0, 1, -1, 2, 3, 30, 365, 2 ** 53, 2 ** 63 - 1, 2 ** 63, -2 ** 63, 10 ** 40, 1.5, 1e308, [], {}, [[]], [None], {"a": 1}, ["drive"], ["drive"] * 3, ["a"] * 300]

ADDRESSES = ["", ":", "::", ":::", "a:b", "::1", "1:2:3:4:5:6:7:8", "::ffff:1.2.3.4", "::1.2.3.n", "1.2.3.nt-Type: x", "[::1]:80", "1.2.3.4:5", "fe80::1%eth0", "-1.-1.-1.-1:", "1" * 60, "1.2.3.4, ", "99999::", "::g"]
CHOICES = {"who": "everyone", "outside": True, "evidence_days": 30, "words_days": 365}
class Storm:
    def __init__(self, s, i, base, settings):
        self.s, self.i, self.base, self.settings = s, i, base, settings
        self.lock, self.seen, self.bad, self.kept, self.sent, self.until = threading.Lock(), collections.Counter(), [], [], 0, time.monotonic() + MINUTES * 60
        who = lambda name, scope=t.ALL, *a, **k: t.Person(i, name, scope, *a, **k)
        self.boss, self.helper, self.alex, self.extra = who("boss", t.ALL + " " + t.DESK), who("helper", t.ALL + " " + t.DESK), who("alex"), who("extra")
        self.robot = who("robot", "support.reports.create", "backup-worker", auth_time=None); self.crowd = [who(f"crowd{n}", t.ALL + (" " + t.DESK if n % 3 == 0 else "")) for n in range(40)]
        self.fixed = {}

    def plant(self):
        """Marked words, and who may see each of them."""
        mark = lambda: "MARK" + secrets.token_hex(12)
        self.marks = {k: mark() for k in ("own", "security", "note", "form")}; ask = self.s.ask; self.pic = t.png(seed=5)
        assert ask("PUT", "/v1/files/" + t.sha(self.pic), self.pic, self.alex, {"Content-Type": "image/png"})[0] == 200
        assert ask("PUT", "/v1/desk/choices", {**CHOICES, "turn": 1}, self.boss)[0] == 200
        send = lambda body, w: int(ask("PUT", f"/v1/reports/{t.new()}", body, w)[1]["reference"])
        self.own, self.hidden = send(t.report(self.marks["own"], evidence=[t.named(self.pic)]), self.alex), send(t.report(self.marks["security"], "security-report"), self.alex)
        for w in (self.helper, self.extra, *self.crowd): ask("GET", "/v1/tickets", who=w)
        assert ask("PUT", f"/v1/reports/{t.new()}", t.report("Storm", product="backup"), self.robot)[0] == 201
        ids = dict(l.split("|") for l in self.base.sql("select subject, id from people").splitlines()); self.extra_id = ids[self.extra.sub]
        assert ask("PUT", f"/v1/desk/people/{ids[self.helper.sub]}", {"role": "helper", "products": ["drive"]}, self.boss)[0] == 200
        assert ask("PUT", f"/v1/desk/tickets/{self.own}/notes/{t.new()}", {"text": self.marks["note"]}, self.helper)[0] == 201
        st, r = ask("PUT", f"/v1/outside/messages/{t.new()}", {"text": self.marks["form"], "name": "Kim"}, None, {"X-Forwarded-For": "198.51.100.1"}); assert st == 201; self.code = r["code"]
        # Nobody changes the role of these, so that it stays clear who may see what.
        self.keep_role = {v for k, v in ids.items() if k != self.extra.sub}; self.roles = self.base.sql(ROLES.format(self.extra_id))
        see = self.marks; self.hides = {None: set(see.values()), self.boss: set(), self.helper: {see["security"], see["form"]}, self.alex: {see["note"], see["form"]}}

    def token(self, w):
        with self.lock:
            if time.monotonic() - getattr(w, "since", -999) > 200: w.t, w.since = None, time.monotonic()
            return w.token()

    # ---- making requests ----

    def body(self, r):
        kind = r.choice(["bug-report", "help-request", "feature-request", "feedback", "security-report"]); more = {"evidence": [t.named(self.pic)]} if r.random() < .1 else {}
        return t.report(f"Storm {r.random()}", kind, r.choice(["drive", "music", "backup", None]), **more)
    def honest(self, r):
        """A request that makes sense."""
        n = r.choice([self.own, self.hidden, r.randrange(1, 400), r.randrange(1, 400)]); new, text = t.new(), {"text": f"Storm {r.random()}"}
        state = {"turn": r.randrange(1, 9), "state": r.choice(["new", "looking", "waiting", "fixing", "check", "closed"])}
        if state["state"] == "closed" or r.random() < .05: state["reason"] = r.choice(["fixed", "answered", "withdrawn", "duplicate"])
        pic = t.png(seed=r.randrange(50)); G, P, D = "GET", "PUT", "DELETE"
        return r.choice([(G, "/v1/tickets", None), (G, f"/v1/tickets?after={n}", None), (G, f"/v1/tickets/{n}", None), (G, f"/v1/tickets/{n}/files/1", None), (D, f"/v1/tickets/{n}/files", None),
            (P, f"/v1/tickets/{n}/messages/{new}", text), (P, f"/v1/tickets/{n}/state", state), (P, f"/v1/reports/{new}", self.body(r)), (P, f"/v1/reports/{new}", self.body(r)), (P, f"/v1/reports/{new}", self.body(r)), (G, f"/v1/reports/{new}", None), (P, "/v1/files/" + t.sha(pic), pic),
            (G, "/v1/desk/me", None), (G, "/v1/desk/tickets", None), (G, f"/v1/desk/tickets?state={state['state']}&after={n}", None), (G, f"/v1/desk/tickets/{n}", None), (G, f"/v1/desk/tickets/{n}/files/1", None), (P, f"/v1/desk/tickets/{n}/messages/{new}", text), (P, f"/v1/desk/tickets/{n}/notes/{new}", text), (P, f"/v1/desk/tickets/{n}/state", state), (D, f"/v1/desk/tickets/{r.randrange(1, 400)}/code", None),
            (G, "/v1/desk/people", None), (P, f"/v1/desk/people/{self.extra_id}", {"role": r.choice(["person", "helper"]), "products": r.choice([[], ["drive"]])}), (G, "/v1/desk/changes", None), (G, f"/v1/desk/changes?after={n}", None),
            (G, "/v1/me", None), (G, "/v1/desk/choices", None), (P, "/v1/desk/choices", {**CHOICES, "turn": r.randrange(1, 9), "who": r.choice(["everyone", "everyone", "chosen"]), "evidence_days": r.choice([7, 30, 90]), "words_days": r.choice([183, 365, None])}),
            (P, f"/v1/desk/people/{self.extra_id}/reports", {"may": r.random() < .5}), (P, f"/v1/desk/tickets/{r.randrange(3, 400)}/deletion", {"turn": r.randrange(1, 5), "delete": r.random() < .7}), (P, f"/v1/outside/messages/{new}", {**text, "name": "Kim"}), (G, "/v1/outside/answer", None), (P, f"/v1/outside/answer/messages/{new}", text), (P, "/v1/outside/answer/done", {"turn": 1}), (G, "/health", None), (P, "/v1/setup", {"code": "ABCD"})])
    def bend(self, r, v, depth=0):
        """The same JSON with something changed in it."""
        if isinstance(v, dict) and v and depth < 5 and r.random() < .85:
            k = r.choice(list(v)); out = dict(v); how = r.random()
            if how < .15: del out[k]
            elif how < .25: out[r.choice(WORDS)] = out[k]
            else: out[k] = self.bend(r, v[k], depth + 1)
            return out
        if isinstance(v, list) and v and r.random() < .6: out = list(v); k = r.randrange(len(out)); out[k] = self.bend(r, out[k], depth + 1); return out
        return r.choice(WORDS) if r.random() < .5 else r.choice(VALUES)
    def break_bytes(self, r, b):
        b = bytearray(b)
        for _ in range(r.randrange(1, 5)):
            at = r.randrange(len(b) + 1); how = r.random()
            if how < .3 and at < len(b): b[at] = r.randrange(256)
            elif how < .5: del b[at:at + r.randrange(1, 30)]
            elif how < .7: b[at:at] = r.randbytes(r.randrange(1, 9))
            elif how < .85: b[at:at] = b[at:at + r.randrange(1, 200)]
            else: b[at:at] = r.choice([b"\r\n", b"\n", b"\r\n\r\n", b"\0", b":", b" ", b"[" * 3000, b"{\"a\":" * 2000, b"\xff\xfe"])
        return bytes(b)
    def one(self, r):
        method, path, body = self.honest(r); w = r.choice([None, self.boss, self.boss, self.helper, self.alex, self.robot, self.extra, r.choice(self.crowd), r.choice(self.crowd), r.choice(self.crowd)]); right, kind = True, "application/json"
        if path.startswith("/v1/outside"): w = None
        head = [("Host", "127.0.0.1"), ("X-Forwarded-For", f"198.51.{r.randrange(256)}.{r.randrange(256)}" if r.random() < .93 else r.choice(ADDRESSES) if r.random() < .5 else self.break_bytes(r, b"2001:db8::192.0.2.1").decode("latin-1").replace("\r", "").replace("\n", ""))]
        if r.random() < .5:  # Another path.
            p = path.split("/"); k = r.randrange(1, len(p)); how = r.random()
            if how < .6: p[k] = urllib.parse.quote(r.choice(NASTY), safe="%?#;/=&+*'\\\"" if r.random() < .5 else "%")
            elif how < .8: p.insert(k, r.choice(["desk", "tickets", "1", "", "files"]))
            else: del p[k]
            path = "/".join(p) or "/"
        if r.random() < .2: path += r.choice("?&") + r.choice(["after", "state", "x", "", "after=1&after"]) + "=" + urllib.parse.quote(r.choice(NASTY + WORDS[:14]).encode("utf-8", "surrogatepass"), safe="%")
        if r.random() < .1: method = r.choice(["GET", "PUT", "DELETE", "POST", "HEAD", "OPTIONS", "PATCH", "TRACE", "get", "PUTT"])
        if isinstance(body, dict) and r.random() < .5: body = self.bend(r, body)
        elif isinstance(body, bytes) and body[:1] == b"{" and r.random() < .5: body = t.compact(self.bend(r, json.loads(body)))
        if body is None and r.random() < .05: body = r.choice([b"", b"{}", b"x" * 100])
        if body is not None and not isinstance(body, bytes): body = json.dumps(body).encode()
        if "/files/" in path: kind = r.choice(["image/png"] * 4 + ["image/jpeg", "text/plain", "text/html", ""])
        if body and r.random() < .15: body = self.break_bytes(r, body)
        if w: head.append(("Authorization", "Bearer " + self.token(w)))
        if r.random() < .03 and w:
            right_one, head[-1] = head[-1], ("Authorization", r.choice(["Bearer ", "Bearer a.b.c", "Basic YTpi", "Bearer " + self.break_bytes(r, self.token(w).encode()).decode("latin-1").replace("\r", "").replace("\n", "")]))
            if head[-1][1].strip() != right_one[1]: w = None  # Sometimes the damage leaves no trace.
        if "outside/answer" in path: head.append(("X-Support-Code", self.code if r.random() < .5 else r.choice(NASTY[:12] + ["ABCD EFGH JKLM NPQR"])))
        if r.random() < .05: head.append((r.choice(["Origin", "Sec-Fetch-Site", "X-Forwarded-For", "Accept", "Range", "If-None-Match", "Expect", "X"]), r.choice(["", "null", "cross-site", "https://evil.example", "a, b", "1" * 200, "bytes=0-1", "100-continue", "é"])))
        if body is not None: head += [("Content-Type", kind), ("Content-Length", str(len(body)))]
        holds = any(k == "X-Support-Code" and v == self.code for k, v in head)
        raw = f"{method} {path} HTTP/1.1\r\n".encode("utf-8", "surrogatepass") + b"".join(f"{k}: {v}\r\n".encode("utf-8", "surrogatepass") for k, v in head)
        if r.random() < .12:  # Not a whole request any more.
            right = False; raw = self.break_bytes(r, raw + b"Connection: close\r\n\r\n" + (body or b"")) if r.random() < .8 else raw + r.choice([b"Content-Length: 5\r\n", b"Content-Length: -1\r\n", b"Transfer-Encoding: chunked\r\n", b"Transfer-Encoding: x\r\n", b"Content-Length: 99999999999999999999\r\n", b" folded: x\r\n"]) + b"\r\n" + (body or b"")
        else: right = not any(c in path for c in " \"") and all(31 < ord(c) < 127 for c in path); raw += b"Connection: close\r\n\r\n" + (body or b"")
        return w, method, path, right, holds, raw, body
    def touches_roles(self, raw):
        """A broken request can still be a right one for somebody whose role has to stay."""
        first = urllib.parse.unquote(raw.split(b"\n")[0].decode("latin-1")).split("?")[0]
        return "people" in first and any(f"/{n.lstrip('0')}" in first.replace("/0", "/") for n in self.keep_role)

    # ---- sending, and looking at the answer ----

    def send(self, raw):
        with socket.create_connection(("127.0.0.1", self.s.port), timeout=40) as c:
            try: c.sendall(raw); c.shutdown(socket.SHUT_WR)
            except OSError: pass  # It may have said no before everything was sent.
            got = bytearray()
            while True:
                try: b = c.recv(65536)
                except ConnectionResetError: break
                if not b: return bytes(got)
                got += b
            return bytes(got)
    def wrong(self, why, raw, got=b""):
        with self.lock:
            self.bad.append(why)
            if len(self.bad) < 15: print(f"WRONG {why}\n      sent {raw[:2500]!r}\n      got  {got[:300]!r}", flush=True)
    def work(self, number):
        r = random.Random(f"{SEED} {number}"); count = 0
        while time.monotonic() < self.until and len(self.bad) < 200:
            w, method, path, right, holds, raw, body = self.one(r)
            if self.touches_roles(raw): continue
            try: got = self.send(raw)
            except TimeoutError: self.wrong("no answer in 40 seconds", raw); continue
            except ConnectionRefusedError: self.wrong("the server is gone", raw); return
            if got.startswith(b"HTTP/1.1 100 Continue\r\n\r\n"): got = got[25:]
            count += 1; status = int(got[9:12]) if got[:9] in (b"HTTP/1.1 ", b"HTTP/1.0 ") and got[9:12].isdigit() else 0
            with self.lock: self.seen[status, right] += 1; self.sent += 1
            hides = set() if w is self.boss else self.hides.get(w, self.hides[None])
            if holds: hides = hides - {self.marks["form"]}
            for k, m in self.marks.items():
                if m in hides and m.encode() in got: self.wrong(f"somebody reads what is not for them: {k}", raw, got[max(0, got.find(m.encode()) - 200):])
            if b"trouble" in got or status >= 500 and not (b"too many files at once" in got or not right and status in (501, 505)): self.wrong(f"answer {status}", raw, got); continue
            if not right: continue
            if status not in FINE and not (status == 501 and method not in ("GET", "PUT", "DELETE")): self.wrong(f"answer {status} to a whole request", raw, got); continue
            head, _, rest = got.partition(b"\r\n\r\n"); size = [l.split(b":")[1] for l in head.split(b"\r\n") if l.lower().startswith(b"content-length:")]
            if method != "HEAD" and size and int(size[0]) != len(rest): self.wrong("half an answer", raw, got); continue
            if status == 201 and method == "PUT" and path.split("?")[0].startswith("/v1/reports/"):
                x = json.loads(rest)
                if x["sha256"] != t.sha(body): self.wrong("a receipt for something else", raw, got)
                with self.lock: self.kept.append((w, x["requestId"], x["sha256"], x["reference"]))
    def older(self):
        """Every limit counts one hour. So the storm goes on where it would only hear "too many". The choices come back to where most is
        possible, and what an administrator wanted deleted goes, as it would once a day."""
        while time.monotonic() < self.until:
            time.sleep(10)
            for table, column in (("tickets", "received"), ("messages", "at"), ("notes", "at"), ("changes", "at")): self.base.sql(f"update {table} set {column} = {column} - interval '61 minutes' where {column} > now() - interval '1 hour'")
            self.base.sql("update choices set who = 'everyone', outside = true, turn = 1"); t.run(PROGRAM, "keep", self.settings)
    def works(self):
        """After all that, somebody new reports, and the desk reads it."""
        self.base.sql("update choices set who = 'everyone'"); st, r = self.s.ask("PUT", f"/v1/reports/{t.new()}", t.report("After the storm"), t.Person(self.i, "late"))
        return st == 201 and self.s.ask("GET", f"/v1/desk/tickets/{r['reference']}", who=self.token(self.boss))[1]["report"]["fields"]["description"] == "After the storm"
    def run(self):
        all_ = [threading.Thread(target=self.work, args=(n,)) for n in range(WORKERS)] + [threading.Thread(target=self.older, daemon=True)]; [x.start() for x in all_]
        last = time.monotonic()
        while any(x.is_alive() for x in all_[:-1]):
            time.sleep(.5)
            if time.monotonic() - last > 300: last = time.monotonic(); print(f"      {self.sent} requests, {len(self.kept)} receipts, {self.s.memory('VmRSS'):.0f} MB", flush=True)
        all_[-1].join()

ROLES = "select string_agg(id || role || coalesce((select string_agg(product, ',' order by product) from helps where person = p.id), ''), ' ' order by id) from people p where id <> {} and subject not like 'late-%'"
# Codi says this when it refuses a request for another website or another name. That is meant for whoever set up the server.
REFUSED = ("from another website was refused", "what this server answers to")
# Each of these finds rows that must not exist.
NEVER = {
    "a ticket is exactly what was sent": "select count(*) from tickets where emptied is null and digest <> encode(sha256(report), 'hex')",
    "every ticket stands in the record": "select count(*) from tickets t where (select count(*) from changes where ticket = t.id and what = 'reported') <> 1",
    "every message stands in the record": "select count(*) from tickets t where emptied is null and (select count(*) from changes where ticket = t.id and what = 'message') <> (select count(*) from messages where ticket = t.id)",
    "every note stands in the record": "select count(*) from tickets t where emptied is null and (select count(*) from changes where ticket = t.id and what = 'note') <> (select count(*) from notes where ticket = t.id)",
    "every change of state stands in the record": "select count(*) from tickets t where (select count(*) from changes where ticket = t.id and what = 'state') <> turn - 1",
    "of a deleted ticket no word is left": "select count(*) from tickets t where emptied is not null and (title <> '' or report <> '' or outside_name is not null or code is not null or exists (select from messages where ticket = t.id) or exists (select from notes where ticket = t.id) or exists (select from evidence where ticket = t.id and (file is not null or label is not null)))",
    "nothing was deleted that nobody asked for": "select count(*) from tickets t where emptied is not null and not exists (select from changes where ticket = t.id and what = 'deletion asked' and who is not null)",
    "there is one set of choices": "select abs(count(*) - 1) from choices",
    "no file is left without its owner's ticket": "select count(*) from evidence e join tickets t on t.id = e.ticket join files f on f.id = e.file where f.owner <> t.owner or f.sha256 <> e.sha256",
}

def main(home):
    base, i = t.Database(home / "base"), t.Identity(home); i.proven = lambda form: True  # Checked by the test. Here it would only slow the storm down.
    where = {"id": "support", "address": "127.0.0.1", "port": 0, "names": ["127.0.0.1"], "proxy": True, "files_key_file": t.private(home / "files.key", t.b64(secrets.token_bytes(32))), "identity": {"issuer": i.issuer, "key_file": str(home / "support.key"), "people": ["support-web"], "programs": {"backup-worker": "backup"}},
        "database": {"host": "127.0.0.1", "port": base.port, "name": "support", **{k: {"name": f"support_{k}", "password_file": t.private(home / f"{k}.word", base.words[f"support_{k}"])} for k in ("owner", "server", "keeper")}}}
    settings = home / "settings.json"; settings.write_text(json.dumps(where)); t.run(PROGRAM, "prepare", settings); print(f"      Seed {SEED}, {MINUTES:g} minutes", flush=True)
    storm = Storm(None, i, base, settings); t.run(PROGRAM, "administrator", settings, storm.boss.sub); s = storm.s = t.Server(PROGRAM, settings, home / "log"); storm.plant(); storm.run()
    t.ok("no request brought a wrong answer", not storm.bad, dict(collections.Counter(storm.bad)) or f"{storm.sent} requests"); print("      " + ", ".join(f"{k[0] or 'closed'}{'' if k[1] else ' (broken)'}: {n}" for k, n in sorted(storm.seen.items())))
    t.ok("the server is still there, and works", s.p.poll() is None and s.ask("GET", "/health")[0] == 200 and storm.works())
    lost = [k for k in storm.kept if (lambda x: (x["status"], x.get("sha256"), x.get("reference")) != ("accepted", k[2], k[3]))(s.ask("GET", f"/v1/reports/{k[1]}", who=storm.token(k[0]))[1])] if len(storm.kept) < 20000 else None
    if lost is None:  # Too many to ask for each, so the database is asked for all of them at once.
        there = dict(l.split("|") for l in base.sql("select id, digest from tickets").splitlines()); lost = [k for k in storm.kept if there.get(k[3]) != k[2]]
    t.ok("every receipt is still true", not lost and storm.kept, f"{len(storm.kept)} receipts, {len(lost)} lost"); [t.ok(k, base.sql(q) == "0") for k, q in NEVER.items()]
    now = base.sql(ROLES.format(storm.extra_id)); t.ok("nobody got another role", now == storm.roles, "" if now == storm.roles else set(now.split()) ^ set(storm.roles.split())); most = s.memory("VmHWM"); t.ok("it needed little memory", most < 150, f"{most:.0f} MB at most, {s.memory('VmRSS'):.0f} MB at the end")
    s.p.terminate(); t.ok("it stops in order", s.p.wait(60) == 0); s.log.flush(); text = (home / "log").read_text(); t.ok("the log holds no words and no tokens", not any(m in text for m in (*storm.marks.values(), "Storm", "Bearer", "eyJ")))
    lines = collections.Counter(l[:160] for l in text.splitlines()); t.ok("nothing unexpected happened inside", not any("trouble" in l and not any(x in l for x in REFUSED) for l in lines), dict(sorted(lines.items(), key=lambda l: (any(x in l[0] for x in REFUSED), -l[1]))[:8]) or ""); base.stop()

if __name__ == "__main__":
    home = pathlib.Path(tempfile.mkdtemp(prefix="support-storm-")); os.chmod(home, 0o755)
    try: main(home)
    finally:
        if shutil.which("pkill"): t.subprocess.run(["pkill", "-9", "-f", str(home)], check=False); time.sleep(.5)
        shutil.rmtree(home, ignore_errors=True)
    print(f"{t.passed} passed, {len(t.wrong)} wrong"); sys.exit(1 if t.wrong else 0)

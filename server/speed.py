#!/usr/bin/env python3
"""Sends many made-up reports, asks for every one of them again, and measures time and memory.
Usage: server/speed.py PROGRAM [REPORTS] [DATABASE]. PROGRAM is the built server. DATABASE is a JSON file with the port and passwords of a
database on this computer that is prepared for it already; without it, one is made and removed again. Identity is a stand-in."""
# SPDX-License-Identifier: AGPL-3.0-only
import json, os, pathlib, secrets, shutil, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
os.environ.setdefault("PROOF_POSTGRES", "" if list(pathlib.Path("/usr/lib/postgresql").glob("*/bin")) else "/none")
import test as t

PROGRAM, REPORTS = os.path.abspath(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 10000
class Ready:
    def __init__(self, f): j = json.loads(pathlib.Path(f).read_text()); self.port, self.words = j["port"], j["words"]
    def stop(self): pass

def main(home):
    base, i = Ready(sys.argv[3]) if len(sys.argv) > 3 else t.Database(home / "base"), t.Identity(home)
    i.proven = lambda form: True  # Checked by the test. Here it would only measure the stand-in.
    where = {"id": "support", "address": "127.0.0.1", "port": 0, "names": ["127.0.0.1"], "files_key_file": t.private(home / "files.key", t.b64(secrets.token_bytes(32))), "identity": {"issuer": i.issuer, "key_file": str(home / "support.key"), "people": ["support-web"], "programs": {}},
        "database": {"host": "127.0.0.1", "port": base.port, "name": "support", **{k: {"name": f"support_{k}", "password_file": t.private(home / f"{k}.word", base.words[f"support_{k}"])} for k in ("owner", "server", "keeper")}}}
    settings = home / "settings.json"; settings.write_text(json.dumps(where)); t.run(PROGRAM, "prepare", settings); boss = t.Person(i, "boss", t.ALL + " " + t.DESK); t.run(PROGRAM, "administrator", settings, boss.sub)
    s = t.Server(PROGRAM, settings, home / "log"); people = [t.Person(i, f"p{n}") for n in range(REPORTS // 50 + 1)]; [s.ask("GET", "/v1/tickets", who=w) for w in people]; print(f"      Memory before: {s.memory('VmRSS'):.0f} MB", flush=True)
    times, kept, lock = {}, {}, threading.Lock()
    def timed(what, *a):
        start = time.monotonic(); r = s.ask(*a)
        with lock: times.setdefault(what, []).append(time.monotonic() - start)
        return r
    def fresh(w):  # Tokens are good for five minutes.
        if time.monotonic() - getattr(w, "since", 0) > 200: w.t, w.since = None, time.monotonic()
        return w
    def send(n):
        w, number = fresh(people[n % len(people)]), t.new(); pic = t.png(seed=n, extra=t.chunk(b"IDAT", t.random.Random(n).randbytes(150000))) if n % 10 == 0 else None
        body = t.report(f"Report {n}. " + "It stops after a while. " * (n % 40), evidence=[t.named(pic)] if pic else [])
        if pic: assert timed("a picture of 150 KB", "PUT", "/v1/files/" + t.sha(pic), pic, w, {"Content-Type": "image/png"})[0] == 200
        st, r = timed("a report", "PUT", f"/v1/reports/{number}", body, w); assert st == 201, (st, r)
        with lock: kept[number] = (w, r, body, pic)
    def look(x):
        number, (w, r, body, pic) = x; fresh(w); a = timed("a receipt again", "GET", f"/v1/reports/{number}", None, w); b = timed("a ticket", "GET", f"/v1/tickets/{r['reference']}", None, w)
        return a == (200, r) and r["sha256"] == t.sha(body) and b[1]["report"] == json.loads(body) and (not pic or timed("a picture back", "GET", f"/v1/tickets/{r['reference']}/files/1", None, w) == (200, pic))
    start = time.monotonic()
    with ThreadPoolExecutor(8) as pool: list(pool.map(send, range(REPORTS)))
    took = time.monotonic() - start; t.ok(f"{REPORTS} reports are taken", len(kept) == REPORTS, f"{REPORTS / took:.0f} a second")
    with ThreadPoolExecutor(8) as pool: same = list(pool.map(look, kept.items()))
    t.ok("every one of them comes back unchanged, with its receipt and picture", len(same) == REPORTS and all(same), f"{len(same) - sum(same)} lost"); fresh(boss)
    for _ in range(30): assert len(timed("the queue of the desk", "GET", "/v1/desk/tickets", None, boss)[1]) == 100
    for k, v in times.items(): v.sort(); print(f"      {k}: {v[len(v) // 2] * 1000:.0f} ms in the middle, {v[len(v) * 95 // 100] * 1000:.0f} ms for 95 of 100, {v[-1] * 1000:.0f} ms at most")
    time.sleep(5); print(f"      Memory: {s.memory('VmHWM'):.0f} MB at most, {s.memory('VmRSS'):.0f} MB after it"); s.p.terminate(); s.p.wait(30); base.stop()

if __name__ == "__main__":
    home = pathlib.Path(tempfile.mkdtemp(prefix="support-speed-")); os.chmod(home, 0o755)
    try: main(home)
    finally:
        if (home / "log").exists() and (home / "log").stat().st_size: print((home / "log").read_text()[-2000:])
        if shutil.which("pkill"): t.subprocess.run(["pkill", "-9", "-f", str(home)], check=False); time.sleep(.5)
        shutil.rmtree(home, ignore_errors=True)
    print(f"{t.passed} passed, {len(t.wrong)} wrong"); sys.exit(1 if t.wrong else 0)

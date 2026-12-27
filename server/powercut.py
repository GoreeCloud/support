#!/usr/bin/env python3
"""Cuts the power again and again while people send reports, and looks whether every receipt was true.
Usage: sudo server/powercut.py CODI [CUTS]. Needs Linux, root and ext4. It touches no real disk.

The database lives on a disk that this program plays. It writes down everything the disk was told, in order, and when it was told to
make sure (a flush). For a power cut at some moment, a disk is put together that holds all up to the last flush before it. Of what came
after that, a random part arrived and the rest is lost, as in a real disk with a memory of its own. Then the file system, the database
and the server start from it. A receipt that somebody had in hand at that moment has to be there."""
# SPDX-License-Identifier: AGPL-3.0-only
import ctypes, mmap, os, pathlib, random, shutil, signal, struct, subprocess, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
import test as t

SIZE = 512 << 20
libc = ctypes.CDLL(None, use_errno=True)

class Disk:
    """One file named `disk`, by the protocol of FUSE. `log` holds every write and flush, and `count` says how many there were."""
    def __init__(self, home):
        self.home, self.image, self.dir, self.log = home, home / "image", home / "played", home / "log-of-disk"; self.dir.mkdir()
        with open(self.image, "wb") as f: f.truncate(SIZE)
        self.shared = mmap.mmap(-1, 16); fd = os.open("/dev/fuse", os.O_RDWR)
        if libc.mount(b"played", os.fsencode(self.dir), b"fuse", 0, f"fd={fd},rootmode=40000,user_id=0,group_id=0,allow_other,max_read=1048576".encode()): raise OSError(ctypes.get_errno(), "the played disk can't be mounted")
        self.pid = os.fork()
        if not self.pid:
            try: self.play(fd)
            finally: os._exit(0)
        os.close(fd)
    def count(self): return struct.unpack("Q", self.shared[:8])[0]
    def play(self, fd):
        image, log, n = os.open(self.image, os.O_RDWR), open(self.log, "wb", buffering=0), 0
        def attr(node): return struct.pack("<QQQQQQIIIIIIIIII", node, 0 if node == 1 else SIZE, 0 if node == 1 else SIZE // 512, 0, 0, 0, 0, 0, 0, 0o40755 if node == 1 else 0o100600, 1, 0, 0, 0, 4096, 0)
        while True:
            try: q = os.read(fd, (1 << 20) + 8192)
            except OSError as e:
                if e.errno == 19: return
                continue
            _, op, unique, node = struct.unpack_from("<IIQQ", q); b, error, out = q[40:], 0, b""
            if op == 26: out = struct.pack("<IIIIHHIIHHI7I", 7, 31, 65536, 0, 12, 9, 1 << 20, 1, 256, 0, 0, *[0] * 7)
            elif op == 1:
                if b.rstrip(b"\0") == b"disk": out = struct.pack("<QQQQII", 2, 0, 3600, 3600, 0, 0) + attr(2)
                else: error = -2
            elif op in (3, 4): out = struct.pack("<QII", 3600, 0, 0) + attr(node)
            elif op in (14, 27): out = struct.pack("<QII", 0, 1, 0)
            elif op == 15: at, size = struct.unpack_from("<QI", b, 8); out = os.pread(image, size, at)
            elif op == 16:
                at, size = struct.unpack_from("<QI", b, 8); data = b[40:40 + size]; os.pwrite(image, data, at); log.write(struct.pack("<cQI", b"w", at, size) + data); n += 1; out = struct.pack("<II", size, 0)
            elif op == 20: log.write(struct.pack("<cQI", b"f", 0, 0)); n += 1
            elif op in (18, 25, 29, 34): pass
            elif op in (2, 36, 42): continue
            else: error = -38
            self.shared[:8] = struct.pack("Q", n)
            try: os.write(fd, struct.pack("<IiQ", 16 + len(out), error, unique) + out)
            except OSError: pass
    def end(self): subprocess.run(["umount", "-l", self.dir], check=False); os.waitpid(self.pid, 0)

def entries(path):
    with open(path, "rb") as f:
        while h := f.read(13): kind, at, size = struct.unpack("<cQI", h); yield kind, at, f.read(size)

def cut_often(home, program, cuts, conf=""):
    """Gives back what was lost: a list of (cut, receipts that people had, receipts that were gone)."""
    home.mkdir(); os.chmod(home, 0o755); disk = Disk(home); there = home / "there"; there.mkdir(); i = t.Identity(home); rng = random.Random(7)
    t.run("mkfs.ext4", "-q", "-F", disk.dir / "disk"); t.run("mount", "-o", "loop", disk.dir / "disk", there); os.chmod(there, 0o755)
    base = t.Database(there / "base", ["--wal-segsize=1", "-k"], "max_wal_size = 24MB\nmin_wal_size = 8MB\nshared_buffers = 16MB\n" + conf)
    where = {"id": "support", "address": "127.0.0.1", "port": 0, "names": ["127.0.0.1"], "files_key_file": t.private(home / "files.key", t.b64(t.secrets.token_bytes(32))), "identity": {"issuer": i.issuer, "key_file": str(home / "support.key"), "people": ["support-web"], "programs": {}},
        "database": {"host": "127.0.0.1", "port": base.port, "name": "support", **{k: {"name": f"support_{k}", "password_file": t.private(home / f"{k}.word", base.words[f"support_{k}"])} for k in ("owner", "server", "keeper")}}}
    settings = home / "settings.json"; settings.write_text(t.json.dumps(where)); t.run(program, "prepare", settings); t.run(program, "administrator", settings, "somebody"); base.sql("checkpoint"); os.sync()
    start = disk.count(); first = home / "first"; t.run("cp", "--sparse=always", disk.image, first); assert disk.count() == start, "the disk was not quiet"
    s, had, lock, over = t.Server(program, settings, home / "log"), [], threading.Lock(), threading.Event()
    def send(k):
        who = [t.Person(i, f"p{k}-{n}") for n in range(12)]; n = 0
        while not over.is_set():
            w, pic, number = who[n % 12], t.png(seed=k * 100000 + n), t.new(); n += 1; body = t.report(f"Report {n} of {k}", evidence=[t.named(pic)] if n % 3 == 0 else [])
            if n % 3 == 0: assert s.ask("PUT", "/v1/files/" + t.sha(pic), pic, w, {"Content-Type": "image/png"})[0] == 200
            st, r = s.ask("PUT", f"/v1/reports/{number}", body, w); at = disk.count()  # Everything the receipt relies on has reached the disk by now.
            if st == 429: return
            assert st == 201, (st, r)
            with lock: had.append((at, number, t.sha(body), w, r))
    with ThreadPoolExecutor(6) as pool:
        work = [pool.submit(send, k) for k in range(6)]; time.sleep(12); over.set(); [w.result() for w in work]
    stop = disk.count(); s.p.kill(); s.p.wait(); base.stop("immediate"); t.run("umount", there); disk.end()
    had.sort(key=lambda h: h[0]); moments = sorted(rng.randrange(had[0][0], stop + 1) for _ in range(cuts)); lost, log, n, late = [], entries(disk.log), 0, []
    rolling = os.open(first, os.O_RDWR)
    for number, k in enumerate(moments):
        while n < k:
            kind, at, data = next(log); n += 1
            if n <= start: continue
            if kind == b"w": late.append((at, data))
            else: [os.pwrite(rolling, d, a) for a, d in late]; late = []
        after = home / "after"; t.run("cp", "--sparse=always", first, after); fd = os.open(after, os.O_RDWR)
        for at, data in late:
            how = rng.randrange(3)  # Arrived, lost, or only some of its sectors.
            if how == 0: os.pwrite(fd, data, at)
            elif how == 2: [os.pwrite(fd, data[x:x + 512], at + x) for x in range(0, len(data), 512) if rng.random() < .5]
        os.close(fd); t.run("mount", "-o", "loop", after, there)
        try:
            (there / "base" / "d" / "postmaster.pid").unlink(missing_ok=True); base.start(); known = dict(l.split("|") for l in base.sql("select request, digest from tickets").splitlines()); mine = [h for h in had if h[0] <= k]; gone = [h for h in mine if known.get(h[1]) != h[2]]
            broken = base.sql("select count(*) from evidence e where not exists (select from pieces where file = e.file)")
            s = t.Server(program, settings, home / "log"); fine = all(s.ask("GET", f"/v1/reports/{h[1]}", who=h[3])[1] == h[4] for h in mine[-20:] if h not in gone)
            for h in mine[-20:]:
                if h in gone: continue
                j = s.ask("GET", f"/v1/tickets/{h[4]['reference']}", who=h[3])[1]
                if j["files"]: d = s.ask("GET", f"/v1/tickets/{h[4]['reference']}/files/1", who=h[3])[1]; fine = fine and len(d) == j["files"][0]["size"]
            fresh = s.ask("PUT", f"/v1/reports/{t.new()}", t.report("After the cut"), t.Person(i, "after"))[0]; s.p.terminate(); s.p.wait(30); base.stop()
            lost.append((k, len(mine), len(gone) + (0 if fine and broken == "0" and fresh == 201 else 1), len(late)))
        except (AssertionError, SystemExit) as e:
            lost.append((k, -1, 1, str(e)[-200:])); subprocess.run(["pkill", "-9", "-f", str(there / "base")], check=False); time.sleep(.5)
        t.run("umount", there); after.unlink()
    os.close(rolling); i.server.shutdown()
    return had, lost

if __name__ == "__main__":
    if os.getuid(): raise SystemExit("this needs root, to mount the played disk")
    cuts = int(sys.argv[2]) if len(sys.argv) > 2 else 25; home = pathlib.Path(tempfile.mkdtemp(prefix="support-cut-")); os.chmod(home, 0o755)
    try:
        program = home / "support"; t.run(t.CODI, "build", t.HERE / "main.codi", "-o", program); began = time.monotonic()
        had, lost = cut_often(home / "real", program, cuts)
        t.ok(f"{cuts} power cuts, and every receipt was true [30]", len(lost) == cuts and not any(x[2] for x in lost), [x for x in lost if x[2]][:5] or f"{len(had)} receipts; at the cuts people had {min(x[1] for x in lost)} to {max(x[1] for x in lost)}; up to {max(x[3] for x in lost)} writes were under way; {time.monotonic() - began:.0f} s")
        had, lost = cut_often(home / "careless", program, 6, "fsync = off\n")
        t.ok("a database that does not wait for the disk loses some, so this test would notice", any(x[2] for x in lost), f"{sum(1 for x in lost if x[2])} of 6 cuts, up to {max(x[2] for x in lost)} receipts gone, {sum(1 for x in lost if x[1] < 0)} times it did not even start")
    finally:
        subprocess.run(["pkill", "-9", "-f", str(home)], check=False); time.sleep(.5)
        for l in reversed(pathlib.Path("/proc/mounts").read_text().splitlines()):
            if str(home) in l: subprocess.run(["umount", "-l", l.split()[1]], check=False)
        shutil.rmtree(home, ignore_errors=True)
    print(f"{t.passed} passed, {len(t.wrong)} wrong"); sys.exit(1 if t.wrong else 0)

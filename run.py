#!/usr/bin/env python3
"""Set up, run and verify Psychology Agent. No Docker. Works on Linux, macOS and Windows.

  python run.py setup   create server/venv, install the API and web dependencies
  python run.py         start the API and the web app; Ctrl+C stops both
  python run.py check   verify everything: config, MongoDB, tests, safety net,
                        web types + build, and a live API/web/chat smoke test

./run.sh <command> does the same from bash (Linux, macOS). On Windows use PowerShell: py run.py <command>.
Needs Python 3.11+, Node 18+ and a MongoDB (local service, or an Atlas URL in .env).
Standard library only, so it runs before the venv exists.
"""
import json
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SERVER, WEB = ROOT / "server", ROOT / "web"
WIN = os.name == "nt"
VENV = SERVER / "venv"
VPY = VENV / ("Scripts/python.exe" if WIN else "bin/python")
NPM = shutil.which("npm.cmd" if WIN else "npm")  # Windows also ships an extensionless sh script
RUN = "py run.py" if WIN else "./run.sh"  # how the user runs us, for hints
WEB_PORT = 3000
MODELS = ["all-MiniLM-L6-v2", "cross-encoder/ms-marco-MiniLM-L-6-v2"]  # brain/rag embeddings + reranker
# Children print emoji; on Windows a piped stdout is cp1252 and would crash on them.
CHILD_ENV = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}


# ----------------------------------------------------------------------------- helpers
def say(msg):
    print(f"[run] {msg}", flush=True)


def die(msg):
    say(f"ERROR: {msg}")
    sys.exit(1)


def read_env():
    """The repo-root .env as a dict; the process environment wins, like the app's settings."""
    env = {}
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                env[key.strip()] = value.strip().strip("'\"")
    env.update({k: v for k, v in os.environ.items() if k in env or k in ("SERVER_PORT", "DATABASE_URL")})
    return env


def api_port(env):
    return int(env.get("SERVER_PORT") or 8000)


def db_url(env):
    """DATABASE_URL from .env (local Mongo by default). The app picks the database by
    DATABASE_NAME, so scratch runs change only that (the URL path sets authSource)."""
    return env.get("DATABASE_URL") or "mongodb://localhost:27017/psychology"


def groq_key_count(env):
    keys = [k for k in re.split(r"[,\s]+", env.get("GROQ_API_KEYS", "")) if k]
    keys += [v for k, v in env.items() if re.fullmatch(r"GROQ_API_KEY(_\d+)?", k) and v]
    return len({k for k in keys if not k.startswith("your-")})


def run(cmd, cwd=ROOT, env=None, capture=False, timeout=None):
    return subprocess.run([str(c) for c in cmd], cwd=cwd, env=env or CHILD_ENV, timeout=timeout,
                          capture_output=capture, text=capture, encoding="utf-8" if capture else None,
                          errors="replace" if capture else None)


def port_busy(port):
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def mongo_ping(url):
    """None if MongoDB answers, else the error text (uses the venv's pymongo)."""
    code = ("import sys; from pymongo import MongoClient; "
            "MongoClient(sys.argv[1], serverSelectionTimeoutMS=4000).admin.command('ping')")
    r = run([VPY, "-c", code, url], capture=True)
    return None if r.returncode == 0 else (r.stderr.strip().splitlines() or ["no answer"])[-1]


MONGO_HINT = """MongoDB is not reachable at DATABASE_URL in .env.
  Windows: install "MongoDB Community Server" (MSI, keep "Install as a Service" ticked).
  Ubuntu:  sudo apt install mongodb-org   (MongoDB's apt repo), then: sudo systemctl enable --now mongod
  macOS:   brew tap mongodb/brew && brew install mongodb-community && brew services start mongodb-community
  Or put a MongoDB Atlas connection string in DATABASE_URL."""


def spawn(cmd, cwd, env, own_console=False):
    # Own process group, so Ctrl+C reaches only run.py and we stop whole trees ourselves
    # (uvicorn --reload and next dev both start child processes).
    # own_console (Windows): uvicorn --reload restarts its worker with a console-wide Ctrl+C,
    # which would also hit run.py; a separate console window keeps it to the API.
    if WIN:
        flag = subprocess.CREATE_NEW_CONSOLE if own_console else subprocess.CREATE_NEW_PROCESS_GROUP
        extra = {"creationflags": flag}
    else:
        extra = {"start_new_session": True}
    return subprocess.Popen([str(c) for c in cmd], cwd=cwd, env=env, **extra)


def stop(proc):
    if proc is None or proc.poll() is not None:
        return
    try:
        if WIN:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
        else:
            os.killpg(proc.pid, signal.SIGTERM)
        proc.wait(timeout=10)  # taskkill returns before the processes are gone
    except subprocess.TimeoutExpired:
        if not WIN:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    except ProcessLookupError:
        pass


def http(url, data=None, token=None, timeout=10):
    """(status, body) for a GET, or a JSON POST when data is given."""
    req = urllib.request.Request(url, method="POST" if data is not None else "GET",
                                 data=json.dumps(data).encode() if data is not None else None)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def wait_http(url, timeout, proc):
    """Poll url until it answers below 500; False if it never does or proc exits first."""
    end = time.time() + timeout
    while time.time() < end:
        if proc.poll() is not None:
            return False
        try:
            if http(url, timeout=5)[0] < 500:
                return True
        except (OSError, urllib.error.URLError):
            pass
        time.sleep(2)
    return False


def need_installed():
    if not VPY.exists():
        die(f"server/venv is missing. Run: {RUN} setup")
    if not NPM:
        die("npm not found. Install Node.js 18+ (https://nodejs.org).")
    if not (WEB / "node_modules").exists():
        die(f"web/node_modules is missing. Run: {RUN} setup")
    if not (ROOT / ".env").exists():
        die(f".env is missing. Run: {RUN} setup (it creates one from .env.example)")


# ----------------------------------------------------------------------------- setup
def find_python():
    """A Python 3.11+ for the venv, preferring 3.11 (what Render runs)."""
    if WIN:
        candidates = [["py", "-3.11"], ["py", "-3.12"], ["py", "-3.13"], ["py", "-3"], ["python"]]
    else:
        candidates = [["python3.11"], ["python3.12"], ["python3.13"], ["python3"]]
    candidates.append([sys.executable])
    for cand in candidates:
        if not shutil.which(cand[0]):
            continue
        r = subprocess.run(cand + ["-c", "import sys; print(sys.version_info >= (3, 11))"],
                           capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip() == "True":
            return cand
    die("Python 3.11+ not found. Install Python 3.11 from https://www.python.org/downloads/")


def setup():
    if not NPM:
        die("npm not found. Install Node.js 18+ (https://nodejs.org) and run setup again.")

    env_file = ROOT / ".env"
    if not env_file.exists():
        text = (ROOT / ".env.example").read_text(encoding="utf-8")
        text = text.replace("JWT_SECRET=change-me-to-a-long-random-string",
                            f"JWT_SECRET={secrets.token_urlsafe(48)}")
        env_file.write_text(text, encoding="utf-8")
        say("Created .env from .env.example (with a random JWT_SECRET). Put your Groq key(s) in it.")

    if VENV.exists() and not VPY.exists():  # e.g. a Linux venv in a folder copied to Windows
        say("server/venv was made on another OS; recreating it ...")
        shutil.rmtree(VENV)
    if not VPY.exists():
        py = find_python()
        say(f"Creating server/venv with {' '.join(py)} ...")
        if run(py + ["-m", "venv", VENV]).returncode:
            die("could not create the venv")
    pip = [VPY, "-m", "pip", "install", "--disable-pip-version-check"]
    run(pip + ["--upgrade", "pip"])
    if sys.platform.startswith("linux"):
        # PyPI's Linux torch pulls several GB of CUDA libraries the app never uses.
        say("Installing CPU-only torch ...")
        if run(pip + ["torch", "--index-url", "https://download.pytorch.org/whl/cpu"]).returncode:
            die("torch install failed")
    say("Installing server/requirements.txt ...")
    if run(pip + ["-r", SERVER / "requirements.txt"]).returncode:
        die("pip install failed (see above)")

    say("Downloading the RAG embedding + reranker models (first time only) ...")
    code = ("from sentence_transformers import SentenceTransformer, CrossEncoder; "
            f"SentenceTransformer({MODELS[0]!r}); CrossEncoder({MODELS[1]!r})")
    if run([VPY, "-c", code]).returncode:
        say("WARNING: model download failed; they download on first use instead.")

    # node_modules holds per-OS binaries (Next's SWC) and shims; one from another OS is rebuilt.
    marker = WEB / "node_modules" / ".run-platform"
    if marker.exists() and marker.read_text().strip() != sys.platform:
        say("web/node_modules was installed on another OS; reinstalling ...")
        shutil.rmtree(WEB / "node_modules")
    say("Installing web dependencies (npm install) ...")
    if run([NPM, "install", "--no-audit", "--no-fund"], cwd=WEB).returncode:
        die("npm install failed")
    marker.write_text(sys.platform)

    env = read_env()
    if not groq_key_count(env):
        say("NEXT: add a Groq key to .env (GROQ_API_KEY_1=gsk_...; free at https://console.groq.com).")
    err = mongo_ping(db_url(env))
    say("MongoDB: reachable." if err is None else MONGO_HINT)
    say(f"Setup done. Start with: {RUN}   (verify everything: {RUN} check)")


# ----------------------------------------------------------------------------- start
def start():
    need_installed()
    env = read_env()
    port = api_port(env)
    if not groq_key_count(env):
        say("WARNING: no Groq key in .env; the app starts, but Aria cannot reply.")
    err = mongo_ping(db_url(env))
    if err:
        die(f"{err}\n{MONGO_HINT}")
    for p, what in ((port, "API (SERVER_PORT in .env)"), (WEB_PORT, "web")):
        if port_busy(p):
            die(f"port {p} for the {what} is already in use. Is the app already running?")

    api_cmd = [VPY, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", port, "--ws-max-size", "65536"]
    if env.get("ENVIRONMENT", "development") != "production":
        api_cmd += ["--reload", "--reload-dir", "app", "--reload-dir", "brain"]
    web_env = {**CHILD_ENV, "NEXT_PUBLIC_API_URL": f"http://localhost:{port}"}

    api = web = None
    try:
        api = spawn(api_cmd, SERVER, CHILD_ENV, own_console="--reload" in api_cmd)
        web = spawn([NPM, "run", "dev", "--", "-p", WEB_PORT, "-H", "127.0.0.1"], WEB, web_env)
        say(f"Starting API on :{port} and web on :{WEB_PORT} (first boot builds the RAG index, ~1-3 min) ...")
        if WIN and "--reload" in api_cmd:
            say("The API's log opens in its own window (needed for --reload on Windows).")
        if not wait_http(f"http://127.0.0.1:{port}/health", 360, api):
            die("the API did not come up (see its output above)")
        say(f"API health: {http(f'http://127.0.0.1:{port}/health')[1]}")
        if not wait_http(f"http://127.0.0.1:{WEB_PORT}/", 240, web):
            die("the web app did not come up (see its output above)")
        say(f"Ready.  Web: http://localhost:{WEB_PORT}   API docs: http://localhost:{port}/docs   Ctrl+C stops both.")
        while api.poll() is None and web.poll() is None:
            time.sleep(1)
        say("A process exited; stopping the other.")
    except KeyboardInterrupt:
        say("Stopping ...")
    finally:
        signal.signal(signal.SIGINT, signal.SIG_IGN)  # a second Ctrl+C must not orphan them
        stop(web)
        stop(api)


# ----------------------------------------------------------------------------- check
RESULTS = []


def step(name, fn):
    say(f"--- {name} ...")
    t0 = time.time()
    try:
        ok, detail = fn()
    except Exception as e:  # noqa: BLE001 - a crashed check is a failed check
        ok, detail = False, f"{type(e).__name__}: {e}"
    RESULTS.append((ok, name, detail, time.time() - t0))
    say(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}")
    return ok


def tail(r, n=40):
    out = (r.stdout or "") + (r.stderr or "")
    return "\n".join(out.strip().splitlines()[-n:])


def last_line(r):
    lines = ((r.stdout or "") + (r.stderr or "")).strip().splitlines()
    return lines[-1] if lines else ""


def check():
    need_installed()
    env = read_env()

    def tools():
        py = run([VPY, "--version"], capture=True)
        node = run([shutil.which("node") or "node", "--version"], capture=True)
        version = tuple(int(x) for x in node.stdout.strip().lstrip("v").split(".")[:2])
        ok = version >= (18, 17)  # Next 14's minimum
        return ok, f"{py.stdout.strip()}, Node {node.stdout.strip()}" + ("" if ok else " (need Node 18.17+)")

    def config():
        n = groq_key_count(env)
        prod = env.get("ENVIRONMENT") == "production"
        weak_jwt = env.get("JWT_SECRET", "") in ("", "change-me-to-a-long-random-string")
        if not n:
            return False, "no Groq key in .env (GROQ_API_KEY_1=... or GROQ_API_KEYS=...)"
        if prod and weak_jwt:
            return False, "ENVIRONMENT=production needs a real JWT_SECRET"
        return True, f"{n} Groq key(s), ENVIRONMENT={env.get('ENVIRONMENT', 'development')}, API port {api_port(env)}"

    def mongo():
        err = mongo_ping(db_url(env))
        return (True, "reachable") if err is None else (False, f"{err}\n{MONGO_HINT}")

    def imports():
        code = ("import importlib.util as u; m=['fastapi','motor','langgraph','langchain_groq','rank_bm25',"
                "'fitz','torch','sentence_transformers','chromadb','pinecone']; "
                "missing=[x for x in m if not u.find_spec(x)]; print('missing: '+', '.join(missing) if missing else 'all present')")
        r = run([VPY, "-c", code], capture=True)
        return r.returncode == 0 and "missing" not in r.stdout, r.stdout.strip() + f" (run: {RUN} setup)" * ("missing" in r.stdout)

    def pytest():
        test_env = {**CHILD_ENV, "DATABASE_URL": db_url(env), "DATABASE_NAME": "psych_test"}
        r = run([VPY, "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider", "-W", "ignore"],
                cwd=SERVER, env=test_env, capture=True)
        return r.returncode == 0, last_line(r) if r.returncode == 0 else tail(r)

    def safety_eval():
        r = run([VPY, SERVER / "brain/eval/run_eval.py", "--offline"], capture=True)
        return r.returncode == 0, last_line(r) if r.returncode == 0 else tail(r)

    def typecheck():
        r = run([NPM, "exec", "--no", "--", "tsc", "--noEmit"], cwd=WEB, capture=True)
        return r.returncode == 0, "no type errors" if r.returncode == 0 else tail(r)

    smoke = {"api": free_port(), "web": free_port()}
    build_env = {**CHILD_ENV, "NEXT_DIST_DIR": ".next-check", "NEXT_TELEMETRY_DISABLED": "1",
                 "NEXT_PUBLIC_API_URL": f"http://localhost:{smoke['api']}"}

    def web_build():
        # Separate dist dir, so a running `next dev` (which owns .next) is not disturbed.
        r = run([NPM, "run", "build"], cwd=WEB, env=build_env, capture=True)
        return r.returncode == 0, "production build OK" if r.returncode == 0 else tail(r)

    def live():
        """Boot the API on a scratch database and a production web build; hit both; one benign chat turn."""
        api_env = {**CHILD_ENV, "DATABASE_URL": db_url(env), "DATABASE_NAME": "psych_smoke"}
        api = web = None
        base = f"http://127.0.0.1:{smoke['api']}"
        try:
            api = spawn([VPY, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", smoke["api"]],
                        SERVER, api_env)
            web = spawn([NPM, "run", "start", "--", "-p", smoke["web"], "-H", "127.0.0.1"], WEB, build_env) \
                if smoke["build_ok"] else None
            if not wait_http(f"{base}/health", 360, api):
                return False, "API did not answer /health"
            health = json.loads(http(f"{base}/health")[1])
            if health.get("database") != "connected":
                return False, f"API up but database {health.get('database')}"
            notes = ["API /health OK"]
            if web:
                if not wait_http(f"http://127.0.0.1:{smoke['web']}/", 120, web):
                    return False, "web build did not serve /"
                for page in ("/", "/login", "/register", "/chat"):
                    code = http(f"http://127.0.0.1:{smoke['web']}{page}")[0]
                    if code != 200:
                        return False, f"web {page} -> HTTP {code}"
                notes.append("web pages 200")
            else:
                notes.append("web skipped (build failed)")
            code, body = http(f"{base}/api/v1/auth/register", {"username": f"smoke_{secrets.token_hex(4)}",
                                                                "password": secrets.token_urlsafe(12)})
            if code != 201:
                return False, f"register -> HTTP {code}: {body[:200]}"
            token = json.loads(body)["access_token"]
            t0 = time.time()
            code, body = http(f"{base}/api/v1/chat/message",
                              {"content": "Hi Aria, work was long today but I'm doing okay."}, token, timeout=300)
            reply = json.loads(body).get("response") if code == 200 else None
            if not reply:
                return False, f"chat -> HTTP {code}: {body[:300]}"
            notes.append(f"chat reply in {time.time() - t0:.1f}s: \"{reply[:70]}...\"")
            return True, "; ".join(notes)
        finally:
            stop(web)
            stop(api)
            code = "import sys; from pymongo import MongoClient; MongoClient(sys.argv[1]).drop_database('psych_smoke')"
            run([VPY, "-c", code, db_url(env)], capture=True)

    try:
        step("Tools", tools)
        step("Config (.env)", config)
        mongo_ok = step("MongoDB", mongo)
        step("Python packages", imports)
        if mongo_ok:
            step("API test suite (pytest, scratch db psych_test)", pytest)
        step("Crisis safety net (offline eval)", safety_eval)
        step("Web type check", typecheck)
        smoke["build_ok"] = step("Web production build", web_build)
        if mongo_ok:
            step("Live smoke test (scratch db psych_smoke)", live)
    finally:
        shutil.rmtree(WEB / ".next-check", ignore_errors=True)

    print()
    for ok, name, detail, secs in RESULTS:
        print(f"  {'PASS' if ok else 'FAIL'}  {name}  ({secs:.0f}s)")
    failed = [r for r in RESULTS if not r[0]]
    print(f"\n  {'ALL CHECKS PASSED' if not failed else f'{len(failed)} CHECK(S) FAILED'}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "start"
    actions = {"setup": setup, "start": start, "check": check}
    if cmd not in actions:
        die(f"unknown command {cmd!r}. Use: setup | start | check")
    # Ctrl+C must work even if we were started with SIGINT ignored; and closing the terminal
    # (SIGHUP) or a kill (SIGTERM) must still run the `finally` blocks that stop the children,
    # which live in their own sessions and would otherwise keep the ports.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    signal.signal(signal.SIGINT, signal.default_int_handler)
    if not WIN:
        for sig in (signal.SIGTERM, signal.SIGHUP):
            signal.signal(sig, lambda *_: sys.exit(130))
    actions[cmd]()

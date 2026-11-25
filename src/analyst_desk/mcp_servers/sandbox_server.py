"""MCP server `python-sandbox`: run small pandas/arith snippets with no network and a time limit.

Defence in depth: this prelude blocks sockets and non-allow-listed imports in-process; docker-compose also
runs this container with `network_mode: none` so the guarantee does not rest on Python alone.
"""
import json
import os
import subprocess
import sys
import tempfile

from fastmcp import FastMCP

from analyst_desk import config

mcp = FastMCP("python-sandbox")

_PRELUDE = r'''
import builtins, socket
try:  # memory cap is Unix-only; skipped on Windows (time limit + blocked sockets still apply)
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
except ImportError:
    pass
def _blocked(*a, **k): raise PermissionError("network / process access disabled in sandbox")
socket.socket = _blocked; socket.create_connection = _blocked; socket.getaddrinfo = _blocked
_ALLOWED = set(%ALLOWED%) | {"builtins", "_io", "io", "sys", "datetime", "decimal", "fractions", "collections", "functools", "itertools", "re", "warnings", "typing", "numbers"}
# explicit deny list: checked BEFORE the sys.modules shortcut, because pandas/numpy already loaded some of these
_DENY = {"os", "subprocess", "ctypes", "_ctypes", "multiprocessing", "socket", "_socket", "ssl", "urllib", "http", "ftplib", "smtplib",
         "telnetlib", "requests", "httpx", "asyncio", "shutil", "pty", "signal", "webbrowser", "importlib", "runpy", "code", "pickle", "marshal"}
_real = builtins.__import__
def _imp(name, *a, **k):
    top = name.split(".")[0]
    if top in _DENY or (top not in _ALLOWED and not top.startswith("_") and top not in sys.modules):
        raise ImportError(f"import of {name!r} is not allowed in sandbox")
    return _real(name, *a, **k)
import sys
# warm allowed libs BEFORE locking down imports
import pandas, numpy
import os as _os                                  # imported for the lockdown only; user code may not import it
for _n in ("system", "popen", "startfile", "execv", "execve", "execl", "execle", "execlp", "execvp", "execvpe", "spawnl", "spawnv", "spawnle",
           "spawnve", "spawnlp", "spawnvp", "fork", "forkpty", "kill", "killpg"):
    if hasattr(_os, _n): setattr(_os, _n, _blocked)
for _m in ("posix", "nt"):                          # the C-level module behind os: reachable through sys.modules even when `import os` is denied
    if _m in sys.modules:
        for _n in ("system", "popen", "startfile", "execv", "execve", "spawnv", "spawnve", "fork", "forkpty", "kill"):
            if hasattr(sys.modules[_m], _n): setattr(sys.modules[_m], _n, _blocked)
import subprocess as _sp
_sp.Popen = _blocked; _sp.run = _blocked; _sp.call = _blocked; _sp.check_call = _blocked; _sp.check_output = _blocked
_ENV = dict(_os.environ); _os.environ.clear()   # user code sees no secrets even through modules that were pre-imported
_real_open = builtins.open
def _open(file, mode="r", *a, **k):
    if any(c in str(mode) for c in "wax+"): raise PermissionError("writing files is disabled in sandbox")
    raise PermissionError("reading files is disabled in sandbox")
builtins.open = _open
builtins.__import__ = _imp
'''


@mcp.tool(annotations={"readOnlyHint": True})
def run_python(code: str) -> dict:
    """Run Python (pandas/numpy only, no network, time-limited). Print a JSON result to stdout.

    Use this for ALL arithmetic (ratios, margins, growth). Never calculate numbers in the model.
    """
    cfg = config.load()["sandbox"]
    prelude = _PRELUDE.replace("%ALLOWED%", repr(cfg["allowed_imports"]))
    with tempfile.TemporaryDirectory() as d:
        script = os.path.join(d, "job.py")
        with open(script, "w") as f:
            f.write(prelude + "\n" + code)
        try:
            p = subprocess.run([sys.executable, "-I", script], capture_output=True, text=True,
                               timeout=cfg["timeout_s"], cwd=d, env={**{k: v for k, v in os.environ.items() if k in ("PATH", "SYSTEMROOT", "TEMP", "TMP")},
                                    "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"})
        except subprocess.TimeoutExpired:
            return {"ok": False, "error": "Timeout", "message": f"exceeded {cfg['timeout_s']}s"}
    if p.returncode != 0:
        return {"ok": False, "error": "RuntimeError", "message": p.stderr[-500:]}
    out = p.stdout.strip()
    try:
        return {"ok": True, "result": json.loads(out)}
    except json.JSONDecodeError:
        return {"ok": True, "result": out}


if __name__ == "__main__":
    mcp.run()

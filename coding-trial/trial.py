#!/usr/bin/env python3
"""Prova di coding con un modello locale. Solo libreria standard; vedi README.md.

    ./trial.py setup            immagini, repo e modello (circa 35 GB)
    ./trial.py model up|down    accende e spegne il modello sulla GPU
    ./trial.py check            i test nascosti funzionano? (non usa il modello)
    ./trial.py run [id ...]     fa lavorare l'agente, un compito alla volta
    ./trial.py report           tabella dei risultati

L'agente gira in un container che raggiunge solo il modello. Non riceve token,
non vede i test nascosti e non fa push: il risultato è una patch in runs/.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
RUNS, REPOS, MODELS, TASKS = HERE / "runs", HERE / "repos", HERE / "models", HERE / "tasks"
IMAGE = "coding-trial:1"
NET = "coding-trial"
LLAMA = "coding-trial-llama"
LLAMA_IMAGE = os.environ.get("LLAMA_IMAGE", "ghcr.io/ggml-org/llama.cpp:server-cuda-b13449")
MODEL = os.environ.get("TRIAL_MODEL", "unsloth/Qwen4-35B-A3B-GGUF:UD-Q4_K_M")
REPO_BASE = os.environ.get("TRIAL_REPO_BASE", "https://github.com/gmottola00")
MINUTES = int(os.environ.get("TRIAL_MINUTES", "30"))
USER = f"{os.getuid()}:{os.getgid()}"


def sh(*cmd: str, **kw: Any) -> subprocess.CompletedProcess[Any]:
    return subprocess.run(cmd, check=kw.pop("check", True), **kw)


def ok(*cmd: str) -> bool:
    return subprocess.run(cmd, capture_output=True).returncode == 0


def tasks() -> dict[str, dict[str, Any]]:
    return {p.parent.name: json.loads(p.read_text()) for p in sorted(TASKS.glob("*/task.json"))}


# --- container ---------------------------------------------------------------


def container(*cmd: str, net: str, work: Path, mounts: tuple[str, ...] = (), env: tuple[str, ...] = (), name: str = "") -> list[str]:
    """Comando `docker run` senza privilegi, con limiti e senza credenziali."""
    args = ["docker", "run", "--rm", "-i", "--init", "--network", net, "--user", USER]
    args += ["--cap-drop", "ALL", "--security-opt", "no-new-privileges"]
    args += ["--memory", "8g", "--cpus", str(min(6, os.cpu_count() or 2)), "--pids-limit", "1024"]
    args += ["--read-only", "--tmpfs", "/tmp:exec,mode=1777,size=4g"]
    args += ["-v", f"{work}:/work"]
    if name:
        args += ["--name", name]
    for m in mounts:
        args += ["-v", m]
    for e in ("PATH=/work/.venv/bin:/usr/local/bin:/usr/bin:/bin", *env):
        args += ["-e", e]
    return [*args, IMAGE, *cmd]


def bash(script: str, **kw: Any) -> list[str]:
    return container("bash", "-c", "mkdir -p $HOME; " + script, **kw)


# --- preparazione ------------------------------------------------------------


def mirror(repo: str) -> Path:
    path = REPOS / f"{repo}.git"
    if not path.exists():
        REPOS.mkdir(exist_ok=True)
        sh("git", "clone", "--quiet", "--mirror", f"{REPO_BASE}/{repo}", str(path))
    return path


def unpack(repo: str, rev: str, into: Path, *paths: str) -> None:
    into.mkdir(parents=True, exist_ok=True)
    tar = sh("git", "-C", str(mirror(repo)), "archive", rev, *paths, stdout=subprocess.PIPE).stdout
    sh("tar", "-x", "-C", str(into), input=tar)


def prepare(task: dict[str, Any], out: Path) -> None:
    """`clean` è il punto di partenza con le dipendenze; `git` ne tiene la storia.

    La storia non viene mai montata nel container dell'agente, e il repo che
    l'agente vede ha un solo commit: la soluzione vera non è lì dentro.
    """
    clean = out / "clean"
    unpack(task["repo"], task["base"], clean)
    (out / "git").mkdir()
    cache = RUNS / ".uv-cache"
    cache.mkdir(parents=True, exist_ok=True)
    who = "git config --global user.name prova && git config --global user.email prova@localhost"
    script = (
        f"set -e; uv sync -q --frozen {task['sync']}; {who}; git config --global init.defaultBranch main; "
        "export GIT_DIR=/git GIT_WORK_TREE=/work; git init -q; git add -A; git commit -qm base; "
        "unset GIT_DIR GIT_WORK_TREE; git init -q; git add -A; git commit -qm base"
    )
    mounts = (f"{out / 'git'}:/git", f"{cache}:/uv")
    sh(*bash(script, net="bridge", work=clean, mounts=mounts, env=("UV_CACHE_DIR=/uv",)))


def hidden(tid: str, task: dict[str, Any], path: Path) -> None:
    """I file di verifica: dal commit originale, oppure da tasks/<id>/hidden."""
    if task.get("fix"):
        unpack(task["repo"], task["fix"], path, *task["overlay"])
    else:
        shutil.copytree(TASKS / tid / "hidden", path)


def verify(tid: str, task: dict[str, Any], out: Path, patch: bytes) -> dict[str, Any]:
    """Applica la patch su una copia pulita e lancia i test, senza rete."""
    tree = out / "verify"
    if tree.exists():
        shutil.rmtree(tree)
    sh("cp", "-a", str(out / "clean"), str(tree))
    tests = out / "hidden"
    if not tests.exists():
        hidden(tid, task, tests)
    mounts = (f"{tests}:/hidden:ro",)
    script = (
        "cat > /tmp/p; if [ -s /tmp/p ]; then git apply --whitespace=nowarn /tmp/p || exit 90; fi; "
        "cp -r /hidden/. /work/; "
        f"timeout 600 {task['test']} || exit 91; timeout 900 {task['all']} || exit 92"
    )
    done = subprocess.run(
        bash(script, net="none", work=tree, mounts=mounts, env=("PYTHONDONTWRITEBYTECODE=1",)),
        input=patch, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    (out / "verify.log").write_bytes(done.stdout)
    shutil.rmtree(tree)
    outcome = {0: "ok", 90: "patch non applicabile", 91: "test nascosti falliti", 92: "ha rotto altri test"}
    return {"passed": done.returncode == 0, "outcome": outcome.get(done.returncode, f"errore {done.returncode}")}


# --- agente ------------------------------------------------------------------


def agent(tid: str, task: dict[str, Any], out: Path) -> dict[str, Any]:
    sh("cp", "-a", str(out / "clean"), str(out / "work"))
    (out / "dsh").mkdir()
    prompt = (TASKS / tid / "prompt.md").read_text()
    prompt += (
        "\n\nThe repository is the current directory; dependencies are installed and there is no network. "
        f"Run the tests with `{task['all']}`. Finish only when the change is complete and the tests pass. "
        "Do not commit.\n"
    )
    name = f"coding-trial-{tid}"
    cmd = container(
        "timeout", str(MINUTES * 60), "dsh", "headless", "--patch", "/opt/dsh.patch.yml",
        "--permission-mode", "workspace-write", "--approval-policy", "never", "--json", "-",
        net=NET, work=out / "work", name=name, mounts=(f"{out / 'dsh'}:/dsh",),
        env=("DSH_HOME=/dsh", "LOCAL_API_KEY=local", "UV_OFFLINE=1", "UV_NO_SYNC=1"),
    )  # fmt: skip
    began = time.time()
    try:
        with (out / "events.jsonl").open("wb") as events, (out / "agent.log").open("wb") as log:
            code = subprocess.run(cmd, input=prompt.encode(), stdout=events, stderr=log).returncode
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)
    seconds = round(time.time() - began)

    tokens = steps = 0
    finished = False
    for line in (out / "events.jsonl").read_text(errors="replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("phase") == "step_end":
            steps += 1
            tokens += (event.get("usage") or {}).get("outputTokens", 0)
        if event.get("type") == "final":
            finished = (event.get("reason") or {}).get("kind") == "completed"
    # 124 è il codice di `timeout`.
    ended = "tempo scaduto" if code == 124 else "finito" if code == 0 and finished else "interrotto"
    return {"ended": ended, "seconds": seconds, "steps": steps, "output_tokens": tokens}


def diff(out: Path) -> bytes:
    """La patch dell'agente. Git gira in un container, con la nostra storia e non la sua:
    hook e configurazione scritti dall'agente non vengono mai eseguiti."""
    script = "export GIT_DIR=/git GIT_WORK_TREE=/work; git add -A && git diff --cached --binary HEAD"
    return sh(
        *bash(script, net="none", work=out / "work", mounts=(f"{out / 'git'}:/git",)), stdout=subprocess.PIPE
    ).stdout


# --- comandi -----------------------------------------------------------------


def fresh(name: str) -> Path:
    out = RUNS / name
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    return out


def pick(ids: list[str]) -> dict[str, dict[str, Any]]:
    known = tasks()
    if unknown := [i for i in ids if i not in known]:
        sys.exit(f"compiti sconosciuti: {', '.join(unknown)}\ndisponibili: {', '.join(known)}")
    return {i: known[i] for i in ids} if ids else known


def cmd_setup(_: argparse.Namespace) -> None:
    version = sh("docker", "version", "-f", "{{.Server.Version}}", capture_output=True, text=True).stdout
    if int(version.split(".")[0]) < 28:
        sys.exit(f"Serve Docker 28 o successivo (qui c'è {version.strip()}): prima la rete non isola dal PC.")
    sh("docker", "build", "-t", IMAGE, str(HERE))
    if not ok("docker", "network", "inspect", NET):
        # `--internal` toglie Internet e la LAN; `isolated` toglie anche il PC, che
        # altrimenti resta raggiungibile dal gateway con tutto ciò che ascolta.
        isolated = "com.docker.network.bridge.gateway_mode_ipv4=isolated"
        sh("docker", "network", "create", "--internal", "-o", isolated, NET)
    for repo in sorted({t["repo"] for t in tasks().values()}):
        print("repo", mirror(repo).name)
    MODELS.mkdir(exist_ok=True)
    # Prima accensione con la rete, per scaricare il modello; poi sempre senza.
    start_model("bridge")
    wait_model(minutes=180)
    sh("docker", "rm", "-f", LLAMA, stdout=subprocess.DEVNULL)
    print("Pronto. Ora: ./trial.py model up")


def start_model(net: str) -> None:
    subprocess.run(["docker", "rm", "-f", LLAMA], capture_output=True)
    cmd = ["docker", "run", "-d", "--name", LLAMA, "--gpus", "all", "--network", net]
    cmd += ["--network-alias", "llama"] if net == NET else []
    cmd += ["-v", f"{MODELS}:/models", "-e", "LLAMA_CACHE=/models", "-e", "HF_HOME=/models/hf", LLAMA_IMAGE]
    cmd += ["--host", "0.0.0.0", "--port", "8080", "-hf", MODEL, "--alias", "coder", "--no-mmproj"]
    # Gli esperti stanno in RAM, i più usati in una cache sulla GPU.
    cmd += ["-ngl", "99", "--n-cpu-moe", "99", "--moe-cache-mib", os.environ.get("TRIAL_MOE_CACHE", "6144")]
    cmd += ["-c", "131072", "-np", "1", "-ctk", "q8_0", "-ctv", "q8_0", "-ub", "2048", "-b", "2048"]
    cmd += ["--temp", "1.0", "--top-p", "0.95", "--top-k", "20", "--min-p", "0.0"]
    cmd += ["--offline"] if net == NET else []
    sh(*cmd, stdout=subprocess.DEVNULL)


def wait_model(minutes: int) -> None:
    until = time.time() + minutes * 60
    probe = ["docker", "exec", LLAMA, "curl", "-sf", "http://localhost:8080/health"]
    print("aspetto il modello (avanzamento: docker logs -f coding-trial-llama)")
    while time.time() < until:
        if ok(*probe):
            return
        state = subprocess.run(
            ["docker", "inspect", "-f", "{{.State.Running}}", LLAMA], capture_output=True, text=True
        ).stdout.strip()
        if state != "true":
            sh("docker", "logs", "--tail", "25", LLAMA, check=False)
            sys.exit("Il modello non è partito: vedi sopra.")
        time.sleep(3)
    sys.exit("Il modello non risponde.")


def cmd_model(args: argparse.Namespace) -> None:
    if args.state == "down":
        subprocess.run(["docker", "rm", "-f", LLAMA], capture_output=True)
        return
    start_model(NET)
    wait_model(minutes=10)
    print("Modello pronto.")


def cmd_check(args: argparse.Namespace) -> None:
    """Senza modifiche i test nascosti devono fallire; con la modifica vera, passare."""
    bad = 0
    for tid, task in pick(args.ids).items():
        out = fresh(f"check-{tid}")
        prepare(task, out)
        before = verify(tid, task, out, b"")
        good = before["outcome"] == "test nascosti falliti"
        after = "nessuna soluzione di riferimento"
        if task.get("fix"):
            patch = sh(
                "git", "-C", str(mirror(task["repo"])), "diff", "--binary", task["base"], task["fix"],
                stdout=subprocess.PIPE,
            ).stdout  # fmt: skip
            after = verify(tid, task, out, patch)["outcome"]
            good = good and after == "ok"
        bad += not good
        print(f"{'ok ' if good else 'NO '} {tid:24} prima: {before['outcome']}; dopo: {after}", flush=True)
        if good:
            shutil.rmtree(out)
    sys.exit(1 if bad else 0)


def run_one(tid: str, task: dict[str, Any]) -> None:
    print(f"{tid}: preparo", flush=True)
    out = fresh(tid)
    prepare(task, out)
    print(f"{tid}: l'agente lavora (massimo {MINUTES} minuti)", flush=True)
    result = agent(tid, task, out)
    patch = diff(out)
    (out / "change.patch").write_bytes(patch)
    checked = verify(tid, task, out, patch) if patch else {"passed": False, "outcome": "nessuna modifica"}
    result = {"task": tid, "model": MODEL, **result, **checked}
    (out / "result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    for name in ("clean", "work", "git", "hidden"):
        shutil.rmtree(out / name, ignore_errors=True)
    print(f"{tid}: {result['outcome']} ({result['seconds']} s)", flush=True)


def cmd_run(args: argparse.Namespace) -> None:
    if not ok("docker", "exec", LLAMA, "true"):
        sys.exit("Il modello è spento: ./trial.py model up")
    for tid, task in pick(args.ids).items():
        try:
            run_one(tid, task)
        except subprocess.CalledProcessError as exc:  # un compito rotto non ferma gli altri
            print(f"{tid}: saltato, {exc.cmd[0]} è uscito con {exc.returncode}", flush=True)
    cmd_report(args)


def cmd_report(_: argparse.Namespace) -> None:
    rows = [json.loads(p.read_text()) for p in sorted(RUNS.glob("*/result.json"))]
    if not rows:
        sys.exit("Nessun risultato: ./trial.py run")
    print(f"\n{'compito':24} {'agente':14} {'min':>5} {'passi':>5} {'token':>7}  esito")
    for r in rows:
        print(
            f"{r['task']:24} {r['ended']:14} {r['seconds'] / 60:5.1f} {r['steps']:5} {r['output_tokens']:7}  {r['outcome']}"
        )
    print(f"\n{sum(r['passed'] for r in rows)} su {len(rows)} superano i test. Le patch: runs/<compito>/change.patch")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(required=True)
    for name, fn in {"setup": cmd_setup, "check": cmd_check, "run": cmd_run, "report": cmd_report}.items():
        p = sub.add_parser(name)
        p.set_defaults(fn=fn)
        if name in ("check", "run"):
            p.add_argument("ids", nargs="*")
    p = sub.add_parser("model")
    p.add_argument("state", choices=["up", "down"])
    p.set_defaults(fn=cmd_model)
    args = parser.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()

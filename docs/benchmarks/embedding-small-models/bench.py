"""Banco dei modelli di embedding sul percorso del prodotto. Vedi README.md (criterio scritto prima).

    python bench.py corpus  SRC_REPO CORPUS_DIR
    python bench.py run     CORPUS_DIR WORK_DIR THREADS MODEL [MODEL...]
    python bench.py speed   WORK_DIR THREADS MODEL [MODEL...]
    python bench.py report  WORK_DIR
"""

from __future__ import annotations

import glob
import json
import os
import shutil
import sqlite3
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUESTIONS = json.loads((HERE / "questions.json").read_text())["questions"]
PREFIX = "src/monthasdevmind/"
SMALL = 22  # i file con al più tanti chunk entrano come distrattori
OLLAMA = "http://127.0.0.1:11434/api/embed"


def _cli(args, env_extra, timeout=7200):
    env = dict(os.environ, **env_extra)
    return subprocess.run(
        ["monthasdevmind", *args], env=env, capture_output=True, text=True, timeout=timeout
    )


def _store(state):
    return glob.glob(str(state) + "/*.knowledge.sqlite3")[0]


def corpus(src, dest):
    """Copia i file bersaglio e i distrattori piccoli; i chunk si contano con un indice lessicale."""
    src, dest = Path(src), Path(dest)
    full = dest.parent / "full"
    for d in (full, dest):
        shutil.rmtree(d, ignore_errors=True)
    archive = subprocess.run(
        ["git", "-C", str(src), "archive", "HEAD", "src/monthasdevmind"],
        capture_output=True, check=True,
    ).stdout
    full.mkdir(parents=True)
    subprocess.run(["tar", "-x", "-C", str(full)], input=archive, check=True)
    shutil.rmtree(full / PREFIX / "tests")
    shutil.rmtree(full / PREFIX / "dashboard" / "static")
    state = dest.parent / "s-count"
    shutil.rmtree(state, ignore_errors=True)
    state.mkdir(mode=0o700)
    done = _cli(["index", str(full), "--state-dir", str(state), "--no-embeddings"], {})
    assert done.returncode == 0, done.stderr[-400:]
    counts = dict(
        sqlite3.connect(_store(state)).execute("select path, count(*) from chunks group by path")
    )
    targets = {PREFIX + f for q in QUESTIONS for f in q["files"]}
    assert targets <= set(counts), targets - set(counts)
    keep = sorted(targets | {p for p, n in counts.items() if n <= SMALL})
    for path in keep:
        (dest / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(full / path, dest / path)
    print(json.dumps({"files": len(keep), "targets": len(targets),
                      "chunks": sum(counts[p] for p in keep), "full_chunks": sum(counts.values())}))


def _files(hits):
    seen = []
    for hit in hits:
        if hit["path"] not in seen:
            seen.append(hit["path"])
    return seen


def _ask(corpus_dir, state, mode, env):
    ranks = {}
    for q in QUESTIONS:
        done = _cli(["search", q["q"], "--repository", str(corpus_dir), "--state-dir", str(state),
                     "--mode", mode, "--top-k", "10", "--json"], env, timeout=600)
        try:
            hits = json.loads(done.stdout)["hits"]
        except (ValueError, KeyError):
            ranks[q["id"]] = {"error": (done.stdout or done.stderr)[-200:]}
            continue
        ranks[q["id"]] = _files(hits)  # i file nell'ordine restituito: il giudizio si dà dopo
    return ranks


def run(corpus_dir, work, threads, models):
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    os.chmod(work, 0o700)
    for model in models:
        state = work / ("s-" + model.replace(":", "_"))
        shutil.rmtree(state, ignore_errors=True)
        state.mkdir(mode=0o700)
        env = {"MONTHASDEVMIND_KNOWLEDGE_MODEL": model,
               "MONTHASDEVMIND_KNOWLEDGE_OLLAMA_THREADS": str(threads)}
        attempts, started = [], time.monotonic()
        for _ in range(3):  # un errore ripetibile non migliora riprovando
            t = time.monotonic()
            done = _cli(["index", str(corpus_dir), "--state-dir", str(state)], env)
            attempts.append({"exit": done.returncode, "seconds": round(time.monotonic() - t, 1),
                             "tail": (done.stdout + done.stderr).strip().splitlines()[-3:]})
            if done.returncode == 0:
                break
        seconds = time.monotonic() - started
        conn = sqlite3.connect(_store(state))
        chunks = conn.execute("select count(*) from chunks").fetchone()[0]
        vectors = conn.execute("select count(*) from vectors").fetchone()[0]
        space = conn.execute("select model, dimension from embedding_spaces").fetchall()
        result = {"model": model, "threads": threads, "index_seconds": round(seconds, 1),
                  "attempts": attempts, "chunks": chunks, "vectors": vectors, "space": space,
                  "loadavg": Path("/proc/loadavg").read_text().split()[:3],
                  "semantic": _ask(corpus_dir, state, "semantic", env),
                  "hybrid": _ask(corpus_dir, state, "hybrid", env)}
        if model == models[0]:
            result["lexical"] = _ask(corpus_dir, state, "lexical", env)
        (work / ("result-" + model.replace(":", "_") + ".json")).write_text(json.dumps(result, indent=1))
        print(model, "indice", round(seconds), "s", "vettori", vectors, "/", chunks, flush=True)


def speed(work, threads, models, sample=64, rounds=3):
    work = Path(work)
    state = sorted(work.glob("s-*"))[0]
    texts = [r[0] for r in sqlite3.connect(_store(state)).execute(
        "select content from chunks order by content_hash limit ?", (sample,))]

    def embed(model, batch):
        body = {"model": model, "input": batch, "truncate": True, "options": {"num_thread": threads}}
        request = urllib.request.Request(OLLAMA, json.dumps(body).encode(),
                                         {"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=900) as response:
            return json.load(response)

    out = {m: [] for m in models}
    for r in range(rounds):
        for model in (models if r % 2 == 0 else list(reversed(models))):
            embed(model, ["warm up"])  # il caricamento resta fuori dal cronometro
            t = time.monotonic()
            for i in range(0, len(texts), 16):
                embed(model, texts[i:i + 16])
            out[model].append(round(len(texts) / (time.monotonic() - t), 2))
            print(model, out[model][-1], "chunk/s", flush=True)
    (work / "speed.json").write_text(json.dumps(
        {"sample": len(texts), "threads": threads, "rounds": out,
         "median": {m: statistics.median(v) for m, v in out.items()}}, indent=1))


def _metrics(answers, questions=QUESTIONS, rotate=0):
    """``rotate`` è il controllo negativo: ogni domanda è giudicata con la risposta di un'altra."""
    values, errors = [], 0
    for index, q in enumerate(questions):
        truth = questions[(index + rotate) % len(questions)]["files"]
        files = answers[q["id"]]
        if not isinstance(files, list):
            errors += 1
            values.append(0)
            continue
        accepted = {PREFIX + f for f in truth}
        values.append(next((n for n, path in enumerate(files, 1) if path in accepted), 0))
    return {"hit1": sum(v == 1 for v in values), "hit5": sum(0 < v <= 5 for v in values),
            "mrr": round(statistics.fmean(1 / v if v else 0 for v in values), 3),
            "errors": errors, "n": len(values)}


def report(work):
    work = Path(work)
    results = [json.loads(p.read_text()) for p in sorted(work.glob("result-*.json"))]
    speeds = json.loads((work / "speed.json").read_text()) if (work / "speed.json").exists() else {}
    summary = {"speed": speeds, "models": {}}
    for r in results:
        summary["models"][r["model"]] = {
            "index_seconds": r["index_seconds"], "attempts": len(r["attempts"]),
            "chunks": r["chunks"], "vectors": r["vectors"], "space": r["space"],
            "semantic": _metrics(r["semantic"]), "hybrid": _metrics(r["hybrid"]),
            "negative_control_hybrid": _metrics(r["hybrid"], rotate=7),
            "by_lang": {lang: {mode: _metrics(r[mode], [q for q in QUESTIONS if q["lang"] == lang])
                               for mode in ("semantic", "hybrid")} for lang in ("en", "it")},
        }
        if "lexical" in r:
            summary["lexical"] = _metrics(r["lexical"])
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    command, rest = sys.argv[1], sys.argv[2:]
    if command == "corpus":
        corpus(*rest)
    elif command == "run":
        run(rest[0], rest[1], int(rest[2]), rest[3:])
    elif command == "speed":
        speed(rest[0], int(rest[1]), rest[2:])
    elif command == "report":
        report(rest[0])
    else:
        sys.exit(__doc__)

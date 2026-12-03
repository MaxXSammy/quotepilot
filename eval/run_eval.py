"""Measure reading accuracy against gold data: rules (offline) or a local model.

    python eval/run_eval.py --set dev --reader offline
    python eval/run_eval.py --set dev --reader ollama --model qwen2.5:7b

Run it with the backend's virtual environment. The held-out set is measured once, at the
end: it needs --final, a committed code state and no earlier result file.
"""

import argparse
import ctypes
import hashlib
import json
import platform
import statistics
import subprocess
import sys
import time
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "eval")]

import scoring  # noqa: E402

from app.extraction import evidence, ollama, parsers, readers, suspicious  # noqa: E402
from app.extraction.offline import Article  # noqa: E402
from app.services import stored_runs  # noqa: E402

SAMPLEDATA = ROOT / "sampledata"
HOLDOUT = ROOT / "eval" / "holdout"
RESULTS = ROOT / "eval" / "results"


def dev_set() -> list[tuple[Path, list[Article], dict]]:
    cases = []
    for path in sorted(SAMPLEDATA.glob("tender_*.json")):
        tender = json.loads(path.read_text(encoding="utf-8"))
        articles = [Article(p["number"], p["article"]) for p in tender["positions"]]
        for quote in tender["quotes"]:
            file = SAMPLEDATA / "documents" / tender["key"] / quote["document"]["file"]
            cases.append((file, articles, quote))
    return cases


def holdout_set() -> list[tuple[Path, list[Article], dict]]:
    gold = json.loads((HOLDOUT / "gold.json").read_text(encoding="utf-8"))
    # This file writes position numbers as text; the application counts in integers.
    articles = [Article(int(p["number"]), p["article"]) for p in gold["tender"]["positions"]]
    return [(HOLDOUT / entry["file"], articles, entry) for entry in gold["documents"]]


# --- where it ran -------------------------------------------------------------------------


def _output(*command: str) -> str:
    try:
        done = subprocess.run(command, capture_output=True, text=True, check=True, cwd=ROOT)  # noqa: S603
    except (OSError, subprocess.CalledProcessError):
        return ""
    return done.stdout.strip()


def _cpu() -> str:
    if sys.platform == "win32":
        import winreg

        key = r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as opened:
            return str(winreg.QueryValueEx(opened, "ProcessorNameString")[0]).strip()
    return platform.processor() or platform.machine()


def _ram_gb() -> int | None:
    if sys.platform != "win32":
        return None
    kilobytes = ctypes.c_ulonglong()
    ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(kilobytes))
    return round(kilobytes.value / 1024**2)


def hardware() -> str:
    parts = [_cpu()]
    if ram := _ram_gb():
        parts.append(f"{ram} GB RAM")
    gpu = _output("nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader")
    parts.append(gpu.splitlines()[0] if gpu else "keine NVIDIA-GPU erkannt")
    return ", ".join(parts)


def _get(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=30) as response:  # noqa: S310 - local address
        return json.load(response)


def model_facts(url: str, model: str) -> dict[str, str]:
    name = model if ":" in model else f"{model}:latest"
    tags = _get(f"{url}/api/tags")["models"]
    digest = next(m["digest"] for m in tags if m["name"] == name)
    return {
        "model": model,
        "model_digest": digest,
        "ollama_version": _get(f"{url}/api/version")["version"],
    }


def gpu_share(url: str, model: str) -> int | None:
    """Percent of the loaded model that sits on the graphics card."""
    for loaded in _get(f"{url}/api/ps")["models"]:
        if loaded["name"].startswith(model) and loaded.get("size"):
            return round(100 * loaded.get("size_vram", 0) / loaded["size"])
    return None


# --- running ------------------------------------------------------------------------------


def measure(cases: list[tuple[Path, list[Article], dict]], reader: readers.Reader) -> list[dict]:
    measured = []
    for file, articles, gold in cases:
        content = file.read_bytes()
        document = parsers.parse(parsers.detect_kind(file.name, content), content)
        started = time.perf_counter()
        failure = None
        try:
            proposals = reader(document, articles).proposals
        except ollama.ExtractionFailed as error:
            proposals, failure = [], str(error)
        drafts = evidence.check(document, proposals, articles)
        duration = round((time.perf_counter() - started) * 1000)
        measured.append(
            {
                "file": file.name,
                "sha256": hashlib.sha256(content).hexdigest(),
                "duration_ms": duration,
                "failure": failure,
                "expected_suspicious": bool(gold.get("suspicious")),
                "flagged_suspicious": bool(suspicious.find(document)),
                "details": scoring.score(gold, drafts),
                "proposals": proposals,
            }
        )
        print(f"  {len(measured)}/{len(cases)} {duration / 1000:.1f} s", flush=True)
    return measured


def report(meta: dict, measured: list[dict], *, with_values: bool) -> dict:
    documents = []
    for item in measured:
        counts = scoring.count(item["details"])
        entry = {
            key: item[key]
            for key in (
                "file",
                "duration_ms",
                "failure",
                "expected_suspicious",
                "flagged_suspicious",
            )
        }
        entry["counts"] = counts
        if with_values:
            entry["not_clean"] = [
                {
                    "field": list(d.field),
                    "outcome": d.outcome,
                    "wanted": d.wanted,
                    "found": d.found,
                }
                for d in item["details"]
                if d.outcome not in ("correct_verified", "trap_flagged")
            ]
        documents.append(entry)
    counts = scoring.count([d for item in measured for d in item["details"]])
    durations = [item["duration_ms"] for item in measured]
    return meta | {
        "documents_measured": len(measured),
        "failed_documents": sum(1 for item in measured if item["failure"]),
        "summary": scoring.summary(counts),
        "counts": counts,
        "duration_ms": {
            "median": round(statistics.median(durations)),
            "max": max(durations),
            "total": sum(durations),
        },
        "documents": documents,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--set", choices=["dev", "holdout"], required=True)
    parser.add_argument("--reader", choices=["offline", "ollama"], required=True)
    parser.add_argument("--model", help="required with --reader ollama")
    parser.add_argument("--url", default="http://127.0.0.1:11434")
    parser.add_argument("--final", action="store_true", help="allow the one held-out run")
    parser.add_argument("--record", action="store_true", help="save the runs shown in the demo")
    args = parser.parse_args()
    if args.reader == "ollama" and not args.model:
        parser.error("--model is required with --reader ollama")
    if args.record and (args.set != "dev" or args.reader != "ollama"):
        parser.error("only model runs on the sample documents are recorded")

    name = args.set + "_" + (args.model.replace(":", "-") if args.reader == "ollama" else "offline")
    target = RESULTS / f"{name}.json"
    dirty = _output("git", "status", "--porcelain", "--", "backend/app", "eval/*.py", "sampledata")
    if args.set == "holdout":
        if not args.final:
            parser.error("the held-out set is measured once, at the end: add --final")
        if target.exists():
            parser.error(f"{target} exists: the held-out set is not measured twice")
        if dirty:
            parser.error("commit the code first: the result has to name an exact state")

    meta: dict = {
        "set": args.set,
        "reader": args.reader,
        "measured_on": date.today().isoformat(),
        "commit": _output("git", "rev-parse", "--short", "HEAD") + (" + changes" if dirty else ""),
        "hardware": hardware(),
    }
    if args.reader == "offline":
        reader: readers.Reader = readers.rules
    else:
        meta |= model_facts(args.url, args.model)
        reader = readers.local_model(url=args.url, model=args.model, timeout=600)
        print("loading the model ...", flush=True)
        warmup = {"model": args.model, "messages": [], "stream": False}
        warmup["options"] = {"num_ctx": ollama.CONTEXT_TOKENS}
        ollama._post(f"{args.url}/api/chat", warmup, 600)

    try:
        cases = dev_set() if args.set == "dev" else holdout_set()
        measured = measure(cases, reader)
    except Exception as error:
        if args.set == "dev":
            raise
        # A traceback could show held-out content.
        sys.exit(f"held-out run failed: {type(error).__name__}")
    if args.reader == "ollama":
        meta["model_on_gpu_percent"] = gpu_share(args.url, args.model)

    result = report(meta, measured, with_values=args.set == "dev")
    RESULTS.mkdir(exist_ok=True)
    target.write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    if args.record:
        recording = stored_runs.Recording(
            model=args.model,
            model_digest=meta["model_digest"],
            ollama_version=meta["ollama_version"],
            hardware=meta["hardware"],
            recorded_on=date.today(),
            documents=[
                stored_runs.Recorded(
                    file=item["file"],
                    sha256=item["sha256"],
                    duration_ms=item["duration_ms"],
                    proposals=item["proposals"],
                )
                for item in measured
            ],
        )
        (SAMPLEDATA / stored_runs.FILE).write_text(
            recording.model_dump_json(indent=1) + "\n", encoding="utf-8", newline="\n"
        )
    shown = {k: result[k] for k in ("summary", "counts", "duration_ms", "failed_documents")}
    print(json.dumps(shown, indent=2))
    print(f"written: {target.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

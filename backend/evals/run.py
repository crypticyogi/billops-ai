"""Measure how well a local model uses the billing tools.

    uv run python -m evals.run --model qwen3:4b

Needs Ollama, the model and the demo data. Checks four things per question:
tool    the right tool was run (or none, for questions that are not about billing)
args    with the right arguments
fact    the answer contains the correct value, taken directly from the billing service
clean   the answer contains no amount that is missing from the tool results

Every answer is saved at once. Running the command again continues where it stopped;
use --fresh to start over. Laptops are much slower on battery, so the script waits for
the charger unless --allow-battery is given. Timings are reported separately.
"""

import argparse
import ctypes
import json
import re
import statistics
import sys
import time
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.agent.llm import ChatModel, GeminiModel, OllamaModel
from app.agent.service import ask
from app.agent.tools import TOOLS
from app.config import Settings
from app.db import build_engine
from app.seed import DEMO_DATE

HERE = Path(__file__).parent
TIMEOUT = 300
COUNTRIES = {"DE": "Germany", "AT": "Austria", "FR": "France", "NL": "Netherlands"} | {
    "US": "United States",
    "GB": "United Kingdom",
    "CH": "Switzerland",
}


NUMBER_WORDS = "zero one two three four five six seven eight nine ten".split()


class _PowerStatus(ctypes.Structure):
    _fields_ = [("ac_line", ctypes.c_ubyte), ("rest", ctypes.c_ubyte * 11)]


def on_mains() -> bool:
    if not hasattr(ctypes, "windll"):
        return True  # only Windows laptops are checked
    status = _PowerStatus()
    ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status))
    return status.ac_line != 0  # 0 = battery, 1 = mains, 255 = unknown


def expected_fact(session: Session, case: dict[str, Any]) -> str:
    tool = TOOLS[case["tool"]]
    value: Any = tool.run(session, DEMO_DATE, tool.args_model(**case["args"])).model_dump(
        mode="json"
    )
    for key in case["fact"].split("."):
        value = value[int(key)] if isinstance(value, list) else value[key]
    return str(value)


def contains_fact(answer: str, fact: str) -> bool:
    text = answer.replace(",", "").lower()
    variants = {fact, COUNTRIES.get(fact, fact)}
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", fact):
        day = date.fromisoformat(fact)
        month = day.strftime("%B")
        variants |= {f"{month} {day.day} {day.year}", f"{day.day} {month} {day.year}"}
    elif re.fullmatch(r"\d+\.\d\d", fact):
        variants.add(fact.removesuffix(".00"))
    elif fact == "0":
        variants |= {"no", "none"}
    elif fact.isdigit() and int(fact) < len(NUMBER_WORDS):
        variants.add(NUMBER_WORDS[int(fact)])
    if len(fact) == 2 and fact in COUNTRIES:  # "DE" must not match inside other words
        return COUNTRIES[fact].lower() in text or re.search(rf"\b{fact}\b", answer) is not None
    return any(re.search(rf"(?<![\w.]){re.escape(v.lower())}(?!\w)", text) for v in variants)


def args_match(expected: dict[str, Any], actual: dict[str, Any]) -> bool:
    for key, value in expected.items():
        if key == "customer" and value:
            if value.lower() not in actual[key].lower():
                return False
        elif actual[key] != value:
            return False
    return True


def grade(case: dict[str, Any], run: Any, results: list[dict[str, Any]], fact: str) -> dict:
    answer = run.answer or ""
    if case["tool"] is None:
        tool = args = right = run.status == "completed" and not results
    else:
        alternative = case.get("also_accept")
        used = [r for r in results if r["tool"] in (case["tool"], alternative)]
        tool = bool(used)
        args = any(
            r["tool"] == alternative or args_match(case["args"], r["arguments"]) for r in used
        )
        right = contains_fact(answer, fact)
    return {"tool": tool, "args": args, "fact": right, "clean": run.unverified_amounts == []}


def summarise(model: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    checks = ("tool", "args", "fact", "clean")
    mains = [row["seconds"] for row in rows if row["on_mains"]]
    battery = [row["seconds"] for row in rows if not row["on_mains"]]
    return {
        "model": model,
        "as_of": DEMO_DATE.isoformat(),
        "questions": len(rows),
        **{check: sum(row[check] for row in rows) for check in checks},
        "all_correct": sum(all(row[check] for check in checks) for row in rows),
        "timed_on_mains": len(mains),
        "median_seconds_mains": round(statistics.median(mains), 1) if mains else None,
        "median_seconds_battery": round(statistics.median(battery), 1) if battery else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--fresh", action="store_true", help="ignore saved answers")
    parser.add_argument("--allow-battery", action="store_true", help="do not wait for the charger")
    parser.add_argument("--pause", type=int, default=0, help="seconds between questions")
    parser.add_argument("--only", help="question numbers such as 7,11,18. Nothing is saved.")
    options = parser.parse_args()
    settings = Settings()
    model: ChatModel = OllamaModel(settings.ollama_url, options.model)
    if options.model.startswith("gemini-"):
        if settings.gemini_api_key is None:
            sys.exit("Set GEMINI_API_KEY in .env first.")
        model = GeminiModel(settings.gemini_api_key.get_secret_value(), options.model)
    cases = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))
    if options.only:
        cases = [cases[int(number) - 1] for number in options.only.split(",")]
    path = HERE / "results" / f"{options.model.replace(':', '-')}.json"
    path.parent.mkdir(exist_ok=True)
    rows: list[dict[str, Any]] = []
    if path.exists() and not options.fresh and not options.only:
        rows = json.loads(path.read_text(encoding="utf-8"))["rows"]
    done = {row["question"] for row in rows}

    engine = build_engine(settings)
    with Session(engine) as session:
        for case in cases:
            if case["question"] in done:
                continue
            if not on_mains() and not options.allow_battery:
                print("Waiting for the charger...", flush=True)
                while not on_mains():
                    time.sleep(5)
            time.sleep(options.pause)
            fact = expected_fact(session, case) if case["tool"] else ""
            started_on_mains = on_mains()
            run, results = ask(session, model, case["question"], DEMO_DATE, timeout=TIMEOUT)
            seconds = round((run.duration_ms or 0) / 1000, 1)
            setup_errors = ("not reachable", "returned an error", "free limit", "rejected")
            if run.error and any(text in run.error for text in setup_errors):
                sys.exit(f"{run.error} Nothing was saved for this question.")
            if seconds > TIMEOUT + 30:
                sys.exit("The computer probably went to sleep. Run the command again to continue.")
            marks = grade(case, run, results, fact)
            row = {
                "question": case["question"],
                **marks,
                "seconds": seconds,
                "on_mains": started_on_mains and on_mains(),
                "calls": [[r["tool"], r["arguments"]] for r in results],
                "expected_fact": fact,
                "answer": run.answer,
                "error": run.error,
                "unverified_amounts": run.unverified_amounts,
            }
            rows.append(row)
            if not options.only:
                save(path, options.model, rows)
            flags = " ".join(f"{k}={'ok' if v else 'NO'}" for k, v in marks.items())
            print(f"{seconds:6.1f}s {flags}  {case['question']}", flush=True)
    engine.dispose()
    print(json.dumps(summarise(options.model, rows), indent=2))


def save(path: Path, model: str, rows: list[dict[str, Any]]) -> None:
    content = {"summary": summarise(model, rows), "rows": rows}
    text = json.dumps(content, indent=2, ensure_ascii=False)
    path.write_text(text + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()

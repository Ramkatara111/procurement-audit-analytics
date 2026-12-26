"""Ask all 25 questions several times, because the LLM can answer differently each time.

    .venv\\Scripts\\python.exe -m evaluation.run_evaluation                      3 runs with the definitions
    .venv\\Scripts\\python.exe -m evaluation.run_evaluation --runs 1 --without   1 run without them

Each run makes 25 calls to the LLM. They start slowly, because the free Gemini limit is per minute.
"""
import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from evaluation.compare import same_answer
from evaluation.questions import QUESTIONS
from src.ask import ask, run_query
from src.llm import MODEL, LLMError

SECONDS_BETWEEN_CALLS = 4.5  # about 13 calls per minute
RESULTS_PATH = Path(__file__).parent / "results.json"


def grade(job: tuple[int, bool]) -> dict:
    number, with_definitions = job
    question, correct_sql = QUESTIONS[number]
    result = ask(question, with_definitions)
    if correct_sql is None:
        # Only a real "I can't answer" counts, not a query that failed.
        correct = not result.answered and not result.sql
    else:
        correct = result.answered and same_answer(run_query(correct_sql)[1], result.rows)
    return {"number": number + 1, "question": question, "with_definitions": with_definitions,
            "correct": correct, "message": result.message, "sql": result.sql,
            "rows": [[str(v) for v in row] for row in result.rows[:10]]}


def ask_all(with_definitions: bool) -> list[dict]:
    """One run: every question once."""
    with ThreadPoolExecutor(max_workers=5) as pool:
        waiting = []
        for number in range(len(QUESTIONS)):
            waiting.append(pool.submit(grade, (number, with_definitions)))
            time.sleep(SECONDS_BETWEEN_CALLS)
        return [w.result() for w in waiting]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=3, help="how many runs, all of them are saved")
    parser.add_argument("--without", action="store_true", help="measure without the definitions")
    args = parser.parse_args()
    name = "without definitions" if args.without else "with definitions"

    saved = json.loads(RESULTS_PATH.read_text(encoding="utf-8")) if RESULTS_PATH.exists() else {}
    runs = []
    for run in range(1, args.runs + 1):
        try:
            results = ask_all(not args.without)
        except LLMError as error:
            raise SystemExit(f"Stopped in run {run}. Finished runs are saved. {error}")
        right = sum(r["correct"] for r in results)
        score = f"{right} of {len(results)} ({100 * right / len(results):.0f}%)"
        print(f"{name}, run {run}: {score}", flush=True)
        for r in results:
            if not r["correct"]:
                print(f"  WRONG {r['number']:>2}. {r['question']}", flush=True)
        runs.append({"date": datetime.now().isoformat(timespec="minutes"), "model": MODEL,
                     "score": score, "results": results})
        saved[name] = runs
        RESULTS_PATH.write_text(json.dumps(saved, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()

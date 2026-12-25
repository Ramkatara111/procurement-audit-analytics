"""Ask all 25 questions twice: with and without the metric definitions.

    .venv\\Scripts\\python.exe -m evaluation.run_evaluation

This makes 50 calls to the LLM. They start slowly, because the free Gemini limit is per minute.
"""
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


def main() -> None:
    try:
        # One call first, so a missing key stops here and not 50 times.
        first = grade((0, True))
        jobs = [(n, d) for d in (True, False) for n in range(len(QUESTIONS))][1:]
        with ThreadPoolExecutor(max_workers=5) as pool:
            waiting = []
            for job in jobs:
                time.sleep(SECONDS_BETWEEN_CALLS)
                waiting.append(pool.submit(grade, job))
            results = [first, *(w.result() for w in waiting)]
    except LLMError as error:
        raise SystemExit(f"Stopped, no accuracy measured: {error}")

    summary = {}
    for name, flag in (("with definitions", True), ("without definitions", False)):
        group = [r for r in results if r["with_definitions"] == flag]
        right = sum(r["correct"] for r in group)
        summary[name] = f"{right} of {len(group)} ({100 * right / len(group):.0f}%)"
        print(f"{name}: {summary[name]}")
        for r in group:
            if not r["correct"]:
                print(f"  WRONG {r['number']:>2}. {r['question']}")
    RESULTS_PATH.write_text(json.dumps(
        {"date": datetime.now().isoformat(timespec="minutes"), "model": MODEL,
         "summary": summary, "results": results}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved to {RESULTS_PATH}")


if __name__ == "__main__":
    main()

"""Run the team's Ask evaluation with actual authorized cloud calls or review scores."""
import argparse
import csv
import json
from pathlib import Path
from datetime import datetime
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
SUITE = ROOT / "docs" / "ask_evaluation_suite.json"


def score(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError("No evaluation records.")
    correct_paths = sum(r["route_correct"].strip().lower() == "yes" for r in rows)
    reviewed = [r for r in rows if r.get("answer_correct", "").strip().lower() in ("yes", "no")]
    correct = sum(r["answer_correct"].strip().lower() == "yes" for r in reviewed)
    print(f"Routing accuracy: {correct_paths}/{len(rows)} = {100*correct_paths/len(rows):.2f}%")
    if reviewed:
        print(f"Reviewed answer accuracy: {correct}/{len(reviewed)} = {100*correct/len(reviewed):.2f}%")
    print(f"Human-reviewed: {len(reviewed)}/{len(rows)}; recorded suite coverage: {len({r['id'] for r in rows})}/25.")
    if len(reviewed) != 25 or len({r["id"] for r in rows}) != 25:
        print("This is not a complete 25-question answer-accuracy result.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=("original", "balanced"), default="original")
    parser.add_argument("--live", action="store_true", help="Authorize actual model and read-only BigQuery calls.")
    parser.add_argument("--start", type=int, default=1)
    parser.add_argument("--limit", type=int, default=25)
    parser.add_argument("--score", type=Path, help="Score a human-reviewed output CSV; no cloud calls.")
    args = parser.parse_args()
    if args.score:
        score(args.score)
        return
    cases = json.loads(SUITE.read_text(encoding="utf-8"))[args.suite]
    if args.start < 1 or args.limit < 1:
        parser.error("--start and --limit must be positive integers")
    cases = cases[args.start-1:args.start-1+args.limit]
    if not cases:
        parser.error("No questions in requested range.")
    if not args.live:
        for c in cases:
            print(f"{c['id']:02d} {c['expected_path']:7} {c['question']}")
        print("No cloud calls made. Run with --live to test the actual authorized system.")
        return
    from google import genai
    from google.cloud import bigquery
    from ai.config import PROJECT_ID, BQ_LOCATION, VERTEX_LOCATION
    from ai.answer_service import answer_question
    bq = bigquery.Client(project=PROJECT_ID, location=BQ_LOCATION)
    ai = genai.Client(vertexai=True, project=PROJECT_ID, location=VERTEX_LOCATION)
    out = ROOT / "out"
    out.mkdir(exist_ok=True)
    path = out / f"ask_evaluation_{args.suite}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    fields = ["id","question","expected_path","expected_outcome","reference",
              "actual_path","route_correct","numbers_answer","review_answer",
              "sql","review_ids","errors","answer_correct","reviewer_notes"]
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for c in cases:
            answer = answer_question(c["question"], bq, ai)
            w.writerow({**c, "actual_path":answer.path,
                "route_correct":"yes" if c["expected_path"]==answer.path else "no",
                "numbers_answer":answer.numbers, "review_answer":answer.review_answer,
                "sql":answer.sql, "review_ids":",".join(str(r["review_id"]) for r in answer.reviews),
                "errors":" | ".join(answer.errors), "answer_correct":"", "reviewer_notes":""})
            f.flush()
            print(f"{c['id']:02d}: {answer.path}; errors: {len(answer.errors)}", flush=True)
    print(f"Saved {len(cases)} answers to {path}. Fill answer_correct (yes/no) after review.")
    score(path)

if __name__ == "__main__":
    main()

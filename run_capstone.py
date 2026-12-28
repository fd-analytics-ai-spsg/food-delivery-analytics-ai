"""Run the FD review-classification capstone, step by step or as one pipeline."""
import argparse
import csv
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from review_cloud import ROOT, config, new_client, run_sql, verify_datasets
from prepare_hand_labels import convert

OUT = ROOT / "out"
DEFAULT_WORKBOOK = ROOT / "data" / "labelling_sheet.xlsx"


def print_rows(rows):
    if not rows:
        print("No rows returned.")
        return
    keys = list(rows[0])
    widths = {k: max(len(k), *(len(str(row.get(k, ""))) for row in rows)) for k in keys}
    print(" | ".join(k.ljust(widths[k]) for k in keys))
    print("-+-".join("-" * widths[k] for k in keys))
    for row in rows:
        print(" | ".join(str(row.get(k, "")).ljust(widths[k]) for k in keys))


def write_csv(rows, name):
    if not rows:
        return
    OUT.mkdir(exist_ok=True)
    path = OUT / name
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Saved {path}")


def prepare(workbook):
    destination = OUT / "hand_labels.csv"
    convert(workbook, destination)
    return destination


def preflight(client):
    verify_datasets(client)
    rows = run_sql(client, "01_preflight.sql")
    print_rows(rows)
    row = rows[0]
    expected = {"total_reviews": 300000, "distinct_review_ids": 300000,
                "distinct_nonnull_texts": 294, "missing_texts": 0}
    if any(row.get(k) != v for k, v in expected.items()):
        raise RuntimeError("Preflight counts differ from assignment; check staging before proceeding.")


def classify(prompt):
    subprocess.run([sys.executable, str(ROOT / "src" / "tag_reviews.py"),
                    "--replace", "--prompt", str(prompt)], cwd=ROOT, check=True)


def publish(client):
    rows = run_sql(client, "02_publish_review_tags.sql")
    print_rows(rows)
    if rows != [{"row_count": 300000, "unique_review_ids": 300000}]:
        raise RuntimeError("Unexpected review_tags counts. Inspect the destination.")


def upload_labels(client, csv_path):
    from google.cloud import bigquery
    project, _ = config()
    location = client.location
    schema = [
        bigquery.SchemaField("text_id", "INT64", mode="REQUIRED"),
        bigquery.SchemaField("comment", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("reviews", "INT64", mode="REQUIRED"),
        bigquery.SchemaField("labeller", "STRING"),
        bigquery.SchemaField("sentiment", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("topic", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("notes", "STRING"),
    ]
    with csv_path.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    records = [{**r, "text_id": int(r["text_id"]), "reviews": int(r["reviews"]),
                "labeller": r["labeller"] or None, "notes": r["notes"] or None}
               for r in rows]
    if len(records) != 294 or len({r["comment"] for r in records}) != 294:
        raise RuntimeError("Expected 294 distinct manual labels.")
    destination = f"{project}.fd_ai.hand_labels"
    job = client.load_table_from_json(records, destination, location=location,
        job_config=bigquery.LoadJobConfig(schema=schema,
            write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE))
    job.result()
    if client.get_table(destination).num_rows != 294:
        raise RuntimeError("Invalid hand_labels table count.")
    print(f"Uploaded 294 manual labels to {destination}")


def evaluate(client):
    rows = run_sql(client, "03_evaluate.sql")
    print_rows(rows)
    write_csv(rows, "evaluation_metrics.csv")
    errors = run_sql(client, "04_errors.sql")
    if errors:
        write_csv(errors, "misclassified_reviews.csv")
    else:
        # Remove stale generated error output if a new evaluation has no errors.
        (OUT / "misclassified_reviews.csv").unlink(missing_ok=True)
    print(f"Disagreements: {len(errors)} unique review texts")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=["prepare", "preflight", "tag", "publish", "upload-labels", "evaluate", "all"])
    parser.add_argument("--workbook", type=Path, default=DEFAULT_WORKBOOK)
    parser.add_argument("--prompt", type=Path, default=ROOT / "src" / "ai" / "prompts" / "tagging_prompt.txt")
    parser.add_argument("--apply", action="store_true",
        help="Authorize billable Gemini calls and/or replacement of the named fd_ai tables.")
    args = parser.parse_args()
    if args.step in {"tag", "publish", "upload-labels", "all"} and not args.apply:
        parser.error("Use --apply to explicitly authorize the writes/calls for this step.")
    if args.step == "prepare":
        prepare(args.workbook)
        return
    if args.step == "all":
        # Validate the local file and prompt before any cloud writes.
        csv_path = prepare(args.workbook)
        if not args.prompt.is_file() or not args.prompt.read_text(encoding="utf-8").strip():
            raise RuntimeError("Classification prompt missing/empty.")
        client = new_client()
        preflight(client)
        classify(args.prompt.resolve())
        publish(client)
        upload_labels(client, csv_path)
        evaluate(client)
        return
    if args.step == "tag":
        classify(args.prompt.resolve())
        return
    client = new_client()
    if args.step == "preflight":
        preflight(client)
    elif args.step == "publish":
        publish(client)
    elif args.step == "upload-labels":
        verify_datasets(client)
        upload_labels(client, prepare(args.workbook))
    elif args.step == "evaluate":
        evaluate(client)


if __name__ == "__main__":
    main()

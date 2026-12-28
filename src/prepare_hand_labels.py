"""Convert the supplied manual labelling workbook to a clean BigQuery CSV."""
import argparse
import csv
from pathlib import Path
from openpyxl import load_workbook

HEADERS = ("text_id", "comment", "reviews", "labeller", "sentiment", "topic", "notes")
SENTIMENTS = {"positive", "neutral", "negative"}
TOPICS = {"delivery", "food quality", "packaging", "pricing", "service", "other"}


def convert(source, destination):
    workbook = load_workbook(source, read_only=True, data_only=True)
    try:
        rows = iter(workbook["labelling_sheet"].values)
        header = next(rows)
        indices = [header.index(name) for name in HEADERS]
        result = []
        for raw in rows:
            values = [raw[i] if i < len(raw) else None for i in indices]
            if all(v is None for v in values):
                continue
            ident, comment, count, labeller, sentiment, topic, notes = values
            if not isinstance(comment, str) or not comment.strip():
                raise ValueError("Missing comment")
            if sentiment not in SENTIMENTS or topic not in TOPICS:
                raise ValueError(f"Invalid original hand label at text_id {ident}")
            if ident is None or int(ident) != ident or count is None or int(count) != count:
                raise ValueError("Invalid ID/review count")
            result.append((int(ident), comment, int(count), labeller, sentiment, topic, notes))
    finally:
        workbook.close()
    if len(result) != 294 or len({r[0] for r in result}) != 294 or len({r[1] for r in result}) != 294:
        raise ValueError("Expected 294 unique hand-labelled IDs and comments")
    if sum(r[2] for r in result) != 300000:
        raise ValueError("Expected review counts to sum to 300000")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(HEADERS)
        writer.writerows(result)
    print(f"Wrote {len(result)} labels to {destination}; original labels preserved.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("workbook", type=Path)
    parser.add_argument("--output", type=Path, default=Path("out/hand_labels.csv"))
    args = parser.parse_args()
    convert(args.workbook, args.output)

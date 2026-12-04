"""Convert the verified SpaPhish v5 CSV to the local training schema."""

import argparse
import csv
import hashlib
import re
from pathlib import Path

SHA256 = "656b2245d58da72d640680e5c2a168673a130b38607f2a427c773bbb167e995e"
YEAR = re.compile(r"^\d{2}/\d{2}/(20\d{2})\b")


def convert(source, output):
    with source.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != SHA256:
            raise ValueError("SpaPhish v5 checksum mismatch.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with (
        source.open(encoding="utf-8-sig", newline="") as raw,
        output.open("w", encoding="utf-8", newline="") as target,
    ):
        reader = csv.DictReader(raw)
        writer = csv.DictWriter(target, fieldnames=["text", "label", "group"], lineterminator="\n")
        writer.writeheader()
        skipped = 0
        for row in reader:
            year = YEAR.match(row["date"])
            if not year:
                skipped += 1
                continue
            writer.writerow(
                {
                    "text": "\n".join([row["subject"], row["body"]]).strip(),
                    "label": row["Label"],
                    "group": year.group(1),
                }
            )
    return skipped


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(f"Excluded rows with missing or invalid dates: {convert(args.source, args.output)}")

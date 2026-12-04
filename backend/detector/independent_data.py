"""Prepare checksum-pinned external evaluation data without training on it."""

import argparse
import csv
import hashlib
import io
from pathlib import Path
from zipfile import ZipFile

SMS_SHA = "1587ea43e58e82b14ff1f5425c88e17f8496bfcdb67a583dbff9eefaf9963ce3"
ENGLISH_SHA = "d09536161bc6d0e94c98f6c9bb24c0c2898ba94bf28eed8f89367297276eb320"
METADATA_SHA = "f1c10cd1dce580c7877ca450a2069007c561781b8d408da07ccd756f07a16732"
MEAJOR_SHA = "5bf5371897ab4e4aa7ac6d8f499869e6c32e4456ed09636731e4069947b69f4f"
INDIC_SHA = "50b633a3a17be7b8622a99757295a73d78567f27c13d6f7b12935ba4f688d190"


def verify(path, expected):
    with path.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != expected:
            raise ValueError(f"Unexpected checksum for {path.name}")


def sms_rows(path):
    verify(path, SMS_SHA)
    with ZipFile(path) as archive, archive.open("SMSSpamCollection") as file:
        for line in io.TextIOWrapper(file, encoding="utf-8"):
            if line.strip():
                label, text = line.rstrip("\r\n").split("\t", 1)
                yield (text, {"ham": 0, "spam": 1}[label], "uci-source-unavailable")


def english_rows(path, metadata, subset):
    verify(path, ENGLISH_SHA)
    verify(metadata, METADATA_SHA)
    with (
        path.open(encoding="utf-8-sig", newline="") as data,
        metadata.open(encoding="utf-8-sig", newline="") as index,
    ):
        for record, meta in zip(csv.DictReader(data), csv.DictReader(index), strict=True):
            label = record["Email Type"]
            if label != meta["email_type"]:
                raise ValueError("English corpus rows and metadata labels are misaligned.")
            if meta["source_category"] == subset:
                yield (
                    record["Email Text"],
                    {"Safe Email": 0, "Phishing Email": 1}[label],
                    meta["template_id"] or subset,
                )


def meajor_rows(path):
    verify(path, MEAJOR_SHA)
    csv.field_size_limit(8_000_000)
    with path.open(encoding="utf-8-sig", newline="") as file:
        for record in csv.DictReader(file):
            if set(record["language"].split(";")) == {"en"}:
                yield (
                    "\n".join((record["subject"], record["body"])).strip()[:8000],
                    {"0.0": 0, "1.0": 1}[record["label"]],
                    record["source"],
                )


def hindi_rows(path):
    verify(path, INDIC_SHA)
    with path.open(encoding="utf-8-sig", newline="") as file:
        for record in csv.DictReader(file):
            if record["language"] == "Hindi":
                yield (record["text"], {"ham": 0, "scam": 1}[record["label"]], "hindi-synthetic")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "kind", choices=["sms", "english-original", "english-generated", "meajor", "hindi"]
    )
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--metadata", type=Path)
    args = parser.parse_args()
    if args.kind == "sms":
        rows = sms_rows(args.source)
    elif args.kind == "meajor":
        rows = meajor_rows(args.source)
    elif args.kind == "hindi":
        rows = hindi_rows(args.source)
    else:
        if args.metadata is None:
            parser.error("The English corpus requires the companion metadata file.")
        subset = {"english-original": "original_v1", "english-generated": "generated_v3"}
        rows = english_rows(args.source, args.metadata, subset[args.kind])
    with args.output.open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(("text", "label", "group"))
        writer.writerows(rows)


if __name__ == "__main__":
    main()

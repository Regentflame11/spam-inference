"""Train locally without retaining raw messages in the service image."""
import argparse
import hashlib
import io
import json
import random
import urllib.request
import zipfile
from collections import Counter
from pathlib import Path

from model import MODEL_PATH, fit, predict

URL = "https://archive.ics.uci.edu/static/public/228/sms+spam+collection.zip"
SHA256 = "1587ea43e58e82b14ff1f5425c88e17f8496bfcdb67a583dbff9eefaf9963ce3"


def read_examples(archive):
    if hashlib.sha256(archive).hexdigest() != SHA256:
        raise ValueError("Unexpected UCI dataset checksum")
    with zipfile.ZipFile(io.BytesIO(archive)) as source:
        lines = source.read("SMSSpamCollection").decode("utf-8").splitlines()
    # Keep duplicates out of the holdout set.
    examples = {}
    for line in lines:
        label, sep, text = line.partition("\t")
        if sep and label in {"spam", "ham"} and text.strip():
            examples[text.strip().casefold()] = label
    return [(label, text) for text, label in examples.items()]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", type=Path, help="Local copy of the UCI ZIP")
    args = parser.parse_args()
    if args.archive:
        archive = args.archive.read_bytes()
    else:
        with urllib.request.urlopen(URL, timeout=60) as response:
            archive = response.read()
    examples = read_examples(archive)
    random.Random(42).shuffle(examples)
    boundary = len(examples) * 4 // 5
    training, holdout = examples[:boundary], examples[boundary:]
    model = fit(training)
    outcomes = Counter((label, predict(model, text)) for label, text in holdout)
    tp = outcomes["spam", "spam"]
    fp = outcomes["ham", "spam"]
    fn = outcomes["spam", "ham"]
    print(f"Train: {len(training)} | Holdout: {len(holdout)}")
    print(f"Spam precision: {tp / (tp + fp):.2%} | Recall: {tp / (tp + fn):.2%}")
    print(f"Accuracy: {1 - (fp + fn) / len(holdout):.2%}")
    MODEL_PATH.write_text(json.dumps(model, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    main()

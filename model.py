"""Multinomial Naive Bayes with Laplace smoothing and a fixed vocabulary."""
import json
import math
import re
from collections import Counter
from pathlib import Path

MODEL_PATH = Path(__file__).with_name("model.json")


def tokens(text):
    return re.findall(r"\w+", text.casefold())


def fit(examples):
    counts = {"ham": Counter(), "spam": Counter()}
    classes = Counter()
    for label, text in examples:
        counts[label].update(tokens(text))
        classes[label] += 1
    vocabulary = counts["ham"].keys() | counts["spam"].keys()
    totals = {label: sum(words.values()) + len(vocabulary) for label, words in counts.items()}
    weights = {}
    for word in sorted(vocabulary):
        spam = (counts["spam"][word] + 1) / totals["spam"]
        ham = (counts["ham"][word] + 1) / totals["ham"]
        weights[word] = math.log(spam / ham)
    return {"prior": math.log(classes["spam"] / classes["ham"]), "weights": weights}


def predict(model, text):
    weights = model["weights"]
    score = model["prior"] + sum(weights.get(word, 0.0) for word in tokens(text))
    return "spam" if score > 0 else "ham"


def load_model():
    model = json.loads(MODEL_PATH.read_text(encoding="utf-8"))
    if not model["weights"] or not math.isfinite(model["prior"]):
        raise ValueError("Invalid model")
    return model

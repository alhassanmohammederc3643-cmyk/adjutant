"""Calibrate dedup thresholds against labeled pairs.

    python -m scripts.calibrate_dedup             # built-in synthetic set
    python -m scripts.calibrate_dedup pairs.csv   # CSV: text_a,text_b,label

Label 1 = same fact (should merge), 0 = different facts (should not).
"""

import csv
import sys

from adjutant import FeatureHashEmbedder, evaluate_thresholds, recommend_threshold

SYNTHETIC = [
    ("Sarah prefers email over phone calls", "Sarah likes email more than phone calls", 1),
    ("Ship releases on Tuesdays", "Releases go out on Tuesdays", 1),
    ("Budget review is on the first Friday", "First Friday is the budget review", 1),
    ("Sarah prefers email over phone calls", "Deploy the edge workers to Lagos", 0),
    ("Ship releases on Tuesdays", "The cat sat on the warm windowsill", 0),
    ("Budget review is on the first Friday", "Buy oat milk and tomatoes", 0),
]


def load_pairs(path):
    if not path:
        return [(a, b, bool(label)) for a, b, label in SYNTHETIC]
    with open(path, newline="", encoding="utf-8") as handle:
        return [
            (row["text_a"], row["text_b"], row["label"].strip() in ("1", "true", "yes"))
            for row in csv.DictReader(handle)
        ]


def main(argv):
    pairs = load_pairs(argv[1] if len(argv) > 1 else None)
    embedder = FeatureHashEmbedder()
    rows = evaluate_thresholds(pairs, embedder)
    best = recommend_threshold(pairs, embedder)
    print(f"{'threshold':>9} {'precision':>9} {'recall':>7} {'f1':>6}")
    for row in rows:
        marker = "  <-- recommended" if row["threshold"] == best else ""
        print(
            f"{row['threshold']:>9.2f} {row['precision']:>9.2f} "
            f"{row['recall']:>7.2f} {row['f1']:>6.2f}{marker}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

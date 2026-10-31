from adjutant import FeatureHashEmbedder, evaluate_thresholds, recommend_threshold

PARAPHRASES = [
    ("Sarah prefers email over phone calls", "Sarah likes email more than phone calls"),
    ("Ship releases on Tuesdays", "Releases go out on Tuesdays"),
    ("Budget review is on the first Friday", "First Friday is the budget review"),
]
DISTRACTORS = [
    ("Sarah prefers email over phone calls", "Deploy the edge workers to Lagos"),
    ("Ship releases on Tuesdays", "The cat sat on the warm windowsill"),
    ("Budget review is on the first Friday", "Buy oat milk and tomatoes"),
]


def _pairs():
    return [(a, b, True) for a, b in PARAPHRASES] + [(a, b, False) for a, b in DISTRACTORS]


def test_recommend_threshold_separates_paraphrases_from_noise():
    threshold = recommend_threshold(_pairs(), FeatureHashEmbedder())
    assert 0.05 <= threshold <= 0.95


def test_recommended_threshold_is_perfect_on_clean_labeled_pairs():
    embedder = FeatureHashEmbedder()
    threshold = recommend_threshold(_pairs(), embedder)
    row = evaluate_thresholds(_pairs(), embedder, [threshold])[0]
    assert row["precision"] == 1.0
    assert row["recall"] == 1.0

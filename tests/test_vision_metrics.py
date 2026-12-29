from turbine_integrity_copilot.vision.metrics import score


def test_scores_count_hits_misses_and_false_alarms():
    truth = {"1": {"crack"}, "2": {"crack"}, "3": {"corrosion"}}
    result = score(truth, {"1": {"crack"}, "3": {"crack"}})
    crack = result["classes"]["crack"]
    assert (crack["precision"], crack["recall"], crack["support"]) == (0.5, 0.5, 2)
    assert result["classes"]["corrosion"]["recall"] == 0.0
    assert result["exact_match"] == 0.333

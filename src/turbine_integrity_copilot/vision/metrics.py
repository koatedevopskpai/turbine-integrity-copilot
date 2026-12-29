"""Image-level, multi-label scores per defect class."""

from __future__ import annotations

from .schemas import DEFECTS


def score(truth: dict[str, set[str]], predicted: dict[str, set[str]]) -> dict:
    """Images with no prediction entry count as nothing found, so failures lower recall."""
    classes = {}
    for defect in DEFECTS:
        actual = {i for i, labels in truth.items() if defect in labels}
        said = {i for i in truth if defect in predicted.get(i, set())}
        hit = len(actual & said)
        precision = hit / len(said) if said else 0.0
        recall = hit / len(actual) if actual else 0.0
        f1 = 2 * precision * recall / (precision + recall) if hit else 0.0
        classes[defect] = {
            "precision": round(precision, 3),
            "recall": round(recall, 3),
            "f1": round(f1, 3),
            "support": len(actual),
        }
    return {
        "images": len(truth),
        "macro_f1": round(sum(c["f1"] for c in classes.values()) / len(classes), 3),
        "exact_match": round(
            sum(predicted.get(i, set()) == labels for i, labels in truth.items()) / len(truth), 3
        ),
        "classes": classes,
    }

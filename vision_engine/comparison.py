from .models import VisualComparison, VisualCritique


def compare_critiques(
    before: VisualCritique, after: VisualCritique, threshold: float = 3.0,
) -> VisualComparison:
    if threshold < 0:
        raise ValueError("improvement threshold cannot be negative")
    improvement = after.overall_score - before.overall_score
    return VisualComparison(
        before.overall_score, after.overall_score, improvement, threshold,
        improvement >= threshold,
    )

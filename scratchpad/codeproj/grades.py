def letter(score):
    """Letter grade for a 0-100 score: A is 90 and above, B 80-89, C 70-79, D 60-69, F below 60."""
    if score >= 90:
        return "A"
    if score >= 80:
        return "B"
    if score >= 70:
        return "C"
    if score >= 60:
        return "D"
    return "F"


def average(scores):
    return sum(scores) / len(scores) if scores else 0

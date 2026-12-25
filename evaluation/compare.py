"""Decide if an answer has the same content as the correct one."""
from collections import Counter
from decimal import Decimal
from itertools import permutations


def simplify(value):
    """Make 5, 5.0 and Decimal('5.00') equal. Numbers are compared to 1 decimal."""
    if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
        return round(float(value), 1)
    if hasattr(value, "isoformat"):
        return value.isoformat()[:10]
    return str(value)


def same_answer(correct: list[tuple], actual: list[tuple]) -> bool:
    """Ignore row order, column order and extra columns. Every correct value must be there."""
    if len(correct) != len(actual):
        return False
    if not correct:
        return True
    want = Counter(tuple(simplify(v) for v in row) for row in correct)
    rows = [tuple(simplify(v) for v in row) for row in actual]
    for picked in permutations(range(len(rows[0])), len(correct[0])):
        if Counter(tuple(row[i] for i in picked) for row in rows) == want:
            return True
    return False

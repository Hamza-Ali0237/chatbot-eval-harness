from math import sqrt

Z95 = 1.959964


def wilson(k: int, n: int, z: float = Z95) -> tuple[float, float]:
    """Wilson score interval for a rate. Stays inside 0..1 at small n, where
    the normal approximation does not."""
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, centre - half), min(1.0, centre + half))


def pct(k: int, n: int) -> str:
    if n == 0:
        return "n/a"
    lo, hi = wilson(k, n)
    return f"{k}/{n} ({k / n:.0%}, {lo:.0%} to {hi:.0%})"


def paired_diff(n11: int, n10: int, n01: int, n00: int, z: float = Z95) -> tuple[float, float, float]:
    """Difference in a paired rate (second run minus first) with Newcombe's
    method 10 interval. n10 passed only in the first run, n01 only in the
    second. The two runs share the same cases, so the correlation between
    them narrows the interval compared with treating them as independent."""
    n = n11 + n10 + n01 + n00
    if n == 0:
        return (0.0, 0.0, 0.0)
    p1, p2 = (n11 + n10) / n, (n11 + n01) / n
    l1, u1 = wilson(n11 + n10, n, z)
    l2, u2 = wilson(n11 + n01, n, z)
    denom = (n11 + n10) * (n01 + n00) * (n11 + n01) * (n10 + n00)
    phi = (n11 * n00 - n10 * n01) / sqrt(denom) if denom else 0.0
    phi = max(-1.0, min(1.0, phi))
    d = p2 - p1
    lo = d - sqrt(max(0.0, (p2 - l2) ** 2 + (u1 - p1) ** 2 - 2 * phi * (p2 - l2) * (u1 - p1)))
    hi = d + sqrt(max(0.0, (u2 - p2) ** 2 + (p1 - l1) ** 2 - 2 * phi * (u2 - p2) * (p1 - l1)))
    return (d, max(-1.0, lo), min(1.0, hi))

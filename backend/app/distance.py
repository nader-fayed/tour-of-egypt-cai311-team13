"""Geodesic Haversine distance calculation, matrix builder, and tour validator.

All solvers operate on a precomputed symmetric N x N matrix of great-circle
distances in kilometers so inner loops only perform array lookups instead of
repeating trigonometric calls.
"""

import math
from collections.abc import Sequence

from app.models import Governorate

EARTH_RADIUS_KM = 6371.0


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in kilometers between two WGS-84 coordinates.

    Uses the spherical Earth radius R = 6371.0 km and computes the complementary
    term b explicitly instead of 1 - a so atan2 stays numerically accurate even
    for nearly antipodal coordinates.
    """
    if lat1 == lat2 and lon1 == lon2:
        return 0.0

    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    sum_phi = phi1 + phi2
    d_lambda = math.radians(lon2 - lon1)

    sin_half_dphi = math.sin(d_phi / 2.0)
    sin_half_dlambda = math.sin(d_lambda / 2.0)
    sin_half_sphi = math.sin(sum_phi / 2.0)
    cos_half_dlambda = math.cos(d_lambda / 2.0)
    cos_prod = math.cos(phi1) * math.cos(phi2)

    a = sin_half_dphi * sin_half_dphi + cos_prod * sin_half_dlambda * sin_half_dlambda
    # Compute 1 - a directly via sin^2((phi1+phi2)/2) + cos(phi1)cos(phi2)cos^2(d_lambda/2)
    # to avoid catastrophic cancellation near antipodal points.
    b = sin_half_sphi * sin_half_sphi + cos_prod * cos_half_dlambda * cos_half_dlambda
    c = 2.0 * math.atan2(math.sqrt(max(0.0, a)), math.sqrt(max(0.0, b)))
    return EARTH_RADIUS_KM * c


def build_distance_matrix(cities: Sequence[Governorate]) -> list[list[float]]:
    """Build a symmetric N x N Haversine distance matrix (km) for the given cities.

    Computes only the upper triangle (j > i) and mirrors each entry across the
    diagonal, cutting trigonometric evaluations in half.
    """
    n = len(cities)
    matrix: list[list[float]] = [[0.0] * n for _ in range(n)]
    for i in range(n):
        ci = cities[i]
        for j in range(i + 1, n):
            cj = cities[j]
            dist = haversine_km(ci.latitude, ci.longitude, cj.latitude, cj.longitude)
            matrix[i][j] = dist
            matrix[j][i] = dist
    return matrix


def evaluate_tour_km(order: Sequence[int], matrix: Sequence[Sequence[float]]) -> float:
    """Compute total closed-loop tour distance in km, including the return leg.

    Sums consecutive edges order[0] -> order[1] -> ... -> order[-1] and then
    adds the closing edge order[-1] -> order[0] back to the home city.
    """
    if not order:
        raise ValueError("Tour order must not be empty")
    n = len(order)
    total = 0.0
    for i in range(n - 1):
        total += matrix[order[i]][order[i + 1]]
    total += matrix[order[-1]][order[0]]
    return total


def validate_tour(
    order: Sequence[int],
    expected_indices: Sequence[int] | int,
    home_idx: int | None = None,
    *,
    start_index: int | None = None,
) -> None:
    """Verify that a route visits each expected city once and starts at home.

    Accepts either start_index or home_idx for caller compatibility, raising a
    ValueError if both are passed with different values.
    """
    if start_index is not None and home_idx is not None and start_index != home_idx:
        raise ValueError(f"Conflicting start_index ({start_index}) and home_idx ({home_idx})")
    home = start_index if start_index is not None else (home_idx if home_idx is not None else 0)

    expected = (
        list(range(expected_indices))
        if isinstance(expected_indices, int)
        else list(expected_indices)
    )
    expected_set = set(expected)

    if home not in expected_set:
        raise ValueError(f"Invalid start_index {home}: must be one of the expected city indices")

    if len(order) != len(expected) or set(order) != expected_set:
        raise ValueError("Tour must visit each expected city exactly once")

    if order[0] != home:
        raise ValueError(f"Tour must start at home city index {home}")


tour_distance_km = evaluate_tour_km
validate_closed_tour = validate_tour

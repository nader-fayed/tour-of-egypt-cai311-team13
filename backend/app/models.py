"""Domain dataclasses for the Tour of Egypt TSP engine.

Kept lightweight and immutable (frozen slots) so active dataset snapshots can
be shared across FastAPI request handlers without defensive copying.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Governorate:
    """Represents a governorate capital node with geodesic coordinates."""

    id: str
    governorate: str
    capital: str
    region: str
    latitude: float
    longitude: float


# Legacy alias kept for compatibility with callers importing CityPoint.
CityPoint = Governorate

"""The lakes. Each point lies on open water, away from the shore."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Lake:
    key: str
    name: str
    lat: float
    lon: float
    tile: str

    @property
    def epsg(self):
        return 32600 + int(self.tile[:2])


LAKES = {
    lake.key: lake
    for lake in (
        Lake("imja", "Imja Tsho", 27.898, 86.925, "45RVL"),
        Lake("lower-barun", "Lower Barun", 27.797, 87.089, "45RWL"),
        Lake("thulagi", "Thulagi", 28.488, 84.485, "45RTM"),
        Lake("tsho-rolpa", "Tsho Rolpa", 27.861, 86.477, "45RVL"),
    )
}

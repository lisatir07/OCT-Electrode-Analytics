"""
Data Models Module

Defines the data structures used to represent measurement
coordinates and experimental measurements throughout the application.
"""

from dataclasses import dataclass


@dataclass
class Point:
    """Represents an individual X and Z coordinate in millimetres."""

    x: float
    z: float

@dataclass
class Measurement:
    """Represents one electrode scan, including its identifying
    information and ordered measurement points.
    """

    filename: str
    sample_id: str
    electrode_type: str
    measurement_number: int
    points: list[Point]


@dataclass
class MeasurementResult:
    """Stores the calculated surface statistics and thicknesses
    for one individual electrode measurement.
    All numerical values are expressed in millimetres.
    """

    measurement: Measurement

    avg1: float
    std1: float

    avg2: float
    std2: float

    thickness1: float

    avg3: float | None = None
    std3: float | None = None

    thickness2: float | None = None
    thickness3: float | None = None
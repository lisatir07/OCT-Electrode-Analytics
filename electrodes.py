"""
Electrode Module

Defines a common interface for processing different electrode types.
Each implementation separates measurement points into their
respective surfaces for subsequent thickness analysis.
"""

from abc import ABC, abstractmethod
from models import Measurement, Point


class Electrode(ABC):
    """Defines the common interface for all electrode types."""

    @abstractmethod
    def group_measurements(self, measurement: Measurement) -> list[list[Point]]:
        """Separate measurement points into their respective surfaces."""
        pass

class SingleSurfaceElectrode(Electrode):
    """Handles single-surface REF and PURE electrode measurements."""

    def group_measurements(self, measurement: Measurement) -> list[list[Point]]:
        """ Separate electrode points from plastic reference points"""

        electrode = measurement.points[0:5]
        plastic = measurement.points[5:11]

        return [electrode, plastic]

class ISMElectrode(Electrode):
    """Handles ISM electrode measurements."""

    def group_measurements(self, measurement: Measurement) -> list[list[Point]]:
        """ Separate electrode points into top, plastic, and bottom surface points."""

        top = measurement.points[0:5]
        plastic = measurement.points[5:11]
        bottom = measurement.points[11:16]

        return [top, plastic, bottom]
            
            
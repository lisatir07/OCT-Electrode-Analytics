"""
Measurement Reader Interface

Defines a common contract for converting experimental data
into Measurement objects, regardless of the input format.

Supports future integration of OCT files and ML-based
measurement extraction without changing the analysis pipeline.
"""

from abc import ABC, abstractmethod
from models import Measurement


class MeasurementReader(ABC):
    """Defines the interface for all measurement readers."""

    @abstractmethod
    def read(self, file_path: str) -> Measurement:
        """Read a file and return a structured Measurement object."""
        pass
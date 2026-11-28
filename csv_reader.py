"""
CSV Reader Module

Responsible for reading and parsing electrode measurement CSV files.

This module extracts the X (horizontal position) and Z (depth)
coordinates from semicolon-separated CSV files and converts them
into structured Measurement objects for further analysis.

By separating data parsing from thickness calculations, the
application can later support direct OCT file processing and
ML-based measurement extraction without modifying the core
analysis algorithms.
"""

from math import isfinite
from pathlib import Path

import pandas as pd

from models import Measurement, Point
from readers import MeasurementReader

class CSVReader(MeasurementReader):
    """Read the semicolon-delimited coordinate export used by the lab."""

    def read(self, file_path: str) -> Measurement:
        """Read a CSV file and return a structured Measurement object."""
       
        # Splits column at each semicolon
        df = pd.read_csv(file_path, sep=";", skipinitialspace=True)

        # Extract only x and z measurements
        coordinates = df[["X1(mm)", "Y1(mm)"]].copy()

        # Standardize column names
        coordinates.columns = ["X", "Z"]

        # Convert each coordinate row into a Point object.
        points: list[Point] = []

        for row in coordinates.itertuples(index=False):
            try:
                x, z = float(row.X), float(row.Z)
            except (TypeError, ValueError) as error:
                raise ValueError(f"Coordinate row {len(points) + 1} must be numeric.") from error
            if not (isfinite(x) and isfinite(z)):
                raise ValueError(f"Coordinate row {len(points) + 1} must be finite.")
            points.append(Point(x, z))

        # Extract the original filename from the file path.
        filename = Path(file_path).name
        parts = Path(file_path).stem.split("_")

        # Identify the electrode type from the filename.
        electrode_type = None

        for part in parts:
            if part.upper() in ["REF", "PURE", "ISM"]:
                electrode_type = part.upper()
                break

        if electrode_type is None:
            raise ValueError("Electrode type not found in filename.")

        # Identify the sample ID from the filename.
        sample_id = None

        for part in parts:
            if part.upper().startswith("S") and part[1:].isdigit():
                sample_id = part.upper()
                break

        if sample_id is None:
            raise ValueError("Sample ID not found in filename.")

        # Identify the measurement number from the filename.
        measurement_number = None

        for i, part in enumerate(parts):
            if part.upper() == "MEASUREMENT":
                if i + 1 < len(parts) and parts[i + 1].isdigit():
                    measurement_number = int(parts[i + 1])
                break

        if measurement_number is None:
            raise ValueError("Measurement number not found in filename.")

        # Validate the expected number of measurement points.
        expected_points = 16 if electrode_type == "ISM" else 11

        if len(points) != expected_points:
            raise ValueError(
                f"{filename}: Expected {expected_points} points, "
                f"but found {len(points)}."
            )
        # Construct a Measurement object using the parsed data.
        measurement = Measurement(
            filename=filename,
            sample_id=sample_id,
            electrode_type=electrode_type,
            measurement_number=measurement_number,
            points=points
        )

        return measurement

if __name__ == "__main__":
    reader = CSVReader()

    measurement = reader.read(
        "data/24_Nov_2026_Ref_Flat_V2_S22_Measurement_2.csv"
    )

    print(measurement)
    print(len(measurement.points))

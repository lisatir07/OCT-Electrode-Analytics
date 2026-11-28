"""
Analysis Module

Responsible for calculating surface averages, standard deviations
and electrode thicknesses from grouped measurement points.

Uses the Z coordinates for mathematical calculations independently
of the original measurement file format or data acquisition method.
"""

import numpy as np
from models import Point
import numpy as np
from models import Point, Measurement, MeasurementResult
from electrodes import SingleSurfaceElectrode, ISMElectrode

def calculate_average(points: list[Point]) -> float:
    """Calculate the average depth of a surface in millimetres."""

    z_values = [point.z for point in points]

    return float(np.mean(z_values))

def calculate_std(points: list[Point]) -> float:
    """
    Calculate the standard deviation of a surface's Z coordinates
    in millimetres.

    Sample standard deviation (ddof=1) is used because the selected
    measurement points represent a subset of the entire surface,
    rather than the complete population.

    This is a provisional methodological assumption that should
    be confirmed with the lab's measurement protocol.
    """

    z_values = [point.z for point in points]

    return float(np.std(z_values, ddof=1))

def calculate_thickness(avg1: float, avg2: float) -> float:
    """Calculate the absolute distance between two average
    surface depths in millimetres.
    """

    return abs(avg1 - avg2)

def analyze_measurement(measurement: Measurement) -> MeasurementResult:
    """Analyze one electrode measurement and return its surface
    statistics and thickness measurements.
    """

    # Select the appropriate electrode implementation.
    if measurement.electrode_type == "ISM":
        electrode = ISMElectrode()

    elif measurement.electrode_type in ["REF", "PURE"]:
        electrode = SingleSurfaceElectrode()

    else:
        raise ValueError("Unsupported electrode type.")

    # Separate the measurement points into surface groups.
    groups = electrode.group_measurements(measurement)

    # Store the calculated statistics for each surface.
    averages = []
    stds = []

    # Calculate the average and standard deviation of each surface.
    for group in groups:
        averages.append(calculate_average(group))
        stds.append(calculate_std(group))

    # Calculate the thickness between the electrode top and plastic. (ISM, REF, PURE)
    thickness1 = calculate_thickness(averages[0], averages[1])

    # Additional results that only apply to ISM.
    avg3 = None
    std3 = None
    thickness2 = None
    thickness3 = None
    
    if measurement.electrode_type == "ISM":
        avg3 = averages[2]
        std3 = stds[2]

        thickness2 = calculate_thickness(averages[2], averages[1])
        thickness3 = calculate_thickness(averages[0], averages[2])

    # Return the calculated statistics and thicknesses.
    return MeasurementResult(
        measurement=measurement,
        avg1=averages[0],
        std1=stds[0],
        avg2=averages[1],
        std2=stds[1],
        avg3=avg3,
        std3=std3,
        thickness1=thickness1,
        thickness2=thickness2,
        thickness3=thickness3
    )

if __name__ == "__main__":
    from csv_reader import CSVReader

    reader = CSVReader()

    measurement = reader.read(
        "data/24_Nov_2026_Ref_Flat_V2_S22_Measurement_2.csv"
    )

    result = analyze_measurement(measurement)

    print("AVG1:", result.avg1)
    print("STD1:", result.std1)
    print("AVG2:", result.avg2)
    print("STD2:", result.std2)
    print("Thickness 1:", result.thickness1)
    print("Thickness 2:", result.thickness2)
    print("Thickness 3:", result.thickness3)
import math


def valid_number(value):
    return (
        type(value) in (int, float)
        and math.isfinite(value)
    )


def validate_gps(data):
    position = data.get("position") or {}

    latitude = position.get("latitude")
    longitude = position.get("longitude")
    accuracy = position.get("accuracy_m")
    age = position.get("fix_age_ms")

    valid = (
        data.get("running") is True
        and data.get("gps_provider_enabled") is True
        and position.get("valid") is True
        and position.get("state") == "VALID"
        and position.get("source") == "GPS_PROVIDER"
        and valid_number(latitude)
        and valid_number(longitude)
        and valid_number(accuracy)
        and valid_number(age)
        and -90 <= latitude <= 90
        and -180 <= longitude <= 180
        and accuracy > 0
        and 0 <= age <= 120000
    )

    return {
        "position_valid": valid,
        "latitude": latitude if valid else None,
        "longitude": longitude if valid else None,
        "accuracy_m": accuracy if valid else None,
        "fix_age_ms": age if valid else None,
        "time_estimated_utc": (
            data.get("time_estimated_utc")
            if data.get("time_estimate_usable") is True
            else None
        ),
        "time_quality": data.get("time_quality"),
    }

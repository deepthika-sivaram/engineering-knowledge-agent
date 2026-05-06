from datetime import datetime, timezone

def to_iso_date(value) -> str:
    '''Convert a datetime, ISO string, or timestamp to an ISO 8601 string in UTC (ending with 'Z').'''
    if isinstance(value, datetime):
        pass
    elif isinstance(value, bool):
        raise ValueError(f"Boolean value {value} is not a valid timestamp")
    elif isinstance(value, str):
        value = value.replace("Z", "+00:00")
        value = datetime.fromisoformat(value)
    elif isinstance(value, (int, float)):
        value = datetime.fromtimestamp(value, tz=timezone.utc)
    else:
        raise ValueError(f"Unsupported type for to_iso_date: {type(value)}")
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    else:
        value = value.astimezone(timezone.utc)
    return value.isoformat().replace("+00:00", "Z")


if __name__ == "__main__":
    assert to_iso_date("2024-01-01T12:00:00Z") == "2024-01-01T12:00:00Z"
    assert to_iso_date("2024-01-01T12:00:00+00:00") == "2024-01-01T12:00:00Z"
    assert to_iso_date("2024-01-01T17:30:00+05:30") == "2024-01-01T12:00:00Z"
    assert to_iso_date(0) == "1970-01-01T00:00:00Z"
    dt_aware = datetime(2024, 1, 1, 12, 0, tzinfo=timezone.utc)
    assert to_iso_date(dt_aware) == "2024-01-01T12:00:00Z"
    dt_naive = datetime(2024, 1, 1, 12, 0)
    assert to_iso_date(dt_naive) == "2024-01-01T12:00:00Z"
    try:
        to_iso_date(None)
        assert False, "Expected ValueError for None input"
    except ValueError:
        pass
    try:
        to_iso_date("not a date")
        assert False, "Expected ValueError for garbage string input"
    except ValueError:
        pass
    try:        
        to_iso_date(True)
        assert False, "Expected ValueError for boolean input"
    except ValueError:
        pass
    print("All tests passed.")
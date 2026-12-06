from datetime import datetime, timezone, timedelta, time


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


# GrandStay operates in Vietnam; persisted timestamps are UTC.
HOTEL_TZ = timezone(timedelta(hours=7))

def hotel_today():
    return datetime.now(HOTEL_TZ).date()

def hotel_date_bounds(start, end):
    """Inclusive local dates as a half-open UTC datetime interval."""
    return (datetime.combine(start, time.min, HOTEL_TZ).astimezone(timezone.utc).replace(tzinfo=None),
            datetime.combine(end + timedelta(days=1), time.min, HOTEL_TZ).astimezone(timezone.utc).replace(tzinfo=None))

def hotel_local_time(utc):
    return utc.replace(tzinfo=timezone.utc).astimezone(HOTEL_TZ)

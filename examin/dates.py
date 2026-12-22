"""Date helpers: parsing and display (Gregorian calendar, English)."""
from datetime import datetime

MONTHS = ["January", "February", "March", "April", "May", "June",
          "July", "August", "September", "October", "November", "December"]


def parse(iso):
    if not iso:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(iso, fmt)
        except ValueError:
            continue
    return None


def fmt_date(iso_or_dt):
    dt = iso_or_dt if isinstance(iso_or_dt, datetime) else parse(iso_or_dt)
    return dt.strftime("%Y-%m-%d") if dt else "—"


def fmt_datetime(iso_or_dt):
    dt = iso_or_dt if isinstance(iso_or_dt, datetime) else parse(iso_or_dt)
    return dt.strftime("%Y-%m-%d  %H:%M") if dt else "—"

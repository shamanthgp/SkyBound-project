"""RFC 5545 compliant iCalendar (.ics) generator."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def _escape(text: str) -> str:
    return (
        str(text or "")
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
        .replace("\r", "\\n")
    )


def _to_ics_time(time_str: str) -> str:
    # e.g. "10:45 AM" -> "104500"
    parts = time_str.strip().split()
    hh_mm = parts[0].split(":")
    hour = int(hh_mm[0])
    minute = int(hh_mm[1]) if len(hh_mm) > 1 else 0
    if len(parts) > 1:
        period = parts[1].upper()
        if period == "PM" and hour != 12:
            hour += 12
        elif period == "AM" and hour == 12:
            hour = 0
    return f"{hour:02d}{minute:02d}00"


def build_booking_ics(booking: dict[str, Any]) -> str:
    date_raw = (booking.get("dep_date") or "").replace("-", "")
    if len(date_raw) != 8 or not date_raw.isdigit():
        date_raw = datetime.now(timezone.utc).strftime("%Y%m%d")

    start_t = _to_ics_time(booking["departure_time"])
    end_t = _to_ics_time(booking["arrival_time"])
    dtstamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    # Handle overnight arrival cleanly
    end_date = date_raw
    if end_t < start_t:
        from datetime import timedelta

        next_day = datetime.strptime(date_raw, "%Y%m%d") + timedelta(days=1)
        end_date = next_day.strftime("%Y%m%d")

    summary = f"SkyBound Flight {booking['flight_code']} ({booking['origin']} to {booking['dest']})"
    description = (
        f"Confirmation: {booking['conf_code']}\n"
        f"Passenger: {booking['passenger_name']}\n"
        f"Airline: {booking['airline']}\n"
        f"Seat: {booking['seat']} ({booking['flight_class']})"
    )

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//SkyBound//Flight Scheduling//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:skybound-{_escape(booking['conf_code'])}@skybound",
        f"DTSTAMP:{dtstamp}",
        f"DTSTART:{date_raw}T{start_t}",
        f"DTEND:{end_date}T{end_t}",
        f"SUMMARY:{_escape(summary)}",
        f"LOCATION:{_escape(booking['origin'])} Terminal",
        f"DESCRIPTION:{_escape(description)}",
        "END:VEVENT",
        "END:VCALENDAR",
        "",
    ]
    return "\r\n".join(lines)

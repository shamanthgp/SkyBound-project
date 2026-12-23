"""Booking management routes with server-side fare computation and ICS export."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.catalog import (
    BASE_OCCUPIED_SEATS,
    SEAT_LETTERS,
    SEAT_ROWS,
    compute_fare_inr,
    find_flight_by_id,
    format_inr,
)
from app.db import PARAM, execute_query, fetch_all, fetch_one, now_ts
from app.ics import build_booking_ics
from app.schemas import BookingCreateRequest
from app.security import generate_conf_code, get_current_email

router = APIRouter(prefix="/api", tags=["bookings"])

_VALID_SEATS = {f"{row}{letter}" for row in SEAT_ROWS for letter in SEAT_LETTERS}


def _serialize_booking(row: dict) -> dict:
    return {
        "confCode": row["conf_code"],
        "passengerName": row["passenger_name"],
        "email": row["email"],
        "passport": row["passport"],
        "dob": row["dob"],
        "flight": {
            "flightCode": row["flight_code"],
            "airline": row["airline"],
            "departureTime": row["departure_time"],
            "arrivalTime": row["arrival_time"],
            "duration": row["duration"],
            "stops": row["stops"],
            "origin": row["origin"],
            "dest": row["dest"],
        },
        "seat": row["seat"],
        "class": row["flight_class"],
        "price": row["price"],
        "priceInr": row.get("price_inr") or 0,
        "userEmail": row["user_email"],
        "depDate": row["dep_date"],
        "createdAt": row.get("created_at") or 0,
    }


@router.get("/bookings")
def list_bookings(email: str = Depends(get_current_email)) -> list[dict]:
    rows = fetch_all(
        f"""
        SELECT conf_code, passenger_name, email, passport, dob, flight_code, airline,
               price, price_inr, departure_time, arrival_time, duration, stops,
               origin, dest, user_email, dep_date, seat, flight_class, created_at
        FROM bookings
        WHERE user_email = {PARAM}
        ORDER BY id DESC
        """,
        (email,),
    )
    return [_serialize_booking(r) for r in rows]


@router.post("/bookings", status_code=status.HTTP_201_CREATED)
def create_bookings(
    body: BookingCreateRequest,
    user_email: str = Depends(get_current_email),
) -> dict:
    flight = find_flight_by_id(body.flightId)
    if not flight:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Selected flight could not be found. Please search again.",
        )

    # Validate departure date isn't in the past
    try:
        dep = date.fromisoformat(body.depDate)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid departure date format.",
        ) from exc
    if dep < date.today():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Departure date cannot be in the past.",
        )

    # Validate requested seats: exist, unique in request, and unoccupied
    requested_seats = [p.seat for p in body.passengers]
    if len(set(requested_seats)) != len(requested_seats):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Each passenger must have a unique seat.",
        )
    for seat in requested_seats:
        if seat not in _VALID_SEATS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Seat {seat} is not available on this aircraft.",
            )

    booked_rows = fetch_all(
        f"SELECT seat FROM bookings WHERE flight_code = {PARAM} AND dep_date = {PARAM}",
        (flight["flightCode"], body.depDate),
    )
    occupied = set(BASE_OCCUPIED_SEATS) | {r["seat"] for r in booked_rows if r.get("seat")}
    conflicts = [seat for seat in requested_seats if seat in occupied]
    if conflicts:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Seat(s) {', '.join(conflicts)} are no longer available. Please pick different seat(s).",
        )

    created: list[dict] = []
    timestamp = now_ts()
    for p in body.passengers:
        conf_code = generate_conf_code()
        fare_inr = compute_fare_inr(flight, body.flightClass, p.seat)
        price_str = format_inr(fare_inr)
        full_name = f"{p.firstName.strip()} {p.lastName.strip()}"

        execute_query(
            f"""
            INSERT INTO bookings (
                conf_code, passenger_name, email, passport, dob,
                flight_code, airline, price, price_inr, departure_time, arrival_time,
                duration, stops, origin, dest, user_email, dep_date, seat, flight_class, created_at
            ) VALUES (
                {PARAM}, {PARAM}, {PARAM}, {PARAM}, {PARAM},
                {PARAM}, {PARAM}, {PARAM}, {PARAM}, {PARAM}, {PARAM},
                {PARAM}, {PARAM}, {PARAM}, {PARAM}, {PARAM}, {PARAM}, {PARAM}, {PARAM}, {PARAM}
            )
            """,
            (
                conf_code,
                full_name,
                body.contactEmail,
                p.passport.strip().upper(),
                p.dob,
                flight["flightCode"],
                flight["airline"],
                price_str,
                fare_inr,
                flight["departureTime"],
                flight["arrivalTime"],
                flight["duration"],
                flight["stops"],
                flight["origin"],
                flight["dest"],
                user_email,
                body.depDate,
                p.seat,
                body.flightClass,
                timestamp,
            ),
        )
        created.append({
            "confCode": conf_code,
            "passengerName": full_name,
            "email": body.contactEmail,
            "passport": p.passport.strip().upper(),
            "dob": p.dob,
            "flight": {
                "flightCode": flight["flightCode"],
                "airline": flight["airline"],
                "departureTime": flight["departureTime"],
                "arrivalTime": flight["arrivalTime"],
                "duration": flight["duration"],
                "stops": flight["stops"],
                "origin": flight["origin"],
                "dest": flight["dest"],
            },
            "seat": p.seat,
            "class": body.flightClass,
            "price": price_str,
            "priceInr": fare_inr,
            "depDate": body.depDate,
            "createdAt": timestamp,
        })

    return {"status": "success", "bookings": created}


@router.get("/bookings/{conf_code}/ics")
def download_booking_ics(
    conf_code: str,
    user_email: str = Depends(get_current_email),
) -> Response:
    row = fetch_one(
        f"""
        SELECT conf_code, passenger_name, airline, flight_code, origin, dest,
               departure_time, arrival_time, dep_date, seat, flight_class
        FROM bookings
        WHERE conf_code = {PARAM} AND user_email = {PARAM}
        """,
        (conf_code, user_email),
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found.")
    ics_text = build_booking_ics(row)
    safe_code = "".join(ch for ch in conf_code if ch.isalnum() or ch == "-")
    return Response(
        content=ics_text,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="SkyBound-{safe_code}.ics"'},
    )


@router.delete("/bookings/{conf_code}")
def cancel_booking(
    conf_code: str,
    user_email: str = Depends(get_current_email),
) -> dict:
    existing = fetch_one(
        f"SELECT conf_code FROM bookings WHERE conf_code = {PARAM} AND user_email = {PARAM}",
        (conf_code, user_email),
    )
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found.")
    execute_query(
        f"DELETE FROM bookings WHERE conf_code = {PARAM} AND user_email = {PARAM}",
        (conf_code, user_email),
    )
    return {"status": "success", "confCode": conf_code}


@router.delete("/bookings")
def clear_bookings(user_email: str = Depends(get_current_email)) -> dict:
    execute_query(f"DELETE FROM bookings WHERE user_email = {PARAM}", (user_email,))
    return {"status": "success", "message": "All bookings cleared."}

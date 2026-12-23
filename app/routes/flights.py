"""Flights, airports, deals, seat availability, and price trend routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, status

from app.catalog import (
    AIRPORTS,
    BASE_OCCUPIED_SEATS,
    EXTRA_LEGROOM_FEE,
    EXTRA_LEGROOM_ROWS,
    SEAT_LETTERS,
    SEAT_ROWS,
    build_deals_with_fares,
    build_price_history,
    filter_and_sort_flights,
    find_flight_by_id,
    generate_flights,
)
from app.db import PARAM, fetch_all

router = APIRouter(prefix="/api", tags=["flights"])


@router.get("/airports")
def list_airports() -> list[dict]:
    return [
        {
            "code": a["code"],
            "city": a["city"],
            "name": a["name"],
            "label": f"{a['city']} ({a['code']})",
        }
        for a in AIRPORTS
    ]


@router.get("/deals")
def list_deals() -> list[dict]:
    return build_deals_with_fares()


@router.get("/price-history")
def price_history(
    origin: str = Query(default="DEL"),
    dest: str = Query(default="BOM"),
) -> dict:
    return build_price_history(origin, dest)


@router.get("/flights")
def search_flights(
    origin: str = Query(default="DEL"),
    dest: str = Query(default="BOM"),
    max_price: int | None = Query(default=None, alias="maxPrice", ge=0),
    min_score: float | None = Query(default=None, alias="minScore", ge=0, le=10),
    amenities: str | None = Query(default=None),
    airlines: str | None = Query(default=None),
    sort: str = Query(default="best"),
) -> dict:
    raw = generate_flights(origin, dest)
    amenity_list = amenities.split(",") if amenities else None
    airline_list = airlines.split(",") if airlines else None
    filtered = filter_and_sort_flights(
        raw,
        max_price=max_price,
        min_score=min_score,
        amenities=amenity_list,
        airlines=airline_list,
        sort_by=sort,
    )
    return {
        "origin": raw[0]["origin"],
        "dest": raw[0]["dest"],
        "count": len(filtered),
        "totalAvailable": len(raw),
        "flights": filtered,
        "airlines": sorted({f["airline"] for f in raw}),
        "priceBounds": {
            "min": min(f["price"] for f in raw),
            "max": max(f["price"] for f in raw),
        },
    }


@router.get("/flights/{flight_id}")
def get_flight_detail(
    flight_id: str,
    dep_date: str | None = Query(default=None, alias="depDate"),
) -> dict:
    flight = find_flight_by_id(flight_id)
    if not flight:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Flight not found.",
        )

    taken = set(BASE_OCCUPIED_SEATS)
    if dep_date:
        try:
            rows = fetch_all(
                f"SELECT seat FROM bookings WHERE flight_code = {PARAM} AND dep_date = {PARAM}",
                (flight["flightCode"], dep_date),
            )
            taken.update(r["seat"] for r in rows if r.get("seat"))
        except Exception:
            pass

    return {
        **flight,
        "seatMap": {
            "rows": SEAT_ROWS,
            "letters": SEAT_LETTERS,
            "extraLegroomRows": sorted(EXTRA_LEGROOM_ROWS),
            "extraLegroomFee": EXTRA_LEGROOM_FEE,
            "occupiedSeats": sorted(taken),
        },
    }

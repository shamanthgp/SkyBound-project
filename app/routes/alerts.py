"""Price drop alert subscription routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from app.catalog import extract_airport_code, format_airport_label
from app.db import PARAM, execute_query, fetch_all, fetch_one, now_ts
from app.schemas import PriceAlertCreate
from app.security import get_current_email

router = APIRouter(prefix="/api", tags=["alerts"])


@router.post("/alerts", status_code=status.HTTP_201_CREATED)
def create_alert(body: PriceAlertCreate) -> dict:
    origin_label = format_airport_label(extract_airport_code(body.origin))
    dest_label = format_airport_label(extract_airport_code(body.dest))

    existing = fetch_one(
        f"SELECT id FROM price_alerts WHERE email = {PARAM} AND origin = {PARAM} AND dest = {PARAM}",
        (body.email, origin_label, dest_label),
    )
    if existing:
        return {
            "status": "exists",
            "id": existing["id"],
            "origin": origin_label,
            "dest": dest_label,
            "message": f"You are already tracking {origin_label} to {dest_label}.",
        }

    execute_query(
        f"""
        INSERT INTO price_alerts (email, origin, dest, target_price, created_at)
        VALUES ({PARAM}, {PARAM}, {PARAM}, {PARAM}, {PARAM})
        """,
        (body.email, origin_label, dest_label, body.targetPrice, now_ts()),
    )
    created = fetch_one(
        f"SELECT id FROM price_alerts WHERE email = {PARAM} AND origin = {PARAM} AND dest = {PARAM}",
        (body.email, origin_label, dest_label),
    )
    return {
        "status": "created",
        "id": created["id"] if created else None,
        "origin": origin_label,
        "dest": dest_label,
        "targetPrice": body.targetPrice,
        "message": f"Price drop alerts activated for {origin_label} to {dest_label}.",
    }


@router.get("/alerts")
def list_my_alerts(user_email: str = Depends(get_current_email)) -> list[dict]:
    rows = fetch_all(
        f"""
        SELECT id, email, origin, dest, target_price, created_at
        FROM price_alerts
        WHERE email = {PARAM}
        ORDER BY id DESC
        """,
        (user_email,),
    )
    return [
        {
            "id": r["id"],
            "origin": r["origin"],
            "dest": r["dest"],
            "targetPrice": r["target_price"],
            "createdAt": r["created_at"],
        }
        for r in rows
    ]


@router.delete("/alerts/{alert_id}")
def delete_alert(alert_id: int, user_email: str = Depends(get_current_email)) -> dict:
    existing = fetch_one(
        f"SELECT id FROM price_alerts WHERE id = {PARAM} AND email = {PARAM}",
        (alert_id, user_email),
    )
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Price alert not found.")
    execute_query(
        f"DELETE FROM price_alerts WHERE id = {PARAM} AND email = {PARAM}",
        (alert_id, user_email),
    )
    return {"status": "deleted", "id": alert_id}

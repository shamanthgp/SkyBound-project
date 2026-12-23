"""End-to-end API smoke tests for SkyBound (stdlib unittest + live HTTP server)."""

from __future__ import annotations

import http.cookiejar
import json
import os
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from datetime import date, timedelta

import uvicorn


class SkyBoundApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        os.environ["SQLITE_PATH"] = os.path.join(cls.tmp.name, "test.db")
        os.environ["SECRET_KEY"] = "test-secret-key-for-skybound-suite"
        os.environ["DEMO_MODE"] = "true"
        os.environ["ENVIRONMENT"] = "development"
        os.environ.pop("DATABASE_URL", None)

        import main  # noqa: E402

        cls.port = 18765
        cls.base = f"http://127.0.0.1:{cls.port}"
        config = uvicorn.Config(main.app, host="127.0.0.1", port=cls.port, log_level="warning")
        cls.server = uvicorn.Server(config)
        cls.thread = threading.Thread(target=cls.server.run, daemon=True)
        cls.thread.start()

        # Wait until /health responds
        for _ in range(50):
            try:
                with urllib.request.urlopen(f"{cls.base}/health", timeout=1) as resp:
                    if resp.status == 200:
                        break
            except Exception:
                time.sleep(0.1)

        cls.jar = http.cookiejar.CookieJar()
        cls.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cls.jar))

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.should_exit = True
        cls.thread.join(timeout=5)
        cls.tmp.cleanup()

    def _req(self, method: str, path: str, body: dict | None = None, token: str | None = None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Accept": "application/json"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(f"{self.base}{path}", data=data, headers=headers, method=method)
        try:
            with self.opener.open(req, timeout=5) as resp:
                raw = resp.read().decode("utf-8")
                return resp.status, dict(resp.headers), json.loads(raw) if raw.startswith(("{", "[")) else raw
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8")
            parsed = json.loads(raw) if raw.startswith(("{", "[")) else raw
            return exc.code, dict(exc.headers), parsed

    def test_01_health_and_security_headers(self) -> None:
        status, headers, data = self._req("GET", "/health?db=1")
        self.assertEqual(status, 200)
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["database"], "sqlite")
        self.assertEqual(headers.get("x-content-type-options") or headers.get("X-Content-Type-Options"), "nosniff")
        self.assertIn("script-src 'self'", headers.get("content-security-policy") or headers.get("Content-Security-Policy", ""))

    def test_02_catalog_and_dynamic_routes(self) -> None:
        status, _, airports = self._req("GET", "/api/airports")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(len(airports), 10)

        status, _, search = self._req("GET", "/api/flights?origin=BLR&dest=GOI&sort=price-low")
        self.assertEqual(status, 200)
        self.assertIn("BLR", search["origin"])
        self.assertIn("GOI", search["dest"])
        self.assertEqual(search["count"], len(search["flights"]))
        prices = [f["price"] for f in search["flights"]]
        self.assertEqual(prices, sorted(prices))

    def test_03_auth_booking_seat_conflict_ics_and_cancel(self) -> None:
        email = "traveler@example.com"
        password = "StrongPassword123!"

        # Signup in DEMO_MODE returns demoOtp
        status, _, signup = self._req("POST", "/api/signup", {
            "name": "Alex Traveler",
            "email": email,
            "password": password,
        })
        self.assertEqual(status, 201)
        self.assertIn("demoOtp", signup)

        # Confirm OTP
        status, _, _ = self._req("POST", "/api/confirm", {"email": email, "otp": signup["demoOtp"]})
        self.assertEqual(status, 200)

        # Login (sets cookie & returns bearer token)
        status, _, login = self._req("POST", "/api/login", {"email": email, "password": password})
        self.assertEqual(status, 200)
        token = login["token"]

        # Verify /api/me works with session cookie
        status, _, me = self._req("GET", "/api/me")
        self.assertEqual(status, 200)
        self.assertEqual(me["email"], email)

        # Fetch flight detail
        _, _, search = self._req("GET", "/api/flights?origin=DEL&dest=BOM")
        flight = search["flights"][0]
        dep_date = (date.today() + timedelta(days=5)).isoformat()

        # Book extra legroom seat 10A
        status, _, created = self._req("POST", "/api/bookings", {
            "flightId": flight["id"],
            "depDate": dep_date,
            "flightClass": "Premium",
            "contactEmail": email,
            "passengers": [{
                "firstName": "Alex",
                "lastName": "Traveler",
                "passport": "Z9876543",
                "dob": "1995-04-12",
                "seat": "10A",
            }],
        }, token=token)
        self.assertEqual(status, 201)
        booking = created["bookings"][0]
        expected_fare = int(round(flight["basePrice"] * 1.2)) + flight["taxPrice"] + 1500
        self.assertEqual(booking["priceInr"], expected_fare)

        # Duplicate seat booking must fail with 409 Conflict
        status, _, _ = self._req("POST", "/api/bookings", {
            "flightId": flight["id"],
            "depDate": dep_date,
            "flightClass": "Economy",
            "contactEmail": email,
            "passengers": [{
                "firstName": "Jamie",
                "lastName": "Guest",
                "passport": "X1234567",
                "dob": "1996-08-20",
                "seat": "10A",
            }],
        }, token=token)
        self.assertEqual(status, 409)

        # Seat 10A must now appear occupied on flight detail
        status, _, detail = self._req("GET", f"/api/flights/{flight['id']}?depDate={dep_date}")
        self.assertEqual(status, 200)
        self.assertIn("10A", detail["seatMap"]["occupiedSeats"])

        # ICS calendar download works and is RFC 5545 formatted
        status, headers, ics_text = self._req("GET", f"/api/bookings/{booking['confCode']}/ics", token=token)
        self.assertEqual(status, 200)
        self.assertIn("BEGIN:VCALENDAR", ics_text)
        self.assertIn(booking["confCode"], ics_text)

        # Price alert create, list, delete
        status, _, alert = self._req("POST", "/api/alerts", {
            "email": email,
            "origin": "DEL",
            "dest": "BOM",
        })
        self.assertEqual(status, 201)
        status, _, alerts = self._req("GET", "/api/alerts", token=token)
        self.assertEqual(status, 200)
        self.assertEqual(len(alerts), 1)
        status, _, _ = self._req("DELETE", f"/api/alerts/{alert['id']}", token=token)
        self.assertEqual(status, 200)

        # Single booking cancellation frees seat 10A
        status, _, _ = self._req("DELETE", f"/api/bookings/{booking['confCode']}", token=token)
        self.assertEqual(status, 200)
        _, _, detail_after = self._req("GET", f"/api/flights/{flight['id']}?depDate={dep_date}")
        self.assertNotIn("10A", detail_after["seatMap"]["occupiedSeats"])

    def test_04_spa_fallback_and_unknown_api_404(self) -> None:
        status, _, html = self._req("GET", "/dashboard")
        self.assertEqual(status, 200)
        self.assertIn("<!DOCTYPE html>", html)

        status, _, err = self._req("GET", "/api/does-not-exist")
        self.assertEqual(status, 404)
        self.assertIn("detail", err)


if __name__ == "__main__":
    unittest.main()

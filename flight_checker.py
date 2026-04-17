#!/usr/bin/env python3
"""
Flight price checker for Bali (DPS) in October
Passengers: 2 adults, 1 child (age 3)
Sources: Skyscanner (RapidAPI), Amadeus, SerpAPI (Google Flights)
"""

import os
import json
import time
import requests
from datetime import datetime, date
from typing import Optional

# ── Configuration ────────────────────────────────────────────────────────────

ORIGIN = "JFK"               # Change to your departure airport IATA code
DESTINATION = "DPS"          # Ngurah Rai International Airport, Bali
DEPART_DATE = "2025-10-15"   # Outbound date (YYYY-MM-DD)
RETURN_DATE = "2025-10-29"   # Return date (YYYY-MM-DD), set None for one-way
ADULTS = 2
CHILDREN = 1                 # Age 3 — counts as a child (2–11 yrs)
CHILD_AGE = 3
CURRENCY = "USD"

# API keys — set via environment variables or replace the defaults below
RAPIDAPI_KEY        = os.getenv("RAPIDAPI_KEY", "YOUR_RAPIDAPI_KEY")
AMADEUS_API_KEY     = os.getenv("AMADEUS_API_KEY", "YOUR_AMADEUS_API_KEY")
AMADEUS_API_SECRET  = os.getenv("AMADEUS_API_SECRET", "YOUR_AMADEUS_API_SECRET")
SERPAPI_KEY         = os.getenv("SERPAPI_KEY", "YOUR_SERPAPI_KEY")

# ── Helpers ───────────────────────────────────────────────────────────────────

def section(title: str):
    print(f"\n{'─' * 60}")
    print(f"  {title}")
    print('─' * 60)

def fmt_price(amount, currency=CURRENCY):
    try:
        return f"{currency} {float(amount):,.2f}"
    except (TypeError, ValueError):
        return str(amount)

# ── Source 1: Skyscanner via RapidAPI ────────────────────────────────────────

def search_skyscanner() -> list[dict]:
    """
    Uses the Sky-Scrapper endpoint on RapidAPI (free tier available).
    https://rapidapi.com/apiheya/api/sky-scrapper
    """
    section("Skyscanner (via RapidAPI / Sky-Scrapper)")

    if RAPIDAPI_KEY == "YOUR_RAPIDAPI_KEY":
        print("  [SKIP] Set RAPIDAPI_KEY env var to enable this source.")
        return []

    base = "https://sky-scrapper.p.rapidapi.com/api/v2/flights"
    headers = {
        "X-RapidAPI-Key": RAPIDAPI_KEY,
        "X-RapidAPI-Host": "sky-scrapper.p.rapidapi.com",
    }

    # Step 1: resolve origin/destination entity IDs
    def resolve_airport(iata: str) -> Optional[str]:
        r = requests.get(
            f"{base.replace('/v2/flights', '/v1/flights')}/searchAirport",
            headers=headers,
            params={"query": iata, "locale": "en-US"},
            timeout=15,
        )
        r.raise_for_status()
        data = r.json().get("data", [])
        for item in data:
            if item.get("skyId") == iata:
                return item.get("entityId")
        return data[0].get("entityId") if data else None

    try:
        origin_id = resolve_airport(ORIGIN)
        dest_id   = resolve_airport(DESTINATION)
        if not origin_id or not dest_id:
            print("  [ERROR] Could not resolve airport entity IDs.")
            return []

        params = {
            "originSkyId":        ORIGIN,
            "destinationSkyId":   DESTINATION,
            "originEntityId":     origin_id,
            "destinationEntityId": dest_id,
            "date":               DEPART_DATE,
            "adults":             ADULTS,
            "children":           CHILDREN,
            "infants":            0,
            "currency":           CURRENCY,
            "market":             "en-US",
            "countryCode":        "US",
        }
        if RETURN_DATE:
            params["returnDate"] = RETURN_DATE
            endpoint = f"{base}/searchFlightsComplete"
        else:
            endpoint = f"{base}/searchFlightsComplete"

        r = requests.get(endpoint, headers=headers, params=params, timeout=30)
        r.raise_for_status()
        itineraries = r.json().get("data", {}).get("itineraries", [])

        results = []
        for it in itineraries[:5]:
            price = it.get("price", {}).get("formatted", "N/A")
            legs  = it.get("legs", [])
            leg0  = legs[0] if legs else {}
            carrier = ", ".join(
                {seg.get("operatingCarrier", {}).get("name", "")
                 for seg in leg0.get("segments", [])}
            )
            results.append({
                "source":   "Skyscanner",
                "price":    price,
                "carrier":  carrier or "N/A",
                "stops":    leg0.get("stopCount", "?"),
                "duration": f"{leg0.get('durationInMinutes', 0) // 60}h "
                            f"{leg0.get('durationInMinutes', 0) % 60}m",
            })
            print(f"  {price:>14}  {carrier:<30}  "
                  f"stops={leg0.get('stopCount','?')}  "
                  f"{leg0.get('durationInMinutes',0)//60}h"
                  f"{leg0.get('durationInMinutes',0)%60}m")

        if not results:
            print("  No results returned.")
        return results

    except requests.HTTPError as e:
        print(f"  [HTTP ERROR] {e}")
        return []
    except Exception as e:
        print(f"  [ERROR] {e}")
        return []


# ── Source 2: Amadeus Flight Offers ─────────────────────────────────────────

def _amadeus_token() -> Optional[str]:
    r = requests.post(
        "https://test.api.amadeus.com/v1/security/oauth2/token",
        data={
            "grant_type":    "client_credentials",
            "client_id":     AMADEUS_API_KEY,
            "client_secret": AMADEUS_API_SECRET,
        },
        timeout=15,
    )
    r.raise_for_status()
    return r.json().get("access_token")


def search_amadeus() -> list[dict]:
    """
    Amadeus Flight Offers Search API (free test environment).
    https://developers.amadeus.com/self-service/category/flights/api-doc/flight-offers-search
    Note: test env uses limited/synthetic data; swap to production for live fares.
    """
    section("Amadeus Flight Offers Search")

    if AMADEUS_API_KEY == "YOUR_AMADEUS_API_KEY":
        print("  [SKIP] Set AMADEUS_API_KEY and AMADEUS_API_SECRET env vars to enable.")
        return []

    try:
        token = _amadeus_token()
        headers = {"Authorization": f"Bearer {token}"}

        # Build traveler list: 2 adults + 1 child
        travelers = [
            {"id": "1", "travelerType": "ADULT"},
            {"id": "2", "travelerType": "ADULT"},
            {"id": "3", "travelerType": "CHILD"},
        ]

        params = {
            "originLocationCode":      ORIGIN,
            "destinationLocationCode": DESTINATION,
            "departureDate":           DEPART_DATE,
            "adults":                  ADULTS,
            "children":                CHILDREN,
            "currencyCode":            CURRENCY,
            "max":                     10,
        }
        if RETURN_DATE:
            params["returnDate"] = RETURN_DATE

        r = requests.get(
            "https://test.api.amadeus.com/v2/shopping/flight-offers",
            headers=headers,
            params=params,
            timeout=30,
        )
        r.raise_for_status()
        offers = r.json().get("data", [])

        results = []
        for offer in offers[:5]:
            total   = offer.get("price", {}).get("grandTotal", "N/A")
            curr    = offer.get("price", {}).get("currency", CURRENCY)
            itin    = offer.get("itineraries", [{}])[0]
            segs    = itin.get("segments", [])
            carrier = segs[0].get("carrierCode", "N/A") if segs else "N/A"
            stops   = len(segs) - 1
            dur     = itin.get("duration", "N/A").replace("PT", "").lower()
            results.append({
                "source":  "Amadeus",
                "price":   fmt_price(total, curr),
                "carrier": carrier,
                "stops":   stops,
                "duration": dur,
            })
            print(f"  {fmt_price(total, curr):>14}  {carrier:<30}  "
                  f"stops={stops}  {dur}")

        if not results:
            print("  No results returned (test environment may lack DPS routes).")
        return results

    except requests.HTTPError as e:
        print(f"  [HTTP ERROR] {e.response.status_code} — {e.response.text[:200]}")
        return []
    except Exception as e:
        print(f"  [ERROR] {e}")
        return []


# ── Source 3: Google Flights via SerpAPI ────────────────────────────────────

def search_google_flights() -> list[dict]:
    """
    SerpAPI Google Flights engine.
    https://serpapi.com/google-flights-api
    Free plan: 100 searches/month.
    """
    section("Google Flights (via SerpAPI)")

    if SERPAPI_KEY == "YOUR_SERPAPI_KEY":
        print("  [SKIP] Set SERPAPI_KEY env var to enable this source.")
        return []

    try:
        params = {
            "engine":          "google_flights",
            "departure_id":    ORIGIN,
            "arrival_id":      DESTINATION,
            "outbound_date":   DEPART_DATE,
            "adults":          ADULTS,
            "children":        CHILDREN,
            "currency":        CURRENCY,
            "hl":              "en",
            "api_key":         SERPAPI_KEY,
        }
        if RETURN_DATE:
            params["return_date"] = RETURN_DATE
            params["type"] = "1"   # round trip
        else:
            params["type"] = "2"   # one way

        r = requests.get(
            "https://serpapi.com/search",
            params=params,
            timeout=30,
        )
        r.raise_for_status()
        data = r.json()

        # SerpAPI returns best_flights and other_flights
        flights = data.get("best_flights", []) + data.get("other_flights", [])

        results = []
        for flight in flights[:5]:
            price    = flight.get("price", "N/A")
            legs     = flight.get("flights", [])
            airline  = legs[0].get("airline", "N/A") if legs else "N/A"
            stops    = len(legs) - 1
            total_dur = flight.get("total_duration", 0)
            dur_str  = f"{total_dur // 60}h {total_dur % 60}m"
            results.append({
                "source":   "Google Flights",
                "price":    fmt_price(price),
                "carrier":  airline,
                "stops":    stops,
                "duration": dur_str,
            })
            print(f"  {fmt_price(price):>14}  {airline:<30}  "
                  f"stops={stops}  {dur_str}")

        if not results:
            print("  No results returned.")
            if "error" in data:
                print(f"  API error: {data['error']}")
        return results

    except requests.HTTPError as e:
        print(f"  [HTTP ERROR] {e}")
        return []
    except Exception as e:
        print(f"  [ERROR] {e}")
        return []


# ── Summary ───────────────────────────────────────────────────────────────────

def print_summary(all_results: list[dict]):
    section("Summary — cheapest options across all sources")
    if not all_results:
        print("  No results to summarise (check your API keys).")
        return

    def price_val(r):
        try:
            return float(r["price"].replace(",", "").split()[-1])
        except Exception:
            return float("inf")

    all_results.sort(key=price_val)
    print(f"  {'Source':<18} {'Price':>14}  {'Carrier':<28}  Stops  Duration")
    print(f"  {'─'*18} {'─'*14}  {'─'*28}  {'─'*5}  {'─'*10}")
    for r in all_results:
        print(f"  {r['source']:<18} {str(r['price']):>14}  "
              f"{str(r['carrier']):<28}  {str(r['stops']):<5}  {r['duration']}")


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    trip_type = "Round-trip" if RETURN_DATE else "One-way"
    print(f"\n{'═' * 60}")
    print(f"  Flight Price Checker — Bali (DPS)")
    print(f"  {trip_type}: {ORIGIN} → {DESTINATION}")
    print(f"  Depart : {DEPART_DATE}" + (f"  Return : {RETURN_DATE}" if RETURN_DATE else ""))
    print(f"  Pax    : {ADULTS} adults, {CHILDREN} child (age {CHILD_AGE})")
    print(f"  Currency: {CURRENCY}")
    print('═' * 60)

    all_results = []
    all_results += search_skyscanner()
    time.sleep(1)
    all_results += search_amadeus()
    time.sleep(1)
    all_results += search_google_flights()

    print_summary(all_results)
    print()


if __name__ == "__main__":
    main()

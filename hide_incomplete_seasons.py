#!/usr/bin/env python3
"""
Tag Emby shows via the Emby API.
Shows with all seasons fully aired are tagged "Complete";
shows with any unaired or future seasons are tagged "Incomplete".
Re-running updates tags as shows progress.
"""
from __future__ import annotations

import sys
from collections import defaultdict
from datetime import date, datetime

import requests

# ── Configuration ────────────────────────────────────────────────────────────
EMBY_HOST    = "http://localhost:8096"
EMBY_API_KEY = "YOUR_EMBY_API_KEY"     # Emby Dashboard → Advanced → API Keys

TVDB_API_KEY = "YOUR_TVDB_API_KEY"     # thetvdb.com → API Access → API Key

# Set to True to print what would happen without making any Emby changes
DRY_RUN = False
# ─────────────────────────────────────────────────────────────────────────────

TVDB_BASE = "https://api4.thetvdb.com/v4"
TODAY = date.today()


# ── Emby helpers ─────────────────────────────────────────────────────────────

def emby_get(path: str, **params):
    params["api_key"] = EMBY_API_KEY
    resp = requests.get(f"{EMBY_HOST}/emby{path}", params=params)
    resp.raise_for_status()
    return resp.json()


def emby_post(path: str, body: dict):
    resp = requests.post(
        f"{EMBY_HOST}/emby{path}",
        params={"api_key": EMBY_API_KEY},
        json=body,
    )
    resp.raise_for_status()


def fetch_all_seasons() -> list[dict]:
    data = emby_get(
        "/Items",
        IncludeItemTypes="Season",
        Recursive="true",
        Fields="ProviderIds",
        Limit=1000,
    )
    return data.get("Items", [])


TAG_COMPLETE   = "Complete"
TAG_INCOMPLETE = "Incomplete"


def tag_series(series_id: str, incomplete: bool) -> str:
    """Apply Complete/Incomplete tag to the series."""
    want_tag   = TAG_INCOMPLETE if incomplete else TAG_COMPLETE
    remove_tag = TAG_COMPLETE   if incomplete else TAG_INCOMPLETE

    if DRY_RUN:
        return f"DRY-RUN: would tag as {want_tag}"

    emby_post(f"/Items/{series_id}/Tags/Delete", {"Tags": [{"Name": remove_tag}]})
    emby_post(f"/Items/{series_id}/Tags/Add",    {"Tags": [{"Name": want_tag}]})
    return f"tagged {want_tag}"


# ── TVDB helpers ──────────────────────────────────────────────────────────────

def tvdb_login() -> str:
    resp = requests.post(f"{TVDB_BASE}/login", json={"apikey": TVDB_API_KEY})
    resp.raise_for_status()
    return resp.json()["data"]["token"]


def tvdb_season_finished(token: str, season_id: str) -> tuple[bool, str | None]:
    """
    Return (finished, last_episode_date_str) for a season using its TVDB season ID.
    """
    headers = {"Authorization": f"Bearer {token}"}
    resp = requests.get(f"{TVDB_BASE}/seasons/{season_id}/extended", headers=headers)
    if resp.status_code == 404:
        return False, None
    resp.raise_for_status()

    episodes = resp.json().get("data", {}).get("episodes") or []
    dated = [ep for ep in episodes if ep.get("aired")]

    if not dated:
        return False, None

    dated.sort(key=lambda ep: ep["aired"], reverse=True)
    last_ep = dated[0]
    last_date = datetime.strptime(last_ep["aired"], "%Y-%m-%d").date()

    if last_date <= TODAY:
        undated = [ep for ep in episodes if not ep.get("aired")]
        if undated:
            return False, last_ep["aired"]
        return True, last_ep["aired"]

    return False, last_ep["aired"]


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    if "YOUR_EMBY_API_KEY" in EMBY_API_KEY:
        print("Error: set EMBY_API_KEY in the script before running.")
        sys.exit(1)
    if "YOUR_TVDB_API_KEY" in TVDB_API_KEY:
        print("Error: set TVDB_API_KEY in the script before running.")
        sys.exit(1)

    print("Authenticating with TVDB…")
    try:
        token = tvdb_login()
    except requests.HTTPError as e:
        print(f"TVDB login failed: {e}")
        sys.exit(1)

    print("Fetching seasons from Emby…")
    try:
        seasons = fetch_all_seasons()
    except requests.HTTPError as e:
        print(f"Emby request failed: {e}")
        sys.exit(1)

    # Group seasons by series
    by_series: dict[str, dict] = {}  # series_id -> {name, series_id, seasons: [...]}
    for season in seasons:
        season_num   = season.get("IndexNumber")
        provider_ids = season.get("ProviderIds") or {}
        tvdb_id      = provider_ids.get("Tvdb") or provider_ids.get("tvdb")
        series_id    = season.get("SeriesId")
        series_name  = season.get("SeriesName", "?")

        if not series_id:
            continue
        if season_num == 0:
            continue  # skip specials

        if series_id not in by_series:
            by_series[series_id] = {"name": series_name, "series_id": series_id, "seasons": []}

        by_series[series_id]["seasons"].append({
            "num": season_num,
            "tvdb_id": tvdb_id,
            "item_id": season["Id"],
        })

    print(f"Found {len(by_series)} show(s)\n")
    if DRY_RUN:
        print("DRY RUN — no Emby changes will be made\n")

    for series_id, show in by_series.items():
        name = show["name"]
        any_incomplete = False
        season_notes = []

        for s in show["seasons"]:
            label = f"S{s['num']:02d}"
            if not s["tvdb_id"]:
                season_notes.append(f"{label}:no-tvdb-id")
                any_incomplete = True
                continue

            try:
                finished, last_date = tvdb_season_finished(token, s["tvdb_id"])
            except requests.HTTPError as e:
                season_notes.append(f"{label}:err")
                any_incomplete = True
                continue

            if not finished:
                any_incomplete = True
            reason = f"future:{last_date}" if last_date and last_date > str(TODAY) \
                else (last_date or "no-dates")
            season_notes.append(f"{label}:{'incomplete' if not finished else 'complete'}({reason})")

        try:
            action = tag_series(series_id, any_incomplete)
        except requests.HTTPError as e:
            print(f"  [ERR]  {name} — Emby update error: {e}")
            continue

        status = "Incomplete" if any_incomplete else "Complete"
        print(f"  [{action}] {name} — {status} | {', '.join(season_notes)}")

    print("\nDone.")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Download Sisal quote PDFs and archive timestamped snapshots on Dropbox."""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import dropbox
import requests
from dropbox.exceptions import ApiError
from dropbox.files import WriteMode

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "config" / "sources.json"
TZ = ZoneInfo("Europe/Rome")
DROPBOX_ROOT = os.getenv("DROPBOX_ROOT", "/Quote_gpt").rstrip("/")
TIMEOUT = (20, 90)
ANTEPOST_SCHEDULE = "0 12,20 * * *"
MAIN_SCHEDULE = "50 7-23 * * *"
BACKUP_SCHEDULE = "*/5 7-23 * * *"


def get_dropbox_client() -> dropbox.Dropbox:
    required = ("DROPBOX_APP_KEY", "DROPBOX_APP_SECRET", "DROPBOX_REFRESH_TOKEN")
    missing = [key for key in required if not os.getenv(key)]
    if missing:
        raise RuntimeError("Missing GitHub Actions secrets: " + ", ".join(missing))
    return dropbox.Dropbox(
        app_key=os.environ["DROPBOX_APP_KEY"],
        app_secret=os.environ["DROPBOX_APP_SECRET"],
        oauth2_refresh_token=os.environ["DROPBOX_REFRESH_TOKEN"],
        timeout=120,
    )


def ensure_folder(dbx: dropbox.Dropbox, path: str) -> None:
    try:
        dbx.files_create_folder_v2(path, autorename=False)
        print(f"Created Dropbox folder: {path}")
    except ApiError as exc:
        if exc.error.is_path() and exc.error.get_path().is_conflict():
            return
        raise


def download_pdf(session: requests.Session, name: str, url: str) -> bytes:
    response = session.get(url, timeout=TIMEOUT, headers={"User-Agent": "quote-archiver/1.0"})
    response.raise_for_status()
    data = response.content
    if not data.startswith(b"%PDF-"):
        content_type = response.headers.get("Content-Type", "unknown")
        raise ValueError(f"{name}: response is not a PDF (Content-Type: {content_type})")
    if len(data) < 512:
        raise ValueError(f"{name}: PDF response is unexpectedly small ({len(data)} bytes)")
    return data


def marker_exists(dbx: dropbox.Dropbox, marker_path: str) -> bool:
    try:
        dbx.files_get_metadata(marker_path)
        return True
    except ApiError as exc:
        if exc.error.is_path() and exc.error.get_path().is_not_found():
            return False
        raise


def main() -> int:
    with SOURCES.open(encoding="utf-8") as handle:
        all_sources = json.load(handle)

    schedule = os.getenv("GITHUB_EVENT_SCHEDULE", "")
    event_name = os.getenv("GITHUB_EVENT_NAME", "")
    now = datetime.now(TZ)
    scheduled_standard = schedule in (MAIN_SCHEDULE, BACKUP_SCHEDULE)

    if schedule == ANTEPOST_SCHEDULE:
        sources = [item for item in all_sources if item["name"] == "Antepost"]
        target = now
        marker_path = None
    elif schedule == BACKUP_SCHEDULE:
        # Backup ticks run every five minutes. Catch the :50 snapshot if the
        # primary scheduled run is delayed, including a ten-minute rollover grace.
        if now.minute >= 50:
            target = now.replace(minute=50, second=0, microsecond=0)
        elif now.minute < 10:
            previous = now - timedelta(hours=1)
            target = previous.replace(minute=50, second=0, microsecond=0)
        else:
            print("Backup check: outside the :50 recovery window; nothing to do.")
            return 0
        if not (7 <= target.hour <= 23) or target.date() != now.date():
            print("Backup check: outside the configured daily archive hours; nothing to do.")
            return 0
        sources = [item for item in all_sources if item["name"] != "Antepost"]
        marker_path = f"{DROPBOX_ROOT}/{now:%Y-%m-%d}/.standard_{target:%Y%m%d_%H}.done"
    elif schedule == MAIN_SCHEDULE:
        target = now.replace(minute=50, second=0, microsecond=0)
        sources = [item for item in all_sources if item["name"] != "Antepost"]
        marker_path = f"{DROPBOX_ROOT}/{now:%Y-%m-%d}/.standard_{target:%Y%m%d_%H}.done"
    elif event_name == "workflow_dispatch":
        # Manual run deliberately archives all nine PDFs.
        target = now
        sources = all_sources
        marker_path = None
    else:
        print(f"Unrecognized scheduled event ({schedule!r}); safely skipping.")
        return 0

    if not sources:
        raise RuntimeError("No matching PDF sources found for this run.")

    day_folder = f"{DROPBOX_ROOT}/{now:%Y-%m-%d}"
    stamp = now.strftime("%Y%m%d_%H%M%S")
    dbx = get_dropbox_client()
    ensure_folder(dbx, DROPBOX_ROOT)
    ensure_folder(dbx, day_folder)

    if marker_path and marker_exists(dbx, marker_path):
        print(f"Archive slot already completed ({marker_path}); skipping duplicate run.")
        return 0

    failures = []
    uploaded = 0
    with requests.Session() as session:
        for item in sources:
            name, url = item["name"], item["url"]
            try:
                content = download_pdf(session, name, url)
                destination = f"{day_folder}/{name}_{stamp}.pdf"
                dbx.files_upload(content, destination, mode=WriteMode.add, autorename=False, mute=True)
                uploaded += 1
                print(f"Uploaded {name}: {len(content)} bytes -> {destination}")
            except Exception as exc:
                failures.append((name, str(exc)))
                print(f"ERROR {name}: {exc}", file=sys.stderr)

    print(f"Finished: {uploaded}/{len(sources)} PDFs uploaded.")
    if failures:
        for name, error in failures:
            print(f"FAILED: {name}: {error}", file=sys.stderr)
        return 1

    if marker_path:
        dbx.files_upload(b"completed\n", marker_path, mode=WriteMode.add, autorename=False, mute=True)
        print(f"Marked archive slot complete: {marker_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Download Sisal quote/result PDFs and archive timestamped snapshots on Dropbox."""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlparse
from zoneinfo import ZoneInfo

import dropbox
import requests
from dropbox.exceptions import ApiError
from dropbox.files import WriteMode

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "config" / "sources.json"
TZ = ZoneInfo("Europe/Rome")
DROPBOX_ROOT = os.getenv("DROPBOX_ROOT", "/Quote_gpt").rstrip("/")
TIMEOUT = (20, 180)
DOWNLOAD_ATTEMPTS = 3
ANTEPOST_SCHEDULE = "0 12,20 * * *"
RESULTS_SCHEDULE = "0 9 * * *"
MAIN_SCHEDULE = "50 7-23 * * *"
BACKUP_SCHEDULE = "*/5 7-23 * * *"
RESULTS_PAGE = "https://media.sportsdatapublishing.com/sisal/area-download/?id=9618626&h=utAnmoqMlz3shktrHy7UfO9JxdyN6fvA3_tl8-fsb-k&s=RISULTATI"


class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() in ("a", "iframe", "embed", "source"):
            href = dict(attrs).get("href") or dict(attrs).get("src")
            if href:
                self.links.append(href)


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


def configure_browser_session(session: requests.Session) -> None:
    """Use ordinary browser navigation headers for Sisal's public PDF endpoints."""
    session.headers.update({
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/pdf,*/*;q=0.8",
        "Accept-Language": "it-IT,it;q=0.9,en-US;q=0.8,en;q=0.7",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
        "Upgrade-Insecure-Requests": "1",
    })


def download_pdf(session: requests.Session, name: str, url: str) -> bytes:
    parsed_url = urlparse(url)
    request_headers = {
        "Referer": (
            "https://landing.sisal.it/volantini/Scommesse_Sport/Quote/"
            if parsed_url.netloc.lower() == "landing.sisal.it"
            else RESULTS_PAGE
        ),
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "same-origin",
    }
    last_error = None
    for attempt in range(1, DOWNLOAD_ATTEMPTS + 1):
        try:
            response = session.get(
                url,
                timeout=TIMEOUT,
                headers=request_headers,
                allow_redirects=True,
            )
            response.raise_for_status()
            print(
                f"HTTP {response.status_code} {name}: final_url={response.url} "
                f"content_type={response.headers.get('Content-Type', 'unknown')}"
            )
            data = response.content
            if not data.startswith(b"%PDF-"):
                content_type = response.headers.get("Content-Type", "unknown")
                raise ValueError(f"{name}: response is not a PDF (Content-Type: {content_type})")
            if len(data) < 512:
                raise ValueError(f"{name}: PDF response is unexpectedly small ({len(data)} bytes)")
            return data
        except requests.RequestException as exc:
            last_error = exc
            if attempt == DOWNLOAD_ATTEMPTS:
                break
            wait_seconds = 5 * attempt
            print(
                f"RETRY {name}: attempt {attempt}/{DOWNLOAD_ATTEMPTS} failed: {exc}; "
                f"retrying in {wait_seconds}s",
                file=sys.stderr,
            )
            import time
            time.sleep(wait_seconds)
    raise last_error


def discover_results_pdfs(session: requests.Session) -> list[dict[str, str]]:
    response = session.get(
        RESULTS_PAGE,
        timeout=TIMEOUT,
        headers={
            "Referer": "https://www.sisal.it/",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "cross-site",
        },
        allow_redirects=True,
    )
    response.raise_for_status()
    parser = LinkParser()
    parser.feed(response.text)
    # Also inspect literal URLs embedded in page scripts/data attributes.
    candidates = list(parser.links)
    candidates.extend(re.findall(r"""(?:https?:)?//[^\s"'<>]+|(?:/|\.?\./)[^\s"'<>]+""", response.text))
    found: dict[str, str] = {}
    for raw in candidates:
        url = urljoin(response.url, raw.replace("&amp;", "&"))
        parsed = urlparse(url)
        if parsed.netloc.lower() != "media.sportsdatapublishing.com" or not parsed.path.rstrip("/").endswith("/sisal/download"):
            continue
        item = parse_qs(parsed.query).get("I", [""])[0].strip().upper()
        if item == "RISULTATI_CALCIO":
            found["Risultati_Calcio"] = url
        elif item in ("RISULTATI_ALTRI SPORT", "RISULTATI_ALTRI+SPORT"):
            found["Risultati_Altri_Sport"] = url
    missing = {"Risultati_Calcio", "Risultati_Altri_Sport"} - set(found)
    if missing:
        raise RuntimeError(
            "Non sono riuscito a individuare nella pagina Risultati entrambi i PDF richiesti. "
            f"Mancano: {', '.join(sorted(missing))}. Verificare se Sisal ha cambiato la pagina."
        )
    return [{"name": name, "url": found[name]} for name in ("Risultati_Calcio", "Risultati_Altri_Sport")]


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
    marker_path = None

    if event_name == "push":
        # Temporary one-file connectivity test for the user-supplied TOP PDF URL.
        sources = [{
            "name": "Calcio_Ris_Esatto_TOP",
            "url": "https://landing.sisal.it/volantini/Scommesse_Sport/Quote/calcio%20ris.esatto%20per%20manifestazione%20TOP.pdf",
        }]
    elif schedule == RESULTS_SCHEDULE:
        with requests.Session() as session:
            configure_browser_session(session)
            sources = discover_results_pdfs(session)
    elif schedule == ANTEPOST_SCHEDULE:
        sources = [item for item in all_sources if item["name"] == "Antepost"]
        # Keep the marker tied to the intended noon/evening slot even if GitHub starts late.
        slot_hour = 12 if now.hour < 20 else 20
        marker_path = f"{DROPBOX_ROOT}/{now:%Y-%m-%d}/.antepost_{now:%Y%m%d}_{slot_hour:02d}.done"
    elif schedule == BACKUP_SCHEDULE:
        # Recover Antepost for up to 30 minutes after its scheduled noon/evening slot.
        if now.hour in (12, 20) and now.minute <= 30:
            sources = [item for item in all_sources if item["name"] == "Antepost"]
            slot_hour = now.hour
            marker_path = f"{DROPBOX_ROOT}/{now:%Y-%m-%d}/.antepost_{now:%Y%m%d}_{slot_hour:02d}.done"
        elif now.minute >= 50:
            target = now.replace(minute=50, second=0, microsecond=0)
        elif now.minute < 10:
            previous = now - timedelta(hours=1)
            target = previous.replace(minute=50, second=0, microsecond=0)
        else:
            print("Backup check: outside the standard/Antepost recovery windows; nothing to do.")
            return 0
        if "sources" not in locals():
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
        sources = all_sources
        with requests.Session() as session:
            configure_browser_session(session)
            sources += discover_results_pdfs(session)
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
        configure_browser_session(session)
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
        dbx.files_upload(b"completed\\n", marker_path, mode=WriteMode.add, autorename=False, mute=True)
        print(f"Marked archive slot complete: {marker_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

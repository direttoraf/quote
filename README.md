# Sisal Quote PDF Archiver

Downloads the eight standard Sisal quote PDFs every hour and archives each snapshot in Dropbox. The separate Antepost PDF is archived twice daily.

## Dropbox layout

```text
/quote_gpt/
  YYYY-MM-DD/
    Altri_sport_YYYYMMDD_HHMMSS.pdf
    ...
    Antepost_YYYYMMDD_HHMMSS.pdf
```

Times in filenames and folder dates use the `Europe/Rome` timezone. Each acquisition creates a timestamped snapshot; previous files are never overwritten.

## Configure Dropbox credentials

This workflow uses a Dropbox API app with **Full Dropbox** access and an OAuth refresh token. Add these repository Actions secrets under **Settings → Secrets and variables → Actions → New repository secret**:

- `DROPBOX_APP_KEY`
- `DROPBOX_APP_SECRET`
- `DROPBOX_REFRESH_TOKEN`

The Dropbox app needs the `files.content.write` and `files.metadata.read` scopes. The OAuth authorization must be granted to the Dropbox account containing `/quote_gpt`.

The configured destination is `/quote_gpt`, matching the Dropbox folder path.

## Schedule

- Eight standard PDFs: daily at minute 50 of every hour from 07:50 through 23:50 (Europe/Rome).
- Risultati Calcio and Risultati Altri Sport: daily at 09:00 (Europe/Rome). Their current download URLs are rediscovered from the Sisal results landing page at each run, rather than stored permanently.\n- Antepost only: daily at 12:00 and 20:00 (Europe/Rome).
- Recovery checks: every five minutes between 07:00 and 23:59. They act only in a short window around each :50 slot, retry a missed standard archive, and use a Dropbox completion marker to avoid duplicate hourly snapshots.
- Manual run: downloads all nine configured quote PDFs and also discovers and downloads the two current results PDFs.

GitHub scheduled workflows can still be delayed or skipped by platform load. The recovery checks improve resilience but cannot guarantee exact-minute execution or recover from a prolonged GitHub outage. The script records failures in the Actions log and fails the run if any requested PDF cannot be downloaded or uploaded.

## Sources

The nine source URLs are maintained in `config/sources.json`.

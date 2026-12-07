# Sisal Quote PDF Archiver

Downloads the eight official Sisal quote PDFs every hour and archives each snapshot in Dropbox.

## Dropbox layout

```text
/quote_gpt/
  YYYY-MM-DD/
    Altri_sport_YYYYMMDD_HHMMSS.pdf
    Basket_Giorno_YYYYMMDD_HHMMSS.pdf
    ...
```

Times in filenames and folder dates use the `Europe/Rome` timezone. Each run creates a new timestamped snapshot; previous files are never overwritten.

## Configure Dropbox credentials

This workflow uses a Dropbox API app with **Full Dropbox** access and an OAuth refresh token. Add these three repository Actions secrets under **Settings → Secrets and variables → Actions → New repository secret**:

- `DROPBOX_APP_KEY`
- `DROPBOX_APP_SECRET`
- `DROPBOX_REFRESH_TOKEN`

The Dropbox app needs the `files.content.write` and `files.metadata.read` scopes. The OAuth authorization must be granted to the Dropbox account containing `/quote_gpt`.

The configured destination is `/quote_gpt`, matching the Dropbox folder path.

## Run

GitHub Actions runs every day at minute 50 of each hour from 07:00 through 23:00 in the Europe/Rome timezone (that is, 07:50, 08:50, ..., 23:50). It can also be started manually from **Actions → Archive Sisal quote PDFs → Run workflow**.

GitHub scheduled workflows can be delayed by platform load and are not guaranteed to start at the exact minute. The script records failures in the Actions log and fails the run if any of the eight PDFs cannot be downloaded or uploaded.

## Sources

The eight source URLs are maintained in `config/sources.json`.

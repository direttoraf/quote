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

Times in filenames and folder dates use the `Europe/Rome` timezone. Each run creates a new timestamped snapshot; previous files are never overwritten.

## Configure Dropbox credentials

This workflow uses a Dropbox API app with **Full Dropbox** access and an OAuth refresh token. Add these three repository Actions secrets under **Settings → Secrets and variables → Actions → New repository secret**:

- `DROPBOX_APP_KEY`
- `DROPBOX_APP_SECRET`
- `DROPBOX_REFRESH_TOKEN`

The Dropbox app needs the `files.content.write` and `files.metadata.read` scopes. The OAuth authorization must be granted to the Dropbox account containing `/quote_gpt`.

The configured destination is `/quote_gpt`, matching the Dropbox folder path.

## Run

- The eight standard PDFs are downloaded every day at minute 50 of each hour from 07:50 through 23:50 (Europe/Rome).
- The Antepost PDF is downloaded separately every day at 12:00 and 20:00 (Europe/Rome).
- A manual run downloads all nine PDFs.

GitHub scheduled workflows can be delayed by platform load and are not guaranteed to start at the exact minute. The script records failures in the Actions log and fails the run if any requested PDF cannot be downloaded or uploaded.

## Sources

The nine source URLs are maintained in `config/sources.json`.

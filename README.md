# Sisal Quote PDF Archiver

Downloads the eight official Sisal quote PDFs every hour and archives each snapshot in Dropbox.

## Dropbox layout

```text
/Quote_gpt/
  YYYY-MM-DD/
    Altri_sport_YYYYMMDD_HHMMSS.pdf
    Basket_Giorno_YYYYMMDD_HHMMSS.pdf
    ...
```

Times in filenames and folder dates use the `Europe/Rome` timezone. Each run creates a new timestamped snapshot; previous files are never overwritten.

## Configure Dropbox credentials

This workflow uses a Dropbox API app with **Full Dropbox** or appropriately scoped access and an OAuth refresh token. Add these three repository Actions secrets under **Settings → Secrets and variables → Actions → New repository secret**:

- `DROPBOX_APP_KEY`
- `DROPBOX_APP_SECRET`
- `DROPBOX_REFRESH_TOKEN`

The Dropbox app needs at least `files.content.write` and `files.content.read` (and `files.metadata.read` if required by the app configuration). Generate an OAuth refresh token for the app and authorize it for the Dropbox account containing `/Quote_gpt`.

The configured root is `/Quote_gpt`. Change `DROPBOX_ROOT` in the workflow if your destination folder is elsewhere. The shared link supplied for the destination resolves to the Dropbox folder named **Quote_gpt**.

## Run

GitHub Actions runs at minute 7 of every UTC hour and can also be started manually from **Actions → Archive Sisal quote PDFs → Run workflow**.

GitHub scheduled workflows use UTC and can be delayed by platform load. They are not guaranteed to start at an exact minute. The script records failures in the Actions log and fails the run if any of the eight PDFs cannot be downloaded or uploaded.

## Sources

The eight source URLs are maintained in `config/sources.json`.

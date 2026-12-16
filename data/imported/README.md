# data/imported – your own files (Import new data, decision D-060)

Files imported from the app ("Your own file" on Start a check) are saved here, unchanged, as
`<name>_<YYYYMMDD-HHMMSS>.csv`, each with a `.meta.json` description (SHA-256 fingerprint, number of
rows, columns, original file name, who imported it and when). Nothing here is ever overwritten.

This folder is ignored by git (only this README is kept), so your files are not shared by accident.
Settings (allowed file types, size limits, required columns): `config/import_settings_v1.1.yaml`
(v1.0 kept). Since V2 the files downloaded from the BIS data portal (WS_TC, WS_CREDIT_GAP, as .zip or
.csv, one or several at once) are accepted: they are converted to the AEGIS 7-column table with the
active profile and saved here as `bis_<datasets>_<YYYYMMDD-HHMMSS>.csv`; the uploaded originals are
not kept (their names and SHA-256 are in the .meta.json).

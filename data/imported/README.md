# data/imported – your own files (Import new data, decision D-060)

Files imported from the app ("Your own file" on Start a check) are saved here, unchanged, as
`<name>_<YYYYMMDD-HHMMSS>.csv`, each with a `.meta.json` description (SHA-256 fingerprint, number of
rows, columns, original file name, who imported it and when). Nothing here is ever overwritten.

This folder is ignored by git (only this README is kept), so your files are not shared by accident.
Settings (allowed file type, size limit, required columns): `config/import_settings_v1.0.yaml`.

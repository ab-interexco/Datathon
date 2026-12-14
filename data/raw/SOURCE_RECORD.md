# BIS source downloads – AEGIS (Team 6)

Step 1 of the test protocol (brief §3.2): unchanged source files. Never edit or overwrite these files.

Download date and time: 2026-12-14, about 14:05 (Paris time, UTC+01:00)
Downloaded from: BIS Data Portal bulk downloads page, https://data.bis.org/bulkdownload (CSV, flat format)

| Dataset | File | Source URL | Size (bytes) | SHA-256 | Server last-modified |
|---|---|---|---|---|---|
| Credit to the non-financial sector | WS_TC_csv_flat.zip | https://data.bis.org/static/bulk/WS_TC_csv_flat.zip | 1823953 | b63b150dda1a9d84f30b398f0bbf2c2ca2bf785e987bd69fafe8d1f741526713 | Fri, 11 Dec 2026 15:02:44 GMT |
| Credit-to-GDP gaps | WS_CREDIT_GAP_csv_flat.zip | https://data.bis.org/static/bulk/WS_CREDIT_GAP_csv_flat.zip | 255277 | 3c46cd659a72c50e208f90c92819614e6ea2b2a5218101996c5ef47ff8d415b7 | Fri, 11 Dec 2026 15:02:04 GMT |

Contents of each zip:
- WS_TC_csv_flat.zip → WS_TC_csv_flat.csv (74,916,212 bytes unzipped)
- WS_CREDIT_GAP_csv_flat.zip → WS_CREDIT_GAP_csv_flat.csv (6,576,955 bytes unzipped)

How to check a file has not changed: compute its SHA-256 and compare with the table.
- Windows PowerShell: Get-FileHash .\WS_TC_csv_flat.zip -Algorithm SHA256
- Python: hashlib.sha256(open(path,'rb').read()).hexdigest()

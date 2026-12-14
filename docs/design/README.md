# CHOSEN DESIGN: the D_*.dc.html files (screens of option A + look of option B: white, black, red, Manrope titles). Build these.

# AEGIS – approved screen design (from Claude Design, 14 Dec 2026)

Live canvas: https://claude.ai/artifact/CKUSzN3Cfg8JQiGGP1kntb

The canvas has 3 options (A Calm navy, B Step by step, C Control room); the team picks ONE. A has all five screens; B and C show Home and Alerts and must be extended in the same style if chosen.

The A files are the visual reference for the React rebuild. Open them in a browser to see layout, colours, words and spacing (they need the canvas runtime for the interactive parts, so read the markup if a part does not render). Copy the look and the words, not the markup: the real app is React.

| File | Screen | Route in the React app |
|---|---|---|
| Main.dc.html | 1 · Start a check (home) | / |
| Alerts.dc.html | 2 · Things to check (list + detail panel) | /alerts and /alerts/:alertId |
| Review.dc.html | 3 · You decide (4 choice cards + required fields) | /decide/:alertId |
| Proof.dc.html | 4 · Proof folder (completion, what's inside, check files, run again) | /proof |
| Practice.dc.html | 5 · Practice results (hidden mistakes found) | /practice |

Screens not drawn yet, to build in the same style: All past checks (/checks), Reviewer timing test (/timing-test), Trends over time (/trends), Settings & changes (/settings).

| B_Home.dc.html / B_Alerts.dc.html | Option B · Step by step | same routes |
| C_Home.dc.html / C_Alerts.dc.html | Option C · Control room | same routes |

The Société Générale logo is at web/public/logos/sg-logo.png (provided by the team). In the design files it appears as /_blob/... (canvas storage): use the local file in the app.

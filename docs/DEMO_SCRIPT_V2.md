# AEGIS V2 – Presentation script (about 10 minutes)

Owner: tech-writer · 15 December 2026 · Branch `v2` · Decisions [D-074 … D-080](DECISIONS.md) · Deployment: [DEPLOY_V2.md](DEPLOY_V2.md)

**Three messages to repeat:**
1. *An alert is a possible issue, never a confirmed error. AEGIS flags and records; a person decides.*
2. *The model opinion is experimental and for information only. It changes no score, no importance and no evaluation.*
3. *Sign-in by email is identification, not proof of identity. That is a known risk, accepted for this demo.*

**Words.** Say the simple word and the official one the first time, for example "the proof folder – the evidence pack". Full list: [GLOSSARY.md](GLOSSARY.md).

**Team roles.** **Driver** (mouse), **Narrator** (talks), **Backup** (second laptop with the local app and screenshots, watches the time).

---

## 0. Before the presentation (30 minutes before)

| Check | How |
|---|---|
| Site up | Open `https://<your-domain>/api/health`. It must answer `{"ok": true, ...}` |
| Model service up | Sign in as `admin@societe-generale.fr` → **Settings → Model service → Check connection** → **Reachable** |
| Accounts ready | In **Settings → Access management** these exist and are active: `analyst.demo@societe-generale.fr` (analyst **and** approver, so the four-eyes refusal shows on its own request), `approver.demo@societe-generale.fr` (approver), `viewer.demo@societe-generale.fr` (viewer). `reviewer.demo@societe-generale.fr` must **not** exist yet: you add it live. If a rehearsal created it, use another address, e.g. `reviewer.live@societe-generale.fr` |
| Demo check ready | As `analyst.demo`, start a check of **Original data** on the server. Note its run ID. Use this check for the live decision and the proof folder, so the official runs stay as they are. Alert IDs do not depend on the check, so it has the same 65 alerts as the official reference run |
| Strong alert ready | In that check, find **`AN03-FR-RATIO-2020Q2-M2`** (France, credit-to-GDP ratio, 2020-Q2, Check first). This is the COVID quarter: GDP fell, so the ratio jumped ([REFERENCE_RUN_NOTES.md](REFERENCE_RUN_NOTES.md)). Second choice: **`AN07-FR-CREDIT-2016Q1-M1`**, rank 1 of the official practice run `RUN-20261215-145950-test-4bf3` |
| Four-eyes ready | On the server (settings changes are allowed online since D-080), sign in as `analyst.demo@societe-generale.fr` and **Ask for a change** on **Settings & changes**, for example the M2 limit `detection.robust_z.threshold` from 3.5 to 4 with the reason "Demo of the four-eyes rule". Wait until its safety test (non-regression) is done: it then shows **Waiting for approval**. Do not approve it before the demo. After the demo, roll back to profile v1.1 (approver) if it was approved. Fallback: the same on the team PC (local app) |
| Browser | Window at least 1280 px, zoom 110–125 %, language **EN**, signed out. Second browser window (private window) for the second person |
| Backup laptop | `run_app.bat` running on the team PC (v2 local app). A **v1** copy in a separate folder (`git worktree add ..\Datathon-v1 v1`, then `run_app.bat` there) for the worst case. Folder [screenshots/react/v2/](screenshots/react/v2/) open |

---

## 1. The 10 minutes, minute by minute

| Time | Screen | Do | Say (short) |
|---|---|---|---|
| **0:00 – 1:00** | Title slide, or the sign-in page | – | "Every quarter, teams check data like the BIS credit series by hand. They miss things, and they cannot prove afterwards what they checked. AEGIS flags unusual values, explains each one in at most 80 words, lets a person decide, and keeps a proof folder for every check." |
| **1:00 – 2:30** | v1 recap: **Proof folder** of the official reference run `RUN-20261215-145947-reference-0bb2`, then **Practice results** of `RUN-20261215-145950-test-4bf3` | Show "Complete 100 %", **Check nothing was changed** → intact. Show "Hidden mistakes found 11 of 11" | "This is version 1, our submission. On the practice data we hid 11 mistakes, locked the answers, then compared: AEGIS found all 11. Of its 85 alerts, 25 pointed at a hidden mistake. Most others are real events such as COVID, so they are possible issues for a person, not errors. Every check has a proof folder with fingerprints, and running it again gives identical alerts." Evidence: [evaluation.md](../runs/RUN-20261215-145950-test-4bf3/evaluation.md), [replay file](../runs/RUN-20261215-145947-reference-0bb2/replay_RUN-20261215-150002-reference-6b69.json) |
| **2:30 – 3:30** | **Settings → Access management** (signed in as `admin@societe-generale.fr`) | **Add a person**: `reviewer.demo@societe-generale.fr`, role **Reviewer** → **Add this person**. Point at the message "… can now sign in to AEGIS by typing this email address." Point at the list: superadmin locked, last sign-in, "Added … by …" | "V2 adds accounts. Only the superadmin, or an admin, adds people, and only `@societe-generale.fr` addresses. Each person gets roles: viewer, reviewer, analyst, approver, admin. Nobody is deleted, only deactivated, and every change is logged." Screenshot: [v2_access_management_1280](screenshots/react/v2/v2_access_management_1280.png) |
| **3:30 – 4:00** | Sign-in page (private window) | Type `reviewer.demo@societe-generale.fr` → **Continue** | "The reviewer signs in with only their email. No password. Be clear: this is identification, not proof of identity. Anyone who types an allowed email gets in as that person. We accepted that for the demo. Production needs the company sign-on." Screenshot: [v2_signin_1280](screenshots/react/v2/v2_signin_1280.png) |
| **4:00 – 6:00** | **Things to check** → alert `AN03-FR-RATIO-2020Q2-M2` → panel **Experimental model opinion – for information only** | Click **Ask the models**. Read the plausibility answer (Plausible / Doubtful / Implausible) and its percentage. Read the top 3 controls and their percentages. If it shows "The model is unsure: no control stands out for this alert", say so. Open **What was sent** | "The team's own model service gives an opinion. One XGBoost model says whether this movement is plausible. A language model, XLM-RoBERTa, sorts the alert text over 31 controls. It runs on our own server, called only when I click. Here is exactly what was sent: public BIS numbers and the AEGIS alert text, nothing else. It is experimental: the training data is still being documented, so it changes nothing. On a real alert this morning the control sorter was only 19 % sure, and the screen says so." Measured on 15 December: plausibility 77 ms, controls 185 ms. Screenshot: [v2_opinion_answer_1280](screenshots/react/v2/v2_opinion_answer_1280.png) |
| **6:00 – 6:45** | **You decide** on the same alert | Choose **Normal movement** (Expected movement), reason: "COVID quarter: GDP fell, so credit-to-GDP rose; BIS data as published." → **Save my decision** | "The person decides, not the model. The decision is saved with the reviewer's email, which comes from the sign-in." |
| **6:45 – 7:15** | **Start a check** (Home) → card **Your last check** | Click **Ask the models** in the volume part | "A second model looks at the amount of data received: Stable, Drifting or Broken. Same rule: information only." Measured: 15 ms. Screenshot: [v2_quality_opinion_1280](screenshots/react/v2/v2_quality_opinion_1280.png) |
| **7:15 – 7:45** | Sign out, sign in as `viewer.demo@societe-generale.fr` → **You decide** | Show the greyed-out form and the button text | "A viewer can read everything but cannot act. The server refuses too, not only the screen: 'Your role does not allow you to …'." Screenshot: [v2_decide_viewer_390](screenshots/react/v2/v2_decide_viewer_390.png) |
| **7:45 – 9:00** | Sign in again as the reviewer → **You decide** → **Close the review and update the proof folder** → **Proof folder** | Close the review. On Proof folder, open "For auditors" → files: point at **`model_opinions.jsonl`** with its fingerprint. Click **Check nothing was changed** → intact | "Every model call is in the proof folder: the exact values sent, the raw answer, the model versions, who asked and when. The log is append-only, so lines are only ever added. Verify says nothing was changed." Field list: [EVIDENCE_FIELDS.md](EVIDENCE_FIELDS.md) |
| **9:00 – 9:45** | **Settings & changes** → change log (on the server) | As `analyst.demo` (the requester, who also holds the approver role): the **Approve** button is disabled, with "You asked for this change, so another approver must decide on it (four-eyes rule)." Sign out, sign in as `approver.demo` → **Approve** → **Approve and put in use** → "Change approved: version … is now active." | "Settings now need two people: the one who asks cannot approve, and the server refuses it, not only the screen. Every approval is logged in the change log." |
| **9:45 – 10:00** | Any screen | – | "V2: our own models as an experimental second opinion, real accounts and roles, true four-eyes approval, running on our own server. An alert is still a possible issue, and a person still decides." |

---

## 2. Backup plan

| Problem | What to do | What to say |
|---|---|---|
| The model service does not answer (the card shows "The model service could not be reached …" or "took too long") | Show the message, then [v2_opinion_answer_1280](screenshots/react/v2/v2_opinion_answer_1280.png) and the error screen [v2_opinion_error_1280](screenshots/react/v2/v2_opinion_error_1280.png). Carry on with the decision: nothing depends on the model | "This is the design: if the model is down, AEGIS works the same. The opinion is extra information, and the failed call is logged." |
| The VPS or the site is down | Switch to the **team PC**: `run_app.bat`, <http://localhost:8501>. The v2 local app has the same accounts and screens. It calls the model service at its public address if that is up | "Same app, running on the laptop." |
| Model service and VPS both down | Team PC, local v2 app without the model part, then the screenshots in [screenshots/react/v2/](screenshots/react/v2/) for the model screens | – |
| The v2 local app fails | The **v1** copy (`..\Datathon-v1`, `run_app.bat`): sign in with any email, show the proof folder, Verify, Practice results 11/11. Then the v2 screenshots | "Version 1 is our submission. V2 adds accounts and the model opinion; here are the screens." |
| Sign-in refused ("This email has no access to AEGIS") | Check the spelling. As admin, add the person again in Access management, or reactivate them | – |
| "Too many sign-in attempts from this connection" | Wait the minutes shown, or use the other prepared account | – |
| Time is short | Skip the volume opinion (6:45) and the viewer (7:15) | – |

---

## 3. Likely jury questions

| Question | Short answer |
|---|---|
| What data were the models trained on? | It is **being documented**. Until it is, we label the models experimental and they change nothing. One rule is fixed: no model may be trained on the answer key of our practice test, or the evaluation would be unfair ([DECISIONS.md](DECISIONS.md) D-072, D-074). |
| Why "experimental"? | Three reasons. The training data is not yet documented. The models were not validated on AEGIS's own data. And on a real alert the control sorter was only 19 % sure. So the opinion is shown and logged, never used for scores, importance, alert IDs or the 11/11 result. |
| Does the model opinion change the results? | No. Scores, importance, alert IDs, replay and the evaluation never read it. A test checks this: `tests/test_model_service.py::test_opinions_change_nothing_and_log_is_append_only`. |
| What exactly is sent to the models? | For one alert: seven numbers computed by AEGIS (credit and ratio changes, implied GDP change, two robust z-scores, two gaps to the peer countries) and the AEGIS alert summary. For the volume: four numbers about rows, missing values, duplicates and drift. All public BIS data. The screen shows it under "What was sent" ([API.md](API.md) §14). |
| Where is the data? | On the team's own OVH server in France. The app and the model service run there, side by side. No external AI provider: the Anthropic assistant of v1 was removed in V2 (D-075). |
| Why no passwords? | It was the user's decision for this demo (D-078). Only people an admin added can sign in, and accounts can be deactivated at once. But it is identification, not proof of identity: anyone who types an allowed email gets in. Production needs the company single sign-on. That is on the roadmap. |
| What does an alert mean? | A possible issue that a person should look at. It is never a confirmed error. Most alerts on the original data are real events such as COVID in 2020 or inflation in 2021–23. |
| How do you know the 11/11 is fair? | The mistakes were hidden by a script with a fixed seed. Their positions were sealed. The answers were locked (frozen) before the comparison, and the thresholds were set on the original data only. |
| What is four-eyes? | Two different people: one asks for a settings change, another approves it. AEGIS refuses an approval by the person who asked. |
| What happens if the model service is down? | AEGIS works the same. The card shows a plain message and the failed call is logged. |
| Can someone change the proof afterwards? | They can change a file, but Verify will show it: each file has a SHA-256 fingerprint in the manifest. The logs are append-only. Fingerprints detect changes; they do not prevent them. |
| What does it cost to run? | One VPS that the team already runs for the model service. No paid AI API. |

---

## 4. After the presentation

- Deactivate the demo accounts in **Access management** (nobody is deleted; the log keeps the history).
- Back up the volumes ([DEPLOY_V2.md](DEPLOY_V2.md) §11).
- Do not present timing results as measured savings. The real reviewer-time test with humans is still to do ([REVIEWER_TIME_TEST.md](REVIEWER_TIME_TEST.md)).

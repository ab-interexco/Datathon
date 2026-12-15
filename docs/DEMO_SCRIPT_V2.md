# AEGIS V2 – Presentation script (about 10 minutes)

Owner: tech-writer · 15 December 2026 · Branch `v2` · Decisions [D-074 … D-080](DECISIONS.md) · Hosting: Render free + Neon free, Frankfurt (D-082, D-083), live at <https://aegis-v2-vys8.onrender.com> · Cost and risks: [SCALABILITY_FINANCE_RISKS.md](SCALABILITY_FINANCE_RISKS.md)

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
| Site up (wake it early) | Open <https://aegis-v2-vys8.onrender.com/api/health> **at least 5 minutes before**. The free plan sleeps after 15 minutes without visits, and the first visit takes about 1 minute. It must answer `{"ok": true, ...}`. Keep a tab open and click in it every 10 minutes until you start |
| Model service up | Sign in as `admin@societe-generale.fr` → **Settings → Model service → Check connection** → **Reachable** |
| Accounts ready | In **Settings → Access management** these exist and are active: `analyst.demo@societe-generale.fr` (analyst **and** approver, so the four-eyes refusal shows on its own request), `approver.demo@societe-generale.fr` (approver), `viewer.demo@societe-generale.fr` (viewer). `reviewer.demo@societe-generale.fr` must **not** exist yet: you add it live. If a rehearsal created it, use another address, e.g. `reviewer.live@societe-generale.fr` |
| Demo check ready | As `analyst.demo`, start a check of **Practice data** on the server. Note its run ID. Use this check for the model opinion, the live decision and the proof folder, so the official runs stay as they are. Alert IDs do not depend on the check, so it has the same 85 alerts as the official practice run `RUN-20261215-145950-test-4bf3` |
| Strong alert ready | In that check, find **`AN07-FR-CREDIT-2016Q1-M1`**: "France · Credit · 2016-Q1, credit and ratio don't match", rank 1 of the official practice run. **Tested live against the real model service on 15 December:** plausibility **Implausible 99.6 %**; controls **DT-01 27.8 %**, DT-04 17.1 %, DT-03 10.4 %, with "The model is unsure". Panel footer: "Models: plausibility XGBoost (F1 0.90) · controls XLM-RoBERTa (accuracy 93.2 %) · trained 15 Dec 2026". Ask it once in rehearsal; the live answer should be the same unless the models change. Second choice: `AN03-FR-RATIO-2020Q2-M2` (France ratio, COVID quarter 2020-Q2, a genuine movement; [REFERENCE_RUN_NOTES.md](REFERENCE_RUN_NOTES.md)) |
| Four-eyes ready | On the server (settings changes are allowed online since D-080), sign in as `analyst.demo@societe-generale.fr` and **Ask for a change** on **Settings & changes**, for example the M2 limit `detection.robust_z.threshold` from 3.5 to 4 with the reason "Demo of the four-eyes rule". Wait until its safety test (non-regression) is done: it then shows **Waiting for approval**. Do not approve it before the demo. After the demo, roll back to profile v1.1 (approver) if it was approved. Fallback: the same on the team PC (local app) |
| Browser | Window at least 1280 px, zoom 110–125 %, language **EN**, signed out. Second browser window (private window) for the second person |
| Backup laptop | `run_app.bat` running on the team PC (v2 local app). A **v1** copy in a separate folder (`git worktree add ..\Datathon-v1 v1`, then `run_app.bat` there) for the worst case. Folder [screenshots/react/v2/](screenshots/react/v2/) open |

---

## 1. The 10 minutes, minute by minute

| Time | Screen | Do | Say (short) |
|---|---|---|---|
| **0:00 – 1:00** | Title slide, or the sign-in page | – | "Every quarter, teams check data like the BIS credit series largely by hand. Things can be missed, and it is hard to prove afterwards what was checked. AEGIS flags unusual values, explains each one in at most 80 words, lets a person decide, and keeps a proof folder for every check." |
| **1:00 – 2:30** | v1 recap: **Proof folder** of the official reference run `RUN-20261215-145947-reference-0bb2`, then **Practice results** of `RUN-20261215-145950-test-4bf3` | Show "Complete 100 %", **Check nothing was changed** → intact. Show "Hidden mistakes found 11 of 11" | "This is version 1, our submission. On the practice data we hid 11 mistakes, locked the answers, then compared: AEGIS found all 11. Of its 85 alerts, 25 pointed at a hidden mistake. Most others are real events such as COVID, so they are possible issues for a person, not errors. Every check has a proof folder with fingerprints, and running it again gives identical alerts." Evidence: [evaluation.md](../runs/RUN-20261215-145950-test-4bf3/evaluation.md), [replay file](../runs/RUN-20261215-145947-reference-0bb2/replay_RUN-20261215-150002-reference-6b69.json) |
| **2:30 – 3:30** | **Settings → Access management** (signed in as `admin@societe-generale.fr`) | **Add a person**: `reviewer.demo@societe-generale.fr`, role **Reviewer** → **Add this person**. Point at the message "… can now sign in to AEGIS by typing this email address." Point at the list: superadmin locked, last sign-in, "Added … by …" | "V2 adds accounts. Only the superadmin, or an admin, adds people, and only `@societe-generale.fr` addresses. Each person gets roles: viewer, reviewer, analyst, approver, admin. An admin can deactivate someone, or delete them; either way the record of who did what is kept, and every change is logged." Screenshot: [v2_access_management_1280](screenshots/react/v2/v2_access_management_1280.png) |
| **3:30 – 4:00** | Sign-in page (private window) | Type `reviewer.demo@societe-generale.fr` → **Continue** | "The reviewer signs in with only their email. No password. Be clear: this is identification, not proof of identity. Anyone who types an allowed email gets in as that person. We accepted that for the demo. Production needs the company sign-on." Screenshot: [v2_signin_1280](screenshots/react/v2/v2_signin_1280.png) |
| **4:00 – 6:00** | **Things to check** → alert `AN07-FR-CREDIT-2016Q1-M1` → panel **Experimental model opinion – for information only** | Click **Ask the models**. Read the plausibility answer and its percentage (tested: **Implausible 99.6 %**). Read the top 3 controls (tested: DT-01 27.8 %, DT-04 17.1 %, DT-03 10.4 %) and the line **"The model is unsure: no control stands out for this alert"**. Point at the footer (model names, F1 0.90, accuracy 93.2 %, trained 15 Dec 2026). Open **What was sent** | "AEGIS flags this quarter because French credit and the credit-to-GDP ratio don't match. Now a second opinion from the team's own model service, on our own server, called only when I click. An XGBoost model says the movement is implausible, 99.6 %. A language model, XLM-RoBERTa, sorts the alert text over 31 controls: its best match is only 27.8 %, so the screen says the model is unsure. We show that honestly. Here is exactly what was sent: public BIS numbers and the AEGIS alert text, nothing else. The scores in the footer are the model team's own validation figures, not measured on AEGIS data. The training data is still being documented, so this stays experimental and changes nothing." Screenshot: [v2_opinion_answer_1280](screenshots/react/v2/v2_opinion_answer_1280.png) |
| **6:00 – 6:45** | **You decide** on the same alert | Choose **Real problem** (Confirmed anomaly), fill the questions the form asks, reason e.g. "Credit and ratio disagree in 2016-Q1; implied GDP moves far more than plausible. Ask the data owner to check the source value." → **Save my decision** | "The person decides, not the model. The decision is saved with the reviewer's email, which comes from the sign-in. AEGIS calls this a possible issue; the reviewer confirms it." |
| **6:45 – 7:15** | **Start a check** (Home) → card **Your last check** | Click **Ask the models** in the volume part | "A second model looks at the amount of data received: Stable, Drifting or Broken. Same rule: information only." Measured: 15 ms. Screenshot: [v2_quality_opinion_1280](screenshots/react/v2/v2_quality_opinion_1280.png) |
| **7:15 – 7:45** | Sign out, sign in as `viewer.demo@societe-generale.fr` → **You decide** | Show the greyed-out form and the button text | "A viewer can read everything but cannot act. The server refuses too, not only the screen: 'Your role does not allow you to …'." Screenshot: [v2_decide_viewer_390](screenshots/react/v2/v2_decide_viewer_390.png) |
| **7:45 – 9:00** | Sign in again as the reviewer → **You decide** → **Close the review and update the proof folder** → **Proof folder** | Close the review. On Proof folder, open "For auditors" → files: point at **`model_opinions.jsonl`** with its fingerprint. Click **Check nothing was changed** → intact | "Every model call is in the proof folder: the exact values sent, the raw answer, the model versions, who asked and when. The log is append-only, so lines are only ever added. Verify says nothing was changed." Field list: [EVIDENCE_FIELDS.md](EVIDENCE_FIELDS.md) |
| **9:00 – 9:45** | **Settings & changes** → change log (on the server) | As `analyst.demo` (the requester, who also holds the approver role): the **Approve** button is disabled, with "You asked for this change, so another approver must decide on it (four-eyes rule)." Sign out, sign in as `approver.demo` → **Approve** → **Approve and put in use** → "Change approved: version … is now active." | "Settings now need two people: the one who asks cannot approve, and the server refuses it, not only the screen. Every approval is logged in the change log." |
| **9:45 – 10:00** | Any screen | – | "V2: our own models as an experimental second opinion, real accounts and roles, true four-eyes approval, running on our own server. An alert is still a possible issue, and a person still decides." |

### 1b. Optional slide: "Scaling up – cost and risks" (60–90 s)

Put it just before the closing line (9:45). To stay near 10 minutes, skip the volume opinion (6:45) when you show it. Source: [SCALABILITY_FINANCE_RISKS.md](SCALABILITY_FINANCE_RISKS.md), "V2 update". The cost model and risk register are by Ann Yebe Ollomo (QA and automation). Read the tag with each number.

**On the slide:**

| | Pilot (1 line) | Department (20 lines) | Group (200 lines) |
|---|---|---|---|
| AEGIS running cost / month | 1 150 € | 4 551 € | 17 914 € |
| Reviewing alerts / month (people) | 780 € | 36 000 € | 180 000 € |
| Pay-back | never (proves the method) | 19.2 months | 11.5 months |

- **People are the cost.** Reviewing alerts costs about 8 to 10 times AEGIS itself at department and group scale. That figure rests on 4 minutes per alert, an **assumption**. AEGIS running costs include 400 € a month for the GPU server, an **assumption** to confirm. Today's hosting is 0 € (Render free + Neon free, **measured**). No AI bill.
- **Precision is the lever.** 25 of 85 alerts point at a planted error (**measured**). Half the alerts means half the review cost.
- **The pay-back depends on one unmeasured number:** the time spent today collecting evidence by hand. At 45 minutes per check (**assumption**) a department pays back in 19 months. At 15 minutes it never does. We will measure it before promising a saving.
- **Top risks:** too many alerts on new data; sign-in by email only; one check at a time, with jobs held in memory; and the answer key visible in our public repository. Action: make the repository private.

**Say:** "Scaling is not a computing problem: a check takes seconds and a megabyte. The cost is people reviewing alerts, so precision is what we tune. And we will not claim a pay-back until the one number it depends on is measured."

---

## 2. Backup plan

| Problem | What to do | What to say |
|---|---|---|
| The model service does not answer (the card shows "The model service could not be reached …" or "took too long") | Show the message, then [v2_opinion_answer_1280](screenshots/react/v2/v2_opinion_answer_1280.png) and the error screen [v2_opinion_error_1280](screenshots/react/v2/v2_opinion_error_1280.png). Carry on with the decision: nothing depends on the model | "This is the design: if the model is down, AEGIS works the same. The opinion is extra information, and the failed call is logged." |
| The site (Render) is down or does not wake up | Switch to the **team PC**: `run_app.bat`, <http://localhost:8501>. The v2 local app has the same accounts and screens. It calls the model service at its public address if that is up | "Same app, running on the laptop." |
| Model service and site both down | Team PC, local v2 app without the model part, then the screenshots in [screenshots/react/v2/](screenshots/react/v2/) for the model screens | – |
| The v2 local app fails | The **v1** copy (`..\Datathon-v1`, `run_app.bat`): sign in with any email, show the proof folder, Verify, Practice results 11/11. Then the v2 screenshots | "Version 1 is our submission. V2 adds accounts and the model opinion; here are the screens." |
| Sign-in refused ("This email has no access to AEGIS") | Check the spelling. As admin, add the person again in Access management, or reactivate them | – |
| "Too many sign-in attempts from this connection" | Wait the minutes shown, or use the other prepared account | – |
| Time is short | Skip the volume opinion (6:45) and the viewer (7:15) | – |

---

## 3. Likely jury questions

| Question | Short answer |
|---|---|
| What data were the models trained on? | It is **being documented**. Until it is, we label the models experimental and they change nothing. One rule is fixed: no model may be trained on the answer key of our practice test, or the evaluation would be unfair ([DECISIONS.md](DECISIONS.md) D-072, D-074). |
| Why "experimental"? | Three reasons. The training data is not yet documented. The models were not validated on AEGIS's own data. And the control sorter is often unsure on AEGIS texts: 27.8 % on our top alert, 19 % on another. So the opinion is shown and logged, never used for scores, importance, alert IDs or the 11/11 result. |
| What do "F1 0.90" and "accuracy 93.2 %" in the footer mean? | They are the model team's own validation scores, reported by the model service with the model versions. F1 is a score from 0 to 1 that balances missed cases and false alarms; accuracy is the share of correct answers. They were measured on the team's validation data, **not on AEGIS alerts**, so they do not prove the models are right here. |
| Does the model opinion change the results? | No. Scores, importance, alert IDs, replay and the evaluation never read it. A test checks this: `tests/test_model_service.py::test_opinions_change_nothing_and_log_is_append_only`. |
| What exactly is sent to the models? | For one alert: seven numbers computed by AEGIS (credit and ratio changes, implied GDP change, two robust z-scores, two gaps to the peer countries) and the AEGIS alert summary. For the volume: four numbers about rows, missing values, duplicates and drift. All public BIS data. The screen shows it under "What was sent" ([API.md](API.md) §14). |
| Where is the data? | The app runs on Render and keeps its data in a Neon database, both in Frankfurt (EU), on free plans (D-082, D-083). The models run on our own OVH server and are called as an API. Only public BIS data is used. No external AI provider: the Anthropic assistant of v1 was removed in V2 (D-075). |
| Why no passwords? | It was the user's decision for this demo (D-078). Only people an admin added can sign in, and accounts can be deactivated or deleted at once. But it is identification, not proof of identity: anyone who types an allowed email gets in. Production needs the company single sign-on. That is on the roadmap. |
| Can you delete someone? | Yes. An admin can deactivate an account (a pause) or delete it, and the person is signed out at once. The record of who did what is kept for audit: the users log keeps a "deleted" entry with who and when, and past decisions and runs keep the email. The superadmin cannot be deleted, nobody can delete themselves, and only the superadmin can delete an admin (D-081). |
| What does an alert mean? | A possible issue that a person should look at. It is never a confirmed error. Most alerts on the original data are real events such as COVID in 2020 or inflation in 2021–23. |
| How do you know the 11/11 is fair? | The mistakes were hidden by a script with a fixed seed. Their positions were sealed. The answers were locked (frozen) before the comparison, and the thresholds were set on the original data only. |
| What is four-eyes? | Two different people: one asks for a settings change, another approves it. AEGIS refuses an approval by the person who asked. |
| What happens if the model service is down? | AEGIS works the same. The card shows a plain message and the failed call is logged. |
| Can someone change the proof afterwards? | They can change a file, but Verify will show it: each file has a SHA-256 fingerprint in the manifest. The logs are append-only. Fingerprints detect changes; they do not prevent them. |
| What does it cost to run? | Today the hosting costs 0 €: Render free and Neon free (measured, today's deployment). The model service needs one GPU server; we use 400 € a month as a placeholder (assumption, price to confirm). No paid AI API. Scaling figures: [SCALABILITY_FINANCE_RISKS.md](SCALABILITY_FINANCE_RISKS.md). |
| What would it cost to scale AEGIS up? | Mostly people, not machines. For 20 production lines, AEGIS itself costs about 4,600 € a month, but reviewing its alerts costs about 36,000 € a month. Both rest on **assumptions**: 4 minutes per alert, and staff and hosting costs. One check takes 2 s on our PC and 23.6 s on the free host, and leaves 1.2 MB of evidence (**measured**). |
| When does it pay for itself? | It depends on one number we have **not measured yet**: how long a team spends today collecting evidence by hand for one check. At 45 minutes (**assumption**), a department pays back in about 19 months and the group in about 11. At 15 minutes, a department never pays back. The first step is to measure it on 3 real production lines. |
| How do you bring the cost down? | Precision. Today 25 of 85 alerts point at a planted error (**measured**, 29 %). The others are mostly real events such as COVID. Every extra alert costs reviewer time, so fewer, better alerts is the lever: thresholds per country, tuned from reviewer feedback through governed changes. |
| What are the biggest risks before a rollout? | Too many alerts on new datasets (score 9). Sign-in by email only (6). One check at a time, with jobs held in memory (6). And our public GitHub repository shows the answer key of the practice test (6). Our 11-of-11 comparison was frozen first and the thresholds were set on the original data only, but any new comparison on that practice set is no longer blind. Action for the project sponsor: make the repository private. |

---

## 4. After the presentation

- Deactivate or delete the demo accounts in **Access management** (the users log and the past decisions keep the history).
- Nothing to back up by hand: the live app keeps its data in the Neon database (D-083).
- Do not present timing results as measured savings. The real reviewer-time test with humans is still to do ([REVIEWER_TIME_TEST.md](REVIEWER_TIME_TEST.md)).

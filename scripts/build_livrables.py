"""Build the documentation part of the deliverables (livrables/documentation/) and the top-level index.

What it does, in order:
1. Copies each deliverable Markdown document (README, docs/..., qa/FINAL_QA_REPORT.md) to
   livrables/documentation/sources/, numbered in reading order (01_README.md, 02_...).
   Email addresses outside the demo domains are masked; the build stops if a secret-looking
   text (an API key) is found. User instruction (16 December 2026): the documentation folder
   does not mention deployment or hosting. Each copy is therefore cleaned with the explicit,
   reviewable list CLEAN below (sections, blocks, lines and phrases removed per file); the repo
   docs themselves are never edited. Every rule must match, or the build reports it; a final
   scan lists any remaining hosting word for review.
2. Converts each copy to HTML (a small built-in Markdown converter: headings, lists, tables,
   code, quotes, links; no extra library needed) and prints it to PDF (A4, page numbers,
   cover line "AEGIS · Équipe 6 · <date>") with Playwright, using Microsoft Edge if present
   (as the browser tests do), else Playwright's Chromium.
3. Copies the chosen screenshots of the React app to livrables/documentation/screenshots/,
   renamed by feature (EN and FR).
4. Writes the French index livrables/00_LISEZ-MOI.md (and its PDF): what AEGIS is, how to open
   it on a PC, and the five parts of livrables/ (presentation, script, video, documentation)
   with every document numbered. The other agents' folders are only read (to show what is
   present), never written.

It reads only the files listed below: never the sealed folder of the evaluation, never
secrets.local.env. It writes only livrables/documentation/ and livrables/00_LISEZ-MOI.*;
re-running replaces those generated files.

Usage (from the project root, after the final QA):
    .venv\\Scripts\\python scripts\\build_livrables.py [--no-pdf] [--date 16/12/2026]
"""
from __future__ import annotations

import argparse
import html
import re
import shutil
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
LIVRABLES = PROJECT_ROOT / "livrables"
OUT = LIVRABLES / "documentation"
SOURCES = OUT / "sources"
SHOTS_OUT = OUT / "screenshots"
# Parts made by other agents: only read to report what is present.
PARTS = [
    ("presentation", ["AEGIS_Soutenance_Equipe6.pdf", "AEGIS_Soutenance_Equipe6.pptx"],
     "Support de la soutenance (PDF à projeter, PowerPoint modifiable).", "Jury, équipe"),
    ("script", ["AEGIS_Script_Soutenance.pdf", "AEGIS_Script_Soutenance.docx", "AEGIS_Script_Soutenance.md"],
     "Script de l'orateur, diapositive par diapositive.", "Équipe (présentation)"),
    ("video", ["AEGIS_demo_FR.mp4", "CHAPITRES.md"],
     "Vidéo de démonstration en français et ses chapitres.", "Jury, tous"),
]
TEAM_LINE = "AEGIS · Équipe 6"
# Documents made mostly of wide tables are printed in landscape.
LANDSCAPE = {"02_SUBMISSION_CHECKLIST", "12_TRACEABILITY", "20_DECISIONS"}

# (output name, source path, what it is for (FR), who should read it (FR))
DOCS: list[tuple[str, str, str, str]] = [
    ("01_README", "README.md",
     "Présentation, installation sous Windows, utilisation (écrans, ligne de commande), nouveautés V2.",
     "Tous ; développeur"),
    ("02_SUBMISSION_CHECKLIST", "docs/SUBMISSION_CHECKLIST.md",
     "Chaque livrable du brief (§6) et chaque critère bloquant (§7.2), avec le fichier qui le prouve.",
     "Jury, chef de projet"),
    ("03_FINAL_QA_REPORT", "qa/FINAL_QA_REPORT.md",
     "Rapport final de recette : chaque critère de la définition de « terminé » avec son résultat.",
     "Jury, chef de projet"),
    ("04_LIMITATIONS", "docs/LIMITATIONS.md",
     "Périmètre, hypothèses, limites connues, décisions ouvertes ; ce qui est testé ou seulement proposé.",
     "Jury, chef de projet"),
    ("05_GLOSSARY", "docs/GLOSSARY.md",
     "Définition simple de chaque terme technique ; mots de l'écran ↔ termes officiels.",
     "Tous"),
    ("06_ANALYSIS", "docs/01_ANALYSIS.md",
     "Analyse : contexte, constats sur les données, conception du test, choix des méthodes, hypothèses.",
     "Jury, chef de projet"),
    ("07_SRS", "docs/02_SRS.md",
     "Exigences (identifiants, critères d'acceptation) ; §6 = définition de « terminé ».",
     "Chef de projet, développeur"),
    ("08_TECHNICAL_DESIGN", "docs/03_TECHNICAL_DESIGN.md",
     "Conception technique : architecture, dossiers, formats de données, dossier de preuves.",
     "Développeur"),
    ("09_DATA_DICTIONARY", "docs/DATA_DICTIONARY.md",
     "Origine des données BIS, construction des jeux de données, colonnes, import des fichiers BIS.",
     "Développeur, réviseur"),
    ("10_METHODS", "docs/METHODS.md",
     "Méthodes de détection M0–M5, calibrage, résultats ; avis de modèles expérimentaux (Ministral).",
     "Jury, développeur"),
    ("11_EVIDENCE_FIELDS", "docs/EVIDENCE_FIELDS.md",
     "Contenu du dossier de preuves, champ par champ (empreintes SHA-256, versions).",
     "Auditeur, développeur"),
    ("12_TRACEABILITY", "docs/TRACEABILITY.md",
     "Exigence → code → test → preuve, pour chaque exigence et chaque décision V2.",
     "Jury, chef de projet"),
    ("13_REFERENCE_RUN_NOTES", "docs/REFERENCE_RUN_NOTES.md",
     "Alertes du run de référence officiel et leurs causes réelles possibles (COVID, inflation…).",
     "Jury, réviseur"),
    ("14_REVIEWER_TIME_TEST", "docs/REVIEWER_TIME_TEST.md",
     "Protocole du test de temps de revue et tableau de résultats (répétition signalée comme telle).",
     "Chef de projet, réviseur"),
    ("15_DEMO_SCRIPT_V2", "docs/DEMO_SCRIPT_V2.md",
     "Déroulé minute par minute de la présentation V2, plan de secours, questions probables du jury.",
     "Équipe (présentation)"),
    ("16_DEMO_SCRIPT_V1", "docs/DEMO_SCRIPT.md",
     "Déroulé de la démonstration v1 (soumission du datathon), avec les mots de la v1.",
     "Équipe (présentation)"),
    ("17_API", "docs/API.md",
     "API web : chaque adresse, ses règles, ses messages ; avis de modèles, comptes, imports.",
     "Développeur"),
    ("18_ROADMAP_V2", "docs/ROADMAP_V2.md",
     "Ce qui est fait en V2 et ce qui reste à faire.",
     "Chef de projet"),
    ("19_SCALABILITY_FINANCE_RISKS", "docs/SCALABILITY_FINANCE_RISKS.md",
     "Coûts à l'échelle (1, 20, 200 lignes), retour sur investissement, registre des risques.",
     "Jury, chef de projet"),
    ("20_DECISIONS", "docs/DECISIONS.md",
     "Journal de toutes les décisions (D-001 …), avec la raison et la preuve.",
     "Chef de projet, auditeur"),
]

# (new name, source under docs/screenshots/react/, caption FR)
SHOTS: list[tuple[str, str, str]] = [
    ("01_lancer_une_verification_EN.png", "validation_start_en_1280.png", "Lancer une vérification (EN)"),
    ("02_lancer_une_verification_FR.png", "validation_start_fr_1280.png", "Lancer une vérification (FR)"),
    ("03_points_a_verifier_explication_EN.png", "fr_summary_alert_en_1280.png", "Points à vérifier, explication de l'alerte (EN)"),
    ("04_points_a_verifier_explication_FR.png", "fr_summary_alert_fr_1280.png", "Points à vérifier, explication en français (FR)"),
    ("05_vous_decidez_EN.png", "fr_summary_decide_en_1280.png", "Vous décidez (EN)"),
    ("06_vous_decidez_FR.png", "fr_summary_decide_fr_1280.png", "Vous décidez (FR)"),
    ("07_avis_modeles_EN.png", "v2/v2_opinion_answer_1280.png", "Avis de modèles expérimental (EN)"),
    ("08_avis_modeles_FR.png", "v2/v2_opinion_answer_fr_1280.png", "Avis de modèles expérimental (FR)"),
    ("09_ministral_reponse_EN.png", "v2/v2_llm_rt_answer_en_1280.png", "Réponse de Ministral (EN)"),
    ("10_ministral_reponse_FR.png", "v2/v2_llm_rt_answer_fr_1280.png", "Réponse de Ministral (FR)"),
    ("11_ministral_en_cours_EN.png", "v2/v2_llm_running_en_1280.png", "Ministral en cours de réponse (EN)"),
    ("12_ministral_exemple_invente_EN.png", "v2/v2_llm_example_en_1280.png", "Ministral : l'exemple inventé, montré à part (EN)"),
    ("13_validation_detection_EN.png", "validation_en_1280.png", "Validation de la détection (EN)"),
    ("14_validation_detection_FR.png", "validation_fr_1280.png", "Validation de la détection (FR)"),
    ("15_import_bis_reussi_EN.png", "import_bis_done_en_1280.png", "Import d'un téléchargement BIS réussi (EN)"),
    ("16_import_bis_reussi_FR.png", "import_bis_done_fr_1280.png", "Import d'un téléchargement BIS réussi (FR)"),
    ("17_import_bis_refuse_EN.png", "import_bis_error_en_1280.png", "Import refusé, avec explication (EN)"),
    ("18_import_bis_refuse_FR.png", "import_bis_error_fr_1280.png", "Import refusé, avec explication (FR)"),
    ("19_reglages_EN.png", "fr_summary_settings_en_1280.png", "Réglages et modifications (EN)"),
    ("20_reglages_FR.png", "fr_summary_settings_fr_1280.png", "Réglages et modifications (FR)"),
    ("21_gestion_acces_EN.png", "v2/v2_access_management_1280.png", "Gestion d'accès (EN)"),
    ("22_connexion_EN.png", "v2/v2_signin_1280.png", "Connexion par e-mail (EN)"),
    ("23_connexion_refusee_EN.png", "v2/v2_signin_refused_1280.png", "Connexion refusée (EN)"),
    ("24_lecteur_lecture_seule_mobile.png", "v2/v2_decide_viewer_390.png", "Lecteur : formulaire en lecture seule (mobile)"),
    ("25_validation_detection_mobile_FR.png", "validation_fr_390.png", "Validation de la détection sur mobile (FR)"),
    ("26_avis_volume_EN.png", "v2/v2_quality_opinion_1280.png", "Avis sur le volume de données (EN)"),
    ("27_dossier_de_preuves_v1.png", "06_proof_folder.png", "Dossier de preuves (capture v1, anciens mots)"),
    ("28_relancer_et_comparer_v1.png", "07_run_again.png", "Relancer et comparer (capture v1, anciens mots)"),
    ("29_toutes_les_verifications_v1.png", "09_past_checks.png", "Toutes les vérifications (capture v1)"),
    ("30_test_chronometrage_v1.png", "10_timing_test.png", "Test de chronométrage (capture v1)"),
    ("31_evolution_v1.png", "11_trends.png", "Évolution dans le temps (capture v1)"),
]

ALLOWED_EMAIL_DOMAINS = {"societe-generale.fr", "example.com", "company.com"}
EMAIL_RE = re.compile(r"([A-Za-z0-9._%+*-]+)@((?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,})")
SECRET_RES = [re.compile(r"sk-ant-[A-Za-z0-9_-]{8,}"),
              re.compile(r"(?:API_KEY|_KEY|SECRET|PASSCODE)\s*=\s*[A-Za-z0-9_\-]{16,}")]


# --------------------------------------------------------------------------- no deployment (user rule)
# User instruction (16 December 2026): "don't mention deployment in documentation".
# Rules applied to the COPIES only, in this order, per source file:
#   ("section", heading)  remove that heading and everything up to the next heading of the same or a higher level
#   ("block", start)      remove the line starting with `start` and the lines after it up to the next blank line
#   ("line", text)        remove every line that contains `text`
#   ("cut", text)         remove the exact text `text` (every occurrence)
#   ("sub", old, new)     replace the exact text `old` by `new` (every occurrence)
# Section numbers are kept (cross-references between documents stay valid); a note under the title says so.
CLEAN: dict[str, list[tuple[str, ...]]] = {
    "README.md": [
        ("sub", "which runs on the team's OVH server and is used as an API", "which runs on the team's model server and is used as an API"),
        ("cut", " (slower when called from Render)"),
        ("line", "- **Online, at no cost.**"),
        ("line", "- **Online demo** (v1; in V2 accounts replace the passcode)"),
        ("line", "- **Online** (§1.5), other people's emails are masked"),
        ("sub", "is listed in `.gitignore` and `.dockerignore`, so git and the online image leave it out;", "is listed in `.gitignore`, so git leaves it out;"),
        ("cut", " The assistant is **switched off on the online demo**."),
        ("section", "### 1.5 Online demo"),
        ("cut", ", masking online"),
        ("cut", ", off online"),
        ("line", "| `config/deploy_settings_v1.1.yaml` |"),
        ("cut", ", on in public mode"),
        ("cut", " (used on the server, [docs/DEPLOY_V2.md](docs/DEPLOY_V2.md))"),
        ("cut", " `AEGIS_TRUST_PROXY=1` (V2) – the app runs behind a trusted reverse proxy (server only). `AEGIS_ALLOWED_HOSTS` (V2, D-080) – the server's own domain, accepted by public mode (server only)."),
        ("line", "- `AEGIS_PUBLIC_MODE`, `AEGIS_EDITOR_PASSCODE`"),
        ("cut", " the online mode (`tests/test_public_mode.py`),"),
        ("sub", "`final_walk.py`, `online_smoke.py` and `signin_fr_smoke.py`", "`final_walk.py` and `signin_fr_smoke.py`"),
        ("line", "├─ Dockerfile, render.yaml"),
        ("line", "├─ deploy/"),
        ("cut", ", online mode (public_mode.py)"),
        ("cut", ", online mode (§11)"),
        ("line", "| [docs/DEPLOY_V2.md](docs/DEPLOY_V2.md) |"),
    ],
    "docs/SUBMISSION_CHECKLIST.md": [
        ("cut", " deploy,"),
        ("cut", " and online host D-063"),
        ("cut", ", online §6"),
        ("line", "6. **Online link (if shown to the jury):**"),
        ("sub", "7. **Submit**", "6. **Submit**"),
    ],
    "docs/LIMITATIONS.md": [
        ("sub", "It is optional, needs a key the user creates, and is off online (§7.3).", "It is optional and needs a key the user creates."),
        ("sub", "AI suggestion, online demo (§7.3)", "AI suggestion (§7.3)"),
        ("cut", " Called from Render it is slower."),
        ("sub", "but the total must be capped at the hosting level.", "but there is no limit on their total."),
        ("sub", "– they replace the email sign-in and the team passcode:", "– they replace the email sign-in:"),
        ("cut", " On the live server (Render free) the disk is temporary, so the file is also copied to the Neon database and restored at every start (D-083). It is still a file store with a database copy, not a real user database. Each place keeps its own accounts: the team PC and the live server do not share them (the database copy is used only where the `DATABASE_URL` variable is set)."),
        ("cut", " Since D-080, settings changes are also allowed online (deploy settings v1.1), protected by roles and four-eyes."),
        ("block", "**Hosting of V2**"),
        ("cut", "; an online demo mode (D-063, D-064)"),
        ("cut", ", a production cloud deployment (the online demo of §7.3 is a temporary demo copy, added at the user's request)"),
        ("sub", "- **Two exceptions, both decided by the user** and both limited to public BIS data:", "- **One exception, decided by the user** and limited to public BIS data:"),
        ("line", "  - **Online demo (D-063):**"),
        ("line", "| Online demo (D-063, D-064) |"),
        ("cut", " The online demo (§7.3) is a separate copy protected by a team passcode."),
        ("sub", "### 7.3 Sign-in, online masking, AI suggestion, French – limits", "### 7.3 Sign-in, AI suggestion, French – limits"),
        ("sub", "– replaces the email sign-in and the team passcode below:", "– replaces the email sign-in below:"),
        ("sub", "(file store); an online copy or a container has its own accounts unless `AEGIS_USERS_DIR` points to a kept volume.", "(file store)."),
        ("block", "**Online demo: masking**"),
        ("sub", " Off online and on any PC without the key.", " Off on any PC without the key."),
        ("cut", ", also left out of the online image"),
        ("sub", "Local app + CLI, plus a temporary online demo.", "Local app + CLI."),
        ("sub", "(Major, online masking)", "(Major, email masking)"),
    ],
    "docs/GLOSSARY.md": [
        ("line", "| **Caddy** |"),
        ("line", "| **Docker, container, volume** |"),
        ("line", "| **Masking (online)** |"),
        ("sub", ", on their OVH server,", ", on the team's model server,"),
        ("line", "| **Passcode (team passcode)**"),
        ("line", "| **Public mode (online demo)** |"),
        ("cut", " On the server the key is set in `deploy/.env` instead."),
        ("line", "| **VPS (virtual private server)** |"),
        ("line", "| Unlock editing (v1 only) · Online demo"),
    ],
    "docs/02_SRS.md": [
        ("cut", " cloud deployment,"),
    ],
    "docs/DATA_DICTIONARY.md": [
        ("line", "- **Online demo:** other people's emails are masked"),
        ("sub", "; on the team's server a Docker volume)", ")"),
        ("sub", "never goes into git or the Docker image.", "never goes into git."),
    ],
    "docs/TRACEABILITY.md": [
        ("sub", "| D-076, D-080 |", "| D-076 |"),
        ("cut", ", `test_D065_public_mode_masks_other_peoples_emails`"),
        ("cut", ", `test_public_mode_off`"),
        ("cut", ", `test_D080_settings_changes_online_with_four_eyes`"),
        ("sub", "off by default without a key and off online;", "off by default without a key;"),
        ("cut", "; masking online"),
        ("line", "| USR-ONLINE –"),
        ("line", "| USR-V2-DEPLOY –"),
    ],
    "docs/DEMO_SCRIPT_V2.md": [
        ("sub", "and staff and hosting costs.", "and staff and running costs."),
        ("cut", " · Hosting: Render free + Neon free, Frankfurt (D-082, D-083), live at <https://aegis-v2-vys8.onrender.com>"),
        ("line", "| Site up (wake it early) |"),
        ("cut", "; from Render it is slower"),
        ("sub", "**Validation data (known issues)** on the server.", "**Validation data (known issues)**."),
        ("sub", "| Four-eyes ready | On the server (settings changes are allowed online since D-080), sign in as", "| Four-eyes ready | Sign in as"),
        ("cut", " (on the server)"),
        ("cut", " Today's hosting is 0 € (Render free + Neon free, **measured**)."),
        ("line", "| The site (Render) is down"),
        ("sub", "| Model service and site both down | Team PC, local v2 app without the model part,", "| Model service down | Local v2 app without the model part,"),
        ("sub", "about a minute per answer, longer from the free host.", "about a minute per answer."),
        ("sub", "The app runs on Render and keeps its data in a Neon database, both in Frankfurt (EU), on free plans (D-082, D-083). The models run on our own OVH server and are called as an API.",
         "The app and its data stay on the team PC. The models run on the team's model server and are called as an API."),
        ("cut", "Today the hosting costs 0 €: Render free and Neon free (measured, today's deployment). "),
        ("sub", "One check takes 2 s on our PC and 23.6 s on the free host, and leaves", "One check takes 2 s on our PC and leaves"),
        ("line", "- Nothing to back up by hand: the live app keeps its data in the Neon database"),
    ],
    "docs/DEMO_SCRIPT.md": [
        ("sub", "and the PC is online.", "and the PC has internet access."),
        ("sub", "It shows the Anthropic AI suggestion and the online passcode, which V2 removes.", "It shows the Anthropic AI suggestion, which V2 removes."),
        ("sub", "Run the demo **on the team PC**, not on the online link (the AI is off online)", "Run the demo **on the team PC**"),
        ("sub", "Last resort: the online link if it is running (no AI, editing needs the team passcode), or the screenshots", "Last resort: the screenshots"),
        ("line", "| Can the jury try it? |"),
    ],
    "docs/API.md": [
        ("sub", '"service_host": "ia.blueseatra.com"', '"service_host": "<model server>"'),
        ("cut", " `POST /api/unlock` / `POST /api/lock` (410),"),
        ("cut", " — D-064 `GET /api/session` · `POST /api/unlock` · `POST /api/lock`"),
        ("sub", "Public mode: needs **no passcode**; 5 invalid tries from one client → **429** `{\"detail\": \"Too many attempts. Please wait 60 seconds and try again.\"}` (same brake as the passcode, separate counter).",
         "5 invalid tries from one client → **429** `{\"detail\": \"Too many attempts. Please wait 60 seconds and try again.\"}`."),
        ("sub", '{"public_mode", "can_edit"', '{"can_edit"'),
        ("cut", ' "passcode_set": null,'),
        ("cut", " On the online demo, the team passcode (§11) still protects writing."),
        ("cut", ", `Secure` in public mode"),
        ("cut", ", `enabled_in_public_mode: false`"),
        ("cut", " On Render, `MINISTRAL_MODEL_API_KEY` is a dashboard-only variable (`sync: false`)."),
        ("sub", "a Postgres store, e.g. Neon via `DATABASE_URL`, can be added later", "a database store can be added later"),
        ("sub", "`Secure` in public mode, on a direct HTTPS request, or behind", "`Secure` on a direct HTTPS request, or behind"),
        ("cut", " In public mode the model-opinion addresses follow `enabled_in_public_mode` of the model-service settings (§14), then this permission."),
        ("cut", "`CF-Connecting-IP` only with `trust_cloudflare_header` / `AEGIS_TRUST_CLOUDFLARE=1` (Cloudflare in front); "),
        ("sub", " (`trusted_proxy_hops` from the right, Caddy alone = 1)", " (`trusted_proxy_hops` from the right)"),
        ("cut", " Not masked in public mode."),
        ("cut", " + public mode"),
        ("cut", ", `api/public_mode.py`"),
        ("section", "## 11. Online demo – public mode (D-063, D-064)"),
        ("cut", " (checked first; in public mode the passcode lock of §11 comes before it)"),
        ("section", "### Masking in public mode"),
        ("line", "| public mode | 403 | The AI assistant is switched off on the online demo. |"),
        ("sub", " (`https://ia.blueseatra.com` + prefix `/aegis`; on the VPS the internal Docker address, see *Deployment* below:", " ("),
        ("sub", "`enabled_in_public_mode: true` + the", "the"),
        ("cut", ", locally and online"),
        ("line", "| public mode with `enabled_in_public_mode: false`"),
        ("section", "### Deployment (Docker on the same VPS as the model service)"),
        ("cut", " (also in `.dockerignore`; the Docker image gets an empty one)"),
        ("cut", " (e.g. a Docker volume)"),
        ("line", "| `POST /api/unlock`, `POST /api/lock` | **410**"),
        ("sub", "### Command line (team PC or inside the container: `docker compose exec <service> python -m aegis users …`)", "### Command line (team PC)"),
        ("cut", " Online (public mode) settings changes stay refused (§11)."),
        ("section", "### Public mode (§11) and deployment in V2"),
        ("section", "## 16. Storage database – keep files on a host with a temporary disk (V2, D-083)"),
    ],
    "docs/ROADMAP_V2.md": [
        ("sub", "(D-076, D-080)", "(D-076)"),
        ("sub", "On the team's OVH server:", "On the team's model server:"),
        ("cut", ", also online"),
        ("line", "| **Permanent online service at no cost**"),
        ("line", "- Keep settings changes made on the server across rebuilds."),
        ("line", "- Automatic backups of the volumes."),
    ],
    "docs/SCALABILITY_FINANCE_RISKS.md": [
        ("sub", "the pilot hosting equals Render + Neon + GPU server", "the pilot hosting equals the GPU server"),
        ("sub", "measured ([qa/live_render_run1.txt](../qa/live_render_run1.txt))", "measured"),
        ("sub", "A new model file deployed on the server", "A new model file put on the server"),
        ("sub", "the team's OVH VPS with one NVIDIA Tesla T4", "the team's model server, with one NVIDIA Tesla T4"),
        ("line", "| Hosting of the app, pilot |"),
        ("sub", "2 s kept for the model. **23.6 s on Render free**, measured live (replay 14.1 s; one model opinion 1.6 s round trip)", "2 s kept for the model"),
        ("line", "| Free storage |"),
        ("line", "| Computer time, Render free speed"),
        ("cut", " (fits Neon free, 1 GB)"),
        ("cut", " Even at Render free speed (23.6 s per check), the group scenario needs about 26 hours of computer time a month."),
        ("sub", "are copied to Neon and restored at start (D-083, QA live restore test)", "are kept across restarts"),
        ("cut", " Dependence on free hosting plans: see R-16"),
        ("line", "| **R-16** *(new)* |"),
        ("cut", ", **first-visit time** of the free plan, and **Neon storage used** (limit 1 GB)"),
        ("cut", " The sealed list of known issues is never copied to the server"),
        ("cut", " AI off in public mode;"),
        ("cut", "; passcode and masking in public mode"),
        # The Lead (16 Dec): keep the cost model; the cost line "Hosting" is called "Infrastructure" in the copy.
        ("sub", "Why \"Hosting\" holds the GPU server: the script has one hosting line per scenario and no separate line for a model service. "
                "Rather than change the teammate's script, v1.1 adds the GPU server into `hosting_eur_per_month` and shows the breakdown in the settings comments. "
                "A test checks that the pilot hosting equals the GPU server (`tests/test_scalability_cost_model.py::test_v11_no_external_ai_and_hosting_includes_the_gpu_server`).",
         "Why \"Infrastructure\" holds the model server: the cost script has one infrastructure line per scenario and no separate line for a model service. "
                "Rather than change the teammate's script, v1.1 adds the model server into that line and shows the breakdown in the settings comments. "
                "A test checks that the pilot infrastructure cost equals the model server (`tests/test_scalability_cost_model.py`)."),
        ("sub", "It is added to \"Hosting\" in every scenario", "It is added to \"Infrastructure\" in every scenario"),
        ("sub", "| Hosting, department / group |", "| Infrastructure, department / group |"),
        ("sub", "| Hosting (incl. GPU server) |", "| Infrastructure (incl. model server) |"),
        ("sub", "| Hosting doubled (app hosting + GPU server, e.g. a second server for availability)", "| Infrastructure doubled (app + model server, e.g. a second server for availability)"),
        ("sub", "sensitivity row \"Hosting doubled\"", "sensitivity row \"Infrastructure doubled\""),
        ("sub", "Hosting, storage and the AI suggestion together", "Infrastructure, storage and the AI suggestion together"),
        ("sub", "Reuse, not hosting, decides the rollout budget.", "Reuse, not infrastructure, decides the rollout budget."),
        ("sub", "| Hosting | 0 € |", "| Infrastructure | 0 € |"),
    ],
    "docs/DECISIONS.md": [
        ("sub", "on the team's GPU server at https://ia.blueseatra.com/api/chat, same", "on the team's model server, same"),
        ("cut", '; "don\'t mention deployment in documentation"'),
        ("cut", " The documentation copies leave out deployment and hosting content; the repo docs are unchanged."),
        ("cut", " Online: team passcode still needed for changes; other people's emails masked in public mode."),
        ("cut", " Online: passcode lock checked before sign-in; other people's emails masked in every /api answer and download, so a masked online download no longer matches its manifest fingerprint (server-side Verify unaffected; local mode unmasked)."),
        ("cut", " Off in public (online) mode."),
        ("sub", ", so places without governance/ (the online copy, Docker) use the same settings as the team PC; .dockerignore ships the new official runs.", ", so places without governance/ use the same settings as the team PC."),
        ("cut", " and the online passcode lock in v2"),
        ("sub", "a product ready for deployment… fix", "a product […] fix"),
        ("sub", "kept out of git and Docker:", "kept out of git:"),
        ("sub", "## Online deployment (user request, 2026-12-15)", "## Decisions of 15–16 December 2026"),
        ("line", "| D-063 |"),
        ("line", "| D-064 |"),
        ("sub", "V2: the experimental model opinion also works on the deployed (public-mode) server, for signed-in users holding the new permission model_opinion.ask (reviewer, analyst, admin). Accounts and roles now protect the app, so the D-074 \"off in public mode\" default is lifted through model service settings v1.1 (v1.0 unchanged).",
         "V2: asking for the experimental model opinion needs the permission model_opinion.ask (reviewer, analyst, admin), given through accounts and roles (model service settings v1.1; v1.0 unchanged)."),
        ("line", "| D-080 |"),
        ("line", "| D-082 |"),
        ("line", "| D-083 |"),
        ("sub", "on their OVH VPS (https://ia.blueseatra.com/aegis: ", "("),
        ("sub", "git, the online server and", "git and"),
        ("sub", "to stay within the free server's memory", "to keep memory use low"),
    ],
}

# Applied to every copy after its own rules, where present (the Lead: say "the team's model server"
# where the models are mentioned, without hosting details).
GLOBAL_SUBS: list[tuple[str, str]] = [
    ("the team's GPU server", "the team's model server"),
    ("on our GPU server", "on the team's model server"),
    ("on our own server", "on the team's model server"),
    ("the team's own servers", "the team's model server"),
    ("the team's own server", "the team's model server"),
    ("on our server", "on the team's model server"),
]

CLEAN_NOTE = ("> Copy for the documentation folder: some passages of the project version are left out. "
              "Section numbers are unchanged, so references between documents stay valid.")
# Words that should no longer appear after cleaning (reported for review, not removed automatically).
HOSTING_WORDS = re.compile(r"\brender\b|\bneon\b|docker|cloudflare|tunnel|public mode|public_mode|"
                           r"online|onrender|redeploy|deploy|hosting|\bvps\b|caddy|\bovh\b|passcode|DEPLOY_V2|"
                           r"render\.yaml|free plan|free host|frankfurt|aegis-v2-|persist\.py|DATABASE_URL|ALLOWED_HOSTS|live server|live app|"
                           r"internet link|web link|\bhosted\b|live_render|online_smoke|test_public_mode|deploy_settings|/api/unlock|blueseatra", re.I)


def _heading_level(line: str) -> int:
    m = re.match(r"^(#{1,6})\s", line)
    return len(m.group(1)) if m else 0


def clean_text(src: str, text: str) -> tuple[str, list[str], list[str]]:
    """Apply CLEAN[src]. Returns (text, what was removed, rules that matched nothing)."""
    done: list[str] = []
    unmatched: list[str] = []
    for rule in CLEAN.get(src, []):
        kind = rule[0]
        lines = text.split("\n")
        if kind == "section":
            head = rule[1]
            idx = [k for k, l in enumerate(lines) if l.strip() == head]
            if not idx:
                unmatched.append(f"section {head!r}")
                continue
            k = idx[0]
            lvl = _heading_level(lines[k])
            j = k + 1
            while j < len(lines) and not (0 < _heading_level(lines[j]) <= lvl):
                j += 1
            done.append(f"section \"{head.lstrip('#').strip()}\" ({j - k} lines)")
            text = "\n".join(lines[:k] + lines[j:])
        elif kind == "block":
            start = rule[1]
            idx = [k for k, l in enumerate(lines) if l.startswith(start)]
            if not idx:
                unmatched.append(f"block {start!r}")
                continue
            k = idx[0]
            j = k
            while j < len(lines) and lines[j].strip():
                j += 1
            done.append(f"block \"{start.strip('*')}\" ({j - k} lines)")
            text = "\n".join(lines[:k] + lines[j:])
        elif kind == "line":
            keep = [l for l in lines if rule[1] not in l]
            if len(keep) == len(lines):
                unmatched.append(f"line {rule[1]!r}")
                continue
            done.append(f"line(s) with \"{rule[1]}\" ({len(lines) - len(keep)})")
            text = "\n".join(keep)
        elif kind in ("cut", "sub"):
            old, new = rule[1], (rule[2] if kind == "sub" else "")
            if old not in text:
                unmatched.append(f"{kind} {old[:60]!r}")
                continue
            done.append(f"{kind}: \"{old[:90]}{'…' if len(old) > 90 else ''}\"" + (f" → \"{new[:60]}\"" if new else ""))
            text = text.replace(old, new)
    for old, new in GLOBAL_SUBS:
        if old in text:
            done.append(f"wording: \"{old}\" → \"{new}\" ({text.count(old)})")
            text = text.replace(old, new)
    if done:
        text = re.sub(r"^(# .+)$", lambda m: m.group(1) + "\n\n" + CLEAN_NOTE, text, count=1, flags=re.M)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text, done, unmatched


def hosting_words_left(text: str) -> list[str]:
    out = []
    for k, line in enumerate(text.split("\n"), 1):
        words = sorted({m.group(0).lower() for m in HOSTING_WORDS.finditer(line)})
        if words:
            m = HOSTING_WORDS.search(line)
            a = max(0, m.start() - 50)
            out.append(f"line {k} [{', '.join(words)}]: …{line[a:m.end() + 50]}…")
    return out


# --------------------------------------------------------------------------- safety

def redact(text: str) -> str:
    """Mask email addresses whose domain is not a demo domain (keeps the first letter)."""
    def sub(m: re.Match) -> str:
        local, domain = m.group(1), m.group(2)
        if domain.lower() in ALLOWED_EMAIL_DOMAINS:
            return m.group(0)
        return f"{local[:1]}***@example.com"
    return EMAIL_RE.sub(sub, text)


def check_no_secret(name: str, text: str) -> None:
    for rx in SECRET_RES:
        m = rx.search(text)
        if m:
            raise SystemExit(f"Stopped: {name} contains text that looks like a secret ({m.group(0)[:12]}…).")


def safe_source(rel: str) -> Path:
    p = (PROJECT_ROOT / rel).resolve()
    if "sealed" in p.parts or p.name == "secrets.local.env":
        raise SystemExit(f"Stopped: {rel} must never be copied.")
    return p


# --------------------------------------------------------------------------- Markdown -> HTML

def slug(text: str) -> str:
    t = re.sub(r"<[^>]+>", "", text).strip().lower()
    t = re.sub(r"[^\w\- ]", "", t, flags=re.UNICODE)
    return t.replace(" ", "-")


class Md:
    """Small Markdown converter for the AEGIS documents (GitHub style subset)."""

    def __init__(self, link_map: dict[str, str]):
        self.link_map = link_map

    # ---- inline
    def inline(self, text: str) -> str:
        codes: list[str] = []

        def keep_code(m: re.Match) -> str:
            codes.append("<code>" + html.escape(m.group(2)) + "</code>")
            return f"\x00{len(codes) - 1}\x00"

        text = re.sub(r"(`+)(.+?)\1", keep_code, text)
        links: list[str] = []

        def keep_auto(m: re.Match) -> str:
            url = m.group(1)
            links.append(f'<a href="{html.escape(url, quote=True)}">{html.escape(url)}</a>')
            return f"\x01{len(links) - 1}\x01"

        text = re.sub(r"<(https?://[^>\s]+)>", keep_auto, text)
        text = re.sub(r"<!--.*?-->", "", text)
        text = re.sub(r"<br\s*/?>", "\x02", text, flags=re.I)
        text = text.replace("\\|", "|")
        text = re.sub(r"\\([\\`*_{}\[\]()#+\-.!<>])", lambda m: "\x03" + str(ord(m.group(1))) + "\x03", text)
        text = html.escape(text, quote=False)

        def link(m: re.Match) -> str:
            label, url = m.group(1), m.group(2).strip()
            url = url.split(" ")[0]
            href = self.fix_href(html.unescape(url))
            return f'<a href="{html.escape(href, quote=True)}">{label}</a>'

        text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", link, text)
        text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
        text = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", text)
        text = re.sub(r"\x03(\d+)\x03", lambda m: html.escape(chr(int(m.group(1)))), text)
        text = text.replace("\x02", "<br>")
        text = re.sub(r"\x01(\d+)\x01", lambda m: links[int(m.group(1))], text)
        text = re.sub(r"\x00(\d+)\x00", lambda m: codes[int(m.group(1))], text)
        return text

    def fix_href(self, url: str) -> str:
        if re.match(r"^[a-z]+:", url) or url.startswith("#"):
            return url
        path, _, anchor = url.partition("#")
        name = Path(path).name
        if name in self.link_map:
            return self.link_map[name] + ("#" + anchor if anchor else "")
        return url  # relative link to a project file: kept as text reference

    # ---- blocks
    def convert(self, text: str) -> str:
        text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
        return self.blocks(text.split("\n"))

    @staticmethod
    def split_row(line: str) -> list[str]:
        s = line.strip()
        if s.startswith("|"):
            s = s[1:]
        if s.endswith("|") and not s.endswith("\\|"):
            s = s[:-1]
        cells, cur, in_code, i = [], "", False, 0
        while i < len(s):
            ch = s[i]
            if ch == "\\" and i + 1 < len(s) and s[i + 1] == "|":
                cur += "\\|"
                i += 2
                continue
            if ch == "`":
                in_code = not in_code
            if ch == "|" and not in_code:
                cells.append(cur.strip())
                cur = ""
            else:
                cur += ch
            i += 1
        cells.append(cur.strip())
        return cells

    LIST_RE = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")

    def blocks(self, lines: list[str]) -> str:
        out: list[str] = []
        i, n = 0, len(lines)
        while i < n:
            line = lines[i]
            st = line.strip()
            if not st:
                i += 1
                continue
            if st.startswith("```"):
                j = i + 1
                buf = []
                while j < n and not lines[j].strip().startswith("```"):
                    buf.append(lines[j])
                    j += 1
                out.append("<pre><code>" + html.escape("\n".join(buf)) + "</code></pre>")
                i = j + 1
                continue
            m = re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", st)
            if m and not line.startswith("    "):
                lvl = len(m.group(1))
                inner = self.inline(m.group(2))
                out.append(f'<h{lvl} id="{slug(inner)}">{inner}</h{lvl}>')
                i += 1
                continue
            if re.match(r"^(-{3,}|\*{3,}|_{3,})$", st):
                out.append("<hr>")
                i += 1
                continue
            if st.startswith("|") and i + 1 < n and re.match(r"^\s*\|?\s*:?-{2,}", lines[i + 1]):
                head = self.split_row(st)
                aligns = []
                for c in self.split_row(lines[i + 1]):
                    c = c.strip()
                    aligns.append("center" if c.startswith(":") and c.endswith(":") else
                                  "right" if c.endswith(":") else "")
                rows = []
                j = i + 2
                while j < n and lines[j].strip().startswith("|"):
                    rows.append(self.split_row(lines[j]))
                    j += 1
                t = ["<table><thead><tr>"]
                for k, c in enumerate(head):
                    a = f' style="text-align:{aligns[k]}"' if k < len(aligns) and aligns[k] else ""
                    t.append(f"<th{a}>{self.inline(c)}</th>")
                t.append("</tr></thead><tbody>")
                for r in rows:
                    t.append("<tr>" + "".join(f"<td>{self.inline(c)}</td>" for c in r) + "</tr>")
                t.append("</tbody></table>")
                out.append("".join(t))
                i = j
                continue
            if st.startswith(">"):
                buf = []
                while i < n and lines[i].strip().startswith(">"):
                    buf.append(re.sub(r"^\s*>\s?", "", lines[i]))
                    i += 1
                out.append("<blockquote>" + self.blocks(buf) + "</blockquote>")
                continue
            if self.LIST_RE.match(line):
                i = self.list_block(lines, i, out)
                continue
            buf = [st]
            i += 1
            while i < n:
                nx = lines[i]
                s2 = nx.strip()
                is_table = s2.startswith("|") and i + 1 < n and re.match(r"^\s*\|?\s*:?-{2,}", lines[i + 1])
                if (not s2 or is_table or s2.startswith(("```", ">")) or re.match(r"^#{1,6}\s", s2)
                        or self.LIST_RE.match(nx) or re.match(r"^(-{3,}|\*{3,})$", s2)):
                    break
                buf.append(s2)
                i += 1
            out.append("<p>" + self.inline(" ".join(buf)) + "</p>")
        return "\n".join(out)

    def list_block(self, lines: list[str], i: int, out: list[str]) -> int:
        m = self.LIST_RE.match(lines[i])
        base = len(m.group(1).expandtabs(4))
        ordered = m.group(2)[0].isdigit()
        start = int(re.match(r"\d+", m.group(2)).group(0)) if ordered else 1
        items: list[list[str]] = []
        n = len(lines)
        while i < n:
            line = lines[i]
            m = self.LIST_RE.match(line)
            indent = len(line) - len(line.lstrip(" ")) if line.strip() else None
            if m and len(m.group(1).expandtabs(4)) == base:
                if m.group(2)[0].isdigit() != ordered:
                    break
                items.append([m.group(3)])
                i += 1
                continue
            if not line.strip():
                # blank: continue the list only if the next non-blank line belongs to it
                j = i + 1
                while j < n and not lines[j].strip():
                    j += 1
                if j < n:
                    nxt = lines[j]
                    ind = len(nxt) - len(nxt.lstrip(" "))
                    m2 = self.LIST_RE.match(nxt)
                    if ind > base or (m2 and len(m2.group(1)) == base and m2.group(2)[0].isdigit() == ordered):
                        items[-1].append("")
                        i += 1
                        continue
                break
            if indent is not None and indent > base:
                items[-1].append(line)
                i += 1
                continue
            if m and len(m.group(1)) < base:
                break
            # lazy continuation of the paragraph
            if not self.LIST_RE.match(line) and not line.strip().startswith(("|", "#", ">", "```")):
                items[-1].append(" " * (base + 2) + line.strip())
                i += 1
                continue
            break
        tag = "ol" if ordered else "ul"
        attr = f' start="{start}"' if ordered and start != 1 else ""
        html_items = []
        for it in items:
            first, rest = it[0], it[1:]
            if rest:
                ind = min((len(x) - len(x.lstrip(" ")) for x in rest if x.strip()), default=0)
                body_lines = [first] + [x[ind:] if x.strip() else "" for x in rest]
                inner = self.blocks(body_lines)
                if inner.startswith("<p>") and inner.count("<p>") == 1:
                    inner = inner[3:].replace("</p>", "", 1)
                html_items.append(f"<li>{inner}</li>")
            else:
                html_items.append(f"<li>{self.inline(first)}</li>")
        out.append(f"<{tag}{attr}>" + "".join(html_items) + f"</{tag}>")
        return i


CSS = """
body { font-family: 'Segoe UI', Arial, sans-serif; font-size: 10pt; line-height: 1.45; color: #111; }
.cover { border-bottom: 3px solid #e60028; padding-bottom: 6px; margin-bottom: 14px; font-size: 9pt;
         color: #444; display: flex; justify-content: space-between; }
.cover b { color: #111; }
h1 { font-size: 19pt; margin: 4px 0 10px; } h2 { font-size: 14pt; margin-top: 20px; border-bottom: 1px solid #ddd; }
h3 { font-size: 12pt; margin-top: 16px; } h4, h5, h6 { font-size: 10.5pt; }
h1, h2, h3, h4 { page-break-after: avoid; break-after: avoid; }
p, li { orphans: 2; widows: 2; }
a { color: #0645ad; text-decoration: none; word-break: break-word; }
code { font-family: Consolas, 'Courier New', monospace; font-size: 8.6pt; background: #f3f3f3;
       padding: 0 2px; border-radius: 2px; overflow-wrap: break-word; }
pre { background: #f6f6f6; border: 1px solid #e2e2e2; padding: 6px 8px; white-space: pre-wrap;
      word-break: break-word; font-size: 8.4pt; page-break-inside: avoid; }
pre code { background: none; padding: 0; }
table { border-collapse: collapse; width: 100%; margin: 8px 0; font-size: 8.4pt; table-layout: auto; }
th, td { border: 1px solid #cfcfcf; padding: 3px 5px; vertical-align: top; text-align: left;
         overflow-wrap: break-word; word-break: normal; }
td code, th code { word-break: break-all; }
th { background: #f1f1f1; } tr { page-break-inside: avoid; break-inside: avoid; }
blockquote { border-left: 3px solid #e60028; margin: 8px 0; padding: 2px 10px; background: #fafafa; color: #333; }
hr { border: none; border-top: 1px solid #ccc; margin: 14px 0; }
img { max-width: 100%; }
"""


def page_html(title: str, body: str, date: str, doc_label: str) -> str:
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
            f"<style>{CSS}</style></head><body>"
            f'<div class="cover"><span><b>{TEAM_LINE}</b> · {html.escape(date)}</span>'
            f"<span>{html.escape(doc_label)}</span></div>{body}</body></html>")


def first_title(text: str, default: str) -> str:
    m = re.search(r"^#\s+(.+)$", text, flags=re.M)
    return m.group(1).strip() if m else default


# --------------------------------------------------------------------------- index (French)

def part_status(folder: str, files: list[str]) -> str:
    d = LIVRABLES / folder
    present = [f for f in files if (d / f).exists()]
    missing = [f for f in files if f not in present]
    if not missing:
        return "Présent"
    if not present:
        return "À ajouter"
    return "Présent : " + ", ".join(f"`{f}`" for f in present) + " ; à ajouter : " + ", ".join(f"`{f}`" for f in missing)


def build_index(date: str, shot_rows: list[tuple[str, str]], missing_shots: list[str]) -> str:
    lines = [
        "# AEGIS – Livrables de l'équipe 6",
        "",
        f"{TEAM_LINE} · {date} · Datathon MBA Big Data & IA (SG GSC × MBA ESG)",
        "",
        "## Ce qu'est AEGIS (en 5 lignes)",
        "",
        "1. AEGIS est une application qui vérifie un jeu de données public de la BIS (Banque des règlements internationaux) sur le crédit.",
        "2. Elle charge les données, contrôle leur qualité et repère les valeurs inhabituelles avec plusieurs méthodes (règles, statistiques, apprentissage automatique).",
        "3. Elle explique chaque alerte en 80 mots au plus, en anglais et en français, et une personne décide : une alerte est un point à vérifier, jamais une erreur confirmée.",
        "4. Chaque vérification produit un dossier de preuves complet, avec une empreinte SHA-256 par fichier, que l'on peut contrôler et relancer à l'identique.",
        "5. Sur un jeu de validation contenant 11 points connus (liste scellée), AEGIS les retrouve tous : 11 sur 11, précision 29 % (25 alertes sur 85).",
        "",
        "## Ouvrir l'application sur un PC Windows",
        "",
        "1. La première fois : installer Python, puis double-cliquer `setup.bat` dans le dossier du projet.",
        "2. Ensuite, à chaque fois : double-cliquer `run_app.bat`. Le navigateur ouvre <http://localhost:8501>.",
        "3. Se connecter avec son adresse e-mail de travail (pas de mot de passe ; c'est une identification, pas une preuve d'identité).",
        "4. En ligne de commande : `.venv\\Scripts\\python -m aegis --help` (lancer, rejouer, vérifier, figer, évaluer).",
        "",
        "Détails : documentation, document 01 (README), §3.",
        "",
        "## Les cinq parties de ce dossier",
        "",
        "| Partie | Contenu | À quoi elle sert | Pour qui | État |",
        "|---|---|---|---|---|",
        "| `00_LISEZ-MOI.pdf` | Ce sommaire | Vue d'ensemble et ordre de lecture. | Tous | Présent |",
    ]
    for folder, files, what, who in PARTS:
        lines.append(f"| `{folder}\\` | {', '.join('`' + f + '`' for f in files)} | {what} | {who} | {part_status(folder, files)} |")
    lines += [
        f"| `documentation\\` | {len(DOCS)} documents PDF numérotés, `sources\\` (Markdown), `screenshots\\` ({len(shot_rows)} captures) | Toute la documentation du projet ; liste ci-dessous. | Selon le document | Présent |",
        "",
        "## Documentation (`documentation\\`)",
        "",
        "Chaque document existe en PDF et en Markdown (dans `documentation\\sources\\`). Les documents techniques sont en anglais ; ce sommaire est en français.",
        "",
        "| N° | Fichier | À quoi il sert | Pour qui |",
        "|---|---|---|---|",
    ]
    for name, _src, what, who in DOCS:
        lines.append(f"| {name[:2]} | `{name}.pdf` | {what} | {who} |")
    lines += [
        "",
        "## Captures d'écran (`documentation\\screenshots\\`)",
        "",
        "Les captures marquées « v1 » datent du 15 décembre et montrent encore les anciens mots (par exemple « Practice results », devenu « Validation de la détection »).",
        "",
        "| Fichier | Ce qu'il montre |",
        "|---|---|",
    ]
    for fname, cap in shot_rows:
        lines.append(f"| `{fname}` | {cap} |")
    if missing_shots:
        lines += ["", "Captures introuvables lors de la construction : " + ", ".join(f"`{m}`" for m in missing_shots) + "."]
    lines += [
        "",
        "## Règles respectées dans ce dossier",
        "",
        "- Données publiques de la BIS uniquement ; aucun secret, aucune clé, aucun e-mail personnel (les adresses hors domaines de démonstration sont masquées).",
        "- Rien ne provient de la liste scellée des points connus : seul le code d'évaluation d'AEGIS la lit, après le verrouillage des résultats.",
        "- La documentation est générée par `scripts/build_livrables.py` à partir des documents du projet ; elle peut être reconstruite après la recette finale.",
        "",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------- PDF

def print_pdfs(jobs: list[tuple[Path, Path, str]], date: str) -> list[str]:
    """jobs = (html file, pdf file, short label). Returns the names that failed."""
    from playwright.sync_api import sync_playwright

    failed: list[str] = []
    footer = ('<div style="font-size:7.5pt;color:#666;width:100%;padding:0 14mm;display:flex;'
              'justify-content:space-between;font-family:Segoe UI,Arial,sans-serif">'
              f'<span>{TEAM_LINE} · {html.escape(date)} · <span class="title"></span></span>'
              '<span>Page <span class="pageNumber"></span> / <span class="totalPages"></span></span></div>')
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="msedge", headless=True)
        except Exception:  # Edge not installed: Playwright's own Chromium
            browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        for html_file, pdf_file, label in jobs:
            try:
                page.goto(html_file.resolve().as_uri(), wait_until="load")
                page.pdf(path=str(pdf_file), format="A4", print_background=True, landscape=label in LANDSCAPE,
                         display_header_footer=True, header_template="<span></span>", footer_template=footer,
                         margin={"top": "14mm", "bottom": "16mm", "left": "12mm", "right": "12mm"})
                print(f"  PDF  {pdf_file.name}")
            except Exception as exc:  # keep going; report at the end
                failed.append(f"{label}: {exc}")
                print(f"  FAILED {label}: {exc}")
        browser.close()
    return failed


def clear_generated() -> None:
    """Remove only what this script generates (documentation/ and the top-level index)."""
    for p in OUT.glob("[0-9][0-9]_*.pdf"):
        p.unlink()
    for p in list(OUT.glob("00_LISEZ-MOI.*")):  # older layout kept the index here
        p.unlink()
    for p in SOURCES.glob("*.md"):
        p.unlink()
    for p in SHOTS_OUT.glob("*.png"):
        p.unlink()
    for p in LIVRABLES.glob("00_LISEZ-MOI.*"):
        p.unlink()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--no-pdf", action="store_true", help="write Markdown and HTML only")
    ap.add_argument("--date", default="16/12/2026", help="date printed on every page")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):  # Windows console: print arrows and accents safely
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    SOURCES.mkdir(parents=True, exist_ok=True)
    SHOTS_OUT.mkdir(parents=True, exist_ok=True)
    clear_generated()
    html_dir = OUT / "_html"
    html_dir.mkdir(exist_ok=True)

    link_map = {Path(src).name: f"{name}.pdf" for name, src, _w, _r in DOCS}
    md = Md(link_map)
    jobs: list[tuple[Path, Path, str]] = []
    failed: list[str] = []
    review: list[str] = []

    # 1-2. documents (cleaned copies)
    for name, src, _what, _who in DOCS:
        path = safe_source(src)
        if not path.exists():
            failed.append(f"{name}: source {src} not found")
            print(f"  MISSING {src}")
            continue
        text = redact(path.read_text(encoding="utf-8"))
        check_no_secret(src, text)
        text, done, unmatched = clean_text(src, text)
        (SOURCES / f"{name}.md").write_text(text, encoding="utf-8", newline="\n")
        title = first_title(text, name)
        hfile = html_dir / f"{name}.html"
        hfile.write_text(page_html(title, md.convert(text), args.date, f"{name[:2]} · {src}"), encoding="utf-8")
        jobs.append((hfile, OUT / f"{name}.pdf", name))
        print(f"  MD   {name}.md  <- {src}")
        for d in done:
            print(f"         removed {d}")
        for u in unmatched:
            msg = f"{src}: cleaning rule matched nothing: {u}"
            print(f"         WARNING {msg}")
            failed.append(msg)
        for w in hosting_words_left(text):
            review.append(f"{name}: {w}")

    # 3. screenshots
    shot_rows, missing = [], []
    react = PROJECT_ROOT / "docs" / "screenshots" / "react"
    for new, src, cap in SHOTS:
        s = react / src
        if s.exists():
            shutil.copy2(s, SHOTS_OUT / new)
            shot_rows.append((new, cap))
        else:
            missing.append(src)

    # 4. top-level index
    index = build_index(args.date, shot_rows, missing)
    check_no_secret("index", index)
    review += [f"00_LISEZ-MOI: {w}" for w in hosting_words_left(index)]
    (LIVRABLES / "00_LISEZ-MOI.md").write_text(index, encoding="utf-8", newline="\n")
    hidx = html_dir / "00_LISEZ-MOI.html"
    hidx.write_text(page_html("AEGIS – Livrables de l'équipe 6", Md({}).convert(index), args.date,
                              "00 · Sommaire").replace('lang="en"', 'lang="fr"'), encoding="utf-8")
    jobs.insert(0, (hidx, LIVRABLES / "00_LISEZ-MOI.pdf", "00_LISEZ-MOI"))

    if not args.no_pdf:
        failed += print_pdfs(jobs, args.date)
        shutil.rmtree(html_dir, ignore_errors=True)

    print(f"\nDone: {len(jobs)} documents, {len(shot_rows)} screenshots -> {LIVRABLES}")
    if review:
        print("\nTo review (hosting words still present after cleaning):\n  " + "\n  ".join(review))
    if missing:
        print("Screenshots not found: " + ", ".join(missing))
    if failed:
        print("Failures:\n  " + "\n  ".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

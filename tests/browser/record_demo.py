"""Record the AEGIS demo video (every feature, French screens, one switch to English). Owner: ui-ux-designer.

Run:  .venv\\Scripts\\python tests\\browser\\record_demo.py [--out livrables\\video] [--ffmpeg PATH] [--keep] [--encode-only]

What it does
- Copies the CURRENT working tree to a scratch folder (tests/browser/b6_smoke.archive_head: tracked + untracked,
  never data/sealed, users/ or secrets.local.env) and starts uvicorn on a free port from that copy, with EMPTY
  scratch folders for runs, governance, reviewer timing test, users and imports. The official runs/, config/,
  governance/, users/ and data/ of the project are never written.
- Demo accounts only (domain aegis.test): analyste.demo@ (viewer, reviewer, analyst), approbateur.demo@
  (viewer, approver) and admin.demo@ (superadmin). No real person's address is used or shown.
- The detection validation "Compare" step is done by the app's own evaluation code (aegis/evaluation): the
  copy's matching rule points to the project's sealed register by path. This script never opens it.
- The real model service is used: MINISTRAL_MODEL_API_KEY / AEGIS_MODEL_API_KEY are read from the project's
  secrets.local.env into the SERVER's environment only (never printed, never shown on screen).
- Drives the app with Playwright (Edge, 1280x720, video on), shows a French caption bar and a visible mouse
  pointer, and records the time of every chapter and every waiting part.
- Post-processing with ffmpeg (imageio-ffmpeg or --ffmpeg): waiting parts are sped up, then
  AEGIS_demo_FR.mp4 (H.264) + AEGIS_demo_FR.webm (the raw recording) + CHAPITRES.md are written to --out.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parents[1]
DOMAIN = "aegis.test"
ANALYST = f"analyste.demo@{DOMAIN}"
APPROVER = f"approbateur.demo@{DOMAIN}"
ADMIN = f"admin.demo@{DOMAIN}"
NEW_PERSON = f"lecteur.demo@{DOMAIN}"
RAW_ZIPS = [PROJECT_ROOT / "data" / "raw" / "WS_TC_csv_flat.zip", PROJECT_ROOT / "data" / "raw" / "WS_CREDIT_GAP_csv_flat.zip"]
W, H = 1280, 720
MODEL_WAIT_SPEED = 8.0
PIPELINE_WAIT_SPEED = 4.0

# --- scratch accounts BEFORE the helpers are imported (signin_helper keeps what is set)
_TMP = Path(tempfile.mkdtemp(prefix="aegis_demo_"))
_acc = yaml.safe_load((PROJECT_ROOT / "config" / "accounts_settings_v1.1.yaml").read_text(encoding="utf-8"))
_acc["accounts_settings"]["superadmin_email"] = ADMIN
_acc["accounts_settings"]["allowed_domains"] = [DOMAIN]
_acc["accounts_settings"]["users_dir"] = (_TMP / "users").as_posix()
(_TMP / "accounts.yaml").write_text(yaml.safe_dump(_acc, allow_unicode=True, sort_keys=False), encoding="utf-8")
os.environ["AEGIS_USERS_DIR"] = str(_TMP / "users")
os.environ["AEGIS_ACCOUNTS_SETTINGS"] = str(_TMP / "accounts.yaml")
os.environ["AEGIS_IMPORTS_DIR"] = str(_TMP / "imports")
(_TMP / "imports").mkdir()
for _k in ("DATABASE_URL", "AEGIS_PUBLIC_MODE", "AEGIS_MODEL_SERVICE_URL", "AEGIS_MODEL_SERVICE_PREFIX", "AEGIS_LLM_URL",
           "AEGIS_MODEL_SERVICE_SETTINGS", "AEGIS_IMPORT_SETTINGS"):
    os.environ.pop(_k, None)  # never the online database; the copy's own settings

sys.path.insert(0, str(HERE))
from b1_smoke import free_port  # noqa: E402
from b6_smoke import Server, archive_head  # noqa: E402
from signin_helper import ensure_account  # noqa: E402


# ----------------------------------------------------------------------------------------- scratch copy
def _load_model_keys() -> list[str]:
    """Key lines of secrets.local.env -> this process's environment (inherited by the server only)."""
    names = ("MINISTRAL_MODEL_API_KEY", "AEGIS_MODEL_API_KEY")
    found = []
    f = PROJECT_ROOT / "secrets.local.env"
    if not f.is_file():
        return found
    for line in f.read_text(encoding="utf-8").splitlines():
        if "=" not in line or line.lstrip().startswith("#"):
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        if k in names and v.strip() and not os.environ.get(k):
            os.environ[k] = v.strip().strip('"').strip("'")
            found.append(k)
    return found


def make_copy(tmp: Path) -> tuple[Path, dict]:
    root = archive_head(tmp, pin_profile=None)  # working tree copy, current default settings
    # a test settings version of the team (its header names a real person): not part of the demo copy
    v12 = root / "config" / "profile_bis_credit_v1.2.yaml"
    if v12.is_file():
        v12.unlink()
    # the copy's matching rule names the project's sealed register by path (read only by aegis/evaluation)
    rule = root / "config" / "matching_rule_v1.0.yaml"
    sealed = (PROJECT_ROOT / "data" / "sealed").as_posix()
    rule.write_text(rule.read_text(encoding="utf-8").replace("data/sealed/", sealed + "/"), encoding="utf-8")

    runs, rt, gov, cfg = tmp / "runs", tmp / "reviewer_time", tmp / "governance", tmp / "settings"
    for d in (runs, rt, gov, cfg):
        d.mkdir()

    def _y(p: Path) -> dict:
        return yaml.safe_load(p.read_text(encoding="utf-8"))

    def _dump(p: Path, data) -> Path:
        p.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
        return p

    r = _y(root / "config" / "reviewer_time_test_v1.0.yaml")
    r["reviewer_time_test"]["storage_dir"] = str(rt)
    g = _y(root / "config" / "governance_v1.0.yaml")
    g["governance"]["storage_dir"] = str(gov)
    a = _y(root / "config" / "app_settings_v1.0.yaml")
    for ds in a["datasets"].values():
        ds["file"], ds["meta"] = str(root / ds["file"]), str(root / ds["meta"])
    for k in ("default_profile", "catalogue", "evidence_checklist", "matching_rule"):
        a[k] = str(root / a[k])
    a["runs_dir"] = str(runs)
    a["reviewer_time_settings"] = str(_dump(cfg / "rt.yaml", r))
    a["governance_settings"] = str(_dump(cfg / "gov.yaml", g))
    return root, {"runs": runs, "rt": rt, "gov": gov, "app": _dump(cfg / "app.yaml", a)}


# ----------------------------------------------------------------------------------------- page helpers
INIT_JS = r"""
(() => {
  const RED = '#E60028';
  const style = () => {
    if (document.getElementById('__demo_style')) return;
    const s = document.createElement('style'); s.id = '__demo_style';
    s.textContent = `body{padding-bottom:104px!important}
      #__cap{position:fixed;left:0;right:0;bottom:0;z-index:2147483646;background:rgba(17,17,17,.94);color:#fff;
        font-family:Manrope,Inter,Arial,sans-serif;padding:14px 32px 16px 28px;border-left:10px solid ${RED};
        box-shadow:0 -4px 18px rgba(0,0,0,.25);pointer-events:none}
      #__cap b{display:block;font-size:26px;line-height:1.25;font-weight:800}
      #__cap span{display:block;font-size:17px;line-height:1.35;color:#D0D5DD;margin-top:4px}
      #__cur{position:fixed;z-index:2147483647;left:-60px;top:-60px;width:26px;height:26px;pointer-events:none;
        transform-origin:4px 4px;transition:transform .12s ease}
      #__cur.down{transform:scale(.8)}
      #__cur i{position:absolute;left:-14px;top:-14px;width:36px;height:36px;border-radius:50%;
        background:rgba(230,0,40,.28);opacity:0;transition:opacity .15s}
      #__cur.down i{opacity:1}`;
    document.head.appendChild(s);
  };
  const cursor = () => {
    let c = document.getElementById('__cur');
    if (!c) {
      c = document.createElement('div'); c.id = '__cur';
      c.innerHTML = '<i></i><svg width="26" height="26" viewBox="0 0 26 26"><path d="M3 2 L3 21 L8 16 L12 24 L15.5 22.5 L11.5 14.5 L18.5 14.5 Z" fill="#111" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg>';
      document.body.appendChild(c);
      const p = JSON.parse(sessionStorage.getItem('__cur') || 'null');
      if (p) { c.style.left = p[0] + 'px'; c.style.top = p[1] + 'px'; }
    }
    return c;
  };
  window.__showCap = (v) => {
    style();
    let el = document.getElementById('__cap');
    if (!v || !v[0]) { if (el) el.remove(); return; }
    if (!el) { el = document.createElement('div'); el.id = '__cap'; document.body.appendChild(el); }
    el.innerHTML = '';
    const b = document.createElement('b'); b.textContent = v[0]; el.appendChild(b);
    if (v[1]) { const s = document.createElement('span'); s.textContent = v[1]; el.appendChild(s); }
  };
  const boot = () => {
    style(); cursor();
    const v = JSON.parse(sessionStorage.getItem('__cap') || 'null');
    if (v) window.__showCap(v);
  };
  document.addEventListener('mousemove', (e) => {
    if (!document.body) return;
    const c = cursor(); c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px';
    sessionStorage.setItem('__cur', JSON.stringify([e.clientX, e.clientY]));
  }, true);
  document.addEventListener('mousedown', () => document.body && cursor().classList.add('down'), true);
  document.addEventListener('mouseup', () => document.body && cursor().classList.remove('down'), true);
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
})();
"""


class Demo:
    def __init__(self, page, base: str):
        self.page, self.base = page, base
        self.t0 = time.monotonic()
        self.chapters: list[tuple[str, float]] = []
        self.fast: list[tuple[float, float, float]] = []
        self.problems: list[str] = []
        self._fast_start: float | None = None

    # time and marks
    def now(self) -> float:
        return time.monotonic() - self.t0

    def chapter(self, title: str) -> None:
        self.chapters.append((title, self.now()))
        print(f"[{self.now():6.1f}s] {title}", flush=True)

    def fast_begin(self, speed: float) -> None:
        self._fast_start = self.now()
        self._fast_speed = speed

    def fast_end(self) -> None:
        if self._fast_start is not None:
            end = self.now()
            if end - self._fast_start > 2:
                self.fast.append((self._fast_start, end, self._fast_speed))
        self._fast_start = None

    # screen helpers
    def cap(self, title: str, sub: str | None = None) -> None:
        self.page.evaluate("v => { sessionStorage.setItem('__cap', JSON.stringify(v)); window.__showCap && window.__showCap(v); }",
                           [title, sub])

    def wait(self, s: float) -> None:
        time.sleep(s)

    def goto(self, path: str) -> None:
        self.page.goto(self.base + path, wait_until="networkidle")
        self.wait(0.8)

    def move(self, loc, pause: float = 0.35) -> None:
        loc.scroll_into_view_if_needed(timeout=15000)
        box = loc.bounding_box()
        if box:
            self.page.mouse.move(box["x"] + min(box["width"] / 2, 60), box["y"] + box["height"] / 2, steps=22)
        self.wait(pause)

    def click(self, loc, pause: float = 0.6) -> None:
        loc.wait_for(state="visible", timeout=20000)
        self.move(loc)
        loc.click()
        self.wait(pause)

    def type(self, loc, text: str) -> None:
        self.click(loc, 0.2)
        loc.fill("")
        loc.press_sequentially(text, delay=45)
        self.wait(0.4)

    def scroll(self, dy: int, steps: int = 6) -> None:
        for _ in range(steps):
            self.page.mouse.wheel(0, dy / steps)
            self.wait(0.12)
        self.wait(0.5)

    def top(self) -> None:
        self.page.evaluate("window.scrollTo({top: 0, behavior: 'smooth'})")
        self.wait(0.7)

    def text_in_main(self, t: str, timeout: float = 20) -> bool:
        try:
            self.page.wait_for_function("t => (document.querySelector('main')?.innerText || '').includes(t)", arg=t,
                                        timeout=timeout * 1000)
            return True
        except Exception:  # noqa: BLE001
            return False

    def step(self, name: str, fn) -> None:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            self.problems.append(f"{name}: {type(exc).__name__}: {str(exc).splitlines()[0][:220]}")
            print(f"  PROBLEM {self.problems[-1]}", flush=True)
            self.fast_end()

    def privacy_check(self, where: str) -> None:
        """Only demo addresses may be on screen."""
        mails = set(re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", self.page.locator("body").inner_text()))
        bad = sorted(m for m in mails if not m.endswith("@" + DOMAIN) and not m.endswith("@societe-generale.fr"))
        if bad:
            self.problems.append(f"privacy ({where}): address(es) on screen: {len(bad)}")


# ----------------------------------------------------------------------------------------- the demo
def run_demo(d: Demo) -> None:  # noqa: C901 - one linear script, chapter by chapter
    page = d.page
    main = page.locator("main")
    state: dict = {}

    def sign_in(email: str, title: str, sub: str) -> None:
        d.goto("/sign-in")
        d.cap(title, sub)
        d.type(page.locator("#signin-email"), email)
        d.click(page.locator("main button[type='submit']"), 1.2)
        page.locator("#account-button").wait_for(timeout=20000)
        d.wait(1.0)

    def sign_out() -> None:
        d.click(page.locator("#account-button"), 0.5)
        d.click(page.get_by_role("menuitem", name="Se déconnecter"), 1.0)
        page.locator("#signin-email").wait_for(timeout=15000)

    def start_check(dataset_value: str, caption: str, sub: str) -> None:
        d.goto("/")
        d.cap(caption, sub)
        d.scroll(420)
        d.click(page.locator("label", has=page.locator(f"input[name='dataset'][value='{dataset_value}']")).first, 0.8)
        d.click(page.get_by_role("button", name="Lancer la vérification →"), 1.0)
        page.locator("#progress-title").wait_for(timeout=20000)
        d.cap(caption, "Les 6 étapes s'enchaînent : ouvrir le fichier, qualité, détection, explication, revue, dossier de preuves (accéléré)")
        d.wait(2.0)
        d.fast_begin(PIPELINE_WAIT_SPEED)
        page.get_by_role("heading", name="Votre vérification est prête").wait_for(timeout=240000)
        d.fast_end()
        d.wait(2.5)

    # ---- 0. title + sign-in
    d.chapter("Connexion et rôles")
    d.goto("/sign-in")
    d.cap("AEGIS – démonstration complète",
          "Trouver, expliquer, prouver : contrôle des données publiques de crédit de la BRI")
    d.wait(4)
    sign_in(ANALYST, "1. Connexion avec un compte de démonstration",
            "Pas de mot de passe : un administrateur ajoute la personne et lui donne ses rôles")
    d.cap("1. Connexion : les rôles du compte sont affichés en haut",
          "Lecteur, réviseur, analyste : chaque bouton vérifie le droit correspondant")
    d.move(page.locator("header [role='group']").first, 1.5)
    d.click(page.locator("#account-button"), 1.8)
    page.keyboard.press("Escape")
    d.wait(0.6)

    # ---- 1. start a check on the reference data
    d.chapter("Lancer une vérification (données BIS de référence)")
    d.step("reference check", lambda: start_check(
        "reference", "2. Lancer une vérification sur les données BIS de référence",
        "Données publiques de la BRI : crédit, crédit/PIB et écart de crédit, 6 pays, 2010 à 2026"))
    d.scroll(300)
    d.wait(2)

    # ---- 2. alert list
    d.chapter("Points à vérifier : liste, classement et filtres")

    def alerts():
        d.goto("/alerts")
        d.cap("3. Points à vérifier : les alertes classées par importance",
              "Une alerte est un point possible à vérifier, jamais une erreur prouvée – c'est une personne qui décide")
        page.locator("tr[data-alert-row]").first.wait_for(timeout=20000)
        d.wait(1.5)
        d.scroll(450)
        d.wait(1.5)
        d.top()
        d.cap("3. Filtres : pays, trimestres, importance, méthode, décision",
              "Exemple : uniquement la France, puis uniquement « À voir en premier »")
        country = main.locator("select").filter(has=page.locator("option[value='FR']")).first
        d.move(country)
        country.select_option("FR")
        d.wait(1.8)
        sev = main.locator("select").filter(has=page.locator("option[value='High']")).first
        d.move(sev)
        sev.select_option("High")
        d.wait(2.2)
        sev.select_option("")
        country.select_option("")
        d.wait(1.0)
    d.step("alerts", alerts)

    # ---- 3. alert detail
    d.chapter("Détail d'une alerte : explication, graphique, chiffres")

    def detail():
        row = page.locator("tr[data-alert-row]").first
        d.click(row, 1.5)
        page.wait_for_url(lambda u: "/alerts/" in u, timeout=15000)
        state["alert_url"] = page.url.replace(d.base, "")
        d.cap("4. L'alerte expliquée en français, en moins de 80 mots",
              "Le texte officiel (anglais), tel qu'enregistré dans le dossier de preuves, reste consultable")
        d.wait(2.5)
        off = page.locator("summary", has_text="Voir le texte officiel")
        if off.count():
            d.click(off.first, 2.5)
        d.cap("4. Écart par rapport à la normale et évolution du chiffre dans le temps",
              "Bande grise : la plage habituelle ; point rouge : le trimestre signalé ; méthodes qui l'ont trouvé")
        aside = page.locator("aside").first
        box = aside.bounding_box() if aside.count() else None
        if box:
            page.mouse.move(box["x"] + box["width"] / 2, box["y"] + 300, steps=15)
        d.scroll(380)
        d.wait(2.5)
        d.scroll(380)
        d.wait(2.0)
    d.step("detail", detail)

    # ---- 4. model opinions (controls/plausibility + Ministral in French)
    d.chapter("Avis des modèles expérimentaux et Ministral (français)")

    def ministral_fr():
        ask = page.get_by_role("button", name="Demander aux modèles")
        if ask.count() and ask.first.is_enabled():
            d.cap("5. Avis expérimental des modèles de l'équipe",
                  "Les contrôles qui correspondent à l'alerte et la plausibilité du mouvement – pour information seulement")
            d.click(ask.first, 0.5)
            d.fast_begin(PIPELINE_WAIT_SPEED)
            try:
                page.get_by_text("Contrôles qui correspondent", exact=False).first.wait_for(timeout=90000)
            except Exception:  # noqa: BLE001
                pass
            d.fast_end()
            d.wait(3.0)
        btn = page.get_by_role("button", name=re.compile(r"Interroger (à nouveau )?le modèle de langage"))
        d.cap("5. Ministral 8B, le modèle de langage de l'équipe",
              "Il lit l'alerte, nomme le contrôle qui lui semble correspondre et propose une explication courte")
        d.click(btn.first, 0.8)
        d.cap("5. Attente de la réponse du modèle (~50 s) accélérée", "La question part avec la langue de l'écran : français")
        d.fast_begin(MODEL_WAIT_SPEED)
        page.get_by_text("Ce que dit et propose le modèle").first.wait_for(timeout=300000)
        d.fast_end()
        d.cap("5. Réponse de Ministral en français",
              "Contrôle choisi, accord ou non avec AEGIS, explication et prochaine étape – n'influence ni le score ni la revue")
        d.wait(1.0)
        d.click(page.locator("summary", has_text="Ce que dit et propose le modèle").first, 1.0)
        d.scroll(300)
        d.wait(5.0)
    d.step("ministral fr", ministral_fr)

    # ---- 5. decide: refusal, then valid decision, close review -> evidence v2
    d.chapter("Vous décidez : champs obligatoires, décision, dossier v2")

    def decide():
        link = page.get_by_role("link", name="Décider →")
        d.click(link.first, 1.5)
        page.wait_for_url(lambda u: "/decide/" in u, timeout=15000)
        save = page.get_by_role("button", name="Enregistrer ma décision")
        save.wait_for(timeout=15000)
        d.cap("6. Vous décidez : quatre réponses possibles",
              "Vrai problème, mouvement normal, fausse alerte ou décider plus tard – chacune demande ses propres champs")
        d.wait(2.5)
        d.cap("6. Un champ obligatoire manque : la décision est refusée", "Rien n'est enregistré tant que la décision n'est pas complète")
        d.click(save, 1.0)
        page.locator("#f-status-error").wait_for(timeout=10000)
        d.wait(2.0)
        d.click(page.locator("[role='radiogroup'] label", has_text="Vrai problème").first, 1.0)
        d.click(save, 1.2)
        d.wait(1.8)
        d.cap("6. Une décision complète est enregistrée (version 1), au nom de la personne connectée",
              "Pourquoi, et quelle action proposer : chaque décision est gardée comme une nouvelle version")
        d.type(page.locator("#f-reason"), "Hausse isolée de l'écart de crédit, non confirmée par les séries voisines.")
        d.type(page.locator("#f-proposed_action"), "Demander la confirmation à la source (BRI) avant publication.")
        d.click(save, 0.5)
        page.get_by_text("Enregistrée en version 1").first.wait_for(timeout=15000)
        d.wait(2.5)
        d.goto("/decide")
        d.cap("6. Clôturer la revue : AEGIS crée la version 2 du dossier de preuves",
              "L'ancienne version est gardée ; les alertes non décidées restent marquées « pas décidées »")
        close = page.get_by_role("button", name="Clôturer la revue et mettre à jour le dossier de preuves")
        d.move(close, 1.5)
        close.click()
        d.text_in_main("version 2", 90)
        d.wait(3.0)
    d.step("decide", decide)

    # ---- 6. evidence pack, verify, replay
    d.chapter("Dossier de preuves : complétude, empreintes, relance")

    def proof():
        d.goto("/proof")
        d.cap("7. Dossier de preuves : 100 % complet, version 2",
              "Entrées, réglages, versions des logiciels, alertes, décisions et la liste de tous les fichiers")
        d.wait(3.0)
        d.cap("7. Contrôler les fichiers : chaque fichier est comparé à son empreinte SHA-256",
              "Si un seul octet change, le contrôle le montre")
        d.click(page.get_by_role("button", name="Contrôler les fichiers"), 0.5)
        d.text_in_main("Chaque fichier correspond à son empreinte", 60)
        d.wait(2.5)
        d.cap("7. Relancer : la même vérification est refaite et comparée",
              "Mêmes identifiants d'alerte, écarts de score au plus 1e-9 (accéléré)")
        d.click(page.get_by_role("button", name="Relancer"), 0.5)
        d.fast_begin(PIPELINE_WAIT_SPEED)
        d.text_in_main("Mêmes résultats", 240) or d.text_in_main("ne sont pas les mêmes", 5)
        d.fast_end()
        d.wait(3.5)
        d.cap("7. Pour les auditeurs : contrôles du dossier, fichiers et empreintes",
              "Le dossier se télécharge en ZIP, avec la liste des empreintes")
        d.click(page.locator("summary", has_text="Pour les auditeurs").first, 1.0)
        d.scroll(500)
        d.wait(3.0)
    d.step("proof", proof)

    # ---- 7. English: same screens, Ministral in English
    d.chapter("Application bilingue : anglais, Ministral en anglais")

    def english():
        if not state.get("alert_url"):
            return
        d.goto(state["alert_url"])
        d.cap("8. Application bilingue : passage en anglais", "Toutes les pages, messages et contrôles existent en anglais et en français")
        d.click(page.locator("header button[lang='en']").first, 2.0)
        d.cap("8. The same alert in English", "Explanation, chart and control names follow the screen language")
        d.wait(2.5)
        btn = page.get_by_role("button", name=re.compile(r"Ask the language model"))
        d.scroll(500)
        d.click(btn.first, 0.8)
        d.cap("8. Ministral asked in English (~50 s wait, sped up)", "The question is sent with the screen language: English")
        d.fast_begin(MODEL_WAIT_SPEED)
        page.wait_for_function("() => !(document.querySelector('main')?.innerText || '').includes('Asking the language model')",
                               timeout=300000)
        d.fast_end()
        d.cap("8. Ministral's answer in English", "Control name and stage in English; the model's text in the requested language")
        sm = page.locator("summary", has_text="What the model says and suggests")
        if sm.count():
            d.click(sm.first, 1.0)
        d.wait(5.0)
        d.click(page.locator("header button[lang='fr']").first, 1.5)
    d.step("english", english)

    # ---- 8. detection validation: check on the validation data, lock, compare
    d.chapter("Validation de la détection : verrouiller, comparer")

    def validation():
        start_check("test", "9. Validation de la détection : vérification sur les données de validation",
                    "Une copie des données avec des points connus et enregistrés ; leur liste est scellée")
        d.goto("/validation")
        d.cap("9. Validation de la détection", "AEGIS a cherché sans voir la liste scellée")
        d.wait(2.0)
        d.cap("9. Verrouiller les résultats", "La liste des alertes est enregistrée avec une empreinte : elle ne peut plus changer sans que cela se voie")
        d.click(page.get_by_role("button", name="Verrouiller les résultats"), 0.5)
        d.text_in_main("Partie 2 sur 2", 60)
        d.wait(2.0)
        d.cap("9. Comparer avec la liste scellée", "La liste est ouverte pour la première fois et comparée aux alertes verrouillées")
        d.click(page.get_by_role("button", name="Comparer avec la liste scellée"), 0.5)
        page.get_by_role("heading", name="Résultat de la validation").wait_for(timeout=120000)
        d.top()
        d.cap("9. Résultat : points connus trouvés, rappel et précision",
              "Chaque alerte sans point connu reste un problème possible à examiner par une personne")
        d.wait(4.5)
        d.scroll(600)
        d.wait(3.0)
        d.scroll(700)
        d.wait(2.5)
    d.step("validation", validation)

    # ---- 9. BIS import + check on the imported file
    d.chapter("Import des fichiers BIS et vérification du fichier importé")

    def bis_import():
        d.goto("/")
        d.cap("10. Importer de nouvelles données : les fichiers téléchargés sur le portail de la BRI",
              "WS_TC et WS_CREDIT_GAP, en .zip tels quels : AEGIS les convertit avec les réglages en vigueur")
        d.scroll(420)
        d.click(page.locator("label", has=page.locator("input[name='dataset'][value='imported']")).first, 1.0)
        d.move(page.locator("label[for='import-file']"), 1.0)
        page.locator("#import-file").set_input_files([str(p) for p in RAW_ZIPS])
        page.get_by_text("WS_TC_csv_flat.zip → WS_TC").first.wait_for(timeout=90000)
        d.cap("10. Fichiers convertis : lignes gardées et lues, origine de chaque fichier",
              "Les originaux ne sont pas gardés ; leurs noms et empreintes sont enregistrés")
        d.move(page.get_by_text("WS_TC_csv_flat.zip → WS_TC").first, 4.0)
        d.click(page.get_by_role("button", name="Lancer la vérification →"), 1.0)
        page.locator("#progress-title").wait_for(timeout=20000)
        d.cap("10. Vérification du fichier importé (accéléré)", "Les mêmes contrôles que pour les données de référence")
        d.fast_begin(PIPELINE_WAIT_SPEED)
        page.get_by_role("heading", name="Votre vérification est prête").wait_for(timeout=240000)
        d.fast_end()
        d.wait(3.0)
    d.step("import", bis_import)

    # ---- 10. all checks + trends
    d.chapter("Toutes les vérifications et évolution dans le temps")

    def history():
        d.goto("/checks")
        d.cap("11. Toutes les vérifications, les plus récentes d'abord",
              "Données utilisées, alertes, décisions, complétude du dossier, verrouillée / comparée")
        d.wait(3.5)
        d.goto("/trends")
        d.cap("11. Évolution dans le temps", "Points à vérifier, dossiers de preuves complets et décisions, vérification après vérification")
        d.wait(2.5)
        d.scroll(600)
        d.wait(2.5)
    d.step("history", history)

    # ---- 11. reviewer timing test
    d.chapter("Test de chronométrage du réviseur")

    def timing():
        d.goto("/timing-test")
        d.cap("12. Test de chronométrage : combien de temps pour décider ?",
              "Format A (lieu, trimestre, score) contre format B (explication AEGIS) – ici en répétition")
        d.wait(2.0)
        go = page.get_by_role("button", name="Préparer et commencer →")
        d.click(go, 1.5)
        start = page.get_by_role("button", name=re.compile(r"^Commencer"))
        d.click(start.first, 1.2)
        for _ in range(3):
            choice = main.locator("fieldset button:not([disabled])").first
            choice.wait_for(timeout=15000)
            d.wait(1.5)
            d.click(choice, 1.2)
        d.wait(1.5)
    d.step("timing", timing)

    # ---- 12. settings: limits, controls catalogue, change request (analyst)
    d.chapter("Réglages : limites, catalogue des contrôles, demande de modification")

    def settings_request():
        d.goto("/settings")
        d.cap("13. Réglages et modifications : les limites utilisées aujourd'hui",
              "Chaque réglage vient d'un fichier versionné ; rien n'est écrit en dur")
        d.wait(2.0)
        d.scroll(700)
        d.wait(1.5)
        sm = page.locator("summary", has_text="la liste des contrôles").first
        d.click(sm, 1.0)
        d.cap("13. Catalogue des contrôles, noms en français", "Identifiant, objectif, étape, conséquence en cas d'échec et responsable")
        d.type(page.locator("#control-search"), "DT-0")
        d.wait(3.0)
        page.locator("#control-search").fill("")
        d.goto("/settings")
        d.cap("13. Demander une modification (règle des quatre yeux)",
              "Une nouvelle version est créée et testée ; elle n'est utilisée qu'après l'accord d'un approbateur")
        param = page.locator("#chg-param")
        d.move(param, 0.6)
        param.select_option("evidence.retention_years")
        d.wait(1.0)
        d.type(page.locator("#chg-value"), "12")
        d.type(page.locator("#chg-reason"), "Durée de conservation alignée sur la politique interne d'archivage.")
        d.click(page.get_by_role("button", name="Demander cette modification"), 0.5)
        d.fast_begin(PIPELINE_WAIT_SPEED)
        d.text_in_main("En attente d'approbation", 240)
        d.fast_end()
        d.cap("13. La demande attend l'accord d'une autre personne",
              "Le test de sécurité (non-régression) a été lancé sur les données d'origine")
        d.scroll(500)
        d.wait(3.0)
    d.step("settings request", settings_request)

    # ---- 13. approver approves
    d.chapter("Double validation : l'approbateur approuve")

    def approve():
        sign_out()
        sign_in(APPROVER, "14. Connexion de l'approbateur", "Une autre personne, avec le rôle Approbateur")
        d.goto("/settings")
        d.cap("14. L'approbateur examine la demande et l'approuve", "Le demandeur ne peut jamais approuver sa propre demande")
        appr = page.get_by_role("button", name="Approuver").first
        d.click(appr, 1.0)
        note = page.locator("textarea[id^='appr-']").first
        d.type(note, "Vérifié avec la politique d'archivage.")
        d.click(page.get_by_role("button", name="Approuver et mettre en service"), 0.5)
        d.text_in_main("Approuvée", 60)
        d.wait(3.0)
    d.step("approve", approve)

    # ---- 14. access management (superadmin)
    d.chapter("Gestion d'accès (administrateur)")

    def access():
        sign_out()
        sign_in(ADMIN, "15. Connexion de l'administrateur", "Gestion des personnes et de leurs rôles")
        d.goto("/settings")
        head = page.get_by_role("heading", name="Gestion d'accès")
        d.move(head, 0.5)
        d.cap("15. Gestion d'accès : ajouter une personne et choisir ses rôles",
              "Seules les adresses du domaine autorisé peuvent recevoir un compte")
        d.type(page.locator("#new-user-email"), NEW_PERSON)
        box = page.locator("form label", has_text="Lecteur").locator("input[type='checkbox']").first
        if box.count() and not box.is_checked():
            d.click(page.locator("form label", has_text="Lecteur").first, 0.6)
        d.click(page.get_by_role("button", name="Ajouter cette personne"), 0.5)
        d.text_in_main(NEW_PERSON, 20)
        d.wait(3.0)
        d.scroll(400)
        d.wait(2.0)
    d.step("access", access)

    # ---- the end
    d.chapter("Fin")
    d.goto("/")
    d.cap("AEGIS : trouver, expliquer, prouver", "Données publiques de la BRI · chaque alerte expliquée · chaque décision prouvée et rejouable")
    d.wait(5.0)
    d.privacy_check("end")


# ----------------------------------------------------------------------------------------- video
def ffmpeg_exe(given: str | None) -> str | None:
    if given:
        return given
    try:
        import imageio_ffmpeg  # type: ignore

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        return shutil.which("ffmpeg")


def video_duration(ff: str, path: Path) -> float:
    out = subprocess.run([ff, "-i", str(path)], capture_output=True, text=True).stderr
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", out)
    if m and m.group(1) != "N/A":
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    # webm from the browser may have no duration: decode to count
    out = subprocess.run([ff, "-i", str(path), "-f", "null", "-"], capture_output=True, text=True).stderr
    times = re.findall(r"time=(\d+):(\d+):([\d.]+)", out)
    h, mi, s = times[-1]
    return int(h) * 3600 + int(mi) * 60 + float(s)


def build_segments(total: float, fast: list[tuple[float, float, float]], offset: float) -> list[tuple[float, float, float]]:
    segs, cur = [], 0.0
    for a, b, sp in sorted(fast):
        a, b = max(0.0, a + offset), min(total, b + offset)
        if b <= a:
            continue
        if a > cur:
            segs.append((cur, a, 1.0))
        segs.append((a, b, sp))
        cur = b
    if cur < total:
        segs.append((cur, total, 1.0))
    return segs


def out_time(t: float, segs: list[tuple[float, float, float]]) -> float:
    acc = 0.0
    for a, b, sp in segs:
        if t >= b:
            acc += (b - a) / sp
        else:
            if t > a:
                acc += (t - a) / sp
            break
    return acc


def encode(ff: str, src: Path, dst: Path, segs: list[tuple[float, float, float]]) -> None:
    parts, labels = [], []
    for i, (a, b, sp) in enumerate(segs):
        parts.append(f"[0:v]trim=start={a:.3f}:end={b:.3f},setpts=(PTS-STARTPTS)/{sp:g},fps=25[v{i}]")
        labels.append(f"[v{i}]")
    graph = ";".join(parts) + ";" + "".join(labels) + f"concat=n={len(segs)}:v=1:a=0,scale={W}:{H},format=yuv420p[out]"
    script = dst.with_suffix(".filter.txt")
    script.write_text(graph, encoding="utf-8")
    tail = ["-map", "[out]", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-movflags", "+faststart", str(dst)]
    # ffmpeg 7+ reads a filter graph from a file with "-/filter_complex"; older ones with "-filter_complex_script"
    r = subprocess.run([ff, "-y", "-i", str(src), "-/filter_complex", str(script)] + tail, capture_output=True, text=True)
    if r.returncode != 0 and "Unrecognized option" in r.stderr:
        r = subprocess.run([ff, "-y", "-i", str(src), "-filter_complex_script", str(script)] + tail,
                           capture_output=True, text=True)
    script.unlink(missing_ok=True)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg failed: " + r.stderr[-800:])


def mmss(t: float) -> str:
    return f"{int(t // 60):02d}:{int(round(t % 60)):02d}" if round(t % 60) < 60 else f"{int(t // 60) + 1:02d}:00"


# ----------------------------------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(PROJECT_ROOT / "livrables" / "video"))
    ap.add_argument("--ffmpeg", default=None)
    ap.add_argument("--keep", action="store_true", help="keep the scratch folder")
    ap.add_argument("--encode-only", action="store_true",
                    help="no recording: encode OUT/AEGIS_demo_FR.webm again with OUT/timing.json")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    ff = ffmpeg_exe(args.ffmpeg)
    if not ff:
        print("ffmpeg not found: pip install imageio-ffmpeg (or pass --ffmpeg)")
        return 2
    if args.encode_only:
        shutil.rmtree(_TMP, ignore_errors=True)
        return finish(ff, out, json.loads((out / "timing.json").read_text(encoding="utf-8")))

    keys = _load_model_keys()
    print(f"model keys loaded into the server environment: {len(keys)} (values never shown)")
    root, sc = make_copy(_TMP)
    for email, roles in ((ANALYST, ["viewer", "reviewer", "analyst"]), (APPROVER, ["viewer", "approver"])):
        ensure_account(email, roles)
    srv = Server(root, sc, free_port(), _TMP / "server.log")
    srv.start(timeout=90)
    vids = _TMP / "video"
    from playwright.sync_api import sync_playwright

    demo = None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="msedge", headless=True)
            ctx = browser.new_context(viewport={"width": W, "height": H}, record_video_dir=str(vids),
                                      record_video_size={"width": W, "height": H}, locale="fr-FR")
            ctx.add_init_script("try { if (!localStorage.getItem('aegis_lang')) localStorage.setItem('aegis_lang', 'fr'); } catch (e) {}")
            ctx.add_init_script(INIT_JS)
            page = ctx.new_page()
            demo = Demo(page, srv.base)
            run_demo(demo)
            page.wait_for_timeout(800)
            raw = Path(page.video.path())
            ctx.close()
            browser.close()
    finally:
        srv.stop()

    shutil.copyfile(raw, out / "AEGIS_demo_FR.webm")
    # the timing data is kept so the encoding can be redone without recording again (--encode-only)
    (out / "timing.json").write_text(json.dumps({"recorded_s": demo.now(), "fast": demo.fast, "chapters": demo.chapters,
                                                 "problems": demo.problems}, ensure_ascii=False, indent=1),
                                     encoding="utf-8")
    if not args.keep:
        shutil.rmtree(_TMP, ignore_errors=True)
    else:
        print("scratch kept:", _TMP)
    return finish(ff, out, json.loads((out / "timing.json").read_text(encoding="utf-8")))


def finish(ff: str, out: Path, tm: dict) -> int:
    """AEGIS_demo_FR.mp4 (waiting parts sped up) + CHAPITRES.md + chapters.json from the raw recording."""
    src = out / "AEGIS_demo_FR.webm"
    total = video_duration(ff, src)
    offset = max(0.0, total - float(tm["recorded_s"]))  # the video starts a little before t0
    segs = build_segments(total, [tuple(x) for x in tm["fast"]], offset)
    chapters = [(str(c), float(t)) for c, t in tm["chapters"]]
    problems = tm.get("problems") or []
    mp4 = out / "AEGIS_demo_FR.mp4"
    encode(ff, src, mp4, segs)
    final = video_duration(ff, mp4)

    lines = ["# AEGIS – vidéo de démonstration : chapitres", "",
             f"Fichier : `AEGIS_demo_FR.mp4` (H.264, {W}×{H}, {mmss(final)}). Source brute : `AEGIS_demo_FR.webm` "
             f"({mmss(total)}, sans accélération).", "",
             "Les attentes des réponses du modèle de langage (environ 1 à 2 minutes chacune) sont accélérées "
             f"(×{MODEL_WAIT_SPEED:g}) dans la vidéo MP4 ; une légende le signale à l'écran. Comptes de démonstration "
             "uniquement (domaine aegis.test), serveur et dossiers de travail temporaires : aucune vérification "
             "officielle n'a été modifiée.", "",
             "| Début | Chapitre |", "|---|---|"]
    for title, t in chapters:
        lines.append(f"| {mmss(out_time(t + offset, segs))} | {title} |")
    lines += ["", "Enregistrée avec `tests/browser/record_demo.py` (Playwright + ffmpeg)."]
    (out / "CHAPITRES.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "chapters.json").write_text(json.dumps({"duration_s": round(final, 1), "raw_s": round(total, 1),
                                                   "chapters": [[c, round(out_time(t + offset, segs), 1)] for c, t in chapters],
                                                   "problems": problems}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"MP4 {mp4} {final:.0f} s (raw {total:.0f} s)")
    for title, t in chapters:
        print(f"  {mmss(out_time(t + offset, segs))}  {title}")
    print("problems:", problems or "none")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())

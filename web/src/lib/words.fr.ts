/**
 * AEGIS – French words (same simple-words rule as words.ts, docs/05_UI_REDESIGN.md section 5).
 *
 * Three parts:
 *  1. FR_DICTS / SCREENS_FR / ROLES_FR / TEXT_FR: French for every entry of words.ts (same kinds and
 *     codes). Only `label` and `help` are translated: the official term (small grey text) is the
 *     term stored in the data and stays as words.ts has it.
 *  2. UI_FR: every fixed sentence written in the pages and components. The key IS the English text
 *     (with {placeholders}); t() only accepts these keys, so a sentence without French breaks the
 *     TypeScript build. English is the key itself, so English never needs a second copy.
 *  3. FR_FIELD_LABELS: French for the aegis review field names used in API messages.
 *
 * Rules: plain French, vouvoiement, short sentences. An alert is a point to check, never an error
 * ("alerte" / "point à vérifier", never "erreur" for an alert). "Erreur cachée" is only used for the
 * mistakes hidden on purpose in the test data. Codes stay as they are (M2, DT-01, AN03, EV-03, run IDs,
 * file names). Write a normal space before : ; ? ! and inside « » – i18n.tsx turns it into the
 * non-breaking space French typography needs.
 */
import type { DICTS, RoleCode, ScreenKey, WordKind } from "./words";
import { TEXT } from "./words";

export interface FrWord {
  /** Simple label shown first. */
  label: string;
  /** One-line help sentence (only where words.ts has one). */
  help?: string;
}

/** Same kinds and the same codes as words.ts DICTS: a missing or extra code fails the build. */
type FrDicts = { [K in WordKind]: { [C in keyof (typeof DICTS)[K]]: FrWord } };

/* ----------------------------------------------------------------- 1. words.ts */
export const SCREENS_FR: Record<ScreenKey, string> = {
  home: "Lancer une vérification",
  alerts: "Points à vérifier",
  decide: "Vous décidez",
  proof: "Dossier de preuves",
  practice: "Résultats du test",
  checks: "Toutes les vérifications",
  timing: "Test de chronométrage",
  trends: "Évolution dans le temps",
  settings: "Réglages et modifications",
};

export const ROLES_FR: Record<RoleCode, string> = {
  reviewer: "Réviseur",
  production_analyst: "Analyste de production",
  control_owner: "Responsable du contrôle",
  auditor: "Auditeur",
  data_specialist: "Spécialiste des données",
};

export const TEXT_FR: Record<keyof typeof TEXT, string> = {
  tagline: "Trouver · Expliquer · Prouver",
  alertNote: "Chaque alerte est un point à vérifier, pas une erreur prouvée – c'est vous qui décidez.",
  auditorPrefix: "Détail technique pour les auditeurs :",
  genericError: "Un problème est survenu. Veuillez réessayer dans un instant.",
  serverDown: "AEGIS ne répond pas. Vérifiez que l'application a été lancée avec run_app.bat, puis actualisez cette page.",
};

export const FR_DICTS = {
  status: {
    New: { label: "Pas encore décidé", help: "Personne n'a encore décidé pour cette alerte." },
    "Confirmed anomaly": { label: "Vrai problème", help: "Le chiffre est faux et doit être corrigé." },
    "Expected movement": { label: "Mouvement normal", help: "Inhabituel, mais il y a une bonne raison." },
    "False positive": { label: "Fausse alerte", help: "Finalement, rien d'inhabituel ici." },
    Deferred: { label: "Décider plus tard", help: "J'ai d'abord besoin de plus d'informations." },
  },

  importance: {
    High: { label: "À voir en premier" },
    Medium: { label: "À voir bientôt" },
    Low: { label: "Pour info" },
  },

  reason: {
    CROSS_SERIES_INCONSISTENCY: { label: "Crédit et ratio ne concordent pas" },
    POINT_SPIKE: { label: "Hausse soudaine" },
    POINT_DROP: { label: "Baisse soudaine" },
    PERSISTENT_SHIFT: { label: "Saut qui dure" },
    PEER_DIVERGENCE: { label: "Différent des autres pays" },
    UNUSUAL_COMBINATION: { label: "Combinaison inhabituelle de mouvements" },
    STALE_SERIES: { label: "Même valeur répétée" },
    MISSING_PERIOD: { label: "Un trimestre manque" },
    MISSING_VALUE: { label: "Une valeur est vide" },
    DUPLICATE: { label: "Même ligne en double" },
    OUT_OF_LIMITS: { label: "Valeur impossible" },
    EVIDENCE_GAP: { label: "Il manque quelque chose dans la preuve" },
  },

  series: {
    CREDIT: { label: "Crédit" },
    RATIO: { label: "Crédit ÷ PIB" },
    GAP: { label: "Écart de crédit" },
    EVIDENCE: { label: "Dossier de preuves" },
  },

  country: {
    FR: { label: "France" },
    DE: { label: "Allemagne" },
    IT: { label: "Italie" },
    ES: { label: "Espagne" },
    GB: { label: "Royaume-Uni" },
    US: { label: "États-Unis" },
    RUN: { label: "Toute la vérification" },
  },

  unit: {
    XDC_BN: { label: "milliards, monnaie nationale" },
    PCT_GDP: { label: "% du PIB" },
    PP_GDP: { label: "points de pourcentage du PIB" },
  },

  field: {
    reason: { label: "Pourquoi ?", help: "En une ou deux phrases" },
    proposed_action: { label: "Que faut-il faire ?", help: "ex. Demander à l'équipe données de corriger la valeur de 2016-Q1" },
    why_valid: { label: "Pourquoi ce mouvement est-il normal ?", help: "ex. Le COVID-19 a fait baisser le PIB en 2020" },
    feedback_label: { label: "Pourquoi était-ce une fausse alerte ?", help: "Choisissez une raison" },
    information_needed: { label: "De quelle information avez-vous besoin ?", help: "ex. Une confirmation de la BRI" },
    follow_up_owner: { label: "Qui assure le suivi ?", help: "Nom ou identifiant" },
    target_review_date: { label: "Décider avant le (date)", help: "" },
    reviewer_id: { label: "Votre nom ou identifiant", help: "ex. ahlem.b" },
    status: { label: "Selon vous, de quoi s'agit-il ?", help: "" },
    closed_by: { label: "Votre nom ou identifiant", help: "" },
  },

  evidenceItem: {
    run_identity: { label: "Qui l'a lancée et quand" },
    input: { label: "Le fichier exact utilisé, avec son empreinte" },
    configuration: { label: "Les réglages utilisés" },
    model: { label: "Le fonctionnement de chaque méthode" },
    execution: { label: "Le journal étape par étape" },
    alerts: { label: "Chaque alerte avec son explication" },
    review: { label: "Vos décisions" },
    output: { label: "Rapport et chiffres de synthèse" },
    reproducibility: { label: "Comment la relancer" },
    file_index: { label: "La liste de tous les fichiers, avec leurs empreintes" },
  },

  control: {
    "EV-01": { label: "Le dossier est assez complet" },
    "EV-02": { label: "Rien d'essentiel ne manque" },
    "EV-03": { label: "Rien n'a été modifié" },
    "EV-04": { label: "La relance donne le même résultat" },
  },

  feedback: {
    threshold_too_low: { label: "Limite trop stricte" },
    genuine_economic_event: { label: "Vrai événement économique" },
    data_revision: { label: "Les données ont été révisées" },
    method_limitation: { label: "Limite de la méthode" },
    other: { label: "Autre" },
  },

  dataset: {
    reference: { label: "Données d'origine", help: "Les vrais chiffres de la BRI, sans aucune modification." },
    test: {
      label: "Données de test",
      help: "Une copie avec des erreurs cachées exprès, pour voir si AEGIS les trouve.",
    },
    imported: {
      label: "Votre fichier",
      help: "Un fichier que vous avez importé, au même format que les données d'origine.",
    },
  },

  method: {
    M0: { label: "Règles de qualité" },
    M1: { label: "Contrôles par règle" },
    M2: { label: "Hausse ou baisse soudaine" },
    M3: { label: "Saut qui dure" },
    M4: { label: "Différent des autres pays" },
    M5: { label: "Apprentissage automatique : combinaison inhabituelle" },
    EV: { label: "Contrôles de la preuve" },
  },

  runStatus: {
    RUNNING: { label: "En cours" },
    COMPLETED: { label: "Terminée" },
    FAILED_LOAD: { label: "Arrêtée : le fichier n'a pas pu être ouvert" },
    FAILED_QUALITY: { label: "Arrêtée : le contrôle qualité a échoué" },
    FAILED_DETECT: { label: "Arrêtée pendant la recherche des valeurs inhabituelles" },
    FAILED_EXPLAIN: { label: "Arrêtée pendant la rédaction des explications" },
    FAILED_EVIDENCE: { label: "Arrêtée pendant l'enregistrement de la preuve" },
    UNKNOWN: { label: "Inconnu – le dossier de la vérification n'a pas pu être lu" },
  },

  stageStatus: {
    done: { label: "Fait" },
    failed: { label: "Arrêté ici" },
    running: { label: "En cours" },
    waiting: { label: "Vous attend" },
    not_needed: { label: "Rien à décider" },
    not_run: { label: "Pas commencé" },
  },

  evidenceStatus: {
    COMPLETE: { label: "Complet", help: "Rien ne manque." },
    INCOMPLETE: { label: "Incomplet", help: "Il manque un élément obligatoire." },
  },

  stage: {
    load: { label: "Ouvrir le fichier" },
    quality: { label: "Vérifier la qualité" },
    detect: { label: "Trouver les valeurs inhabituelles" },
    explain: { label: "Expliquer" },
    review: { label: "Vous décidez" },
    evidence: { label: "Enregistrer la preuve" },
  },

  errorType: {
    single_value_spike_or_drop: { label: "Hausse ou baisse soudaine" },
    sustained_level_shift: { label: "Saut qui dure" },
    repeated_value: { label: "Même valeur répétée" },
    missing_row: { label: "Un trimestre manque" },
    missing_value: { label: "Une valeur est vide" },
    cross_series_inconsistency: { label: "Crédit et ratio ne concordent pas" },
    duplicate_row: { label: "Même ligne en double" },
  },

  setting: {
    "detection.rules.stale.min_identical": {
      label: "Même valeur répétée : nombre de trimestres d'affilée avant une alerte",
    },
    "detection.rules.cross_series.max_implied_gdp_change_pct": {
      label: "Crédit et ratio ne concordent pas : plus forte variation du PIB acceptée (%)",
    },
    "detection.robust_z.threshold": {
      label: "Hausse ou baisse soudaine : à partir de quel écart une variation donne une alerte",
    },
    "detection.robust_z.high_if_score_at_least": {
      label: "Hausse ou baisse soudaine : score à partir duquel l'alerte passe « À voir en premier »",
    },
    "detection.robust_z.window": {
      label: "Hausse ou baisse soudaine : nombre de trimestres d'historique comparés",
    },
    "detection.changepoint.min_relative_shift": {
      label: "Saut qui dure : plus petit changement durable (0.1 = 10 %)",
    },
    "detection.changepoint.min_duration_quarters": {
      label: "Saut qui dure : nombre de trimestres que le nouveau niveau doit tenir",
    },
    "detection.changepoint.penalty": {
      label: "Saut qui dure : sévérité de la recherche d'un nouveau niveau",
    },
    "detection.peers.threshold": {
      label: "Différent des autres pays : écart nécessaire pour donner une alerte",
    },
    "detection.peers.window": {
      label: "Différent des autres pays : nombre de trimestres d'historique comparés",
    },
    "detection.iforest.enabled": { label: "Apprentissage automatique activé" },
    "load.expected_rows": { label: "Nombre de lignes attendues dans le fichier de données" },
    "load.row_tolerance_pct": { label: "Écart accepté sur le nombre de lignes (%)" },
    "load.max_data_age_days": { label: "Âge maximal des données (jours depuis le téléchargement)" },
    "quality.stop_if_excluded_pct_above": {
      label: "Arrêter la vérification si plus de cette part des lignes est écartée (%)",
    },
    "detection.robust_z.min_history": {
      label: "Hausse ou baisse soudaine : nombre minimal de trimestres d'historique",
    },
    "detection.changepoint.min_size": { label: "Saut qui dure : nombre minimal de trimestres par niveau" },
    "detection.changepoint.compare_quarters": {
      label: "Saut qui dure : trimestres comparés avant et après",
    },
    "detection.peers.min_history": {
      label: "Différent des autres pays : nombre minimal de trimestres d'historique",
    },
    "detection.iforest.n_estimators": { label: "Apprentissage automatique : nombre d'arbres" },
    "detection.iforest.max_samples": { label: "Apprentissage automatique : trimestres tirés pour chaque arbre" },
    "detection.iforest.min_history": { label: "Apprentissage automatique : nombre minimal de trimestres d'historique" },
    "detection.iforest.score_threshold": { label: "Apprentissage automatique : limite de score" },
    "detection.iforest.usual_range_spreads": {
      label: "Apprentissage automatique : largeur de la plage habituelle (en écarts typiques)",
    },
    "detection.iforest.contamination": {
      label: "Apprentissage automatique : part attendue de trimestres inhabituels (utilisée seulement sans limite de score)",
    },
    "detection.iforest.random_seed": {
      label: "Apprentissage automatique : graine aléatoire (nombre de départ fixe, même résultat à chaque fois)",
    },
    "ranking.severity_weight.High": { label: "Classement : poids de « À voir en premier »" },
    "ranking.severity_weight.Medium": { label: "Classement : poids de « À voir bientôt »" },
    "ranking.severity_weight.Low": { label: "Classement : poids de « Pour info »" },
    "review.deferred_escalation_days": {
      label: "Décider plus tard : jours de retard avant de prévenir le responsable du contrôle",
    },
    "evidence.retention_years": { label: "Dossier de preuves : nombre d'années de conservation" },
    "evidence.completion_threshold_pct": {
      label: "Dossier de preuves : part minimale qui doit être complète (%)",
    },
    "evidence.replay_score_tolerance": {
      label: "Relancer : plus grand écart de score encore considéré comme identique",
    },
  },

  timingFormat: {
    A: { label: "Format A – liste brute", help: "Seulement le lieu, le trimestre et le score. Aucune explication." },
    B: { label: "Format B – fiches expliquées", help: "L'explication d'AEGIS, les raisons et les chiffres autour." },
  },
  timingOrder: {
    AB: { label: "A d'abord, puis B" },
    BA: { label: "B d'abord, puis A" },
  },
  timingLabel: {
    real: { label: "Vrai test", help: "De vraies personnes décident ; les temps comptent comme une mesure." },
    rehearsal: {
      label: "Répétition",
      help: "Un essai de l'outil. Les temps ne sont pas une mesure et aucun gain de temps ne peut être annoncé.",
    },
  },

  term: {
    run: { label: "Vérification" },
    alert: { label: "Point à vérifier" },
    evidence: { label: "Dossier de preuves" },
    hash: { label: "Empreinte" },
    verify: { label: "Vérifier que rien n'a changé" },
    replay: { label: "Relancer et comparer" },
    freeze: { label: "Verrouiller les réponses" },
    recall: { label: "Erreurs cachées trouvées" },
    precision: { label: "Alertes qui visaient une erreur cachée" },
    evaluation: { label: "Résultats du test" },
    governance: { label: "Réglages et modifications" },
    monitoring: { label: "Évolution dans le temps" },
    runs: { label: "Toutes les vérifications" },
  },
} satisfies FrDicts;

/* ------------------------------------------ 3. aegis review field names (API messages) */
/** aegis.pipeline.review.FIELD_LABELS -> French, used to translate "<Field> is required." messages. */
export const FR_FIELD_LABELS: Record<string, string> = {
  "Alert ID": "L'identifiant de l'alerte",
  Status: "Le statut",
  "Reviewer ID": "L'identifiant du réviseur",
  Reason: "La raison",
  "Decision time": "L'heure de la décision",
  "Proposed action": "L'action proposée",
  "Why the movement is valid": "La raison pour laquelle le mouvement est normal",
  "Feedback label": "La raison de la fausse alerte",
  "Information needed": "L'information nécessaire",
  "Follow-up owner": "La personne chargée du suivi",
  "Target review date": "La date de décision prévue",
};

/* ------------------------------------------------------------ 2. page and component texts */
/**
 * Key = the English text as written in the code ({name} = a value filled in at run time).
 * Plurals: one key per form ("{n} alert" / "{n} alerts"); tn() picks the right one per language
 * (French: 0 and 1 are singular).
 */
export const UI_FR = {
  /* ---------- lib/api.ts */
  "Please check this field.": "Veuillez vérifier ce champ.",
  "Some fields need your attention.": "Certains champs demandent votre attention.",
  "We could not find what you asked for. It may have been moved or never existed.":
    "Nous n'avons pas trouvé ce que vous demandez. Cela a peut-être été déplacé ou n'a jamais existé.",
  "The request could not be completed. Please check your input and try again.":
    "La demande n'a pas pu aboutir. Vérifiez votre saisie et réessayez.",

  /* ---------- shared */
  "Loading…": "Chargement…",
  "Try again": "Réessayer",
  "Cancel": "Annuler",
  "Continue": "Continuer",
  "Open": "Ouvrir",
  "Search": "Rechercher",
  "Clear filters": "Effacer les filtres",
  "All": "Tous",
  "Any": "Tous",
  "Yes": "Oui",
  "No": "Non",
  "Required": "Obligatoire",
  "Saving…": "Enregistrement…",
  "Start a check →": "Lancer une vérification →",
  "No check yet": "Aucune vérification pour l'instant",
  "Import new data": "Importer de nouvelles données",
  "Your name or ID": "Votre nom ou identifiant",
  "e.g. ahlem.b": "ex. ahlem.b",
  "Please type your name or ID.": "Veuillez saisir votre nom ou identifiant.",
  "A reason is required.": "Une raison est obligatoire.",
  "Open the proof folder": "Ouvrir le dossier de preuves",
  "Open the proof folder →": "Ouvrir le dossier de preuves →",
  "Technical detail for auditors:": "Détail technique pour les auditeurs :",
  "Official: {term}": "Officiel : {term}",
  "Official status: {status}": "Statut officiel : {status}",
  "Official importance: {importance}": "Importance officielle : {importance}",
  "Official label: {value}": "Libellé officiel : {value}",
  "Official measure: {measure}": "Mesure officielle : {measure}",
  "Selected alert": "Alerte sélectionnée",
  "Loading this alert…": "Chargement de l'alerte…",
  "Loading the alerts…": "Chargement des alertes…",
  "Next alert →": "Alerte suivante →",
  "See the list": "Voir la liste",
  "Things to check": "Points à vérifier",
  "Proof folder": "Dossier de preuves",
  "Practice results": "Résultats du test",
  "Importance": "Importance",
  "Where": "Où",
  "Why it was flagged": "Pourquoi elle a été signalée",
  "Your decision": "Votre décision",
  "When": "Quand",
  "Data": "Données",
  "All data": "Toutes les données",
  "Result": "Résultat",
  "Progress": "Avancement",
  "Control": "Contrôle",
  "Step": "Étape",
  "Owner": "Responsable",
  "File": "Fichier",
  "From": "Du",
  "To": "Au",
  "In use": "En service",
  "not run": "non lancé",
  "Complete — nothing missing": "Complet — rien ne manque",
  "Incomplete — something required is missing": "Incomplet — il manque un élément obligatoire",
  "Running for {s} s": "En cours depuis {s} s",
  "{n} alert": "{n} alerte",
  "{n} alerts": "{n} alertes",
  "alert": "alerte",
  "alerts": "alertes",
  " · by {name}": " · par {name}",
  " · run again": " · relancée",
  "Your file: {name}": "Votre fichier : {name}",
  "Download the results (Markdown)": "Télécharger les résultats (Markdown)",

  /* ---------- App.tsx / SignIn.tsx (sign-in work in progress: re-checked in step 2) */
  "Checking who is signed in…": "Vérification de la connexion…",
  "Loading the trends…": "Chargement des évolutions…",
  "Sign in · AEGIS": "Connexion · AEGIS",
  "Sign in": "Connexion",
  "Please type your work email.": "Veuillez saisir votre e-mail professionnel.",
  "Type your work email. It is saved with every decision you make.":
    "Saisissez votre e-mail professionnel. Il est enregistré avec chacune de vos décisions.",
  "Work email": "E-mail professionnel",
  "name@company.com": "nom@entreprise.com",
  "Signing in…": "Connexion…",
  "No password: this names you in the records, it does not check who you are.":
    "Pas de mot de passe : l'e-mail vous identifie dans les enregistrements, il ne vérifie pas qui vous êtes.",

  /* ---------- Layout / TopBar / SideMenu / UnlockDialog / LanguageSwitch */
  "Online demo – anyone can look; changes need the team passcode and are temporary.":
    "Démo en ligne – tout le monde peut regarder ; les modifications demandent le code de l'équipe et sont temporaires.",
  "Skip to the page content": "Aller au contenu de la page",
  "You typed the team passcode: you can make changes on this online demo.":
    "Vous avez saisi le code de l'équipe : vous pouvez faire des modifications sur cette démo en ligne.",
  "Editing unlocked": "Modification déverrouillée",
  "Unlock editing": "Déverrouiller la modification",
  "Signed in as {email}": "Connecté en tant que {email}",
  "Signed in as": "Connecté en tant que",
  "Sign out": "Se déconnecter",
  "AEGIS home: Start a check": "Accueil AEGIS : Lancer une vérification",
  "AEGIS logo": "Logo AEGIS",
  "You are:": "Vous êtes :",
  "Your role decides what you can do. Only a Reviewer can save decisions.":
    "Votre rôle décide de ce que vous pouvez faire. Seul un réviseur peut enregistrer des décisions.",
  "Main menu": "Menu principal",
  "YOUR 3 MOVES": "VOS 3 GESTES",
  "MORE": "PLUS",
  "(current page)": "(page actuelle)",
  "({n} alert not decided yet)": "({n} alerte pas encore décidée)",
  "({n} alerts not decided yet)": "({n} alertes pas encore décidées)",
  "Please type the team passcode.": "Veuillez saisir le code de l'équipe.",
  "On the online demo anyone can look. To start a check, import a file or save a decision, type the team passcode.":
    "Sur la démo en ligne, tout le monde peut regarder. Pour lancer une vérification, importer un fichier ou enregistrer une décision, saisissez le code de l'équipe.",
  "Changes made online are temporary.": "Les modifications faites en ligne sont temporaires.",
  "Team passcode": "Code de l'équipe",
  "Hide": "Masquer",
  "Show": "Afficher",
  "(locked: needs the team passcode)": "(verrouillé : il faut le code de l'équipe)",
  "Language": "Langue",
  "English": "English",
  "French": "Français",
  "Original text (English)": "Texte d'origine (anglais)",
  "This text comes from the AEGIS engine and is part of the official, fingerprinted record, so it is not translated.":
    "Ce texte vient du moteur AEGIS et fait partie de l'enregistrement officiel protégé par empreinte : il n'est donc pas traduit.",

  /* ---------- PageHeader / States / Placeholders */
  "STEP {n} OF 4": "ÉTAPE {n} SUR 4",
  "Coming in the next batch": "Arrive dans la prochaine version",
  "Page not found": "Page introuvable",
  "This page does not exist. Use the menu on the left to go back to your checks.":
    "Cette page n'existe pas. Utilisez le menu à gauche pour revenir à vos vérifications.",

  /* ---------- Chips */
  "Not decided": "Pas décidé",

  /* ---------- RunSwitcher / StepProgress / LimitsTable */
  "Check you are looking at": "Vérification affichée",
  "The 6 steps of the check": "Les 6 étapes de la vérification",
  "{n} waiting": "{n} en attente",
  "Step {i} of 6: {stage} in progress.": "Étape {i} sur 6 : {stage} en cours.",
  "Limit": "Limite",
  "Value": "Valeur",
  "Used by": "Utilisée par",
  " · control {id}": " · contrôle {id}",

  /* ---------- Reminders */
  "{n} alert put aside with “{status}” is past its date": "{n} alerte mise de côté avec « {status} » a dépassé sa date",
  "{n} alerts put aside with “{status}” are past their date": "{n} alertes mises de côté avec « {status} » ont dépassé leur date",
  "· was due {date}": "· prévue le {date}",
  " ({n} day late)": " ({n} jour de retard)",
  " ({n} days late)": " ({n} jours de retard)",
  " · follow-up: {owner}": " · suivi : {owner}",
  "Tell the control owner": "Prévenir le responsable du contrôle",
  "Open each one and make a decision. Official: {status} follow-up, control RV-02.":
    "Ouvrez chacune et prenez une décision. Officiel : suivi {status}, contrôle RV-02.",

  /* ---------- LastCheck */
  "The details of this check could not be loaded.": "Le détail de cette vérification n'a pas pu être chargé.",
  "Your check is ready": "Votre vérification est prête",
  "Your last check is ready": "Votre dernière vérification est prête",
  "Your last check": "Votre dernière vérification",
  "{n} check first": "{n} à voir en premier",
  "{n} check soon": "{n} à voir bientôt",
  "{n} for info": "{n} pour info",
  "Not saved yet": "Pas encore enregistré",
  "Numbers read": "Chiffres lus",
  "{n} set aside by the quality check": "{n} écartés par le contrôle qualité",
  "Values opened from the data file": "Valeurs lues dans le fichier de données",
  "Start deciding →": "Commencer à décider →",
  "run": "vérification",
  " · status {status}": " · statut {status}",
  " · settings v{v}": " · réglages v{v}",
  " · evidence pack v{v}": " · dossier de preuves v{v}",

  /* ---------- LoadNote */
  "{n} country": "{n} pays",
  "{n} countries": "{n} pays",
  "{a} × {s} series × {q} quarters": "{a} × {s} séries × {q} trimestres",
  "Your file has {n} row; AEGIS expected {expected}{breakdown}.": "Votre fichier a {n} ligne ; AEGIS en attendait {expected}{breakdown}.",
  "Your file has {n} rows; AEGIS expected {expected}{breakdown}.": "Votre fichier a {n} lignes ; AEGIS en attendait {expected}{breakdown}.",
  "AEGIS noticed something about your file when opening it.": "AEGIS a remarqué quelque chose en ouvrant votre fichier.",
  "Missing quarters are listed as possible issues, so this check can show many alerts. Check that the file is complete.":
    "Les trimestres manquants sont listés comme points à vérifier : cette vérification peut donc montrer beaucoup d'alertes. Vérifiez que le fichier est complet.",
  "The check went on as usual; the alerts are possible issues to look at.":
    "La vérification s'est poursuivie normalement ; les alertes sont des points à examiner.",
  "AEGIS message ({id}{name}):": "Message d'AEGIS ({id}{name}) :",

  /* ---------- StartCheck */
  "{n} numbers": "{n} chiffres",
  "{from} to {to}": "{from} à {to}",
  "The real BIS numbers, untouched.": "Les vrais chiffres de la BRI, sans aucune modification.",
  "A copy of the original data with mistakes hidden on purpose, to test if AEGIS finds them.":
    "Une copie des données d'origine avec des erreurs cachées exprès, pour voir si AEGIS les trouve.",
  "A CSV file of your own, in the same format as the original data.":
    "Votre propre fichier CSV, au même format que les données d'origine.",
  "AEGIS lost track of this check, probably because the app was restarted. Look for it in All past checks, or start it again.":
    "AEGIS a perdu la trace de cette vérification, sans doute parce que l'application a redémarré. Cherchez-la dans Toutes les vérifications, ou relancez-la.",
  "Please type your name or ID, so the proof folder says who ran the check.":
    "Veuillez saisir votre nom ou identifiant, pour que le dossier de preuves indique qui a lancé la vérification.",
  "Please upload a file, or choose one you imported before.":
    "Veuillez importer un fichier, ou en choisir un que vous avez déjà importé.",
  "Another check is already running. Wait until it finishes, then try again.":
    "Une autre vérification est déjà en cours. Attendez qu'elle se termine, puis réessayez.",
  "Start a new check": "Lancer une nouvelle vérification",
  "Which data do you want to check?": "Quelles données voulez-vous vérifier ?",
  "Your own file": "Votre propre fichier",
  " · downloaded {date}": " · téléchargé le {date}",
  "Please type your name or ID first: it is saved with the file.":
    "Veuillez d'abord saisir votre nom ou identifiant : il est enregistré avec le fichier.",
  "The details of the two datasets could not be loaded; you can still start a check.":
    "Le détail des deux jeux de données n'a pas pu être chargé ; vous pouvez quand même lancer une vérification.",
  "Saved in the proof folder as the person who ran the check.":
    "Enregistré dans le dossier de preuves comme la personne qui a lancé la vérification.",
  "Settings version": "Version des réglages",
  " (in use)": " (en service)",
  "Checking…": "Vérification…",
  "Start the check →": "Lancer la vérification →",
  "Takes less than a minute.": "Prend moins d'une minute.",
  "Your check is running": "Votre vérification est en cours",
  "In progress": "En cours",
  "You can stay on this page: the steps update by themselves. Step 5, “You decide”, is your part once the check is finished.":
    "Vous pouvez rester sur cette page : les étapes se mettent à jour toutes seules. L'étape 5, « Vous décidez », est votre partie une fois la vérification terminée.",
  "The check stopped before the end": "La vérification s'est arrêtée avant la fin",
  "It stopped at step {i}, “{stage}”.": "Elle s'est arrêtée à l'étape {i}, « {stage} ».",
  "Nothing was lost: what was done so far is saved in the proof folder.":
    "Rien n'est perdu : ce qui a déjà été fait est enregistré dans le dossier de preuves.",
  "You can try again with the button above. If it stops again, show this message to the data specialist.":
    "Vous pouvez réessayer avec le bouton ci-dessus. Si elle s'arrête encore, montrez ce message au spécialiste des données.",
  "Settings version {v} (the one in use) will be applied.": "La version {v} des réglages (celle en service) sera appliquée.",
  "Recorded as {email}": "Enregistré au nom de {email}",

  /* ---------- ImportPanel */
  "The file to check": "Le fichier à vérifier",
  "{n} row": "{n} ligne",
  "{n} rows": "{n} lignes",
  "{n} series": "{n} séries",
  "quarters {from} to {to}": "trimestres {from} à {to}",
  "Uploaded {when}": "Importé {when}",
  "saved as": "enregistré sous",
  "Upload a {csv} in the same format as the original data: the 7 columns {columns}, and one row per country, series and quarter (for example 2024-Q1).":
    "Importez un {csv} au même format que les données d'origine : les 7 colonnes {columns}, et une ligne par pays, série et trimestre (par exemple 2024-Q1).",
  "CSV file": "fichier CSV",
  " Use the same countries ({list})": " Utilisez les mêmes pays ({list})",
  " and the same series ({list})": " et les mêmes séries ({list})",
  "On this online demo the file is kept only until the server restarts.":
    "Sur cette démo en ligne, le fichier n'est gardé que jusqu'au redémarrage du serveur.",
  "The file stays on this computer.": "Le fichier reste sur cet ordinateur.",
  "Download a template": "Télécharger un modèle",
  "Download the original data as an example": "Télécharger les données d'origine comme exemple",
  "Use another file": "Utiliser un autre fichier",
  "Uploading {name}…": "Import de {name}…",
  "the file": "le fichier",
  "Drag your CSV file here, or": "Glissez votre fichier CSV ici, ou",
  "Choose a file": "Choisir un fichier",
  "CSV only. Saved with the file as uploaded by {email}.": "CSV uniquement. Enregistré avec le fichier comme importé par {email}.",
  "CSV only. Your name or ID (below) is saved with the file.":
    "CSV uniquement. Votre nom ou identifiant (ci-dessous) est enregistré avec le fichier.",
  "The file was not imported.": "Le fichier n'a pas été importé.",
  "Files already imported ({n})": "Fichiers déjà importés ({n})",
  "by {name}": "par {name}",
  "Check {name} again": "Vérifier {name} à nouveau",
  "Use this file": "Utiliser ce fichier",

  /* ---------- AlertDetail / AlertChart / chartData */
  "How far from normal": "Écart par rapport à la normale",
  "Found by a fixed rule ({method}), so there is no score: the rule is either met or not.":
    "Trouvée par une règle fixe ({method}) : il n'y a donc pas de score, la règle est respectée ou non.",
  "Score {score}, limit {limit}": "Score {score}, limite {limit}",
  "Score {score} · the limit is {limit} (black line) ·": "Score {score} · la limite est {limit} (trait noir) ·",
  "about {n} times the limit": "environ {n} fois la limite",
  "just at the limit": "juste à la limite",
  "This alert is not part of the check you are looking at. Pick one in the list.":
    "Cette alerte ne fait pas partie de la vérification affichée. Choisissez-en une dans la liste.",
  "This alert could not be loaded.": "Cette alerte n'a pas pu être chargée.",
  "Drawing the chart…": "Dessin du graphique…",
  "No usual range for this kind of check.": "Pas de plage habituelle pour ce type de contrôle.",
  "Grey mark: the usual range for this quarter only.": "Repère gris : la plage habituelle pour ce trimestre seulement.",
  "Grey band: the usual range, quarter by quarter.": "Bande grise : la plage habituelle, trimestre par trimestre.",
  "Dashed lines: the average level before and after the jump.": "Lignes pointillées : le niveau moyen avant et après le saut.",
  "Shaded quarters: the same value repeated.": "Trimestres grisés : la même valeur répétée.",
  "This alert is about the proof folder": "Cette alerte concerne le dossier de preuves",
  "It is not about one number, so there is no chart. See what is missing in the proof folder.":
    "Elle ne concerne pas un chiffre précis : il n'y a donc pas de graphique. Voyez ce qui manque dans le dossier de preuves.",
  "The number over time, next to other countries": "Le chiffre dans le temps, à côté des autres pays",
  "The number over time": "Le chiffre dans le temps",
  "{where} over time; the alert quarter {period} is shown in red.":
    "{where} dans le temps ; le trimestre de l'alerte, {period}, est en rouge.",
  "{where} over time; the alert quarter {period} is shown in red with the usual range in grey.":
    "{where} dans le temps ; le trimestre de l'alerte, {period}, est en rouge et la plage habituelle en gris.",
  "No values to draw for this alert.": "Aucune valeur à dessiner pour cette alerte.",
  "Change this quarter, next to other countries": "Variation de ce trimestre, à côté des autres pays",
  "{name} over the same quarters": "{name} sur les mêmes trimestres",
  "{name} for {country} over time, to compare with {series}.": "{name} pour {country} dans le temps, à comparer avec {series}.",
  "Found in {n} way": "Trouvée de {n} façon",
  "Found in {n} ways": "Trouvée de {n} façons",
  "This alert · {method}": "Cette alerte · {method}",
  "Open this alert · {method}": "Ouvrir cette alerte · {method}",
  "{method} · flagged a nearby quarter": "{method} · a signalé un trimestre proche",
  "Decide on this →": "Décider →",
  " · method {m} · alert": " · méthode {m} · alerte",
  "· group": "· groupe",
  "Quarter": "Trimestre",
  "Quarter {q}": "Trimestre {q}",
  "Usual range": "Plage habituelle",
  "Other countries": "Autres pays",
  "This alert ({period})": "Cette alerte ({period})",
  "Average level before / after": "Niveau moyen avant / après",
  "Same value repeated": "Même valeur répétée",
  "Change this quarter by country.": "Variation de ce trimestre par pays.",
  "Middle of the other countries: {value}.": "Milieu des autres pays : {value}.",
  "Change this quarter{unit}": "Variation de ce trimestre{unit}",
  "Change": "Variation",
  "Other series": "Autre série",

  /* ---------- Home */
  "Check a dataset in 3 simple moves": "Vérifiez un jeu de données en 3 gestes simples",
  "AEGIS finds unusual numbers in bank data, explains each one in plain words, lets you decide what it means, and keeps a proof folder anyone can check later.":
    "AEGIS trouve les chiffres inhabituels dans des données bancaires, explique chacun avec des mots simples, vous laisse décider de ce qu'il signifie et garde un dossier de preuves que chacun peut contrôler plus tard.",
  "1 · AEGIS finds": "1 · AEGIS trouve",
  "Opens the file, checks nothing is missing, and spots numbers that look unusual.":
    "Ouvre le fichier, vérifie que rien ne manque et repère les chiffres qui semblent inhabituels.",
  "2 · You decide": "2 · Vous décidez",
  "Read why each one was flagged, then choose: real problem, normal, false alarm or later.":
    "Lisez pourquoi chacun a été signalé, puis choisissez : vrai problème, normal, fausse alerte ou plus tard.",
  "3 · AEGIS proves": "3 · AEGIS prouve",
  "Saves every step in a proof folder with fingerprints, so the check can be run again.":
    "Enregistre chaque étape dans un dossier de preuves avec des empreintes, pour pouvoir relancer la vérification.",
  "Looking for your last check…": "Recherche de votre dernière vérification…",
  "Start one above: it takes less than a minute.": "Lancez-en une ci-dessus : cela prend moins d'une minute.",

  /* ---------- Alerts */
  "The unusual numbers AEGIS found, with the most important at the top. Pick one to see why it was flagged.":
    "Les chiffres inhabituels trouvés par AEGIS, les plus importants en haut. Choisissez-en un pour voir pourquoi il a été signalé.",
  "The list of alerts could not be loaded.": "La liste des alertes n'a pas pu être chargée.",
  "Loading your checks…": "Chargement de vos vérifications…",
  "Start one first: AEGIS will then list here the numbers that look unusual.":
    "Lancez-en d'abord une : AEGIS listera ensuite ici les chiffres qui semblent inhabituels.",
  "the original data": "les données d'origine",
  "the practice data": "les données de test",
  "your file: {name}": "votre fichier : {name}",
  "this check": "cette vérification",
  "AEGIS found {n} alert in {data}. The most important are at the top. Pick one to see why it was flagged.":
    "AEGIS a trouvé {n} alerte dans {data}. Les plus importantes sont en haut. Choisissez-en une pour voir pourquoi elle a été signalée.",
  "AEGIS found {n} alerts in {data}. The most important are at the top. Pick one to see why it was flagged.":
    "AEGIS a trouvé {n} alertes dans {data}. Les plus importantes sont en haut. Choisissez-en une pour voir pourquoi elle a été signalée.",
  "AEGIS found {n} alert ({groups} numbers) in {data}. The most important are at the top. Pick one to see why it was flagged.":
    "AEGIS a trouvé {n} alerte ({groups} chiffres) dans {data}. Les plus importantes sont en haut. Choisissez-en une pour voir pourquoi elle a été signalée.",
  "AEGIS found {n} alerts ({groups} numbers) in {data}. The most important are at the top. Pick one to see why it was flagged.":
    "AEGIS a trouvé {n} alertes ({groups} chiffres) dans {data}. Les plus importantes sont en haut. Choisissez-en une pour voir pourquoi elle a été signalée.",
  "Alerts decided": "Alertes décidées",
  "{decided} of {total} decided": "{decided} sur {total} décidées",
  "Filter the alerts": "Filtrer les alertes",
  "Country, series or quarter": "Pays, série ou trimestre",
  "Country": "Pays",
  "All countries": "Tous les pays",
  "From quarter": "Du trimestre",
  "First": "Le premier",
  "To quarter": "Au trimestre",
  "Last": "Le dernier",
  "How important": "Importance",
  "Found by": "Trouvée par",
  "Any way": "Toutes les façons",
  "Nothing unusual found": "Rien d'inhabituel trouvé",
  "AEGIS did not flag any number in this check, so there is nothing to decide.":
    "AEGIS n'a signalé aucun chiffre dans cette vérification : il n'y a donc rien à décider.",
  "No alert matches these filters.": "Aucune alerte ne correspond à ces filtres.",
  "Alerts of the selected check, most important first. Press Enter on a row to see it on the right.":
    "Alertes de la vérification choisie, les plus importantes d'abord. Appuyez sur Entrée sur une ligne pour la voir à droite.",
  "How many ways AEGIS found this number unusual": "De combien de façons AEGIS a trouvé ce chiffre inhabituel",
  "Ways": "Façons",
  "Showing {shown} of {total}": "{shown} affichées sur {total}",
  " (filtered from {total})": " (filtrées parmi {total})",
  "Show more": "Afficher plus",
  "Download this list (CSV)": "Télécharger cette liste (CSV)",
  "Pick an alert in the list to see why it was flagged.": "Choisissez une alerte dans la liste pour voir pourquoi elle a été signalée.",

  /* ---------- Decide */
  "Look at the alert, choose what it means, and say why. Your decision is saved in the proof folder and never erased.":
    "Regardez l'alerte, choisissez ce qu'elle signifie et dites pourquoi. Votre décision est enregistrée dans le dossier de preuves et jamais effacée.",
  "Start a check first, then decide on what AEGIS found.": "Lancez d'abord une vérification, puis décidez de ce qu'AEGIS a trouvé.",
  "The proof folder is updated": "Le dossier de preuves est à jour",
  "Your decisions are now saved in {version} of the proof folder": "Vos décisions sont maintenant enregistrées dans la {version} du dossier de preuves",
  "version {v}": "version {v}",
  " (version {v} is kept unchanged)": " (la version {v} est gardée sans modification)",
  ". It is": ". Elle est",
  "{pct} complete": "{pct} complète",
  "{pct} — incomplete": "{pct} — incomplète",
  "evidence pack v{v} · {status} · closed by {name}": "dossier de preuves v{v} · {status} · clôturé par {name}",
  "Close the review": "Clôturer la revue",
  "Every alert has a decision": "Chaque alerte a une décision",
  "Close the review to add your decisions to the proof folder. AEGIS makes a new version of the folder; the earlier one is kept.":
    "Clôturez la revue pour ajouter vos décisions au dossier de preuves. AEGIS crée une nouvelle version du dossier ; l'ancienne est gardée.",
  "{n} alert is still not decided: it will stay ‘not decided’ in the new proof folder version.":
    "{n} alerte n'est pas encore décidée : elle restera « pas décidée » dans la nouvelle version du dossier de preuves.",
  "{n} alerts are still not decided: they will stay ‘not decided’ in the new proof folder version.":
    "{n} alertes ne sont pas encore décidées : elles resteront « pas décidées » dans la nouvelle version du dossier de preuves.",
  "Version {v} of the proof folder (made {when}) already contains these {n} decision: nothing has changed since. Closing again makes a new version with the same decisions.":
    "La version {v} du dossier de preuves (créée {when}) contient déjà cette {n} décision : rien n'a changé depuis. Clôturer à nouveau crée une nouvelle version avec les mêmes décisions.",
  "Version {v} of the proof folder (made {when}) already contains these {n} decisions: nothing has changed since. Closing again makes a new version with the same decisions.":
    "La version {v} du dossier de preuves (créée {when}) contient déjà ces {n} décisions : rien n'a changé depuis. Clôturer à nouveau crée une nouvelle version avec les mêmes décisions.",
  "Updating the proof folder…": "Mise à jour du dossier de preuves…",
  "Close the review and update the proof folder": "Clôturer la revue et mettre à jour le dossier de preuves",
  "Only a Reviewer can close the review.": "Seul un réviseur peut clôturer la revue.",
  "Decision history": "Historique des décisions",
  "Every decision is kept as a new version. Nothing is erased.": "Chaque décision est gardée comme une nouvelle version. Rien n'est effacé.",
  "No decision yet. Yours will be version 1.": "Pas encore de décision. La vôtre sera la version 1.",
  "Version {v}": "Version {v}",
  "Current": "Actuelle",
  "This alert is not part of the check you are looking at.": "Cette alerte ne fait pas partie de la vérification affichée.",
  "Saved as version {v}": "Enregistrée en version {v}",
  "Looking for the next alert to decide…": "Recherche de la prochaine alerte à décider…",
  "Nothing to decide": "Rien à décider",
  "AEGIS did not flag any number in this check.": "AEGIS n'a signalé aucun chiffre dans cette vérification.",
  "Everything is decided": "Tout est décidé",
  "All {n} alerts of this check have a decision. You can still change one from the list.":
    "Les {n} alertes de cette vérification ont une décision. Vous pouvez encore en modifier une depuis la liste.",
  "Why it was flagged: {reason}": "Pourquoi elle a été signalée : {reason}",
  "How far from normal: score {score}, the limit is {limit}": "Écart par rapport à la normale : score {score}, la limite est {limit}",
  "Found in 1 way": "Trouvée d'une seule façon",
  "Found in {n} different ways": "Trouvée de {n} façons différentes",
  "See the chart and all numbers": "Voir le graphique et tous les chiffres",
  "{decided} of {total} alerts decided in this check": "{decided} alertes décidées sur {total} dans cette vérification",
  "What do you think it is?": "Selon vous, de quoi s'agit-il ?",
  "You are looking as {role}. Only a {reviewer} can save a decision, so the form is read-only. You can still read the alert and its history.":
    "Vous consultez en tant que {role}. Seul un {reviewer} peut enregistrer une décision : le formulaire est donc en lecture seule. Vous pouvez quand même lire l'alerte et son historique.",
  "Reviewer": "Réviseur",
  "Choose one of the four answers above: the questions to answer appear here.":
    "Choisissez une des quatre réponses ci-dessus : les questions à remplir apparaissent ici.",
  "Date and time are added for you when you save.": "La date et l'heure sont ajoutées pour vous à l'enregistrement.",
  "Save my decision": "Enregistrer ma décision",
  "Stored as: {name}": "Enregistré sous : {name}",
  "Pick a reason": "Choisissez une raison",
  "Please complete the fields shown in red.": "Veuillez compléter les champs indiqués en rouge.",

  /* ---------- Proof */
  "Everything AEGIS did is saved here, so anyone can check it later or run it again.":
    "Tout ce qu'a fait AEGIS est enregistré ici, pour que chacun puisse le contrôler plus tard ou le relancer.",
  "Start a check first: AEGIS saves its proof folder at the end.":
    "Lancez d'abord une vérification : AEGIS enregistre son dossier de preuves à la fin.",
  "Proof folder {pct} complete": "Dossier de preuves complet à {pct}",
  "Check nothing was changed": "Vérifier que rien n'a changé",
  "AEGIS recalculates the fingerprint of every file and compares it with the list saved at the end of the check.":
    "AEGIS recalcule l'empreinte de chaque fichier et la compare à la liste enregistrée à la fin de la vérification.",
  "Checking the files…": "Contrôle des fichiers…",
  "Check the files": "Contrôler les fichiers",
  "✓ Every file matches its fingerprint ({ok} of {checked} files unchanged)":
    "✓ Chaque fichier correspond à son empreinte ({ok} fichiers sur {checked} inchangés)",
  "✗ Some files no longer match their fingerprint. Do not use this folder: AEGIS must make a new version.":
    "✗ Certains fichiers ne correspondent plus à leur empreinte. N'utilisez pas ce dossier : AEGIS doit en créer une nouvelle version.",
  "Changed:": "Modifiés :",
  "Missing:": "Manquants :",
  "{n} file only grew or was added after this version (allowed, e.g. new decisions or a run-again comparison).":
    "{n} fichier a seulement grandi ou a été ajouté après cette version (autorisé, par ex. de nouvelles décisions ou une comparaison de relance).",
  "{n} files only grew or were added after this version (allowed, e.g. new decisions or a run-again comparison).":
    "{n} fichiers ont seulement grandi ou ont été ajoutés après cette version (autorisé, par ex. de nouvelles décisions ou une comparaison de relance).",
  "Official: {verify} · fingerprint = {hash}": "Officiel : {verify} · empreinte = {hash}",
  "Run it again and compare": "Relancer et comparer",
  "AEGIS runs the same check again with the saved file and settings, then compares the results. This adds a check to All past checks.":
    "AEGIS relance la même vérification avec le fichier et les réglages enregistrés, puis compare les résultats. Une vérification s'ajoute à Toutes les vérifications.",
  "Running it again…": "Relance en cours…",
  "Run it again": "Relancer",
  "✓ Same results: {compared} of {total} alerts identical, biggest score difference {diff} (limit {tol})":
    "✓ Mêmes résultats : {compared} alertes sur {total} identiques, plus grand écart de score {diff} (limite {tol})",
  "✗ The results are not the same.": "✗ Les résultats ne sont pas les mêmes.",
  "Only in the first check: {n} alerts": "Seulement dans la première vérification : {n} alertes",
  "Only in the new check: {n} alerts": "Seulement dans la nouvelle vérification : {n} alertes",
  "Open the new check →": "Ouvrir la nouvelle vérification →",
  "AEGIS could not run this check again.": "AEGIS n'a pas pu relancer cette vérification.",
  "Running it again stopped before the end.": "La relance s'est arrêtée avant la fin.",
  "Last time ({when}): same results, biggest score difference {diff} (limit {tol}).":
    "La dernière fois ({when}) : mêmes résultats, plus grand écart de score {diff} (limite {tol}).",
  "Last time ({when}): different results, biggest score difference {diff} (limit {tol}).":
    "La dernière fois ({when}) : résultats différents, plus grand écart de score {diff} (limite {tol}).",
  "Version of the proof folder": "Version du dossier de preuves",
  "No proof folder yet": "Pas encore de dossier de preuves",
  "Opening the proof folder…": "Ouverture du dossier de preuves…",
  "Version {v} was made when the review was closed{when}. Earlier versions are kept unchanged.":
    "La version {v} a été créée à la clôture de la revue{when}. Les versions précédentes sont gardées sans modification.",
  "Version {v} was made at the end of the check{when}. Earlier versions are kept unchanged.":
    "La version {v} a été créée à la fin de la vérification{when}. Les versions précédentes sont gardées sans modification.",
  "How complete the proof folder is": "À quel point le dossier de preuves est complet",
  "The bank asks for at least {pct}. Missing input, settings, software versions or file list would block the folder, whatever the score.":
    "La banque demande au moins {pct}. S'il manque les données d'entrée, les réglages, les versions des logiciels ou la liste des fichiers, le dossier est bloqué, quel que soit le score.",
  "What's inside": "Ce qu'il contient",
  "not needed yet": "pas encore nécessaire",
  "present": "présent",
  "something missing": "il manque quelque chose",
  "Not needed yet": "Pas encore nécessaire",
  "Not needed yet: no decision recorded": "Pas encore nécessaire : aucune décision enregistrée",
  "{n} required item(s) missing": "{n} élément(s) obligatoire(s) manquant(s)",
  "What is missing": "Ce qui manque",
  "These block the folder, whatever the score:": "Ces éléments bloquent le dossier, quel que soit le score :",
  "Open the report": "Ouvrir le rapport",
  "(opens in a new tab)": "(s'ouvre dans un nouvel onglet)",
  "Download the proof folder": "Télécharger le dossier de preuves",
  "Download everything (with fingerprints list)": "Tout télécharger (avec la liste des empreintes)",
  "For auditors: controls, files and fingerprints": "Pour les auditeurs : contrôles, fichiers et empreintes",
  "In simple words": "En mots simples",
  "Detail": "Détail",
  "Manifest: {n} files, fingerprints {algo}.": "Manifeste : {n} fichiers, empreintes {algo}.",
  "Completeness {num} of {den} applicable items": "Complétude : {num} éléments applicables sur {den}",
  ", {n} not applicable": ", {n} non applicables",
  "Search a file": "Rechercher un fichier",
  "Name, part or fingerprint": "Nom, partie ou empreinte",
  "Files listed in the manifest, with their fingerprints (SHA-256)": "Fichiers listés dans le manifeste, avec leurs empreintes (SHA-256)",
  "Part": "Partie",
  "Size (bytes)": "Taille (octets)",
  "Fingerprint": "Empreinte",

  /* ---------- Practice */
  "We hid {mistakes} in a copy of the data and locked the answer card away. AEGIS searched without seeing it. Then we open the card and compare.":
    "Nous avons caché {mistakes} dans une copie des données et mis la fiche réponse sous clé. AEGIS a cherché sans la voir. Ensuite, nous ouvrons la fiche et comparons.",
  "{n} mistakes": "{n} erreurs",
  "mistakes": "des erreurs",
  "Start a check on the practice data first.": "Lancez d'abord une vérification sur les données de test.",
  "Show the official practice check": "Afficher la vérification de test officielle",
  "Loading the practice results…": "Chargement des résultats du test…",
  "This check used your own file": "Cette vérification a utilisé votre propre fichier",
  "This check used the {data}": "Cette vérification a utilisé les {data}",
  "Imported files have no answer card: nobody hid mistakes in them on purpose, so there is nothing to compare with.":
    "Les fichiers importés n'ont pas de fiche réponse : personne n'y a caché d'erreurs exprès, il n'y a donc rien à comparer.",
  "Its alerts are still things to check, and its proof folder works as usual.":
    "Ses alertes restent des points à vérifier, et son dossier de preuves fonctionne normalement.",
  "Practice results need the {data}: a copy of the original data with mistakes hidden on purpose. Only there can AEGIS be compared with the answer card. Choose a practice check above, or start one.":
    "Les résultats du test demandent les {data} : une copie des données d'origine avec des erreurs cachées exprès. C'est seulement là qu'AEGIS peut être comparé à la fiche réponse. Choisissez une vérification de test ci-dessus, ou lancez-en une.",
  "Start a practice check →": "Lancer une vérification de test →",
  "The alerts were locked before the answer card was opened": "Les alertes ont été verrouillées avant l'ouverture de la fiche réponse",
  "The alerts were locked {when} by {name}": "Les alertes ont été verrouillées {when} par {name}",
  "Part 1 of 2": "Partie 1 sur 2",
  "Part 2 of 2": "Partie 2 sur 2",
  "Lock the answers": "Verrouiller les réponses",
  "Locking saves this check's list of {n} alerts with a fingerprint. After that, nobody can change the alerts without it showing, so the comparison with the answer card is fair.":
    "Le verrouillage enregistre la liste des {n} alertes de cette vérification avec une empreinte. Ensuite, personne ne peut modifier les alertes sans que cela se voie : la comparaison avec la fiche réponse est donc équitable.",
  "This check did not finish, so its answers cannot be locked. Start a new practice check.":
    "Cette vérification ne s'est pas terminée : ses réponses ne peuvent donc pas être verrouillées. Lancez une nouvelle vérification de test.",
  "This check has no alerts to lock.": "Cette vérification n'a aucune alerte à verrouiller.",
  "Open the answer card and compare": "Ouvrir la fiche réponse et comparer",
  "The answer card is not on this server: the comparison is done on the team PC.":
    "La fiche réponse n'est pas sur ce serveur : la comparaison se fait sur le PC de l'équipe.",
  " Below: the official result.": " Ci-dessous : le résultat officiel.",
  "The official practice check, compared on the team PC:": "La vérification de test officielle, comparée sur le PC de l'équipe :",
  "AEGIS opens the sealed list of hidden mistakes for the first time and compares it with the locked alerts. The result is saved with the check.":
    "AEGIS ouvre pour la première fois la liste scellée des erreurs cachées et la compare aux alertes verrouillées. Le résultat est enregistré avec la vérification.",
  "{evaluation} (FR-EVAL-03) · matching rule {id} v{v}": "{evaluation} (FR-EVAL-03) · règle de correspondance {id} v{v}",
  "The alerts changed after they were locked, so the comparison is not allowed. Start a new practice check.":
    "Les alertes ont changé après leur verrouillage : la comparaison n'est donc pas autorisée. Lancez une nouvelle vérification de test.",
  "This check cannot be compared right now.": "Cette vérification ne peut pas être comparée pour l'instant.",
  "Hidden mistakes found": "Erreurs cachées trouvées",
  "Alerts that pointed at a hidden mistake": "Alertes qui visaient une erreur cachée",
  "of {total} ({pct})": "sur {total} ({pct})",
  "None missed.": "Aucune manquée.",
  "{n} missed. The table below shows which kind.": "{n} manquée(s). Le tableau ci-dessous montre de quel type.",
  "Official measure: recall {pct} · stored value {value}": "Mesure officielle : rappel (recall) {pct} · valeur enregistrée {value}",
  "Official measure: precision {pct} · stored value {value}": "Mesure officielle : précision {pct} · valeur enregistrée {value}",
  "See what they are below.": "Voyez ci-dessous de quoi il s'agit.",
  " · counted by number instead of by alert: {match} of {total} (stored value {value})":
    " · compté par chiffre au lieu de par alerte : {match} sur {total} (valeur enregistrée {value})",
  "Mistake by mistake": "Erreur par erreur",
  "Hidden mistakes by kind: how many were hidden and how many AEGIS found.":
    "Erreurs cachées par type : combien ont été cachées et combien AEGIS en a trouvé.",
  "Kind of mistake": "Type d'erreur",
  "Hidden": "Cachées",
  "Found": "Trouvées",
  "✓ All found": "✓ Toutes trouvées",
  "None found": "Aucune trouvée",
  "{n} of {total} found": "{n} trouvée(s) sur {total}",
  "Total": "Total",
  "See each hidden mistake and the alerts that pointed at it": "Voir chaque erreur cachée et les alertes qui la visaient",
  "found": "trouvée",
  "missed": "manquée",
  " by {methods}": " par {methods}",
  "Register entry {id}": "Entrée du registre {id}",
  "With only {n} hidden mistakes, these results show the idea works. They do not prove how it would do on every dataset.":
    "Avec seulement {n} erreurs cachées, ces résultats montrent que l'idée fonctionne. Ils ne prouvent pas ce que donnerait chaque jeu de données.",
  "The {n} other alerts": "Les {n} autres alertes",
  "These alerts did not point at a hidden mistake. That does not make them wrong: each one is still something unusual to look at.":
    "Ces alertes ne visaient pas une erreur cachée. Elles ne sont pas fausses pour autant : chacune reste un point inhabituel à examiner.",
  "Other alerts by year": "Autres alertes par année",
  "Note saved with the comparison": "Note enregistrée avec la comparaison",
  "Alerts that did not point at a hidden mistake": "Alertes qui ne visaient pas une erreur cachée",
  "Downloads and technical detail": "Téléchargements et détail technique",
  "Download the comparison report (Markdown)": "Télécharger le rapport de comparaison (Markdown)",
  "Download the results (JSON)": "Télécharger les résultats (JSON)",
  "answer card (sealed register) {file} fingerprint": "fiche réponse (registre scellé) {file} empreinte",
  "not checked": "non contrôlée",
  "matching rule": "règle de correspondance",

  /* ---------- Checks */
  "All past checks": "Toutes les vérifications",
  "Every check that was run, newest first. Find one and open it to work on it.":
    "Toutes les vérifications lancées, les plus récentes d'abord. Trouvez-en une et ouvrez-la pour travailler dessus.",
  "Search and filters": "Recherche et filtres",
  "ID, name, data…": "Identifiant, nom, données…",
  "Any result": "Tous les résultats",
  "Checks run again": "Vérifications relancées",
  "Show them": "Les afficher",
  "Hide them": "Les masquer",
  "Show only them": "N'afficher qu'elles",
  "At least … % complete": "Complet à au moins … %",
  "Loading the checks…": "Chargement des vérifications…",
  "No check matches": "Aucune vérification ne correspond",
  "Try fewer filters or another search.": "Essayez moins de filtres ou une autre recherche.",
  "Start a check: it will appear here.": "Lancez une vérification : elle apparaîtra ici.",
  "Past checks, newest first": "Vérifications passées, les plus récentes d'abord",
  "Started by": "Lancée par",
  "Practice": "Test",
  "by": "par",
  "things to check": "points à vérifier",
  "proof": "preuve",
  "Locked": "Verrouillée",
  "Compared": "Comparée",
  "Official: Frozen": "Officiel : Frozen",
  "Official: Evaluated": "Officiel : Evaluated",
  "Open the check of {when}": "Ouvrir la vérification du {when}",
  "Proof folder of the check of {when}": "Dossier de preuves de la vérification du {when}",

  /* ---------- Trends */
  "How the number of things to check, the proof folders and the decisions change from one check to the next.":
    "Comment le nombre de points à vérifier, les dossiers de preuves et les décisions évoluent d'une vérification à l'autre.",
  "What to show": "Que montrer",
  "Include checks that were run again": "Inclure les vérifications relancées",
  "Nothing to show yet": "Rien à montrer pour l'instant",
  "No finished check matches this choice. Start a check to see trends.":
    "Aucune vérification terminée ne correspond à ce choix. Lancez une vérification pour voir les évolutions.",
  "{title}. The numbers are in the table “See the numbers” below.": "{title}. Les chiffres sont dans le tableau « Voir les chiffres » ci-dessous.",
  " (P)": " (T)",
  " (O)": " (O)",
  " again": " relancée",
  "Things to check per check": "Points à vérifier par vérification",
  "How many alerts each check raised, by importance.": "Combien d'alertes chaque vérification a donné, par importance.",
  "Proof folder complete": "Dossier de preuves complet",
  "Share of the proof folder that is complete": "Part du dossier de preuves qui est complète",
  " (the bank asks for at least {pct})": " (la banque demande au moins {pct})",
  "Decisions made": "Décisions prises",
  "For each check: alerts already decided by a person and alerts not decided yet.":
    "Pour chaque vérification : les alertes déjà décidées par une personne et celles pas encore décidées.",
  "Checks on the practice data that were compared with the answer card.":
    "Vérifications sur les données de test qui ont été comparées à la fiche réponse.",
  "No practice check has been compared yet.": "Aucune vérification de test n'a encore été comparée.",
  "Open Practice results": "Ouvrir les résultats du test",
  "See the numbers": "Voir les chiffres",
  "Numbers behind the charts, oldest check first": "Chiffres derrière les graphiques, la plus ancienne vérification d'abord",
  "Check": "Vérification",
  "Proof complete": "Preuve complète",
  "Decided": "Décidées",
  "Not decided yet": "Pas encore décidées",
  " (run again)": " (relancée)",
  "Limits in use": "Limites en service",
  "Settings & changes": "Réglages et modifications",
  "run summaries": "résumés des vérifications",

  /* ---------- Settings */
  "The settings AEGIS uses today, how to ask for a change, and every change made so far.":
    "Les réglages qu'AEGIS utilise aujourd'hui, comment demander une modification, et toutes les modifications faites jusqu'ici.",
  "Loading the settings…": "Chargement des réglages…",
  "Please choose the setting to change.": "Veuillez choisir le réglage à modifier.",
  "Please give the new value.": "Veuillez indiquer la nouvelle valeur.",
  "Please choose the settings version to make active.": "Veuillez choisir la version des réglages à mettre en service.",
  "Ask for a change": "Demander une modification",
  "A change never edits the current settings: AEGIS saves a new version and keeps the old one. It then runs a safety test (the original data is checked again with the old and the new settings, a few seconds) and records everything in the change log.":
    "Une modification ne touche jamais aux réglages actuels : AEGIS enregistre une nouvelle version et garde l'ancienne. Il lance ensuite un test de sécurité (les données d'origine sont vérifiées à nouveau avec l'ancien et le nouveau réglage, quelques secondes) et note tout dans le journal des modifications.",
  "ask for a settings change": "demander une modification des réglages",
  "Setting to change": "Réglage à modifier",
  "Today: {value}": "Aujourd'hui : {value}",
  "Choose a setting…": "Choisissez un réglage…",
  "Key limits": "Limites principales",
  "Other settings": "Autres réglages",
  "New value": "Nouvelle valeur",
  "e.g. {value}": "ex. {value}",
  "Why is this change needed?": "Pourquoi cette modification est-elle nécessaire ?",
  "e.g. Too many false alarms on the credit gap": "ex. Trop de fausses alertes sur l'écart de crédit",
  "Approved by (control owner)": "Approuvée par (responsable du contrôle)",
  "Optional. The name of the control owner who approved this change; written in the change log.":
    "Facultatif. Le nom du responsable du contrôle qui a approuvé cette modification ; noté dans le journal des modifications.",
  "Use the new version straight away if the safety test passes": "Mettre la nouvelle version en service tout de suite si le test de sécurité réussit",
  "Official: activate if the non-regression test passes": "Officiel : activate if the non-regression test passes",
  "Checking the change…": "Contrôle de la modification…",
  "Ask for this change": "Demander cette modification",
  "The settings change is being checked.": "La modification des réglages est en cours de contrôle.",
  "The change is recorded.": "La modification est enregistrée.",
  "now in use": "maintenant en service",
  "saved, not in use": "enregistrée, pas en service",
  "Version {v} is now active.": "La version {v} est maintenant en service.",
  "Go back to an older settings version": "Revenir à une ancienne version des réglages",
  "Choose another saved version to use from now on. Nothing is deleted: the switch is written down with your name and reason.":
    "Choisissez une autre version enregistrée à utiliser désormais. Rien n'est supprimé : le changement est noté avec votre nom et la raison.",
  "There is only one settings version (version {v}), so there is nothing to go back to.":
    "Il n'existe qu'une seule version des réglages (version {v}) : il n'y a donc rien vers quoi revenir.",
  "switch the settings version": "changer de version des réglages",
  "Version to use": "Version à utiliser",
  "Choose a version…": "Choisissez une version…",
  " (from {date})": " (depuis le {date})",
  "Why go back?": "Pourquoi revenir en arrière ?",
  "Use this version": "Utiliser cette version",
  "Official: activate profile version (roll back)": "Officiel : activate profile version (roll back)",
  "Settings can only be changed on the team PC. On this online demo you can see the settings in use and every change made so far.":
    "Les réglages ne peuvent être modifiés que sur le PC de l'équipe. Sur cette démo en ligne, vous voyez les réglages en service et toutes les modifications faites jusqu'ici.",
  "Official: Governance · change request and roll back are switched off online (D-064)":
    "Officiel : Governance · la demande de modification et le retour arrière sont désactivés en ligne (D-064)",
  "Made active {when}": "Mise en service {when}",
  " by {name}": " par {name}",
  " · reason: {reason}": " · raison : {reason}",
  "These are the original settings delivered with AEGIS; nobody has changed them.":
    "Ce sont les réglages d'origine livrés avec AEGIS ; personne ne les a modifiés.",
  "{n} version is saved.": "{n} version est enregistrée.",
  "{n} versions are saved.": "{n} versions sont enregistrées.",
  "Key limits of the settings in use": "Limites principales des réglages en service",
  " · change {id}": " · modification {id}",
  "Change log": "Journal des modifications",
  "No change yet: the settings are still the original version.": "Aucune modification pour l'instant : les réglages sont toujours la version d'origine.",
  "Put in use": "Mise en service",
  "Not put in use": "Pas mise en service",
  "For auditors: the list of controls ({n}) and every setting": "Pour les auditeurs : la liste des contrôles ({n}) et tous les réglages",
  "For auditors: the list of controls and every setting": "Pour les auditeurs : la liste des contrôles et tous les réglages",
  "Search a control": "Rechercher un contrôle",
  "ID, name, step or owner": "Identifiant, nom, étape ou responsable",
  "Control catalogue": "Catalogue des contrôles",
  "What it makes sure": "Ce qu'il garantit",
  "If it fails": "En cas d'échec",

  /* ---------- TimingTest */
  "Reviewer timing test": "Test de chronométrage",
  "Measure how long a reviewer takes to decide with a bare list and with the AEGIS explanations, and whether the decisions agree.":
    "Mesurez le temps qu'un réviseur met à décider avec une liste brute et avec les explications d'AEGIS, et si les décisions concordent.",
  "{s} s": "{s} s",
  "Typical time with format A": "Temps habituel avec le format A",
  "bare list · middle value (median)": "liste brute · valeur du milieu (médiane)",
  "Typical time with format B": "Temps habituel avec le format B",
  "explained cards · middle value (median)": "fiches expliquées · valeur du milieu (médiane)",
  "Same decision in both formats": "Même décision dans les deux formats",
  "{n} alerts compared": "{n} alertes comparées",
  "Still open": "Encore ouvertes",
  "{deferred} “{status}”, {open} not decided": "{deferred} « {status} », {open} pas décidées",
  "Different decisions between A and B": "Décisions différentes entre A et B",
  "{n} decisions · Official: reviewer-time test (FR-EVAL-05)": "{n} décisions · Officiel : reviewer-time test (FR-EVAL-05)",
  "Loading the session…": "Chargement de la session…",
  "Session": "Session",
  "Back to the timing test": "Retour au test de chronométrage",
  "· now": "· maintenant",
  "{format}: {n} of {total} decided": "{format} : {n} sur {total} décidées",
  "Continue with": "Continuer avec",
  "The clock starts when an alert appears and stops when you choose. Decide as you would at work; there is no right answer to find.":
    "Le chrono démarre quand une alerte apparaît et s'arrête quand vous choisissez. Décidez comme au travail ; il n'y a pas de bonne réponse à trouver.",
  "Time on this alert": "Temps sur cette alerte",
  "{n} seconds": "{n} secondes",
  "Format A shows only the place, the quarter and the score.": "Le format A montre seulement le lieu, le trimestre et le score.",
  "Values around this quarter": "Valeurs autour de ce trimestre",
  "The seconds are sent to AEGIS together with your choice.": "Les secondes sont envoyées à AEGIS avec votre choix.",
  "Working out the results…": "Calcul des résultats…",
  "Results of this session": "Résultats de cette session",
  "Please choose the check to use.": "Veuillez choisir la vérification à utiliser.",
  "A reviewer ID is required.": "Un identifiant de réviseur est obligatoire.",
  "Set up a test": "Préparer un test",
  "One reviewer decides on the same alerts twice: once with a bare list (format A) and once with the AEGIS explanations (format B). AEGIS picks the alerts (one per number) and times each decision.":
    "Un réviseur décide deux fois sur les mêmes alertes : une fois avec une liste brute (format A) et une fois avec les explications d'AEGIS (format B). AEGIS choisit les alertes (une par chiffre) et chronomètre chaque décision.",
  "Start a check": "Lancer une vérification",
  "Check to use": "Vérification à utiliser",
  "Number of alerts": "Nombre d'alertes",
  "Between {min} and {max}.": "Entre {min} et {max}.",
  "Which alerts?": "Quelles alertes ?",
  "AEGIS picks them": "AEGIS les choisit",
  "The same choice every time, one alert per number.": "Le même choix à chaque fois, une alerte par chiffre.",
  "Choose them myself": "Je les choisis moi-même",
  "Tick between {min} and {max} alerts.": "Cochez entre {min} et {max} alertes.",
  "Alerts to use": "Alertes à utiliser",
  "{n} chosen": "{n} choisie(s)",
  "Reviewer name or ID": "Nom ou identifiant du réviseur",
  "Order of the two formats": "Ordre des deux formats",
  "Swap the order between reviewers: the second format is often faster because the alerts are already known.":
    "Inversez l'ordre d'un réviseur à l'autre : le second format est souvent plus rapide parce que les alertes sont déjà connues.",
  "Is this a real test or a rehearsal?": "Est-ce un vrai test ou une répétition ?",
  "Setting up…": "Préparation…",
  "Set up and begin →": "Préparer et commencer →",
  "Past sessions": "Sessions passées",
  "No session yet. Set up a test above.": "Aucune session pour l'instant. Préparez un test ci-dessus.",
  "Past timing sessions, oldest first": "Sessions de chronométrage passées, les plus anciennes d'abord",
  "Kind": "Type",
  "Order": "Ordre",
  "See results": "Voir les résultats",
  "All sessions together": "Toutes les sessions ensemble",
  "No {kind} session yet.": "Aucune session de type « {kind} » pour l'instant.",
  " The real test with people still has to be done.": " Le vrai test avec des personnes reste à faire.",
  "All {kind} sessions": "Toutes les sessions de type « {kind} »",

  /* ---------- ImportPanel (step 2) */
  " · fingerprint (SHA-256)": " · empreinte (SHA-256)",

  /* ---------- AlertDetail (step 2) */
  "#{rank} · found {n} way": "n°{rank} · trouvée de {n} façon",
  "#{rank} · found {n} ways": "n°{rank} · trouvée de {n} façons",

  /* ---------- AlertChart (step 2) */
  "Dashed line: the middle value of the other countries ({value}).":
    "Ligne pointillée : la valeur du milieu des autres pays ({value}).",
  "{name}: {value}.": "{name} : {value}.",

  /* ---------- Alerts (step 2) */
  "AEGIS found {n} alert on {groups} numbers in {data}. The most important are at the top. Pick one to see why it was flagged.":
    "AEGIS a trouvé {n} alerte sur {groups} chiffres dans {data}. Les plus importantes sont en haut. Choisissez-en une pour voir pourquoi elle a été signalée.",
  "AEGIS found {n} alerts on {groups} numbers in {data}. The most important are at the top. Pick one to see why it was flagged.":
    "AEGIS a trouvé {n} alertes sur {groups} chiffres dans {data}. Les plus importantes sont en haut. Choisissez-en une pour voir pourquoi elle a été signalée.",
  "{count} decided": "{count} décidées",
  "{a} of {b}": "{a} sur {b}",

  /* ---------- Decide (step 2) */
  "← Back to the list": "← Retour à la liste",
  "Alert {i} of {n}": "Alerte {i} sur {n}",
  "by {name} · {when}": "par {name} · {when}",

  /* ---------- Proof (step 2) */
  " (latest)": " (la plus récente)",
  "Passed": "Réussi",
  "Failed": "Échoué",
  "Warning": "Avertissement",
  "Not run yet": "Pas encore lancé",
  "{shown} of {total} files": "{shown} fichiers sur {total}",
  ". Checklist v{v} · run {run} · evidence v{ev}.":
    ". Liste de contrôle v{v} · vérification {run} · preuve v{ev}.",

  /* ---------- Proof (step 2b) */
  "Evidence controls of version {v}": "Contrôles de la preuve de la version {v}",

  /* ---------- Practice (step 2) */
  "Working…": "En cours…",
  "The other {n} did not point at a hidden mistake.": "Les {n} autres ne visaient pas une erreur cachée.",
  "{n} missed": "{n} manquée(s)",
  "{year}: {n} alert": "{year} : {n} alerte",
  "{year}: {n} alerts": "{year} : {n} alertes",
  "These alerts did not point at a hidden mistake. That does not make them wrong: each one is still something unusual for a person to look at in {link}. Here is when they happened:":
    "Ces alertes ne visaient pas une erreur cachée. Elles ne sont pas fausses pour autant : chacune reste un point inhabituel qu'une personne doit examiner dans {link}. Voici quand elles ont eu lieu :",
  "{term} (FR-EVAL-01)": "{term} (FR-EVAL-01)",
  "{term} (FR-EVAL-03) · not available on the online demo (D-064)":
    "{term} (FR-EVAL-03) · non disponible sur la démo en ligne (D-064)",
  " · alerts locked {when} by {name} · locked list fingerprint":
    " · alertes verrouillées {when} par {name} · empreinte de la liste verrouillée",
  " · compared {when}": " · comparée {when}",

  /* ---------- Checks (step 2) */
  "e.g. 95": "ex. 95",
  "Run again of": "Relance de",
  "by ": "par ",
  " things to check": " points à vérifier",
  "proof ": "preuve ",
  "{n} check. The highlighted row is the check you are working on.":
    "{n} vérification. La ligne en surbrillance est la vérification sur laquelle vous travaillez.",
  "{n} checks. The highlighted row is the check you are working on.":
    "{n} vérifications. La ligne en surbrillance est la vérification sur laquelle vous travaillez.",
  "Official: {status}": "Officiel : {status}",

  /* ---------- Trends (step 2) */
  "Official: {monitoring} · {replay} included": "Officiel : {monitoring} · {replay} incluses",
  "Official: {monitoring} · {replay} excluded": "Officiel : {monitoring} · {replay} exclues",
  "Only {n} check so far: trends become meaningful after more checks.":
    "Seulement {n} vérification pour l'instant : les évolutions prennent du sens après plusieurs vérifications.",
  "Only {n} checks so far: trends become meaningful after more checks.":
    "Seulement {n} vérifications pour l'instant : les évolutions prennent du sens après plusieurs vérifications.",
  "(O) = {o} · (P) = {p}": "(O) = {o} · (T) = {p}",
  "Share of the proof folder that is complete; the dashed line is the minimum ({pct}).":
    "Part du dossier de preuves qui est complète ; la ligne pointillée est le minimum ({pct}).",
  "Share of the proof folder that is complete.": "Part du dossier de preuves qui est complète.",
  "Complete (%)": "Complet (%)",
  "recall {r} · precision {p} ·": "rappel {r} · précision {p} ·",
  "The limits AEGIS uses today to decide what is unusual. To ask for a change, go to {link}.":
    "Les limites qu'AEGIS utilise aujourd'hui pour décider de ce qui est inhabituel. Pour demander une modification, allez dans {link}.",
  "Source: {source}": "Source : {source}",

  /* ---------- Settings (step 2) */
  "Only the {owner} can {what}. You are using AEGIS as {role}, so this part is read-only. If you are the {ownerLower}, choose that role at the top right.":
    "Seul le {owner} peut {what}. Vous utilisez AEGIS en tant que {role}, cette partie est donc en lecture seule. Si vous êtes le {ownerLower}, choisissez ce rôle en haut à droite.",
  "Today: {value} · {setting}": "Aujourd'hui : {value} · {setting}",
  "{name} (today {value})": "{name} (aujourd'hui {value})",
  "{name}: {old} → {new} · version {ov} → {nv}": "{name} : {old} → {new} · version {ov} → {nv}",
  "Safety test: {message}": "Test de sécurité : {message}",
  "Official: {term} · change request (FR-GOV-03)": "Officiel : {term} · change request (FR-GOV-03)",
  "Version {v} (from {date})": "Version {v} (à partir du {date})",
  "Settings in use: version {v}": "Réglages utilisés : version {v}",
  "Made active {when} by {name}": "Mise en service {when} par {name}",
  "profile {id} v{v} · file {file} · source {source}": "profil {id} v{v} · fichier {file} · source {source}",
  "{name} changed {setting} from {old} to {new}": "{name} a modifié {setting} de {old} à {new}",
  "Why: {reason}": "Pourquoi : {reason}",
  "Version {a} → {b}": "Version {a} → {b}",
  "Safety test: passed": "Test de sécurité : réussi",
  "Safety test: failed": "Test de sécurité : échoué",
  "Safety test: not run": "Test de sécurité : non lancé",
  "Control catalogue version {v} ({file}), in force from {date}, owner {owner}.":
    "Catalogue des contrôles version {v} ({file}), en vigueur depuis le {date}, responsable {owner}.",
  "{shown} of {total} controls": "{shown} contrôles sur {total}",
  "Limit: {value}": "Limite : {value}",
  "Every setting of version {v} (read-only)": "Tous les réglages de la version {v} (lecture seule)",

  /* ---------- Settings (step 2b) */
  "Choose another saved version to use from now on. Nothing is deleted: the switch is written down with who you are and reason.":
    "Choisissez une autre version enregistrée à utiliser désormais. Rien n'est supprimé : le changement est noté avec votre identité et la raison.",
  "Switching…": "Changement en cours…",

  /* ---------- TimingTest (step 2) */
  "REHEARSAL": "RÉPÉTITION",
  "REAL TEST": "TEST RÉEL",
  "{a} “{status}”, {b} not decided": "{a} « {status} », {b} non décidées",
  "{id}: A = {a}, B = {b}": "{id} : A = {a}, B = {b}",
  "{s} session(s) · {r} reviewer(s) · {d} timed decisions · Official: reviewer-time test (FR-EVAL-05)":
    "{s} session(s) · {r} réviseur(s) · {d} décisions chronométrées · Officiel : reviewer-time test (FR-EVAL-05)",
  "Reviewer {name} · {n} alerts · {order}": "Réviseur {name} · {n} alertes · {order}",
  "{n} of {total} decided": "{n} sur {total} décidées",
  "Continue with {format}": "Continuer avec {format}",
  "First: {format}": "D'abord : {format}",
  "Next: {format}": "Ensuite : {format}",
  "Start {format}": "Commencer {format}",
  "{format} · alert {i} of {n}": "{format} · alerte {i} sur {n}",
  "Score {score}": "Score {score}",
  "empty": "vide",
  "No finished check with alerts yet. {link} first.":
    "Aucune vérification terminée avec des alertes pour l'instant. {link} d'abord.",
  "{data} · {when} · {n} alerts": "{data} · {when} · {n} alertes",
  "{n} chosen (between {min} and {max})": "{n} choisie(s) (entre {min} et {max})",
  "Official: order {o}": "Officiel : ordre {o}",
  "{label} sessions": "Sessions {label}",
  "No {label} session yet.": "Aucune session {label} pour l'instant.",
  "All {label} sessions": "Toutes les sessions {label}",

  /* ---------- English parity fixes */
  "{a} \"{status}\", {b} not decided": "{a} « {status} », {b} non décidées",
  "{title}. The numbers are in the table \"See the numbers\" below.":
    "{title}. Les chiffres sont dans le tableau « Voir les chiffres » ci-dessous.",

  /* ---------- English parity fixes 2 */
  "{n} alert put aside with \"{status}\" is past its date":
    "{n} alerte mise de côté avec « {status} » a dépassé sa date",
  "{n} alerts put aside with \"{status}\" are past their date":
    "{n} alertes mises de côté avec « {status} » ont dépassé leur date",

  /* ---------- M5 movements table */
  "What moved this quarter": "Ce qui a bougé ce trimestre",
  "Movement": "Mouvement",
  "This quarter": "Ce trimestre",
  "Outside?": "En dehors ?",
  "Stands out most": "Ressort le plus",
  "{n} points": "{n} points",
  "{series}: change": "{series} : variation",
  "{series}: difference from other countries": "{series} : écart avec les autres pays",
  "{n} of {total} movements is outside its usual range.":
    "{n} mouvement sur {total} est en dehors de sa plage habituelle.",
  "{n} of {total} movements are outside their usual range.":
    "{n} mouvements sur {total} sont en dehors de leur plage habituelle.",
  "Usual range: the middle value of this country's quarters, plus or minus {k} typical spreads.":
    "Plage habituelle : la valeur du milieu des trimestres de ce pays, plus ou moins {k} écarts typiques.",
  "Middle change of the other countries: {v}.": "Variation du milieu des autres pays : {v}.",
  "Official: {method} · {trees} trees · seed {seed}": "Officiel : {method} · {trees} arbres · graine {seed}",

  /* ---------- M5 movements table 2 */
  "in %": "en %",
  "in points": "en points",

  /* ---------- M5 movements table 3 */
  "Outside the usual range": "En dehors de la plage habituelle",

  /* ---------- AI suggestion (D-070) */
  "Confidence: low": "Confiance : faible",
  "Confidence: medium": "Confiance : moyenne",
  "Confidence: high": "Confiance : élevée",
  "AI suggestions are switched off on the online demo.":
    "Les suggestions de l'IA sont désactivées sur la démo en ligne.",
  "AI suggestions are not available on this server.":
    "Les suggestions de l'IA ne sont pas disponibles sur ce serveur.",
  "The AI could not answer. You can still decide on your own.":
    "L'IA n'a pas pu répondre. Vous pouvez quand même décider vous-même.",
  "Ask AI for a suggestion": "Demander une suggestion à l'IA",
  "Optional. The AI only suggests; you decide and save.":
    "Facultatif. L'IA ne fait que suggérer ; c'est vous qui décidez et enregistrez.",
  "The AI is reading this alert…": "L'IA lit cette alerte…",
  "This can take 10 to 30 seconds ({s} s).": "Cela peut prendre de 10 à 30 secondes ({s} s).",
  "AI suggestion – you decide": "Suggestion de l'IA – vous décidez",
  "Suggested decision": "Décision suggérée",
  "Draft reason": "Brouillon de raison",
  "What to check": "Ce qu'il faut vérifier",
  "Copied into the form below. Check it, change what you need, then click “Save my decision”.":
    "Copié dans le formulaire ci-dessous. Relisez-le, modifiez ce qu'il faut, puis cliquez sur « Enregistrer ma décision ».",
  "Use this suggestion": "Utiliser cette suggestion",
  "Ignore": "Ignorer",
  "This answer cannot be chosen for this alert, so it cannot be copied.":
    "Cette réponse ne peut pas être choisie pour cette alerte, elle ne peut donc pas être copiée.",
  "Made by {model}. Nothing is saved until you click “Save my decision”.":
    "Produit par {model}. Rien n'est enregistré tant que vous ne cliquez pas sur « Enregistrer ma décision ».",
  "AI suggestions in this check": "Suggestions de l'IA dans cette vérification",
  "Above the limit": "Au-dessus de la limite",
  "Within the limit": "Dans la limite",
  "Nobody has asked the AI for a suggestion in this check yet.":
    "Personne n'a encore demandé de suggestion à l'IA dans cette vérification.",
  "AI suggestions accepted without change: {a} of {n} ({pct}) – limit {limit}":
    "Suggestions de l'IA acceptées sans modification : {a} sur {n} ({pct}) – limite {limit}",
  "Changed before saving: {e} · Ignored: {r}": "Modifiées avant l'enregistrement : {e} · Ignorées : {r}",
  "Why we watch this: if almost every AI suggestion is kept as it is, people may be approving it without checking. A person must always look at the alert and decide.":
    "Pourquoi nous le suivons : si presque toutes les suggestions de l'IA sont gardées telles quelles, les personnes les approuvent peut-être sans vérifier. Une personne doit toujours examiner l'alerte et décider.",
  "Official: {term} · status {status}": "Officiel : {term} · statut {status}",

  /* ---------- AI suggestion (D-070) 2 */
  "No decision has been saved after an AI suggestion yet.":
    "Aucune décision n'a encore été enregistrée après une suggestion de l'IA.",
  "AI suggestions asked: {n}": "Suggestions de l'IA demandées : {n}",
} as const satisfies Record<string, string>;

/** Every fixed sentence that t() accepts (the English text). */
export type UiKey = keyof typeof UI_FR;

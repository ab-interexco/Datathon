/**
 * French for the fixed messages the AEGIS API sends ({"detail": ...}, fields[].message, job and
 * action "message"). Sources: api/*.py, api/public_mode.py, api/identity.py, docs/API.md and the aegis
 * messages the API passes on verbatim (review, freeze, evaluate, reviewer-time, settings change,
 * verify, replay, runner).
 *
 * Exact English text -> French. Messages with values inside (IDs, numbers, names) are matched with
 * a pattern and the values are copied as they are. Unknown messages are shown in English, unchanged.
 * Codes, run IDs, file names and technical details after a colon stay as the server wrote them.
 *
 * Write a normal space before : ; ? ! – i18n.tsx adds the French non-breaking space.
 */
import { FR_DICTS, FR_FIELD_LABELS } from "./words.fr";

/** A file name in an import message: "x.zip", "x.csv" or "x.zip (member.csv)". */
const NAME = "(.+?\\.(?:zip|csv)(?: \\([^)]*\\))?)";
/** "160 MB" -> "160 Mo". */
const mo = (s: string) => s.replace(/ MB$/, " Mo").replace(/ bytes$/, " octets");
/** Plain series words of the import settings (series_words) in French. */
const SERIES_WORDS_FR: Record<string, string> = { credit: "crédit", ratio: "ratio", "credit gap": "écart de crédit" };
const seriesWords = (s: string) =>
  s
    .split(/, | and /)
    .map((w) => SERIES_WORDS_FR[w] ?? w)
    .join(", ")
    .replace(/, ([^,]+)$/, " et $1");

/* ------------------------------------------------------------------ exact messages */
export const API_FR_EXACT: Record<string, string> = {
  /* generic answers (api/main.py) */
  "Something went wrong on the server. Please try again. The technical details are in the server window.":
    "Un problème est survenu sur le serveur. Veuillez réessayer. Le détail technique est dans la fenêtre du serveur.",
  "The request could not be completed.": "La demande n'a pas pu aboutir.",
  "This action is not allowed on this address.": "Cette action n'est pas autorisée à cette adresse.",
  "Some values are missing or not valid.": "Certaines valeurs manquent ou ne sont pas valides.",
  "Please give a text value.": "Veuillez indiquer un texte.",
  "This value is required.": "Cette valeur est obligatoire.",
  "The request must be a JSON object.": "La demande doit être un objet JSON.",
  "The request is not valid JSON.": "La demande n'est pas un JSON valide.",
  "This value is not valid.": "Cette valeur n'est pas valide.",
  "This server is not set up correctly; please contact the team.":
    "Ce serveur n'est pas configuré correctement ; veuillez contacter l'équipe.",
  "File not found.": "Fichier introuvable.",

  "matches the recorded hash": "correspond à l'empreinte enregistrée",
  "DOES NOT match the recorded hash": "NE correspond PAS à l'empreinte enregistrée",

  /* experimental model opinion (api/model_service.py, D-074) */
  "The model service is not set up on this computer (no access key).":
    "Le service de modèles n'est pas configuré sur cet ordinateur (pas de clé d'accès).",
  "The model service is switched off on the online demo.": "Le service de modèles est désactivé sur la démo en ligne.",
  "The model service is switched off in the settings.": "Le service de modèles est désactivé dans les réglages.",
  "The model service settings could not be read.": "Les réglages du service de modèles n'ont pas pu être lus.",
  "The model service could not be reached. Please check the internet connection or try again later.":
    "Le service de modèles est injoignable. Vérifiez la connexion internet ou réessayez plus tard.",
  "The model service did not accept the access key. Ask the team to check it.":
    "Le service de modèles n'a pas accepté la clé d'accès. Demandez à l'équipe de la vérifier.",
  /* language-model opinion (D-084) */
  "The language model is not used on the practice data, so the practice result stays independent.":
    "Le modèle de langage n'est pas utilisé sur les données de validation, pour que le résultat de la validation reste indépendant.",
  "The language model is not used on the validation data (known issues), so the detection validation stays independent.":
    "Le modèle de langage n'est pas utilisé sur les données de validation (points connus), pour que la validation de la détection reste indépendante.",
  "The language model is already answering a question. Please wait.":
    "Le modèle de langage répond déjà à une question. Veuillez patienter.",
  "The language model key is not set on this server.": "La clé du modèle de langage n'est pas configurée sur ce serveur.",
  "The model's answer could not be read.": "La réponse du modèle n'a pas pu être lue.",
  "The language model is not used on this kind of data.": "Le modèle de langage n'est pas utilisé sur ce type de données.",
  "The language model is switched off in the settings.": "Le modèle de langage est désactivé dans les réglages.",
  "The language model is not set up in the settings.": "Le modèle de langage n'est pas configuré dans les réglages.",
  "The language model took too long to answer. Please try again.": "Le modèle de langage a mis trop de temps à répondre. Veuillez réessayer.",
  "The language model could not be reached. Please try again later.": "Le modèle de langage n'a pas pu être joint. Veuillez réessayer plus tard.",
  "The language model server did not accept the access key. Ask the team to check it.":
    "Le serveur du modèle de langage n'a pas accepté la clé d'accès. Demandez à l'équipe de la vérifier.",
  "The language model named in the settings is not on the server.": "Le modèle de langage indiqué dans les réglages n'est pas sur le serveur.",
  "Language model opinion (experimental) – for information only": "Avis du modèle de langage (expérimental) – pour information seulement",
  "This answer comes from the team's own fine-tuned language model (in French). It can be wrong; it does not change the alert, its score, the review or the evidence. A person decides.":
    "Cette réponse vient du modèle de langage affiné par l'équipe (en français). Elle peut être fausse ; elle ne change ni l'alerte, ni son score, ni la revue, ni les preuves. Une personne décide.",
  "This answer comes from the team's own fine-tuned language model (in the language of the screen). It can be wrong; it does not change the alert, its score, the review or the evidence. A person decides.":
    "Cette réponse vient du modèle de langage affiné par l'équipe (dans la langue de l'écran). Elle peut être fausse ; elle ne change ni l'alerte, ni son score, ni la revue, ni les preuves. Une personne décide.",
  "The model service took too long to answer. Please try again.": "Le service de modèles a mis trop de temps à répondre. Veuillez réessayer.",
  "The model service answer could not be used (it was not in the expected form).":
    "La réponse du service de modèles n'a pas pu être utilisée (elle n'avait pas la forme attendue).",
  "The model service call failed. Please try again later.": "L'appel au service de modèles a échoué. Veuillez réessayer plus tard.",
  "AEGIS could not compute any of the values the plausibility model needs for this alert.":
    "AEGIS n'a pu calculer aucune des valeurs dont le modèle de plausibilité a besoin pour cette alerte.",
  "This alert has no summary text to send to the controls sorter.":
    "Cette alerte n'a pas de texte de résumé à envoyer au classeur de contrôles.",
  "This check has no data-quality results (stage 2), so no volume opinion can be asked.":
    "Cette vérification n'a pas de résultats de qualité des données (étape 2) : aucun avis sur le volume ne peut être demandé.",
  "Nothing was sent to the model service.": "Rien n'a été envoyé au service de modèles.",
  "The model is unsure: no control stands out for this alert.": "Le modèle n'est pas sûr : aucun contrôle ne ressort pour cette alerte.",

  /* accounts and sign-in by email (api/accounts.py, D-076 / D-078) */
  "Please sign in first: type your email address on the sign-in page.":
    "Veuillez d'abord vous connecter : saisissez votre adresse e-mail sur la page de connexion.",
  "This email has no access to AEGIS. Ask your administrator.": "Cet e-mail n'a pas accès à AEGIS. Demandez à votre administrateur.",
  "Please type your email address.": "Veuillez saisir votre adresse e-mail.",
  "Only the superadmin can deactivate an administrator.": "Seul le superadministrateur peut désactiver un administrateur.",
  "Sign-in is not available: the accounts settings could not be read. Please contact the team.":
    "La connexion n'est pas disponible : les réglages des comptes n'ont pas pu être lus. Veuillez contacter l'équipe.",
  "Type the email address your administrator added for you. There is no password.":
    "Saisissez l'adresse e-mail que votre administrateur a ajoutée pour vous. Il n'y a pas de mot de passe.",
  "This action is not given to any role, so it is refused.": "Cette action n'est donnée à aucun rôle : elle est refusée.",
  "Choose at least one role.": "Choisissez au moins un rôle.",
  "The superadmin account cannot be deactivated.": "Le compte superadministrateur ne peut pas être désactivé.",
  "The superadmin account cannot be deleted.": "Le compte superadministrateur ne peut pas être supprimé.",
  "Only the superadmin can delete an administrator.": "Seul le superadministrateur peut supprimer un administrateur.",
  "You cannot delete your own account. Ask another administrator.":
    "Vous ne pouvez pas supprimer votre propre compte. Demandez à un autre administrateur.",
  "The superadmin always keeps the administrator role.": "Le superadministrateur garde toujours le rôle d'administrateur.",
  "Only the superadmin can give or remove the administrator role.":
    "Seul le superadministrateur peut donner ou retirer le rôle d'administrateur.",
  "You cannot change your own roles or deactivate your own account. Ask another administrator.":
    "Vous ne pouvez pas modifier vos propres rôles ni désactiver votre propre compte. Demandez à un autre administrateur.",
  "Nothing to change: send roles and/or active.": "Rien à modifier : envoyez des rôles et/ou l'état actif.",
  "The team passcode is no longer used: sign in with your AEGIS account; what you can do depends on your roles.":
    "Le code de l'équipe n'est plus utilisé : connectez-vous avec votre compte AEGIS ; ce que vous pouvez faire dépend de vos rôles.",
  "You requested this change, so another approver must decide on it (four-eyes rule).":
    "Vous avez demandé cette modification : un autre approbateur doit donc décider (règle des quatre yeux).",
  "This change was already approved.": "Cette modification a déjà été approuvée.",
  "This change was already rejected.": "Cette modification a déjà été refusée.",

  /* sign-in (api/identity.py, D-065) */
  "Please sign in with your email first.": "Veuillez d'abord vous connecter avec votre e-mail.",
  "Please type a valid email address, for example name@company.com.":
    "Veuillez saisir une adresse e-mail valide, par exemple nom@entreprise.com.",

  /* GET /api/datasets – imported item (BIS import) */
  "Your own file: the AEGIS template, or the WS_TC / WS_CREDIT_GAP files downloaded from the BIS data portal (.zip or .csv, several at once).":
    "Votre propre fichier : le modèle AEGIS, ou les fichiers WS_TC / WS_CREDIT_GAP téléchargés sur le portail de données de la BRI (.zip ou .csv, plusieurs à la fois).",

  /* online demo (api/public_mode.py, D-064) */
  "Editing is locked on the online demo. Click 'Unlock editing' and type the team passcode.":
    "La modification est verrouillée sur la démo en ligne. Cliquez sur « Déverrouiller la modification » et saisissez le code de l'équipe.",
  "Settings can only be changed on the team PC.": "Les réglages ne peuvent être modifiés que sur le PC de l'équipe.",
  "The sealed list of known issues is not on this server. Compare on the team PC.":
    "La liste scellée des points connus n'est pas sur ce serveur. Faites la comparaison sur le PC de l'équipe.",
  "This passcode is not right.": "Ce code n'est pas le bon.",
  "Editing is not available on this server: no team passcode was set.":
    "La modification n'est pas disponible sur ce serveur : aucun code d'équipe n'a été défini.",
  "This address is not allowed for this application.": "Cette adresse n'est pas autorisée pour cette application.",
  "Editing is always open on this computer.": "La modification est toujours ouverte sur cet ordinateur.",
  "Editing is unlocked.": "La modification est déverrouillée.",
  "Editing is locked.": "La modification est verrouillée.",
  "Please type the team passcode.": "Veuillez saisir le code de l'équipe.",
  "Online version of AEGIS. Sign in with your AEGIS account; what you can do depends on your roles.":
    "Version en ligne d'AEGIS. Connectez-vous avec votre compte AEGIS ; ce que vous pouvez faire dépend de vos rôles.",
  "Online demo – changes are temporary. Anyone can look; editing needs the team passcode.":
    "Démo en ligne – les modifications sont temporaires. Tout le monde peut regarder ; modifier demande le code de l'équipe.",

  /* runs, jobs, alerts, proof */
  "Please type your name or ID.": "Veuillez saisir votre nom ou identifiant.",
  "Please choose or import the file to check.": "Veuillez choisir ou importer le fichier à vérifier.",
  "Use COMPLETE or INCOMPLETE.": "Utilisez COMPLETE ou INCOMPLETE.",
  "Please give a number from 0 to 100.": "Veuillez indiquer un nombre de 0 à 100.",
  "Please give a date like 2026-12-14.": "Veuillez indiquer une date comme 2026-12-14.",
  "Use exclude or only.": "Utilisez exclude ou only.",
  "A check is already running. Please wait until it has finished.":
    "Une vérification est déjà en cours. Veuillez attendre qu'elle soit terminée.",
  "This check is still running. Please wait until it has finished.":
    "Cette vérification est encore en cours. Veuillez attendre qu'elle soit terminée.",
  "This job is not known. It may belong to an earlier start of the application; the check itself is in the list of past checks.":
    "Cette tâche est inconnue. Elle date peut-être d'un démarrage précédent de l'application ; la vérification elle-même est dans la liste des vérifications passées.",
  "The check has started.": "La vérification a démarré.",
  "The check is finished.": "La vérification est terminée.",
  "The check stopped early.": "La vérification s'est arrêtée avant la fin.",
  "The check is being run again to compare the results.": "La vérification est relancée pour comparer les résultats.",
  "The replay is finished.": "La relance est terminée.",
  "This check has no list of alerts to download.": "Cette vérification n'a pas de liste d'alertes à télécharger.",
  "This check has no proof folder yet.": "Cette vérification n'a pas encore de dossier de preuves.",
  "File not found in this check.": "Fichier introuvable dans cette vérification.",
  "This data file cannot be downloaded.": "Ce fichier de données ne peut pas être téléchargé.",
  "Detection methods are not available yet; only data-quality alerts.":
    "Les méthodes de détection ne sont pas encore disponibles ; seulement les alertes de qualité des données.",
  "Evidence module not available yet.": "Le module de preuve n'est pas encore disponible.",

  /* decisions (api/review_view.py + aegis review) */
  "Only a reviewer can save a decision.": "Seul un réviseur peut enregistrer une décision.",
  "Only a reviewer can close the review.": "Seul un réviseur peut clôturer la revue.",
  "The decision was not saved. Please complete or correct the fields shown.":
    "La décision n'a pas été enregistrée. Veuillez compléter ou corriger les champs indiqués.",
  "Decision time must be a date and time with a time zone, e.g. 2026-12-14T15:30:00+01:00.":
    "L'heure de la décision doit être une date et une heure avec un fuseau horaire, par ex. 2026-12-14T15:30:00+01:00.",
  "Target review date must be a date in the form YYYY-MM-DD.":
    "La date de décision prévue doit être une date au format AAAA-MM-JJ.",

  /* practice results (freeze / evaluate) */
  "This run was already evaluated; the saved result is shown.":
    "Cette vérification a déjà été comparée ; le résultat enregistré est affiché.",

  /* reviewer timing test */
  "Please choose the check to use.": "Veuillez choisir la vérification à utiliser.",
  "Use real or rehearsal.": "Utilisez real ou rehearsal.",
  "A reviewer ID is required.": "Un identifiant de réviseur est obligatoire.",
  "Format must be A or B.": "Le format doit être A ou B.",
  "Seconds must be a number.": "Les secondes doivent être un nombre.",
  "Each decision must be a dictionary.": "Chaque décision doit être un dictionnaire.",
  "Each decision needs a format A or B.": "Chaque décision doit avoir un format A ou B.",
  "The session must be a dictionary.": "La session doit être un dictionnaire.",
  "The run has no readable profile: cannot read the random seed.":
    "La vérification n'a pas de réglages lisibles : impossible de lire la graine aléatoire.",

  /* settings changes */
  "Please choose the setting to change.": "Veuillez choisir le réglage à modifier.",
  "Please give the new value.": "Veuillez indiquer la nouvelle valeur.",
  "Please choose the settings version to make active.": "Veuillez choisir la version des réglages à mettre en service.",
  "A reason is required.": "Une raison est obligatoire.",
  "'requested by' is required.": "Le demandeur est obligatoire.",
  "The setting to change (param) is required.": "Le réglage à modifier (param) est obligatoire.",
  "No free profile version number found.": "Aucun numéro de version des réglages n'est libre.",
  "Only the control owner can request or activate a settings change.":
    "Seul le responsable du contrôle peut demander ou mettre en service une modification des réglages.",
  "The settings change is being checked (two test runs).":
    "La modification des réglages est en cours de contrôle (deux vérifications de test).",
  "The settings change is recorded.": "La modification des réglages est enregistrée.",
  "Non-regression not run for this request.": "Le test de non-régression n'a pas été lancé pour cette demande.",

  /* import: BIS downloads, .zip, several files (V2, docs/API.md §10) */
  "This file is neither the AEGIS format nor a BIS download. Use the template, or the CSV/ZIP file downloaded from the BIS data portal (WS_TC or WS_CREDIT_GAP).":
    "Ce fichier n'est ni au format AEGIS ni un téléchargement de la BRI. Utilisez le modèle, ou le fichier CSV/ZIP téléchargé sur le portail de données de la BRI (WS_TC ou WS_CREDIT_GAP).",
  "This file uses ';' as separator. Save it as 'CSV UTF-8 (comma delimited)' or use the template.":
    "Ce fichier utilise « ; » comme séparateur. Enregistrez-le au format « CSV UTF-8 (délimité par des virgules) » ou utilisez le modèle.",
  "A file in the AEGIS format must be imported on its own. Several files can be imported together only when they are all BIS downloads.":
    "Un fichier au format AEGIS doit être importé seul. Plusieurs fichiers ne peuvent être importés ensemble que s'ils sont tous des téléchargements de la BRI.",
  "Please import one file at a time.": "Veuillez importer un fichier à la fois.",

  /* import your own file */
  "Importing a file is not available: the import settings file is missing or not valid.":
    "L'import de fichier n'est pas disponible : le fichier de réglages de l'import manque ou n'est pas valide.",
  "Please choose a file to import.": "Veuillez choisir un fichier à importer.",
  "The file cannot be imported.": "Le fichier ne peut pas être importé.",
  "The file name is not allowed: please use a plain file name, without folders.":
    "Ce nom de fichier n'est pas autorisé : utilisez un nom de fichier simple, sans dossier.",
  "The file is empty.": "Le fichier est vide.",
  "The file has column names but no data rows.": "Le fichier a des noms de colonnes mais aucune ligne de données.",
  "The file could not be saved under a new name; please try again in a second.":
    "Le fichier n'a pas pu être enregistré sous un nouveau nom ; veuillez réessayer dans une seconde.",

  /* verify */
  "No evidence manifest found for this run: integrity cannot be checked.":
    "Aucun manifeste de preuve trouvé pour cette vérification : l'intégrité ne peut pas être contrôlée.",
};

/* ------------------------------------------------------------------ helpers */
const status = (s: string) => FR_DICTS.status[s as keyof typeof FR_DICTS.status]?.label ?? s;
const quoteStatus = (s: string) => `« ${status(s)} »`;
/** "Confirmed anomaly, Expected movement, …" -> the French simple labels. */
const statusList = (list: string) =>
  list
    .split(", ")
    .map((s) => status(s.trim()))
    .join(", ");
const field = (label: string) => FR_FIELD_LABELS[label] ?? label;
const dataset = (d: string) => FR_DICTS.dataset[d as keyof typeof FR_DICTS.dataset]?.label ?? d;
const orList = (list: string) => list.replace(/ or /g, " ou ");
const fieldLabels = Object.keys(FR_FIELD_LABELS)
  .sort((a, b) => b.length - a.length)
  .map((l) => l.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))
  .join("|");

type Rule = [RegExp, (m: RegExpExecArray) => string];

/* ------------------------------------------------------------------ messages with values */
export const API_FR_PATTERNS: Rule[] = [
  /* generic / online demo / sign-in */
  [/^Too many wrong passcodes\. Please wait (\d+) seconds and try again\.$/, (m) => `Trop de codes faux. Veuillez attendre ${m[1]} secondes et réessayer.`],
  [/^Too many attempts\. Please wait (\d+) seconds and try again\.$/, (m) => `Trop de tentatives. Veuillez attendre ${m[1]} secondes et réessayer.`],
  /* the address is captured, not written here: the built app must hold no external-looking address */
  [/^This application only answers on this computer: open it at (\S+?)\.$/, (m) => `Cette application ne répond que sur cet ordinateur : ouvrez-la à l'adresse ${m[1]}.`],
  [/^There is no API address (.+)\.$/, (m) => `Il n'y a pas d'adresse d'API ${m[1]}.`],
  [/^The AEGIS settings could not be read: ([\s\S]*)$/, (m) => `Les réglages d'AEGIS n'ont pas pu être lus : ${m[1]}`],

  /* runs and jobs */
  [/^No check found with the ID (.+)\.$/, (m) => `Aucune vérification trouvée avec l'identifiant ${m[1]}.`],
  [/^No imported file with the ID (.+)\.$/, (m) => `Aucun fichier importé avec l'identifiant ${m[1]}.`],
  [/^Please choose the data to check: (.+)\.$/, (m) => `Veuillez choisir les données à vérifier : ${orList(m[1]!)}.`],
  [/^The data file for this choice was not found: (.+)$/, (m) => `Le fichier de données de ce choix est introuvable : ${m[1]}`],
  [/^There is no valid settings version (.+)\.$/, (m) => `Il n'y a pas de version valide des réglages ${m[1]}.`],
  [/^There is no valid settings file (.+)\.$/, (m) => `Il n'y a pas de fichier de réglages valide ${m[1]}.`],
  [/^The check could not start: ([\s\S]*)$/, (m) => `La vérification n'a pas pu démarrer : ${m[1]}`],
  [/^Run completed: (\d+) possible issue\(s\) to review\.$/, (m) => `Vérification terminée : ${m[1]} point(s) à vérifier.`],
  [/^Run stopped at stage (\w+): ([\s\S]*)$/, (m) => `Vérification arrêtée à l'étape ${m[1]} : ${m[2]}`],
  [/^Evidence pack could not be built: ([\s\S]*)$/, (m) => `Le dossier de preuves n'a pas pu être créé : ${m[1]}`],
  [/^No alert with the ID (.+) in this check\.$/, (m) => `Aucune alerte avec l'identifiant ${m[1]} dans cette vérification.`],

  /* proof folder */
  [/^There is no proof folder version (.+) for this check\.$/, (m) => `Il n'y a pas de version ${m[1]} du dossier de preuves pour cette vérification.`],
  [/^The proof folder could not be updated: ([\s\S]*)$/, (m) => `Le dossier de preuves n'a pas pu être mis à jour : ${m[1]}`],
  [
    /^Integrity confirmed: (\d+) of (\d+) files unchanged since evidence version (\d+) was built(?:; (\d+) append-only log\(s\) grew without change)?\.$/,
    (m) =>
      `Intégrité confirmée : ${m[1]} fichiers sur ${m[2]} inchangés depuis la création de la version ${m[3]} du dossier de preuves` +
      (m[4] ? ` ; ${m[4]} journal(aux) en ajout seul a(ont) grandi sans modification.` : "."),
  ],
  [
    /^Integrity problem in evidence version (\d+): (\d+) file\(s\) changed, (\d+) file\(s\) missing\. Never edit evidence: create a new version\.$/,
    (m) =>
      `Problème d'intégrité dans la version ${m[1]} du dossier de preuves : ${m[2]} fichier(s) modifié(s), ${m[3]} fichier(s) manquant(s). Ne modifiez jamais une preuve : créez une nouvelle version.`,
  ],
  [/^Evidence version (\S+) has no manifest\.json: integrity cannot be checked\.$/, (m) => `La version ${m[1]} du dossier de preuves n'a pas de manifest.json : l'intégrité ne peut pas être contrôlée.`],
  [/^manifest\.json of evidence version (\S+) cannot be read: ([\s\S]*)$/, (m) => `Le manifest.json de la version ${m[1]} du dossier de preuves ne peut pas être lu : ${m[2]}`],
  [
    /^Replay identical: (\d+) alert IDs identical, largest score difference (\S+) \(tolerance (\S+)\)\.$/,
    (m) => `Relance identique : ${m[1]} identifiants d'alerte identiques, plus grand écart de score ${m[2]} (tolérance ${m[3]}).`,
  ],
  [
    /^Replay differs: (\d+) alert\(s\) only in the original, (\d+) only in the replay, (\d+) score\(s\) beyond tolerance (\S+); replay status (\S+)\.$/,
    (m) =>
      `La relance diffère : ${m[1]} alerte(s) seulement dans l'original, ${m[2]} seulement dans la relance, ${m[3]} score(s) au-delà de la tolérance ${m[4]} ; statut de la relance ${m[5]}.`,
  ],
  [/^The replay could not be completed: ([\s\S]*)$/, (m) => `La relance n'a pas pu aboutir : ${m[1]}`],

  /* decisions (aegis.pipeline.review) */
  [/^Unknown field\(s\): (.+)\.$/, (m) => `Champ(s) inconnu(s) : ${m[1]}.`],
  [/^Status is required: choose one of (.+)\.$/, (m) => `Le statut est obligatoire : choisissez parmi ${statusList(m[1]!)}.`],
  [/^'(.+)' is set automatically; choose one of (.+)\.$/, (m) => `${quoteStatus(m[1]!)} est attribué automatiquement ; choisissez parmi ${statusList(m[2]!)}.`],
  [/^Unknown status '(.+)': choose one of (.+)\.$/, (m) => `Statut inconnu « ${m[1]} » : choisissez parmi ${statusList(m[2]!)}.`],
  [new RegExp(`^(${fieldLabels}) is required when the status is '(.+)'\\.$`), (m) => `${field(m[1]!)} est obligatoire quand le statut est ${quoteStatus(m[2]!)}.`],
  [new RegExp(`^(${fieldLabels}) is required\\.$`), (m) => `${field(m[1]!)} est obligatoire.`],
  [/^Feedback label must be one of: (.+)\.$/, (m) => `La raison de la fausse alerte doit être l'une de : ${m[1]}.`],
  [/^Target review date (\S+) is before the decision date (\S+)\.$/, (m) => `La date de décision prévue ${m[1]} est avant la date de la décision ${m[2]}.`],
  [/^Alert (\S+) is not part of this run\.$/, (m) => `L'alerte ${m[1]} ne fait pas partie de cette vérification.`],
  [/^Run ID (\S+) does not match this run \((.+)\)\.$/, (m) => `L'identifiant ${m[1]} ne correspond pas à cette vérification (${m[2]}).`],

  /* practice results */
  [
    /^Run (\S+) is not frozen\. Freeze it first \((.+)\); the register stays sealed until then\.$/,
    (m) => `La vérification ${m[1]} n'est pas verrouillée. Verrouillez-la d'abord (${m[2]}) ; le registre reste scellé jusque-là.`,
  ],
  [/^The alerts of run (\S+) changed since they were frozen; comparison refused\.$/, (m) => `Les alertes de la vérification ${m[1]} ont changé depuis leur verrouillage ; comparaison refusée.`],
  [
    /^Run (\S+) is on the '(.+)' dataset; the error register describes the '(.+)' dataset\.$/,
    (m) => `La vérification ${m[1]} porte sur le jeu de données « ${dataset(m[2]!)} » ; la liste scellée des points connus décrit le jeu « ${dataset(m[3]!)} ».`,
  ],
  [/^Run (\S+) has no (\S+): only a run that finished detection and explanation can be frozen\.$/, (m) => `La vérification ${m[1]} n'a pas de ${m[2]} : seule une vérification qui a fini la détection et l'explication peut être verrouillée.`],
  [/^Run (\S+) has status (\S+); only a COMPLETED run can be frozen\.$/, (m) => `La vérification ${m[1]} a le statut ${m[2]} ; seule une vérification COMPLETED peut être verrouillée.`],
  [/^Run already frozen at (.+); nothing changed\.$/, (m) => `Vérification déjà verrouillée le ${m[1]} ; rien n'a changé.`],
  [/^(\d+) alerts frozen; the run can now be evaluated\.$/, (m) => `${m[1]} alertes verrouillées ; la vérification peut maintenant être comparée.`],
  [/^(\d+) of (\d+) deliberate changes found; precision (\d+)%\.$/, (m) => `${m[1]} points connus trouvés sur ${m[2]} ; précision ${m[3]} %.`],
  [/^The error register declares (\d+) errors but (\d+) could be read; comparison refused\.$/, (m) => `La liste scellée annonce ${m[1]} points connus mais ${m[2]} ont pu être lus ; comparaison refusée.`],
  [/^Series or periods could not be read for register entries (.+); comparison refused\.$/, (m) => `Les séries ou périodes n'ont pas pu être lues pour les entrées ${m[1]} du registre ; comparaison refusée.`],
  [/^The error register was not found at the path given in (.+)\.$/, (m) => `La liste scellée des points connus est introuvable au chemin indiqué dans ${m[1]}.`],

  /* reviewer timing test */
  [/^'(.+)' is not a valid session ID\.$/, (m) => `« ${m[1]} » n'est pas un identifiant de session valide.`],
  [/^The run has only (\d+) alert\(s\) to choose from; (\d+) requested\.$/, (m) => `La vérification n'a que ${m[1]} alerte(s) à choisir ; ${m[2]} demandée(s).`],
  [/^Format order must be one of (.+)\.$/, (m) => `L'ordre des formats doit être l'un de : ${m[1]}.`],
  [/^Label must be one of (.+)\.$/, (m) => `Le type doit être l'un de : ${m[1]}.`],
  [/^Alert\(s\) not in run (\S+): (.+)$/, (m) => `Alerte(s) absente(s) de la vérification ${m[1]} : ${m[2]}`],
  [/^Choose between (\d+) and (\d+) alerts \((\d+) given\)\.$/, (m) => `Choisissez entre ${m[1]} et ${m[2]} alertes (${m[3]} indiquée(s)).`],
  [/^A session with ID (\S+) already exists\.$/, (m) => `Une session avec l'identifiant ${m[1]} existe déjà.`],
  [/^No reviewer-time session with ID (\S+)\.$/, (m) => `Aucune session de chronométrage avec l'identifiant ${m[1]}.`],
  [/^Alert (\S+) is not part of session (\S+)\.$/, (m) => `L'alerte ${m[1]} ne fait pas partie de la session ${m[2]}.`],
  [/^Decision on alert (\S+) which is not in the session\.$/, (m) => `Décision sur l'alerte ${m[1]}, qui n'est pas dans la session.`],
  [/^Status must be one of: (.+) \(alert (\S+), format (\S+)\)\.$/, (m) => `Le statut doit être l'un de : ${statusList(m[1]!)} (alerte ${m[2]}, format ${m[3]}).`],
  [/^Status must be one of: (.+)\.$/, (m) => `Le statut doit être l'un de : ${statusList(m[1]!)}.`],
  [/^Seconds must be a number \(alert (\S+)\)\.$/, (m) => `Les secondes doivent être un nombre (alerte ${m[1]}).`],
  [/^Seconds must be between 0 and (\S+) \(alert (\S+)\)\.$/, (m) => `Les secondes doivent être entre 0 et ${m[1]} (alerte ${m[2]}).`],
  [/^Seconds must be between 0 and (\S+)\.$/, (m) => `Les secondes doivent être entre 0 et ${m[1]}.`],

  /* settings changes */
  [/^Version (.+) is now active\.$/, (m) => `La version ${m[1]} est maintenant en service.`],
  [/^The settings change could not be completed: ([\s\S]*)$/, (m) => `La modification des réglages n'a pas pu aboutir : ${m[1]}`],
  [/^Setting '(.+)' does not exist in the profile \(stopped at '(.+)'\)\.$/, (m) => `Le réglage « ${m[1]} » n'existe pas dans les réglages (arrêt à « ${m[2]} »).`],
  [/^New value (.+) does not have the same type as the current value (.+)\.$/, (m) => `La nouvelle valeur ${m[1]} n'est pas du même type que la valeur actuelle ${m[2]}.`],
  [/^Profile version '(.+)' is not of the form major\.minor\.$/, (m) => `La version des réglages « ${m[1]} » n'est pas de la forme majeure.mineure.`],
  [/^'(.+)' is managed by the workflow and cannot be changed directly\.$/, (m) => `« ${m[1]} » est géré par le processus et ne peut pas être modifié directement.`],
  [/^'(.+)' is a group of settings; change one value at a time\.$/, (m) => `« ${m[1]} » est un groupe de réglages ; modifiez une valeur à la fois.`],
  [/^'(.+)' already has the value (.+): nothing to change\.$/, (m) => `« ${m[1]} » a déjà la valeur ${m[2]} : rien à modifier.`],
  [/^The new value makes the profile invalid: ([\s\S]*)$/, (m) => `La nouvelle valeur rend les réglages invalides : ${m[1]}`],
  [/^Non-regression failed: ([\s\S]*)$/, (m) => `Le test de non-régression a échoué : ${m[1]}`],
  [
    /^Both runs completed with COMPLETE evidence\. Alerts (\d+) -> (\d+) \((\d+) added, (\d+) removed\)\.$/,
    (m) => `Les deux vérifications sont terminées avec une preuve COMPLETE. Alertes ${m[1]} -> ${m[2]} (${m[3]} ajoutée(s), ${m[4]} retirée(s)).`,
  ],
  [
    /^Profile v(\S+) created \((.+)\)\. Non-regression (\w+)\. It is now the active profile\.$/,
    (m) => `Réglages v${m[1]} créés (${m[2]}). Non-régression ${m[3]}. C'est maintenant la version en service.`,
  ],
  [
    /^Profile v(\S+) created \((.+)\)\. Non-regression (\w+)\. Active profile unchanged \(v(.+)\)\.$/,
    (m) => `Réglages v${m[1]} créés (${m[2]}). Non-régression ${m[3]}. La version en service ne change pas (v${m[4]}).`,
  ],

  /* V2: model service, accounts, approvals */
  [/^The model service did not accept the values sent \(HTTP (\d+)\)\.$/, (m) => `Le service de modèles n'a pas accepté les valeurs envoyées (HTTP ${m[1]}).`],
  [/^The language model server had a problem \(HTTP (\d+)\)\. Please try again later\.$/, (m) => `Le serveur du modèle de langage a rencontré un problème (HTTP ${m[1]}). Veuillez réessayer plus tard.`],
  [/^No language model question with the ID (.+) \(the server may have restarted\)\.$/, (m) => `Aucune question au modèle de langage avec l'identifiant ${m[1]} (le serveur a peut-être redémarré).`],
  [/^The model service had a problem \(HTTP (\d+)\)\. Please try again later\.$/, (m) => `Le service de modèles a rencontré un problème (HTTP ${m[1]}). Veuillez réessayer plus tard.`],
  [/^Too many sign-in attempts from this connection\. Please wait (\d+) minutes and try again\.$/, (m) => `Trop de tentatives de connexion depuis cette connexion. Veuillez attendre ${m[1]} minutes et réessayer.`],
  [/^(\S+) already has an account\.$/, (m) => `${m[1]} a déjà un compte.`],
  [/^(\S+) can now sign in to AEGIS by typing this email address\.$/, (m) => `${m[1]} peut maintenant se connecter à AEGIS en saisissant cette adresse e-mail.`],
  [/^(\S+) is deactivated and signed out everywhere\.$/, (m) => `${m[1]} est désactivé et déconnecté partout.`],
  [/^(\S+) is active again\.$/, (m) => `${m[1]} est de nouveau actif.`],
  [/^(\S+) is deleted\. They can no longer sign in\. The history of their actions is kept\.$/, (m) => `${m[1]} est supprimé. Cette personne ne peut plus se connecter. L'historique de ses actions est conservé.`],
  [/^Roles of (\S+) saved\. They apply at once\.$/, (m) => `Rôles de ${m[1]} enregistrés. Ils s'appliquent tout de suite.`],
  [/^Your role does not allow you to (.+)\. Ask an administrator if you need it\.$/, (m) => `Votre rôle ne vous permet pas de faire ceci (${m[1]}). Demandez-le à un administrateur si vous en avez besoin.`],
  [/^Please type a valid email address, for example first\.last@(.+)\.$/, (m) => `Veuillez saisir une adresse e-mail valide, par exemple prenom.nom@${m[1]}.`],
  [/^Only addresses ending in (.+) can have an AEGIS account\.$/, (m) => `Seules les adresses se terminant par ${m[1]} peuvent avoir un compte AEGIS.`],
  [/^There is no account for (\S+)\.$/, (m) => `Il n'y a pas de compte pour ${m[1]}.`],
  [/^Unknown role: (.+)\. Choose from: (.+)\.$/, (m) => `Rôle inconnu : ${m[1]}. Choisissez parmi : ${m[2]}.`],
  [/^Change approved: version (.+) is now active\.$/, (m) => `Modification approuvée : la version ${m[1]} est maintenant en service.`],
  [/^This change cannot be approved: its non-regression check did not pass \((\w+)\)\.([\s\S]*)$/, (m) => `Cette modification ne peut pas être approuvée : son test de non-régression n'est pas passé (${m[1]}).${m[2]}`],

  /* import: BIS downloads, .zip, several files (V2). File names are kept as they are. */
  [/^You can import at most (\d+) files at once\.$/, (m) => `Vous pouvez importer au plus ${m[1]} fichiers à la fois.`],
  [/^The same file was chosen twice: (.+) and (.+)\.$/, (m) => `Le même fichier a été choisi deux fois : ${m[1]} et ${m[2]}.`],
  [
    /^Two files are the same BIS dataset \((.+)\): (.+) and (.+)\. Please choose only one of them\.$/,
    (m) => `Deux fichiers sont le même jeu de données de la BRI (${m[1]}) : ${m[2]} et ${m[3]}. Veuillez n'en choisir qu'un.`,
  ],
  [new RegExp(`^${NAME} is not a valid ZIP file\\.$`, "i"), (m) => `${m[1]} n'est pas un fichier ZIP valide.`],
  [new RegExp(`^${NAME} contains no CSV file\\.$`, "i"), (m) => `${m[1]} ne contient aucun fichier CSV.`],
  [
    new RegExp(`^${NAME} contains too many files \\((\\d+)\\); the limit is (\\d+)\\.$`, "i"),
    (m) => `${m[1]} contient trop de fichiers (${m[2]}) ; la limite est de ${m[3]}.`,
  ],
  [
    new RegExp(`^${NAME} is too big once unzipped \\((.+)\\); the limit is (.+)\\.$`, "i"),
    (m) => `${m[1]} est trop gros une fois décompressé (${mo(m[2]!)}) ; la limite est de ${mo(m[3]!)}.`,
  ],
  [
    new RegExp(`^${NAME} is protected by a password; please use the file as downloaded\\.$`, "i"),
    (m) => `${m[1]} est protégé par un mot de passe ; veuillez utiliser le fichier tel que téléchargé.`,
  ],
  [new RegExp(`^${NAME} could not be read from its ZIP file\\.$`, "i"), (m) => `${m[1]} n'a pas pu être lu dans son fichier ZIP.`],
  [new RegExp(`^${NAME} could not be read from its ZIP file \\((.+)\\)\\.$`, "i"), (m) => `${m[1]} n'a pas pu être lu dans son fichier ZIP (${m[2]}).`],
  [new RegExp(`^${NAME} is empty\\.$`, "i"), (m) => `${m[1]} est vide.`],
  [
    new RegExp(`^${NAME} is the BIS dataset (\\S+), which AEGIS does not use here\\. Use the BIS download\\(s\\) (.+)\\.$`, "i"),
    (m) => `${m[1]} est le jeu de données ${m[2]} de la BRI, qu'AEGIS n'utilise pas ici. Utilisez le ou les téléchargements de la BRI ${m[3]!.replace(/ and /g, " et ")}.`,
  ],
  [
    new RegExp(`^AEGIS could not tell which BIS dataset ${NAME} is\\. Use the file\\(s\\) downloaded from the BIS data portal: (.+)\\.$`, "i"),
    (m) => `AEGIS n'a pas pu savoir quel jeu de données de la BRI est ${m[1]}. Utilisez le ou les fichiers téléchargés sur le portail de données de la BRI : ${m[2]!.replace(/ and /g, " et ")}.`,
  ],
  [
    new RegExp(`^${NAME} looks like a BIS download but has no (\\S+) column\\.$`, "i"),
    (m) => `${m[1]} ressemble à un téléchargement de la BRI mais n'a pas de colonne ${m[2]}.`,
  ],
  [
    new RegExp(`^${NAME} has no column (.+), needed for the series (\\S+)\\.$`, "i"),
    (m) => `${m[1]} n'a pas de colonne ${m[2]}, nécessaire pour la série ${m[3]}.`,
  ],
  [new RegExp(`^${NAME} has column names but no data rows\\.$`, "i"), (m) => `${m[1]} a des noms de colonnes mais aucune ligne de données.`],
  [new RegExp(`^${NAME} could not be read as UTF-8 text\\.$`, "i"), (m) => `${m[1]} n'a pas pu être lu comme du texte UTF-8.`],
  [new RegExp(`^${NAME} could not be read as a CSV file \\((.+)\\)\\.$`, "i"), (m) => `${m[1]} n'a pas pu être lu comme un fichier CSV (${m[2]}).`],
  [
    /^No row of the file matches the active profile \(countries (.+); series (.+); periods (\S+) to (\S+)\)\. Nothing was imported\.$/,
    (m) => `Aucune ligne du fichier ne correspond aux réglages en vigueur (pays ${m[1]} ; séries ${m[2]} ; périodes ${m[3]} à ${m[4]}). Rien n'a été importé.`,
  ],
  /* import notes (shown with the imported file) */
  [
    /^Converted from the BIS downloads?: (\d+) rows kept out of (\d+) rows read \(profile (\S+) version (\S+): (\d+) countries, periods (\S+) to (\S+)\)\.$/,
    (m) => `Converti à partir des téléchargements de la BRI : ${m[1]} lignes gardées sur ${m[2]} lignes lues (réglages ${m[3]} version ${m[4]} : ${m[5]} pays, périodes ${m[6]} à ${m[7]}).`,
  ],
  [
    /^Only (.+) series were found; the (.+) \((.+)\) (?:was|were) not included\.$/,
    (m) => `Seules les séries ${seriesWords(m[1]!)} ont été trouvées ; les séries ${seriesWords(m[2]!)} (${m[3]}) n'ont pas été incluses.`,
  ],
  [/^No rows were found for (.+); the load and quality checks will report it\.$/, (m) => `Aucune ligne n'a été trouvée pour ${m[1]} ; les contrôles de chargement et de qualité le signaleront.`],
  [/^(\d+) row\(s\) whose period is not a quarter \(like 2010-Q1\) were left out\.$/, (m) => `${m[1]} ligne(s) dont la période n'est pas un trimestre (comme 2010-Q1) ont été écartée(s).`],
  [/^The CSV file (.+) inside (.+) was imported\.$/, (m) => `Le fichier CSV ${m[1]} contenu dans ${m[2]} a été importé.`],

  /* import your own file */
  [/^Only these file types can be imported: (.+)\.$/, (m) => `Seuls ces types de fichier peuvent être importés : ${m[1]}.`],
  [/^The file is too big: the limit is (.+)\.$/, (m) => `Le fichier est trop gros : la limite est de ${m[1]!.replace(/ MB$/, " Mo").replace(/ bytes$/, " octets")}.`],
  [/^The file could not be read as (\S+) text\. Save it as CSV (\S+) and try again\.$/, (m) => `Le fichier n'a pas pu être lu comme du texte ${m[1]}. Enregistrez-le en CSV ${m[2]} et réessayez.`],
  [
    /^Missing column\(s\): (.+)\. The file needs these columns: (.+) \(see the template\)\.$/,
    (m) => `Colonne(s) manquante(s) : ${m[1]}. Le fichier doit avoir ces colonnes : ${m[2]} (voir le modèle).`,
  ],
];

/** French for one API message, or null when it is not known (the caller then shows the English). */
export function apiMessageFr(message: string): string | null {
  const msg = message.trim();
  if (!msg) return null;
  const exact = API_FR_EXACT[msg];
  if (exact) return exact;
  for (const [re, fr] of API_FR_PATTERNS) {
    const m = re.exec(msg);
    if (m) return fr(m);
  }
  // several files: "<file name>: <message>" (the file name is kept as it is)
  const named = new RegExp(`^${NAME}: ([\\s\\S]+)$`, "i").exec(msg);
  if (named) {
    const rest = apiMessageFr(named[2]!);
    if (rest) return `${named[1]} : ${rest}`;
  }
  return null;
}

/**
 * AEGIS V2 – French for the V2 screens (D-074 model opinion, D-076/D-077 accounts and sign-in links,
 * four-eyes approvals). Same rules as words.fr.ts (plain French, vouvoiement; an alert is a point to
 * check, never an error). Spread into UI_FR in words.fr.ts, so t() accepts these keys.
 * Write a normal space before : ; ? ! – i18n.tsx adds the French non-breaking space.
 */
export const UI_V2_FR = {
  /* ---------- roles and permissions */
  "Needs the {role} role. Ask an administrator if you need it.":
    "Il faut le rôle {role}. Demandez-le à un administrateur si vous en avez besoin.",
  "Needs the {roles} role. Ask an administrator if you need it.":
    "Il faut le rôle {roles}. Demandez-le à un administrateur si vous en avez besoin.",
  "(not allowed: {why})": "(non autorisé : {why})",
  "This part is read-only for you.": "Pour vous, cette partie est en lecture seule.",
  "The form is read-only; you can still read the alert and its history.":
    "Le formulaire est en lecture seule ; vous pouvez quand même lire l'alerte et son historique.",
  "Your roles": "Vos rôles",
  "Your roles:": "Vos rôles :",

  /* ---------- sign-in by email (D-078) */
  "Sign in with your work email.": "Connectez-vous avec votre e-mail professionnel.",
  "Please type your email address.": "Veuillez saisir votre adresse e-mail.",
  "Signing in…": "Connexion…",
  "Your email names you in the records (decisions, proof folder). No access yet? Ask your administrator to add you.":
    "Votre e-mail vous identifie dans les enregistrements (décisions, dossier de preuves). Pas encore d'accès ? Demandez à votre administrateur de vous ajouter.",
  "There is no password.": "Il n'y a pas de mot de passe.",


  /* ---------- access management */
  "Who can use AEGIS and what they may do. A person you add signs in by typing their email; there is no password. You can deactivate someone for a while or delete them; every change is written down and their past actions are kept.":
    "Qui peut utiliser AEGIS et ce que chacun peut faire. Une personne que vous ajoutez se connecte en saisissant son e-mail ; il n'y a pas de mot de passe. Vous pouvez désactiver une personne pour un temps ou la supprimer ; chaque modification est enregistrée et ses actions passées sont conservées.",
  "Add this person": "Ajouter cette personne",
  "{email} can now sign in to AEGIS by typing this email address.": "{email} peut maintenant se connecter à AEGIS en saisissant cette adresse e-mail.",
  "Only the superadmin can deactivate an administrator.": "Seul le superadministrateur peut désactiver un administrateur.",
  "Deactivate {email}? They are signed out at once and can no longer sign in. Nothing is deleted: you can reactivate them later.":
    "Désactiver {email} ? La personne est déconnectée tout de suite et ne peut plus se connecter. Rien n'est supprimé : vous pourrez la réactiver plus tard.",
  "A sign-in lasts {d} days on a browser. Known limit: typing an allowed email is identification, not proof of identity (D-078).":
    "Une connexion dure {d} jours sur un navigateur. Limite connue : saisir un e-mail autorisé identifie la personne, mais ne prouve pas son identité (D-078).",
  "Access management": "Gestion d'accès",
  "Loading the people…": "Chargement des personnes…",
  "Add a person": "Ajouter une personne",
  "first.last@{domain}": "prenom.nom@{domain}",
  "Only {domains} addresses.": "Uniquement les adresses {domains}.",
  "Please type a valid email address, for example first.last@{domain}.":
    "Veuillez saisir une adresse e-mail valide, par exemple prenom.nom@{domain}.",
  "Only addresses ending in {domains} can have an AEGIS account.":
    "Seules les adresses se terminant par {domains} peuvent avoir un compte AEGIS.",
  "Choose at least one role.": "Choisissez au moins un rôle.",
  "Roles": "Rôles",
  "Only the superadmin can give or remove the administrator role.":
    "Seul le superadministrateur peut donner ou retirer le rôle d'administrateur.",
  "Only the superadmin can give this role.": "Seul le superadministrateur peut donner ce rôle.",
  "Adding…": "Ajout…",
  "{n} person": "{n} personne",
  "{n} people": "{n} personnes",
  "Superadmin": "Superadministrateur",
  "You": "Vous",
  "Active": "Actif",
  "Deactivated": "Désactivé",
  "Last sign-in {when}": "Dernière connexion {when}",
  "Never signed in": "Jamais connecté",
  "The superadmin account is locked: it always keeps every right.":
    "Le compte superadministrateur est verrouillé : il garde toujours tous les droits.",
  "You cannot change your own roles or deactivate your own account. Ask another administrator.":
    "Vous ne pouvez pas modifier vos propres rôles ni désactiver votre propre compte. Demandez à un autre administrateur.",
  "Edit roles": "Modifier les rôles",
  "Deactivate": "Désactiver",
  "Reactivate": "Réactiver",
  "Save the roles": "Enregistrer les rôles",
  "Changes apply at once, also to pages already open.": "Les changements s'appliquent tout de suite, y compris aux pages déjà ouvertes.",
  "Yes, deactivate": "Oui, désactiver",
  "Delete": "Supprimer",
  "Deleting…": "Suppression…",
  "Delete {email}? They can no longer sign in. The history of their actions is kept.":
    "Supprimer {email} ? Cette personne ne pourra plus se connecter. L'historique de ses actions est conservé.",
  "Added {when} by {name}": "Ajouté {when} par {name}",
  "changed {when} by {name}": "modifié {when} par {name}",

  /* ---------- four-eyes approvals */
  "Four-eyes rule: the new version is not used until another person with the Approver role approves it in the change log below.":
    "Règle des quatre yeux : la nouvelle version n'est pas utilisée tant qu'une autre personne ayant le rôle Approbateur ne l'a pas approuvée dans le journal des modifications ci-dessous.",
  "Approved": "Approuvée",
  "Rejected": "Refusée",
  "Waiting for approval": "En attente d'approbation",
  "Before the four-eyes rule": "Avant la règle des quatre yeux",
  "Approve": "Approuver",
  "Reject": "Refuser",
  "You asked for this change, so another approver must decide on it (four-eyes rule).":
    "Vous avez demandé cette modification : un autre approbateur doit donc décider (règle des quatre yeux).",
  "Note (optional)": "Note (facultative)",
  "Why do you reject it?": "Pourquoi la refusez-vous ?",
  "Approve and put in use": "Approuver et mettre en service",
  "Reject the change": "Refuser la modification",
  "Change approved.": "Modification approuvée.",
  "Change rejected.": "Modification refusée.",

  /* ---------- experimental model opinion (D-074) */
  "Experimental model opinion – for information only": "Avis de modèle expérimental – pour information",
  "Experimental": "Expérimental",
  "It changes nothing: not the scores, not the importance, not the review. You decide.":
    "Il ne change rien : ni les scores, ni l'importance, ni la revue. C'est vous qui décidez.",
  "Two models of the team's own model service look at this quarter: is the movement plausible, and which controls match the alert text?":
    "Deux modèles du service de modèles de l'équipe examinent ce trimestre : le mouvement est-il plausible, et quels contrôles correspondent au texte de l'alerte ?",
  "A model of the team's own model service looks at the amount of data received: is it stable, drifting or broken?":
    "Un modèle du service de modèles de l'équipe examine la quantité de données reçues : est-elle stable, en dérive ou cassée ?",
  "Ask the models": "Demander aux modèles",
  "Asking the models…": "Question aux modèles…",
  "Usually a few seconds ({s} s).": "En général quelques secondes ({s} s).",
  "Model service: {host} · settings v{v}": "Service de modèles : {host} · réglages v{v}",
  "Experimental model opinion: not set up on this server.": "Avis de modèle expérimental : pas configuré sur ce serveur.",
  "Is this movement plausible?": "Ce mouvement est-il plausible ?",
  "Is the amount of data stable?": "La quantité de données est-elle stable ?",
  "Plausible": "Plausible",
  "Doubtful": "Douteux",
  "Implausible": "Peu plausible",
  "Stable": "Stable",
  "Drifting": "En dérive",
  "Broken": "Cassé",
  "Confidence {pct}": "Confiance {pct}",
  "Probability of each answer": "Probabilité de chaque réponse",
  "The plausibility model gave no answer.": "Le modèle de plausibilité n'a pas répondu.",
  "The volume model gave no answer.": "Le modèle de volume n'a pas répondu.",
  "Controls that best match this alert": "Contrôles qui correspondent le mieux à cette alerte",
  "The controls sorter gave no answer.": "Le classeur de contrôles n'a pas répondu.",
  "Model: {name}": "Modèle : {name}",
  "not an AEGIS control": "pas un contrôle AEGIS",
  "The model is unsure: no control stands out for this alert.": "Le modèle n'est pas sûr : aucun contrôle ne ressort pour cette alerte.",
  "Not computed (sent as empty, never guessed):": "Non calculé (envoyé vide, jamais deviné) :",
  "What was sent": "Ce qui a été envoyé",
  "Only public BIS numbers and the AEGIS alert text are sent. Nothing else leaves AEGIS.":
    "Seuls des chiffres publics de la BRI et le texte de l'alerte AEGIS sont envoyés. Rien d'autre ne sort d'AEGIS.",
  "Values sent to the model service": "Valeurs envoyées au service de modèles",
  "Text sent to the controls sorter": "Texte envoyé au classeur de contrôles",
  "Models:": "Modèles :",
  "Models: details below": "Modèles : détail ci-dessous",
  "Model details": "Détail des modèles",
  "plausibility": "plausibilité",
  "controls": "contrôles",
  "volume": "volume",
  "accuracy {pct}": "exactitude {pct}",
  "F1 {v}": "F1 {v}",
  "trained {date}": "entraînés le {date}",
  "opinion {id}, {when}": "avis {id}, {when}",
  "plausibility model {v}": "modèle de plausibilité {v}",
  "volume model {v}": "modèle de volume {v}",
  "Credit change this quarter (%)": "Variation du crédit ce trimestre (%)",
  "Credit-to-GDP ratio change this quarter (%)": "Variation du ratio crédit/PIB ce trimestre (%)",
  "Implied GDP change this quarter (%)": "Variation du PIB implicite ce trimestre (%)",
  "How unusual the credit change is (robust z)": "À quel point la variation du crédit est inhabituelle (z robuste)",
  "How unusual the ratio change is (robust z)": "À quel point la variation du ratio est inhabituelle (z robuste)",
  "Credit change compared with the other countries": "Variation du crédit comparée aux autres pays",
  "Ratio change compared with the other countries": "Variation du ratio comparée aux autres pays",
  "Rows received ÷ rows expected (1 = as expected)": "Lignes reçues ÷ lignes attendues (1 = comme prévu)",
  "Missing values (%)": "Valeurs manquantes (%)",
  "Duplicate rows set aside (%)": "Lignes en double mises de côté (%)",
  "Change in the number of rows over 4 quarters (%)": "Variation du nombre de lignes sur 4 trimestres (%)",

  /* ---------- settings: model service card */
  "Model service": "Service de modèles",
  "Set up": "Configuré",
  "Not set up": "Pas configuré",
  "The team's own model service gives an experimental opinion on alerts and on the amount of data, for information only. It never changes scores, importance, the review or the proof folder rules.":
    "Le service de modèles de l'équipe donne un avis expérimental sur les alertes et sur la quantité de données, pour information. Il ne change jamais les scores, l'importance, la revue ni les règles du dossier de preuves.",
  "The model service status could not be read.": "L'état du service de modèles n'a pas pu être lu.",
  "Address": "Adresse",
  "Controls model": "Modèle des contrôles",
  " · top {n}": " · {n} premiers",
  "Check connection": "Vérifier la connexion",
  "Checking the connection…": "Vérification de la connexion…",
  "Calls the service now; nothing is saved in a check.": "Appelle le service maintenant ; rien n'est enregistré dans une vérification.",
  "The model service is not set up, so nothing was called.": "Le service de modèles n'est pas configuré : rien n'a été appelé.",
  "Reachable": "Joignable",
  "Not reachable": "Injoignable",
  " · answered in {ms} ms": " · réponse en {ms} ms",
  "Model versions ({n})": "Versions des modèles ({n})",

  /* ---------- settings: storage card (D-083) */
  "Storage": "Stockage",
  "Saved to the database (Neon)": "Enregistré dans la base de données (Neon)",
  "Kept on this computer only": "Gardé sur cet ordinateur uniquement",
  "Where AEGIS keeps its checks, decisions and accounts, so they survive a restart of the server.":
    "Où AEGIS garde ses vérifications, décisions et comptes, pour qu'ils survivent à un redémarrage du serveur.",
  "Last saved": "Dernier enregistrement",
  "Not yet": "Pas encore",
  "Files saved": "Fichiers enregistrés",
  "Saved since the server started": "Enregistrés depuis le démarrage du serveur",
  "Brought back at start": "Récupérés au démarrage",
  "Last problem:": "Dernier problème :",
  "Official: folder persistence (D-083)": "Officiel : persistance des dossiers (D-083)",
  "{n} bytes": "{n} octets",
  "{n} KB": "{n} Ko",
  "{n} MB": "{n} Mo",

  /* ---------- language-model opinion (D-084) */
  "Language model (Ministral 8B) – experimental": "Modèle de langage (Ministral 8B) – expérimental",
  "The team's language model reads the alert and names the control it thinks fits, with a short explanation.":
    "Le modèle de langage de l'équipe lit l'alerte et nomme le contrôle qui lui semble correspondre, avec une courte explication.",
  "Ask the language model (about 40 s)": "Interroger le modèle de langage (environ 40 s)",
  "Ask the language model again (about 40 s)": "Interroger à nouveau le modèle de langage (environ 40 s)",
  "Asking the language model…": "Interrogation du modèle de langage…",
  "You can keep working; the answer will appear here.": "Vous pouvez continuer à travailler ; la réponse s'affichera ici.",
  "Same control as AEGIS": "Même contrôle qu'AEGIS",
  "Different control from AEGIS": "Contrôle différent de celui d'AEGIS",
  "Different control from AEGIS (AEGIS: {id})": "Contrôle différent de celui d'AEGIS (AEGIS : {id})",
  "What the model says and suggests": "Ce que dit et propose le modèle",
  "What the model says": "Ce que dit le modèle",
  "The model's own description of the control – not a proof.": "La description du contrôle par le modèle lui-même – pas une preuve.",
  "Suggested next step": "Prochaine étape proposée",
  "Example given by the model (invented, not about this alert)": "Exemple donné par le modèle (inventé, ne concerne pas cette alerte)",
  "Nature: {v}": "Nature : {v}",
  "longer than 80 words": "plus de 80 mots",
  "the list of controls could not be read, so the control was not checked":
    "la liste des contrôles n'a pas pu être lue, le contrôle n'a donc pas été vérifié",
  "opinion {id}": "avis {id}",
  "Language model": "Modèle de langage",
  available: "disponible",
  "not available": "non disponible",
  "answering a question now": "répond à une question en ce moment",
  "server reachable": "serveur joignable",
  "server not reachable": "serveur injoignable",
  "model present: yes": "modèle présent : oui",
  "model present: no": "modèle présent : non",
  "model present: not checked": "modèle présent : non vérifié",
  "unknown control": "contrôle inconnu",
  "answer not in the expected form": "réponse pas dans la forme attendue",
  "some parts of the answer are missing": "certaines parties de la réponse manquent",
  "answered in {s} s": "réponse en {s} s",
  "model {m}": "modèle {m}",
  "asked by {name}": "demandé par {name}",
  "{n} words": "{n} mots",
  "An opinion for information only. It changes nothing; you decide.": "Un avis pour information seulement. Il ne change rien ; c'est vous qui décidez.",
  "The language model is not used for this check.": "Le modèle de langage n'est pas utilisé pour cette vérification.",
  "The language model took too long to answer. Please try again later.":
    "Le modèle de langage a mis trop de temps à répondre. Veuillez réessayer plus tard.",

  /* ---------- layout */
  "Online demo – what you can do depends on your roles; changes are temporary.":
    "Démo en ligne – ce que vous pouvez faire dépend de vos rôles ; les modifications sont temporaires.",
} as const satisfies Record<string, string>;

/** French names and one-line descriptions of the V2 account roles (words.ts ACCOUNT_ROLES). */
export const ACCOUNT_ROLES_FR: Record<string, { label: string; help: string }> = {
  viewer: { label: "Lecteur", help: "Peut tout consulter. Ne peut rien modifier." },
  reviewer: { label: "Réviseur", help: "Décide sur les alertes, clôture les revues, passe le test de chronométrage." },
  analyst: {
    label: "Analyste",
    help: "Lance des vérifications, importe des fichiers, relance des vérifications, verrouille et compare les vérifications d'entraînement, demande des modifications de réglages.",
  },
  approver: { label: "Approbateur", help: "Approuve les modifications de réglages – jamais celles qu'il ou elle a demandées." },
  admin: { label: "Administrateur", help: "Gère les personnes et leurs rôles ; peut tout faire." },
};

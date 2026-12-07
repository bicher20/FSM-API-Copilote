# Grille de suivi du pilote

Une colonne par prospect. Pas de nom d'entreprise ici si le fichier est partagé : un code (P1, P2, P3) suffit,
la correspondance reste dans le CRM.

Sources, sans aucun pistage :
- ce que le prospect déclare (formulaire [retour pilote](../.github/ISSUE_TEMPLATE/retour-pilote.yml) ou mail) ;
- les temps par étape affichés par `nomadia essai` (le prospect les copie) ;
- les crédits affichés sur son portail de test (il nous les donne) ;
- nos propres échanges (dates des mails, appels).

`python3 skill/scripts/adoption_report.py --md rapport.md` regroupe les retours déposés sur GitHub.

## Grille

| Indicateur | P1 | P2 | P3 |
|---|---|---|---|
| Profil (technique / décideur) | | | |
| Langage et outil actuel | | | |
| J0 — invitation envoyée (date) | | | |
| J1 — essai commencé (date) | | | |
| Clé de test créée (date, ou « non ») | | | |
| Temps actif jusqu'au premier plan simulé (min) | | | |
| Temps actif jusqu'au premier plan réel (min) | | | |
| Délai J0 → premier plan réel (jours ouvrés) | | | |
| Temps par étape 1 à 6 (s) | | | |
| Étape de blocage (0 à 6, ou « aucune ») | | | |
| Message de blocage (sans clé ni donnée client) | | | |
| Taille du test (interventions / techniciens) | | | |
| Taux d'interventions planifiées (plan réel) | | | |
| Crédits consommés | | | |
| Nombre de demandes d'aide | | | |
| Satisfaction (1 à 5) | | | |
| Verbatim (mot pour mot) | | | |
| Décision du prospect | | | |
| Décision suivante (nous) + date | | | |

## Définitions

**J0 — invitation envoyée.** Date et heure du mail d'invitation. Point de départ de tous les délais.

**J1 — essai commencé.** Première commande lancée, ou à défaut première question reçue. Écart J0 → J1 = délai
d'engagement.

**Temps actif jusqu'au premier plan simulé.** Minutes de travail effectif, déclarées par le prospect, entre le
début de l'installation et l'ouverture de `plan.html` produit par `nomadia essai … --demo`. Les pauses ne
comptent pas.

**Temps actif jusqu'au premier plan réel.** Même mesure, jusqu'au premier `plan.html` produit par
`nomadia essai … --yes` avec la clé de test. Inclut la création du compte et de la clé.

**Délai J0 → premier plan réel.** Jours ouvrés (lundi à vendredi, hors jours fériés) entre J0 et le premier plan
réel. Mesure la friction totale : attente de la clé, disponibilité du prospect, blocages.

**Temps par étape.** Les 6 durées affichées par `nomadia essai` : 1 lecture et géocodage, 2 conversion,
3 vérification, 4 coût, 5 calcul du plan, 6 carte. On garde celles du premier passage réussi en `--yes`.

**Étape de blocage.** La première étape où le prospect s'est arrêté plus de 10 minutes, ou a dû demander de
l'aide. 0 = avant le parcours (installation, Python, clé). « Aucune » si tout est passé seul.

**Taux d'interventions planifiées.** `jobs_allocated / jobs_submitted` du premier plan réel. Un taux bas n'est pas
un échec du pilote : c'est souvent une donnée à corriger (compétences, créneaux). Noter la raison principale.

**Crédits consommés.** Crédits débités sur le compte de test du prospect pendant le pilote (géocodage compris).

**Demandes d'aide.** Mails, appels ou issues où le prospect nous demande de l'aide pour avancer.

**Satisfaction.** Note de 1 (inutilisable) à 5 (je le montre à mon équipe), donnée dans le retour.

**Verbatim.** Une ou deux phrases du prospect, mot pour mot, entre guillemets. Sans nom de personne.

**Décision du prospect.** « Je continue », « J'attends quelque chose (quoi) », « Ce n'est pas pour moi ».

**Décision suivante (nous).** Une action datée : rendez-vous décideur, correction produit, relance, abandon.

## Seuils de succès

| Indicateur | Succès | À surveiller | Échec |
|---|---|---|---|
| Premier plan simulé, temps actif | ≤ 15 min | 15 à 30 min | > 30 min ou jamais |
| Premier plan réel, temps actif | ≤ 30 min | 30 à 60 min | > 60 min ou jamais |
| Délai J0 → premier plan réel | < 1 jour ouvré | 1 à 3 jours ouvrés | > 3 jours ouvrés |
| Étape de blocage | aucune | une, levée par la doc | une, levée seulement par nous |
| Demandes d'aide | 0 | 1 | 2 ou plus |
| Satisfaction | 4 ou 5 | 3 | 1 ou 2 |
| Décision | « Je continue » | « J'attends » | « Pas pour moi » |

**Le pilote est un succès** si au moins 2 prospects sur 3 obtiennent un premier plan réel en moins d'un jour
ouvré, et si au moins 1 décide de continuer.

## Relances

- J0 + 2 jours ouvrés sans J1 : relance courte, proposer un appel de 15 minutes.
- Blocage signalé : réponse sous 2 jours ouvrés, puis noter si la doc l'aurait évité.
- J0 + 5 jours ouvrés : demander le retour, même partiel (« jusqu'où êtes-vous allé ? »).

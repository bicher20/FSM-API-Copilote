# Intégration Nomadia Scheduler API — générée

Cette intégration est **ajoutée à côté** de votre code : rien d'existant n'est modifié, sauf un seul
point d'appel (voir plus bas). Éteinte par défaut (`NOMADIA_MODE=off`).

## Les 3 modes

| `NOMADIA_MODE` | Ce qui se passe | Risque pour l'appli |
|---|---|---|
| `off` (défaut) | Ancienne logique uniquement, aucun appel réseau | aucun |
| `shadow` | Ancienne logique renvoyée ; l'API est appelée en arrière-plan, comparée, journalisée dans `nomadia_shadow.jsonl` | aucun (échec de l'API ignoré) |
| `on` | Plan Nomadia renvoyé ; **repli automatique** sur l'ancienne logique au moindre échec | faible, repli testé |

## Compte test uniquement

`NOMADIA_ENV=test` (défaut) : seule `NOMADIA_TEST_API_KEY` est lue — **la clé de production n'est jamais lue**.
`NOMADIA_ENV=prod` n'est accepté qu'avec `NOMADIA_CONFIRM_PROD=yes` et `NOMADIA_PROD_API_KEY` ; sinon l'appel
est refusé et l'ancienne logique s'exécute.

## Tester sans clé ni crédit : la sandbox locale

```bash
python -m unittest nomadia_integration.test_integration -v      # suite de tests complète
python nomadia_integration/sandbox/sandbox_server.py            # ou : serveur local à la main
export NOMADIA_BASE_URL=http://127.0.0.1:8787/api NOMADIA_TEST_API_KEY=sandbox NOMADIA_MODE=shadow
```
La sandbox est un **simulateur** : elle valide la forme des échanges, pas la qualité des plans (ne jamais
chiffrer un gain avec). Pour simuler des pannes : `NOMADIA_SANDBOX_FAIL=engine_timeout|engine_error|no_credits|slow`
(honoré uniquement vers 127.0.0.1/localhost).

## Passer sur le compte test réel de Nomadia

```bash
export NOMADIA_TEST_API_KEY=...        # clé du compte test, jamais dans le code ni dans git
unset NOMADIA_BASE_URL                 # retour à l'API réelle
export NOMADIA_MODE=shadow             # d'abord shadow, plusieurs jours, puis on
```
Le journal affiche le plan du compte (`warning` si ce n'est pas un compte d'essai) et les crédits consommés.

## Données personnelles

`"pseudonymize_ids": true` dans `mapping.json` : l'API ne voit que des ids opaques (`J1`, `R1`…), les vrais ids
sont restitués localement. Aucun nom, téléphone ni e-mail n'est envoyé. Le journal reste chez vous.

## Rapport d'essai

`python <skill>/scripts/nomadia.py report nomadia_shadow.jsonl --md rapport.md`

## Le point d'appel (la seule ligne à modifier dans votre code)

```python
from nomadia_integration import schedule
resultat = schedule(jobs, resources, legacy=lambda: ancien_planificateur(jobs, resources))
```

## À adapter (adapters.py)
`legacy_to_neutral` (pour comparer en shadow) et `neutral_to_client` (pour le mode `on`). Le reste est piloté
par `mapping.json`.

## Variables d'environnement
`NOMADIA_MODE`, `NOMADIA_ENV`, `NOMADIA_TEST_API_KEY`, `NOMADIA_PROD_API_KEY`, `NOMADIA_CONFIRM_PROD`,
`NOMADIA_BASE_URL`, `NOMADIA_TIMEOUT` (50 s), `NOMADIA_LOG`, `NOMADIA_TEST_PLANS`, `NOMADIA_SANDBOX_FAIL`.

> Schéma de l'API v1 identique à l'OpenAPI officiel de la doc (vérifié le 04/12/2026), pas encore vérifié par un appel réel au moment de la
> génération : lancer d'abord la suite de tests, puis un premier appel `shadow` sur le compte test.

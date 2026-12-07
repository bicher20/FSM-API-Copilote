# ESN et intégrateurs

[← Retour au README](../README.md) · 🇬🇧 [English](en/esn.md)

Ce qui t'importe : chiffrer vite, ne rien casser chez le client, réutiliser.

## Le parcours

```bash
nomadia fit                          # 2 min : API v1, adaptations, ou offre complète ?
nomadia estimate /depot-client       # fourchette d'effort heuristique + signaux hors v1 (--md pour une proposition)
nomadia scan /depot-client           # mode intégration : scanner le dépôt client (lecture seule)
nomadia adapter …                    # générer l'adaptateur (off / shadow / on + repli)
nomadia report journal.jsonl         # après un essai shadow : rapport d'une page (--md), critères de passage en `on`
```

Le [mode intégration](../skill/reference/integration-mode.md) branche l'appli du client sans risque : adaptateur
généré, mode shadow, repli, compte test par défaut, tests sur la sandbox locale (`nomadia sandbox`). Rien
d'existant n'est modifié chez le client sauf un point d'appel.

Gros volumes : `nomadia split` découpe un payload > 50 ressources / 2 000 jobs en lots par zone. L'optimisation ne
traverse pas les lots : la perte est annoncée, à dire au client.

Le client dans le langage du projet (Java, C#, PHP, Go…) : [langages.md](langages.md).

## Distribuer le skill à un client

Un client peut recevoir ce repo tel quel : tout ce qui n'est pas dans `skill/` (dont `internal/`) n'est jamais
installé chez lui. Règles : **une clé API par client, jamais partagée** (aucune clé en dur dans ce repo) ; **donner
la version exacte** (`version:` dans `skill/SKILL.md`, entrée du [`CHANGELOG.md`](../skill/CHANGELOG.md)) ; le client
utilise son propre agent. Son guide de démarrage : [skill/ONBOARDING.md](../skill/ONBOARDING.md).

```bash
python scripts/package_for_client.py --client "Nom du client"   # → dist/<client>-v<version>.zip
```

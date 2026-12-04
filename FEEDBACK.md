# Signaler un problème ou une suggestion

Ce skill est distribué à plusieurs clients, chacun potentiellement sur une version
différente (voir `skill/CHANGELOG.md`). Pour qu'un retour soit traitable, préciser
systématiquement :

0. **L'API v1 depuis la migration 2.0** : si un appel réel renvoie un 400 sur un payload que
   `doctor.py` valide, ou une réponse qui ne ressemble pas à `summary`/`routes`/`usage`, joindre le
   corps d'erreur complet (`code`, `details`) — c'est l'information qui permet de recaler le skill.
1. **La version du skill** — ligne `version:` dans `skill/SKILL.md`, ou nom du
   package reçu (ex: `acme-v1.7.zip`, voir `scripts/package_for_client.py`).
2. **Ce qui a été demandé à l'agent IA** (le message exact, pas un résumé) et quel
   agent (Claude Code, Cursor, Copilot agent...) — le comportement peut varier d'un
   agent à l'autre même avec les mêmes instructions.
3. **Le payload minimal qui reproduit le problème** — si possible en partant d'un
   fichier de `skill/examples/` modifié, plutôt qu'un payload de production complet
   (plus simple à diagnostiquer, et évite d'envoyer des données client réelles pour
   rien).
4. **La sortie obtenue** de `scripts/doctor.py` sur ce payload, et ce qui était attendu
   à la place.

## Canal

Issues GitHub de ce repo, ou contact direct : Marouane Bicher, ingénieur solutions Nomadia —
marouane.bicher@nomadia.com — +33 7 80 90 16 25.

## Ce qui n'est pas un bug

- Un `[WARN]` de `validate_payload.py` ou une recommandation de
  `recommend_improvements.py` n'est jamais une erreur du skill — c'est une suggestion à
  évaluer, pas une alerte à faire disparaître à tout prix.
- Un comportement différent selon l'agent IA utilisé (Claude Code vs Cursor vs autre)
  n'est pas un bug du skill lui-même si les instructions de `SKILL.md` ont bien été
  suivies — voir la note "agent-agnostique" en tête de `SKILL.md` : le skill donne les
  mêmes instructions à tous, il ne contrôle pas comment chaque agent les exécute.

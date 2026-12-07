# Ton langage

[← Retour au README](../README.md) · 🇬🇧 [English](en/langages.md)

Tu veux du code dans **ton** langage, pas du Python ? Le copilote te donne un client prêt.

| Python | JavaScript | TypeScript | Java / Kotlin | C# / .NET | PHP | Go | Ruby | Shell | PowerShell |
|---|---|---|---|---|---|---|---|---|---|
| ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |

Un client sans dépendance par langage, **même contrat** (erreurs par code, retry 502/504 seulement, repli
`scheduleOrFallback`, environnement de test), chacun **testé à chaque commit** contre la sandbox. Le skill détecte
le langage de ton projet et adapte ses conseils à ton écosystème (Spring, ASP.NET, Laravel, Rails, Django,
NestJS…).

```bash
nomadia snippet --detect .            # détecte le langage de ton projet et te donne le client
nomadia snippet --lang java           # ou choisis : java, csharp, php, go, ruby, typescript…
```

Détails et contrat commun : [`skill/snippets/README.md`](../skill/snippets/README.md).

## OpenAPI et Postman

Une spécification OpenAPI et une collection Postman (identiques à l'OpenAPI officiel de la doc, vérifié chaque
semaine, et au validateur du skill) sont dans `skill/reference/` :
[`openapi-v1.json`](../skill/reference/openapi-v1.json) et
[`nomadia.postman_collection.json`](../skill/reference/nomadia.postman_collection.json). De quoi générer un SDK
(Java, .NET…) ou tester à la main. `nomadia openapi` les régénère.

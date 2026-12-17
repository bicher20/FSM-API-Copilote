# Faire porter le copilote par Nomadia

Aujourd'hui le dépôt vit sur un compte personnel GitHub. Pour une DSI ou un acheteur, c'est un frein : ils
veulent voir que l'outil est **officiel, maintenu et publié par Nomadia**. Cette page liste ce qu'il faut
décider, qui le fait, et comment le faire sans rien casser. Le travail technique est prêt ; il manque des
décisions et des accès côté Nomadia.

## Ce qu'il faut obtenir de Nomadia

| # | Décision ou accès | Qui | Pourquoi |
|---|---|---|---|
| 1 | Une organisation GitHub Nomadia qui accueille le dépôt (et le droit d'y créer un dépôt) | admin GitHub / DSI | confiance, continuité si une personne part |
| 2 | Une adresse pour la démo, idéalement un sous-domaine Nomadia (ex. `demo-api.nomadia.com`) | DSI (un enregistrement DNS CNAME) | adresse stable et officielle, qui ne changera plus |
| 3 | Un lien vers le copilote depuis la doc publique `scheduler-json-api.readme.io` | produit / doc | c'est là que les développeurs arrivent |
| 4 | Un compte PyPI au nom de Nomadia | DSI | `pip install nomadia-copilote`, sans adresse GitHub |
| 5 | **L'adresse de production de l'API** : `scheduler-api.nomadia-app.com` ne répondait pas le 04/12/2026 | équipe API | un prospect convaincu doit pouvoir passer en production |
| 6 bis | Facultatif : un serveur de routage (OSRM) hébergé par Nomadia, renseigné dans la variable `OSRM_URL` | DSI | tracés routiers de la démo sans dépendre des serveurs gratuits |
| 6 ter | Facultatif : une clé NextBillion dans le secret `NEXTBILLION_API_KEY` | avant-vente | tracés de la démo avec le trafic habituel, et matrices avec trafic des pages de comparaison (sinon OSRM, sans trafic) |
| 6 | Qui reçoit les retours (issues, pilote) et qui valide une nouvelle version | produit | maintenance assumée |

## Le transfert, étape par étape (≈ 30 minutes, réversible)

1. **Transférer le dépôt** : GitHub → Settings → General → Danger Zone → *Transfer ownership* → l'organisation
   Nomadia. GitHub redirige ensuite l'ancienne adresse (clone, pages web, issues). Les étoiles, issues et
   l'historique suivent.
2. **Mettre à jour les adresses** (la démo GitHub Pages, elle, n'est pas redirigée) :
   ```bash
   python3 skill/scripts/move_repo.py --to <organisation>/FSM-API-Copilote                 # aperçu
   python3 skill/scripts/move_repo.py --to <organisation>/FSM-API-Copilote \
           --site https://demo-api.nomadia.com/ --apply                                    # écriture
   ```
   Le script réécrit le README, le site, le paquet et la doc, puis on lance les tests et on pousse.
3. **Vérifier les réglages** dans le nouveau dépôt :
   - Settings → Secrets → `NOMADIA_TEST_API_KEY` présent (sinon le recréer, clé du compte de **test**) ;
   - Settings → Pages → Source : *GitHub Actions* ; si sous-domaine : *Custom domain* + DNS CNAME vers
     `<organisation>.github.io` ;
   - Actions → lancer « Démo en ligne » une fois (`refresh_volume` non coché : les plans sont recalculés seulement
     s'ils n'existent pas encore à la nouvelle adresse ; prévoir alors ~90 000 crédits de test, une seule fois).
4. **Publier sur PyPI** : suivre l'en-tête de `.github/workflows/publish-pypi.yml` (3 réglages, aucun mot de
   passe stocké). À la release suivante, `pip install nomadia-copilote` fonctionne.
5. **Annoncer** : lien depuis la doc publique, mise à jour de la signature mail et des supports d'avant-vente.

## Ce qui ne change pas

Le code, les tests, les exemples, l'environnement de test par défaut, la règle « jamais de clé dans le dépôt »,
et le contact affiché aux prospects (modifiable dans `build_demo_site.py` et `gallery.html` si besoin).

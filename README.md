# spyrale-media

Visuels Instagram de SPYRALE, générés automatiquement du lundi au vendredi.

- `generator/challenges.json` : banque de défis (chaque réponse est vérifiée par calcul avec sympy avant publication).
- `generator/render.py` : `verify`, `next`, `mark`, `preview`.
- `generator/posted.json` : journal des défis déjà publiés (ne pas modifier à la main).
- `instagram/` : images publiées (URL publique utilisée par Instagram).

Planning : lundi erreur (fond cahier), mardi astuce, mercredi QCM (bleu), jeudi problème (orange), vendredi erreur (nuit).
Pour ajouter des défis : ajouter une entrée dans `challenges.json` puis lancer `python3 generator/render.py verify`.

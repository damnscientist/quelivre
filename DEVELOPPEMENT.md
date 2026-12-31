# Développement

Le but : aider à choisir un livre, aussi simplement que possible. Ni serveur, ni framework, ni étape
de build.

| Fichier | Rôle |
|---|---|
| `dashboard.py` | Lit les epub, nettoie les données, génère la page |
| `template.html` | La page : HTML, CSS et JS ; `__DATA__` y est remplacé par les livres, `__ICON__` par l'icône |
| `icone.svg` | L'icône : onglet du navigateur et en-tête |

Tests : `python3 -m doctest dashboard.py`

## Où toucher

| Je veux… | Où |
|---|---|
| Changer les regroupements de genres par défaut | `GENRES` dans `dashboard.py` |
| Changer la couleur d'un genre | `HUES` dans `template.html` |
| Ajouter une donnée par livre (année, taille…) | `parse_package()` puis `read_book()` |
| Filtrer partout, recherche comprise | une fonction dans `FILTERS` (`template.html`) |
| Changer ce qui est proposé | `suggestions()` (tirage) et `topRated()` (mieux notés) dans `template.html` |
| Ajouter une vue ou un onglet | une fonction et une ligne dans `VIEWS` |
| Écrire un autre script sur les livres | `from dashboard import load_books`, puis `load_books(Path("…"))` |

`id` identifie un livre (titre + auteurs) : s'en servir pour toute donnée mémorisée, jamais de la
position dans la liste. Corriger un titre ou un auteur change son `id`.

## Pourquoi c'est fait ainsi

- **Pas de serveur.** La page ne fait que lire des données qui changent peu. Un serveur deviendrait utile
  pour synchroniser les livres lus entre appareils ou télécharger les livres à distance ; regarder alors
  Calibre-Web et Kavita avant d'écrire quoi que ce soit.
- **Les données sont dans la page.** Un navigateur interdit à une page locale de charger un fichier voisin
  avec `fetch`.
- **Les couvertures sont à part.** Intégrées, elles feraient passer la page d'environ 1 à 40 Mo pour 1600
  livres. Sans le dossier `covers/`, la page affiche les titres à la place.
- **Le code et les livres sont séparés.** Notes et corrections sont propres à une bibliothèque : elles vivent
  avec elle, pas dans le dépôt.
- **Les corrections vont dans une table, pas dans les epub**, qui ne sont jamais écrits.
- **Un `.opf` ou un `.jpg` voisin passe avant l'epub** : c'est ce que Calibre exporte, donc la version
  corrigée par l'utilisateur, alors que l'epub peut garder d'anciennes métadonnées.
- **Les doublons sont fusionnés à l'affichage seulement** : même titre et mêmes auteurs, sauf si les numéros
  de tome diffèrent.
- **« Les mieux notés » pondère par le nombre de votes** : une note portée par peu de votes est ramenée vers
  la moyenne. Une seule entrée par série.
- **La liste des livres lus est la seule donnée impossible à régénérer.** Une liste abîmée n'est jamais
  écrasée sans copie (clés `livres-lus.secours…` du `localStorage`) ; si la copie est impossible, rien n'est
  enregistré et la page le dit.
- **L'adresse retient la vue, l'historique retient la recherche et la fiche ouverte** : « Précédent » ferme
  une fiche au lieu de quitter la page.

## Pistes

- Lien pour ouvrir l'epub depuis la fiche.
- Filtrer par décennie ou par longueur.
- Récupération des notes pour les nouveaux livres.

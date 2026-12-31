# <img src="icone.svg" width="36" alt=""> Quelivre

*« Quel livre ? »* Quelivre transforme un dossier d'epub en une page web pour **choisir quoi lire** :
on part d'un genre, on regarde les couvertures, ou on laisse le hasard proposer.

![Accueil : une carte par genre](captures/accueil.webp)

![Fiche d'un livre, en mode sombre](captures/fiche.webp)

*Les livres, auteurs, couvertures et notes de ces captures sont fictifs.*

## Ce que ça fait

- Classe les livres par genre, auteur et série, à partir des métadonnées des epub.
- Propose un livre au hasard dans un genre, sans jamais tomber sur un tome 7 si le premier est là.
- Marque les livres lus : ils ne sont plus proposés, et une série commencée propose le tome suivant.
- Recherche instantanée, couvertures, mode sombre, affichage mobile.
- Pas de serveur, pas de compte, rien d'envoyé sur Internet : un script Python et une page HTML.

Les epub ne sont jamais modifiés.

## Installation

Il faut Python 3.9 ou plus récent. [Pillow](https://python-pillow.org) est facultatif : sans lui, la
page affiche les titres à la place des couvertures.

```sh
git clone https://github.com/damnscientist/quelivre.git
cd quelivre
pip install pillow      # ou le paquet python-pillow / python3-pil de ta distribution
```

## Utilisation

```sh
python3 dashboard.py ~/chemin/vers/mes/livres
```

Ouvre ensuite `dashboard.html`, créé dans le dossier des livres avec un dossier `covers/`. Relance la
commande quand tu ajoutes des livres. `--doublons` liste les livres présents en plusieurs exemplaires.

Les genres viennent des étiquettes (*tags*) des epub, et les séries des métadonnées écrites par
[Calibre](https://calibre-ebook.com) ou de celles d'EPUB 3. Une bibliothèque bien étiquetée donne une
page bien rangée. **Si tu utilises Calibre**, tes étiquettes et séries ne sont dans les fichiers epub
qu'après « Intégrer les métadonnées » (*Embed metadata*). Plus simple : exporte tes livres avec
« Enregistrer sur le disque » (*Save to disk*) et donne le dossier obtenu à Quelivre. Les fichiers `.opf`
et `.jpg` placés à côté de chaque epub, sous le même nom, passent avant le contenu de l'epub.

Pour consulter la page sur un autre appareil, copie `dashboard.html` avec le dossier `covers/`.

**La liste des livres lus** est gardée par le navigateur, pas dans un fichier : chaque
appareil a la sienne. L'onglet « Lus » permet de
l'exporter et de l'importer : fais-le de temps en temps, et avant de déplacer `dashboard.html`.

## Réglages (facultatif)

Deux fichiers à créer dans le dossier des livres.

**`reglages.json`** corrige ce que les epub contiennent de travers :

```json
{
  "genres": {"Science Fiction": "SF", "À trier": null},
  "noms": {"Vernes, Jule": "Jules Verne"},
  "livres": {
    "fichier.epub": {"title": "Le bon titre", "series": "La série", "index": 1, "genres": ["Roman"]}
  }
}
```

- `genres` renomme une étiquette, ou l'ignore avec `null` ;
- `noms` corrige un auteur ou une série, tel qu'écrit dans l'epub ;
- `livres` corrige un livre précis ; tous les champs sont facultatifs.

**`notes.json`** ajoute des notes de lecteurs, affichées en étoiles et utilisées pour « Les mieux notés » :

```json
{
  "Le Tour du monde en quatre-vingts jours — Jules Verne": {"note": 4.0, "votes": 96, "oeuvre": "Le Tour du monde en quatre-vingts jours"}
}
```

La clé est « Titre — Premier auteur » (casse, accents et ponctuation sont ignorés), `oeuvre` le titre sous lequel le livre a été noté. Quelivre ne va
pas chercher ces notes : à toi de les remplir, par exemple depuis [Open Library](https://openlibrary.org).

## Limites

- L'interface est en français, et les regroupements de genres par défaut aussi.
- Testé sous Linux avec un navigateur basé sur Chromium. Firefox, Safari et Windows n'ont pas été testés.

## Étendre

Voir [DEVELOPPEMENT.md](DEVELOPPEMENT.md) : où toucher selon le besoin, et pourquoi c'est fait ainsi.

## Licence

[MIT](LICENSE). Développé avec l'aide de Claude (Anthropic).

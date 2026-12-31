#!/usr/bin/env python3
"""Quelivre : génère la page dashboard.html d'un dossier d'epub.

Usage : python3 dashboard.py [dossier] [--doublons]
        dossier : là où sont les livres (par défaut, le dossier courant)
        --doublons : détaille les fichiers en double
Tests : python3 -m doctest dashboard.py

Le dossier des livres contient aussi, tous facultatifs ou générés :
    livre.opf, livre.jpg   métadonnées et couverture exportées par Calibre à côté de livre.epub,
                           prioritaires sur le contenu de l'epub
    notes.json       notes des lecteurs (voir add_ratings)
    reglages.json    corrections propres à cette bibliothèque (voir load_settings)
    dashboard.html   la page générée
    covers/          les vignettes générées
"""
import collections, hashlib, html, io, json, math, posixpath, re, sys, unicodedata, zipfile
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote, unquote

try:
    from PIL import Image  # seulement pour les couvertures
except ImportError:
    Image = None
else:
    Image.MAX_IMAGE_PIXELS = 25_000_000  # Pillow refuse au-delà du double

MAX_ENTRY = 50_000_000  # octets : un fichier plus gros dans un epub est refusé

HERE = Path(__file__).resolve().parent  # template.html et icone.svg

# Étiquettes des epub -> genres affichés (None = ignorée) ; à compléter dans reglages.json
GENRES = {
    "Fiction": "Roman",
    "Roman Fantastique": "Fantastique",
    "Bit-lit": "Fantasy urbaine",
    "Horreur": "Terreur",
    "Noir": "Policier", "Roman noir": "Policier",
    "Suspense": "Thriller",
    "Policier Historique": "Policier", "Romance historique": "Romance",
    "Sentimental": "Romance", "Erotique": "Romance", "Érotique": "Romance",
    "Littérature": "Roman", "Littérature japonaise": "Roman",
    "Littérature américaine": "Roman", "Littérature étrangère": "Roman",
    **dict.fromkeys(["Développement personnel", "Santé", "Psychologie", "Essai",
                     "Pédagogie", "Technique"], "Non-fiction"),
}


# --- Fichiers du dossier des livres ----------------------------------------

def load_json(path):
    """Contenu d'un objet JSON, vide si le fichier n'existe pas. Mal formé : on arrête tout."""
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except ValueError as error:
        sys.exit(f"{path.name} est mal formé, rien n'a été généré : {error}")
    if not isinstance(data, dict):
        sys.exit(f"{path.name} doit contenir un objet {{...}}, rien n'a été généré")
    return data


def load_settings(folder):
    """Lit reglages.json, dont les trois sections sont facultatives :

    genres : {"étiquette de l'epub": "genre affiché", ou null pour l'ignorer}
    noms   : {"auteur ou série tel qu'écrit dans l'epub": "forme voulue"}
    livres : {"fichier.epub": {"title": ..., "series": ..., "index": ..., "genres": [...]}}
    """
    def valid(section, value):
        if section == "genres":
            return value is None or isinstance(value, str)
        if section == "noms":
            return isinstance(value, str)
        types = {"title": str, "series": (str, type(None)), "index": (int, float, type(None)), "genres": list}
        return (isinstance(value, dict) and all(k in types and isinstance(v, types[k]) for k, v in value.items())
                and all(isinstance(g, str) for g in value.get("genres", [])))

    settings = {"genres": {}, "noms": {}, "livres": {}}
    for section, content in load_json(folder / "reglages.json").items():
        if section not in settings or not isinstance(content, dict):
            print(f"reglages.json : section ignorée (attendu : genres, noms, livres) : {section}")
            continue
        for name, value in content.items():
            if valid(section, value):
                settings[section][name] = value
            else:
                print(f"reglages.json : valeur ignorée dans « {section} » (voir le README) : {name}")
    settings["genres"] = GENRES | settings["genres"]
    return settings


# --- Normalisation ---------------------------------------------------------

def key(s):
    """Clé de comparaison : ignore accents, casse, ponctuation et ordre des mots.

    >>> key("Card, Orson Scott") == key("Orson Scott CARD")
    True
    >>> key("Война и мир") == key("Анна Каренина")
    False
    """
    ascii_text = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return " ".join(sorted(re.findall(r"[a-z0-9]+", ascii_text))) or s.casefold()


def authors(raw, names={}):
    """Découpe et remet dans l'ordre les auteurs d'une balise dc:creator.

    `names` donne les corrections : {"écrit dans l'epub": "forme voulue"}.

    >>> authors("Card,Orson Scott")
    ['Orson Scott Card']
    >>> authors("Nesbo, Jo")
    ['Jo Nesbo']
    >>> authors("Kate Burton, Romilla Ready")
    ['Kate Burton', 'Romilla Ready']
    >>> authors("Herbert,Brian-Anderson,Kevin J.")
    ['Brian Herbert', 'Kevin J. Anderson']
    >>> authors("Asimov, Isaac; Silverberg, Robert")
    ['Isaac Asimov', 'Robert Silverberg']
    >>> authors("Jean-Christophe Grangé")
    ['Jean-Christophe Grangé']
    >>> authors("Verne J.", {"Verne J.": "Jules Verne"})
    ['Jules Verne']
    """
    raw = names.get(raw, raw)
    if ";" in raw:
        return [name for part in raw.split(";") for name in authors(part.strip(), names)]
    raw = re.sub(r"^([^\s,]+), ", r"\1,", raw)  # 'Nesbo, Jo' -> 'Nesbo,Jo'
    if raw.count(",") > 1 and ", " not in raw:
        parts = re.split(r"-(?=[^-,]+,)", raw)
    else:
        parts = re.split(r"\s*&\s*|,\s+", raw)
    ordered = (" ".join(reversed(p.split(",", 1))) for p in parts)
    return [" ".join(name.split()) for name in ordered if name.strip()]


def summary(text, limit=450):
    """Texte brut et tronqué d'un résumé HTML.

    >>> summary("<p>Un&nbsp;<b>robot</b></p><script>x()</script>")
    'Un robot'
    """
    text = re.sub(r"(?s)<script.*?</script>", " ", text)
    text = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).split())
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


def volume(raw):
    """Numéro de tome, ou None s'il est absent ou absurde.

    >>> volume("1,5"), volume("3.0"), volume("nan"), volume(None)
    (1.5, 3.0, None, None)
    """
    try:
        number = float(str(raw).replace(",", "."))
    except ValueError:
        return None
    return number if math.isfinite(number) else None


# --- Lecture des epub ------------------------------------------------------

def read_entry(z, name):
    if z.getinfo(name).file_size > MAX_ENTRY:
        raise ValueError(f"{name} est trop gros")
    return z.read(name)


def read_metadata(path):
    """Métadonnées brutes d'un livre. Les fichiers .opf et .jpg exportés par Calibre passent avant l'epub."""
    opf, jpg = path.with_suffix(".opf"), path.with_suffix(".jpg")
    meta = parse_package(opf.read_bytes()) if opf.is_file() else read_epub(path)
    if jpg.is_file():
        meta["cover"] = jpg.name
    elif opf.is_file():
        meta["cover"] = read_epub(path)["cover"]
    return meta


def read_epub(path):
    """Métadonnées contenues dans l'epub ; `cover` est un chemin dans l'epub."""
    with zipfile.ZipFile(path) as z:
        container = ET.fromstring(read_entry(z, "META-INF/container.xml"))
        opf = next(e for e in container.iter() if e.tag.endswith("rootfile")).get("full-path")
        return parse_package(read_entry(z, opf), opf)


def parse_package(xml, opf=""):
    """Métadonnées d'un fichier OPF, `opf` étant son chemin dans l'epub."""
    meta = {"title": None, "description": "", "subjects": [], "creators": [], "series": None, "index": None}
    package = ET.fromstring(xml)
    items, cover_id, cover_href = {}, None, None
    for e in package.iter():
        tag, text = e.tag.split("}")[-1], (e.text or "").strip()
        if tag in ("title", "description") and text:
            meta[tag] = meta[tag] or text
        elif tag == "subject" and text:
            meta["subjects"].append(text)
        elif tag == "creator" and text:
            meta["creators"].append(text)
        elif tag == "item":
            items[e.get("id")] = e.get("href")
            if "cover-image" in (e.get("properties") or ""):
                cover_href = e.get("href")
        elif tag == "meta":
            name, value = e.get("name") or e.get("property"), e.get("content") or text
            if name == "cover":
                cover_id = value
            elif name in ("calibre:series", "belongs-to-collection"):
                meta["series"] = meta["series"] or value
            elif name in ("calibre:series_index", "group-position"):
                meta["index"] = meta["index"] or value
    cover = items.get(cover_id) or cover_href
    meta["cover"] = cover and posixpath.normpath(posixpath.join(posixpath.dirname(opf), unquote(cover)))
    return meta


def read_book(path, folder, settings):
    """Un livre tel que la page l'attend, sauf `id`, `cover` et `rating`, ajoutés par load_books()."""
    try:
        meta = read_metadata(path)
    except Exception as error:
        print(f"Illisible : {path.name} ({error})")
        meta = {"title": None, "description": "", "subjects": [], "creators": [], "series": None, "index": None, "cover": None}
    title = meta["title"] or path.stem
    # Titres Amazon : "Titre: Série - Tome 2 (Collection) (French Edition)"
    if title.endswith("(French Edition)"):
        title = re.sub(r"(\s*\([^)]*\))+$", "", title)
        if m := re.fullmatch(r"(.+?): (.+?)(?: - Tome |, T)(\d+)", title):
            title, meta["series"], meta["index"] = m.groups()
    series = settings["noms"].get(meta["series"], meta["series"])
    names = [name for raw in meta["creators"] for name in authors(raw, settings["noms"])]
    book = {
        "file": str(path.relative_to(folder)),
        "title": title,
        "authors": list(dict.fromkeys(names)) or ["Inconnu"],
        "series": series,
        "index": volume(meta["index"]) if series else None,
        "genres": list(dict.fromkeys(filter(None, (settings["genres"].get(s, s) for s in meta["subjects"])))),
        "summary": summary(meta["description"]),
        "cover": meta["cover"],  # .jpg voisin ou chemin dans l'epub, remplacé par la vignette
    }
    return book | settings["livres"].get(path.name, {})


# --- Traitements sur l'ensemble --------------------------------------------

def unify_names(books):
    """Garde l'écriture la plus fréquente de chaque auteur, série et genre."""
    def most_common(names):
        variants = collections.defaultdict(collections.Counter)
        for name in names:
            variants[key(name)][name] += 1
        return {k: c.most_common(1)[0][0] for k, c in variants.items()}

    best_author = most_common(a for b in books for a in b["authors"])
    best_series = most_common(b["series"] for b in books if b["series"])
    best_genre = most_common(g for b in books for g in b["genres"])
    for b in books:
        b["genres"] = list(dict.fromkeys(best_genre[key(g)] for g in b["genres"]))
        b["authors"] = [best_author[key(a)] for a in b["authors"]]
        b["series"] = b["series"] and best_series[key(b["series"])]


def merge_duplicates(books, verbose=False):
    """Fusionne les exemplaires d'un même livre et donne à chacun un `id` stable."""
    unique = {}
    for b in books:
        k = (key(b["title"]), *sorted(map(key, b["authors"])))
        if k in unique and None not in (b["index"], unique[k]["index"]) and b["index"] != unique[k]["index"]:
            k += (str(b["index"]),)  # même titre mais tomes différents : deux livres
        if k not in unique:
            unique[k] = b | {"id": hashlib.md5("|".join(k).encode()).hexdigest()[:10]}
            continue
        kept = unique[k]
        if verbose:
            print(f"Doublon : {b['file']}\n     de : {kept['file']}")
        if not kept["series"]:
            kept["series"], kept["index"] = b["series"], b["index"]
        if not kept["cover"] and b["cover"]:
            kept["file"], kept["cover"] = b["file"], b["cover"]
        kept["genres"] = list(dict.fromkeys(kept["genres"] + b["genres"]))
        kept["summary"] = max(kept["summary"], b["summary"], key=len)
    return list(unique.values())


def fill_genres(books):
    """Un livre sans genre reprend le genre habituel de ses auteurs."""
    usual = collections.defaultdict(collections.Counter)
    for b in books:
        for a in b["authors"]:
            usual[a].update(b["genres"])
    for b in books:
        if not b["genres"]:
            found = sum((usual[a] for a in b["authors"]), collections.Counter())
            b["genres"] = [found.most_common(1)[0][0]] if found else ["Non classé"]


def valid_rating(r):
    """
    >>> valid_rating({"note": 4.2, "votes": 12, "oeuvre": "Dune"})
    True
    >>> valid_rating({"note": "4,2", "votes": 12, "oeuvre": "Dune"}), valid_rating([4.2])
    (False, False)
    """
    return (isinstance(r, dict) and type(r.get("note")) in (int, float) and 0 <= r["note"] <= 5
            and type(r.get("votes")) is int and r["votes"] > 0 and isinstance(r.get("oeuvre"), str))


def add_ratings(books, folder):
    """Ajoute les notes de notes.json : {"Titre — Premier auteur": {"note": 4.2, "votes": 12, "oeuvre": "titre original"}}"""
    ratings = {}
    for name, rating in load_json(folder / "notes.json").items():
        if valid_rating(rating):
            ratings[key(name)] = name, {k: rating[k] for k in ("note", "votes", "oeuvre")}
        else:
            print(f"Note ignorée (attendu : note de 0 à 5, votes, oeuvre) : {name}")
    for b in books:
        _, b["rating"] = ratings.pop(key(f"{b['title']} {b['authors'][0]}"), (None, None))
    for name, _ in ratings.values():
        print(f"Note sans livre correspondant : {name}")


def thumbnail(folder, file, cover):
    """Écrit la vignette de couverture si nécessaire et renvoie son nom de fichier."""
    epub = folder / file
    jpg = epub.with_suffix(".jpg")
    source = jpg if jpg.is_file() else epub
    out = folder / "covers" / (hashlib.md5(file.encode()).hexdigest()[:12] + ".webp")
    if not cover:
        return None
    if not Image or (out.exists() and out.stat().st_mtime >= source.stat().st_mtime):
        return out.name if out.exists() else None
    try:
        if source == jpg:
            data = jpg.read_bytes()
        else:
            with zipfile.ZipFile(epub) as z:
                data = read_entry(z, cover)
        image = Image.open(io.BytesIO(data)).convert("RGB")
        image.thumbnail((300, 450))
        partial = out.with_suffix(".tmp")  # jamais de vignette à moitié écrite
        image.save(partial, "WEBP", quality=72)
        partial.replace(out)
        return out.name
    except Exception as error:
        print(f"Couverture illisible : {file} ({error})")
        return None


def add_covers(books, folder):
    """Remplace `cover` par le nom de la vignette et supprime les vignettes devenues inutiles."""
    if not Image:
        print("Pillow absent : aucune nouvelle couverture (paquet python-pillow)")
    covers = folder / "covers"
    covers.mkdir(exist_ok=True)
    with ThreadPoolExecutor() as pool:
        names = list(pool.map(lambda b: thumbnail(folder, b["file"], b["cover"]), books))
    for b, name in zip(books, names):
        b["cover"] = name
    for old in covers.glob("*.webp"):
        if re.fullmatch(r"[0-9a-f]{12}", old.stem) and old.name not in names:
            old.unlink()


# --- Programme -------------------------------------------------------------

def load_books(folder, verbose=False):
    """Tous les livres du dossier, nettoyés, fusionnés et notés (sans générer les vignettes)."""
    paths = [p for p in sorted(folder.rglob("*.epub")) if p.is_file() and not p.name.startswith(".")]
    if not paths:
        sys.exit(f"Aucun epub dans {folder}, rien n'a été généré")
    settings = load_settings(folder)
    for name in settings["livres"].keys() - {p.name for p in paths}:
        print(f"reglages.json : correction sans livre correspondant : {name}")
    books = [read_book(p, folder, settings) for p in paths]
    unify_names(books)
    unique = merge_duplicates(books, verbose)
    fill_genres(unique)
    add_ratings(unique, folder)
    print(f"fichiers : {len(paths)}, livres : {len(unique)}, doublons : {len(paths) - len(unique)} (détail : --doublons)")
    return unique


def write_page(books, folder):
    data = json.dumps(books, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    template = (HERE / "template.html").read_text(encoding="utf-8")
    icon = "data:image/svg+xml," + quote((HERE / "icone.svg").read_text(encoding="utf-8"))
    page = template.replace("__ICON__", icon).replace("__DATA__", data)
    (folder / "dashboard.html").write_text(page, encoding="utf-8")


def main():
    args = [a for a in sys.argv[1:] if a != "--doublons"]
    if len(args) > 1 or any(a.startswith("-") for a in args):
        sys.exit(__doc__)
    folder = Path(args[0] if args else ".").expanduser().resolve()
    if not folder.is_dir():
        sys.exit(f"Dossier introuvable : {folder}")
    books = load_books(folder, verbose="--doublons" in sys.argv)
    add_covers(books, folder)
    write_page(books, folder)
    print(f"couvertures : {sum(bool(b['cover']) for b in books)}, livres notés : {sum(bool(b['rating']) for b in books)}")
    print(f"-> {folder / 'dashboard.html'}")


if __name__ == "__main__":
    main()

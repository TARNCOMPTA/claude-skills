#!/usr/bin/env python3
"""
Découpe des scans contenant plusieurs pièces : un PDF d'une page par pièce, puis un ZIP.

1) Rendre les pages pour les regarder :
       python3 decoupe.py rendre scan.pdf photo.jpg -o pages
2) Décrire les pièces dans pieces.json (coordonnées en pixels des images rendues) :
       [{"page": "pages/scan_p1.png", "cadre": [x0, y0, x1, y1],
         "angle": 0, "masques": [[x0, y0, x1, y1]], "couleur": false,
         "date": "2026-01-15", "nature": "Facture", "fournisseur": "Exemple", "montant": "42,50"}]
   angle : degrés à appliquer (positif = sens inverse des aiguilles d'une montre).
   montant : null s'il est illisible.
3) Produire :
       python3 decoupe.py decouper pieces.json -o sortie

Aucun caractère n'est ajouté ni redessiné : seules des opérations d'image sont appliquées.
"""
import argparse, json, math, os, re, subprocess, sys, tempfile, unicodedata, zipfile

from PIL import Image, ImageDraw, ImageFilter, ImageOps

A4 = (2480, 3508)          # A4 portrait à 300 dpi
MARGE = 90
ZOOM_MAX = 2.5             # au-delà, un petit ticket devient flou


def rendre(entrees, sortie, dpi):
    os.makedirs(sortie, exist_ok=True)
    for i, f in enumerate(entrees, 1):
        base = re.sub(r"[^\w.-]+", "_", os.path.splitext(os.path.basename(f))[0])
        if len(entrees) > 1:
            base = f"{i:02d}_{base}"
        if f.lower().endswith(".pdf"):
            with tempfile.TemporaryDirectory() as tmp:
                subprocess.run(["pdftoppm", "-r", str(dpi), "-png", os.path.abspath(f),
                                os.path.join(tmp, "p")], check=True)
                for n, nom in enumerate(sorted(os.listdir(tmp)), 1):
                    cible = os.path.join(sortie, f"{base}_p{n}.png")
                    Image.open(os.path.join(tmp, nom)).save(cible)
                    print(cible, Image.open(cible).size)
        else:
            cible = os.path.join(sortie, f"{base}_p1.png")
            ImageOps.exif_transpose(Image.open(f)).convert("RGB").save(cible)
            print(cible, Image.open(cible).size)


def propre(texte):
    t = unicodedata.normalize("NFKD", str(texte)).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9,]+", "-", t).strip("-")


def nom_fichier(p):
    date = p.get("date") or ""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        date = "DATE-A-VERIFIER"
    montant = propre(p["montant"]) if p.get("montant") else "MONTANT-A-VERIFIER"
    nature = re.sub(r"-", "_", propre(p.get("nature") or "Piece"))
    return f"{date}_{nature}_{propre(p.get('fournisseur') or 'INCONNU')}_{montant}"


def traiter(p):
    img = Image.open(p["page"]).convert("RGB")
    d = ImageDraw.Draw(img)
    for m in p.get("masques", []):
        d.rectangle(m, fill="white")
    x0, y0, x1, y1 = p["cadre"]
    if not (0 <= x0 < x1 <= img.width and 0 <= y0 < y1 <= img.height):
        raise ValueError(f"cadre {p['cadre']} hors de la page {img.size}")
    img = img.crop((x0, y0, x1, y1))
    if p.get("angle"):
        img = img.rotate(float(p["angle"]), resample=Image.BICUBIC, expand=True, fillcolor="white")
    if not p.get("couleur"):
        img = img.convert("L")
    zoom = min((A4[0] - 2 * MARGE) / img.width, (A4[1] - 2 * MARGE) / img.height, ZOOM_MAX)
    img = img.resize((round(img.width * zoom), round(img.height * zoom)), Image.LANCZOS)
    # fond blanchi puis gamma doux : ni seuillage ni épaississement
    lut = [round(255 * (min(v / 235, 1)) ** 1.35) for v in range(256)]
    img = img.point(lut * len(img.getbands()))
    img = img.filter(ImageFilter.UnsharpMask(radius=1.2, percent=60, threshold=2))
    page = Image.new(img.mode, A4, "white")
    page.paste(img, ((A4[0] - img.width) // 2, MARGE))
    return page


def planche(vignettes, chemin):
    col, w, h = 4, 440, 660
    p = Image.new("RGB", (col * w, math.ceil(len(vignettes) / col) * h), "#888888")
    d = ImageDraw.Draw(p)
    for i, (nom, v) in enumerate(vignettes):
        x, y = (i % col) * w, (i // col) * h
        p.paste(v, (x + 8, y + 8))
        d.text((x + 8, y + h - 20), f"{i + 1}. {nom}"[:70], fill="white")
    p.save(chemin)


def decouper(fichier, sortie):
    with open(fichier, encoding="utf-8") as f:
        pieces = json.load(f)
    if not pieces:
        sys.exit("Erreur : aucune pièce décrite.")
    if os.path.isdir(sortie) and os.listdir(sortie):
        sys.exit(f"Erreur : {sortie} n'est pas vide, choisir un dossier neuf.")
    # tout est préparé avant d'écrire : une pièce en erreur ne laisse pas un lot incomplet
    pages = []
    for i, p in enumerate(pieces, 1):
        try:
            pages.append((nom_fichier(p), traiter(p)))
        except Exception as ex:
            sys.exit(f"Erreur sur la pièce {i} : {ex}. Aucun fichier produit.")
    os.makedirs(sortie, exist_ok=True)
    vus, noms, vignettes = {}, [], []
    for base, page in pages:
        vus[base] = vus.get(base, 0) + 1
        nom = f"{base}.pdf" if vus[base] == 1 else f"{base}_{vus[base]}.pdf"
        page.save(os.path.join(sortie, nom), "PDF", resolution=300, quality=90)
        noms.append(nom)
        v = page.convert("RGB")
        v.thumbnail((424, 620))
        vignettes.append((nom, v))
    with zipfile.ZipFile(os.path.join(sortie, "pieces.zip"), "w") as z:
        for n in noms:
            z.write(os.path.join(sortie, n), n)
    planche(vignettes, os.path.join(sortie, "planche.png"))
    print(f"{len(noms)} pièce(s) :", *noms, sep="\n  ")
    for base, n in vus.items():
        if n > 1:
            print(f"ATTENTION : {n} pièces nommées {base}, vérifier qu'il ne s'agit pas d'un doublon.")
    if any("A-VERIFIER" in n for n in noms):
        print("ATTENTION : date ou montant à vérifier sur au moins une pièce.")
    utilisees = {os.path.normpath(p["page"]) for p in pieces}
    for d in {os.path.dirname(u) or "." for u in utilisees}:
        for f in sorted(os.listdir(d)):
            c = os.path.normpath(os.path.join(d, f))
            if re.search(r"_p\d+\.png$", f) and c not in utilisees:
                print(f"ATTENTION : aucune pièce découpée dans {c}.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    r = sp.add_parser("rendre"); r.add_argument("entrees", nargs="+"); r.add_argument("-o", default="pages")
    r.add_argument("--dpi", type=int, default=200)
    c = sp.add_parser("decouper"); c.add_argument("pieces"); c.add_argument("-o", default="sortie")
    a = ap.parse_args()
    rendre(a.entrees, a.o, a.dpi) if a.cmd == "rendre" else decouper(a.pieces, a.o)


if __name__ == "__main__":
    main()

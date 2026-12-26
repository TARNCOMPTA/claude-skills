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
   montant : null s'il est illisible ; négatif pour un avoir.
3) Produire :
       python3 decoupe.py decouper pieces.json -o sortie
4) Contrôler le lot : une page A4 par PDF, aucune page blanche, bon nombre de pièces :
       python3 decoupe.py controler sortie --pieces 5

Code retour : 0 = OK, 1 = erreur ou lot à revoir.

Aucun caractère n'est ajouté ni redessiné : seules des opérations d'image sont appliquées.
"""
import argparse, json, math, os, re, sys, unicodedata, zipfile
from datetime import datetime

import pypdfium2 as pdfium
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
            pdf = pdfium.PdfDocument(f)
            for n in range(len(pdf)):
                img = pdf[n].render(scale=dpi / 72).to_pil().convert("RGB")
                cible = os.path.join(sortie, f"{base}_p{n + 1}.png")
                img.save(cible)
                print(cible, img.size)
            pdf.close()
        else:
            cible = os.path.join(sortie, f"{base}_p1.png")
            img = ImageOps.exif_transpose(Image.open(f)).convert("RGB")
            img.save(cible)
            print(cible, img.size)


def propre(texte):
    t = unicodedata.normalize("NFKD", str(texte)).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9,]+", "-", t).strip("-")


def montant_nom(m):
    """42.5, "42,50" ou "1 234,5 €" -> 42,50 ; un avoir garde son signe moins."""
    if m in (None, ""):
        return "MONTANT-A-VERIFIER"
    s = "".join(str(m).split()).replace("€", "").replace("\u2212", "-").replace(",", ".")
    try:
        return f"{float(s):.2f}".replace(".", ",")
    except ValueError:
        raise ValueError(f"montant « {m} » illisible (mettre null si la pièce ne le montre pas)")


def nom_fichier(p):
    date = p.get("date") or ""
    if date:
        try:
            date = datetime.strptime(date, "%Y-%m-%d").strftime("%Y-%m-%d")
        except ValueError:
            raise ValueError(f"date « {date} » impossible (attendu AAAA-MM-JJ, ou null si illisible)")
    date = date or "DATE-A-VERIFIER"
    montant = montant_nom(p.get("montant"))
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


def recouvrements(pieces):
    """Paires de cadres d'une même page qui se recouvrent sans masque : une pièce
    risque de contenir un morceau de sa voisine."""
    alertes = []
    for i, a in enumerate(pieces):
        for j in range(i + 1, len(pieces)):
            b = pieces[j]
            if os.path.normpath(a["page"]) != os.path.normpath(b["page"]):
                continue
            (ax0, ay0, ax1, ay1), (bx0, by0, bx1, by1) = a["cadre"], b["cadre"]
            commun = max(0, min(ax1, bx1) - max(ax0, bx0)) * max(0, min(ay1, by1) - max(ay0, by0))
            plus_petit = min((ax1 - ax0) * (ay1 - ay0), (bx1 - bx0) * (by1 - by0))
            if commun > 0.02 * plus_petit and not (a.get("masques") or b.get("masques")):
                alertes.append(f"ATTENTION : les cadres des pièces {i + 1} et {j + 1} se recouvrent, vérifier ou ajouter un masque.")
    return alertes


def controler(dossier, attendu):
    """Relit les PDF produits : une page A4 par pièce, non blanche, et le bon nombre."""
    if not os.path.isdir(dossier):
        sys.exit(f"Erreur : dossier {dossier} introuvable.")
    noms = sorted(n for n in os.listdir(dossier) if n.lower().endswith(".pdf"))
    defauts = [] if noms else ["aucun PDF dans ce dossier"]
    if attendu is not None and len(noms) != attendu:
        defauts.append(f"{len(noms)} PDF pour {attendu} pièce(s) repérée(s)")
    for n in noms:
        try:
            pdf = pdfium.PdfDocument(os.path.join(dossier, n))
        except pdfium.PdfiumError:
            defauts.append(f"{n} : PDF illisible")
            continue
        if len(pdf) != 1:
            defauts.append(f"{n} : {len(pdf)} pages, une seule attendue")
        l, h = pdf[0].get_size()
        if abs(l - 595) > 3 or abs(h - 842) > 3:
            defauts.append(f"{n} : page de {l:.0f} x {h:.0f} points, A4 portrait attendu")
        gris = pdf[0].render(scale=0.5).to_pil().convert("L")
        if sum(gris.histogram()[:200]) < 0.0005 * gris.width * gris.height:
            defauts.append(f"{n} : page presque blanche")
        pdf.close()
    for d in defauts:
        print("A REVOIR :", d)
    if defauts:
        sys.exit(1)
    print(f"Lot correct : {len(noms)} PDF, une page A4 chacun, aucune page blanche.")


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
    try:
        with open(fichier, encoding="utf-8") as f:
            pieces = json.load(f)
    except (OSError, ValueError) as ex:
        sys.exit(f"Erreur : {fichier} illisible ({ex}).")
    if not isinstance(pieces, list) or not pieces:
        sys.exit("Erreur : aucune pièce décrite.")
    for i, p in enumerate(pieces, 1):
        if not isinstance(p, dict) or not p.get("page") or len(p.get("cadre") or []) != 4:
            sys.exit(f"Erreur sur la pièce {i} : « page » et « cadre » [x0, y0, x1, y1] sont obligatoires.")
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
    for alerte in recouvrements(pieces):
        print(alerte)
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
    v = sp.add_parser("controler"); v.add_argument("dossier"); v.add_argument("--pieces", type=int)
    a = ap.parse_args()
    if a.cmd == "rendre":
        try:
            rendre(a.entrees, a.o, a.dpi)
        except (OSError, pdfium.PdfiumError) as ex:
            sys.exit(f"Erreur : fichier illisible ({ex}).")
    elif a.cmd == "controler":
        controler(a.dossier, a.pieces)
    else:
        decouper(a.pieces, a.o)


if __name__ == "__main__":
    main()

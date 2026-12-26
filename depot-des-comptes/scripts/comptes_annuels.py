#!/usr/bin/env python3
"""
Liasse fiscale PDF -> PDF des comptes annuels à déposer (bilan et compte de résultat),
régime normal (2050 à 2053) ou simplifié (2033-A et 2033-B), annexe jointe en option.

Usage :
    python3 comptes_annuels.py liasse.pdf [liasse2.pdf ...] [--outdir DOSSIER]
    python3 comptes_annuels.py liasse.pdf --annexe annexe.pdf
    python3 comptes_annuels.py liasse.pdf --nom "EXEMPLE SARL" --cloture 31-12-2025
Options :
    --avec-detail   écrit les pages « DETAIL … » dans un SECOND fichier, à ne pas déposer
Code retour : 0 = OK, 1 = au moins une liasse en erreur.
"""
import argparse
import os
import re
import sys
from datetime import datetime

from pypdf import PdfReader, PdfWriter

REGIMES = {"normal": ["2050", "2051", "2052", "2053"], "simplifié": ["2033-A", "2033-B"]}
DETAIL = re.compile(r"DETAIL\s+(BILAN\s+ACTIF|BILAN\s+PASSIF|COMPTE\s+DE\s+RESULTAT)")
# 1re page d'une liasse Cegid Quadra (formulaire 2065) : ouverture, clôture, SIRET, dénomination
IDENTITE = re.compile(
    r"Cegid Quadra\s*(\d{8})(\d{8})\s*x?\s*(\d[\d ]{10,20}\d)\s+"
    r"([A-Z0-9ÉÈÀÎÇÂÊÔÛÙ&\.\'\- ]+?)\s{3,}")


def marqueur(numero):
    return re.compile(r"N°\s*" + re.escape(numero) + r"(?![0-9A-Z])")


def analyser(reader):
    """Retourne (régime, pages du bilan et du compte de résultat, pages de détail)."""
    textes = [p.extract_text() or "" for p in reader.pages]
    if not any(t.strip() for t in textes):
        raise ValueError("PDF sans texte (scan) : fournir la liasse générée par le logiciel.")
    detail = [i for i, t in enumerate(textes) if DETAIL.search(t)]
    trouves = {}
    for regime, numeros in REGIMES.items():
        pages = {}
        for n in numeros:
            for i, t in enumerate(textes):
                if i not in detail and marqueur(n).search(t):
                    pages[n] = i
                    break
        trouves[regime] = pages
    complets = [r for r, p in trouves.items() if len(p) == len(REGIMES[r])]
    if len(complets) != 1:
        lus = {r: sorted(p) for r, p in trouves.items() if p}
        raise ValueError(f"Bilan et compte de résultat non identifiés sans ambiguïté (tableaux lus : {lus or 'aucun'}).")
    regime = complets[0]
    return regime, list(dict.fromkeys(trouves[regime][n] for n in REGIMES[regime])), detail


def identite(reader, nom, cloture):
    if not (nom and cloture):
        m = IDENTITE.search((reader.pages[0].extract_text() or "").replace("\n", ""))
        if not m:
            raise ValueError("Nom ou date de clôture illisible en 1re page : relancer avec --nom et --cloture.")
        d = m.group(2)
        nom = nom or m.group(4)
        cloture = cloture or f"{d[:2]}-{d[2:4]}-{d[4:]}"
    nom = re.sub(r'[\\/:*?"<>|]+', "-", re.sub(r"\s+", " ", nom)).strip(" .-")
    return nom, cloture


def ecrire(chemin, pages):
    writer = PdfWriter()
    for p in pages:
        writer.add_page(p)
    with open(chemin, "wb") as f:
        writer.write(f)


def traiter(chemin, a, faits):
    reader = PdfReader(chemin)
    regime, pages, detail = analyser(reader)
    nom, cloture = identite(reader, a.nom, a.cloture)
    try:
        datetime.strptime(cloture, "%d-%m-%Y")
    except ValueError:
        raise ValueError(f"Date de clôture impossible : {cloture}. Relancer avec --cloture JJ-MM-AAAA.")
    contenu = [reader.pages[i] for i in pages]
    if a.annexe:
        contenu += list(PdfReader(a.annexe).pages)
    sortie = os.path.join(a.outdir, f"{nom} - Comptes annuels - cloture {cloture}.pdf")
    if sortie in faits:
        raise ValueError(f"même société et même clôture que {faits[sortie]} : garder une seule des deux liasses.")
    ecrire(sortie, contenu)
    faits[sortie] = chemin
    print(f"OK  {chemin} -> {sortie} (régime {regime}, {len(contenu)} pages, "
          f"{'annexe jointe' if a.annexe else 'SANS annexe'})")
    if a.avec_detail:
        if detail:
            s2 = os.path.join(a.outdir, f"{nom} - DETAIL NE PAS DEPOSER - cloture {cloture}.pdf")
            ecrire(s2, [reader.pages[i] for i in detail])
            print(f"    détail (interne, ne pas déposer) -> {s2}")
        else:
            print("    aucune page de détail trouvée")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdfs", nargs="+")
    ap.add_argument("--outdir", default=".")
    ap.add_argument("--annexe")
    ap.add_argument("--nom")
    ap.add_argument("--cloture", help="JJ-MM-AAAA")
    ap.add_argument("--avec-detail", action="store_true")
    a = ap.parse_args()
    if len(a.pdfs) > 1 and (a.annexe or a.nom or a.cloture):
        ap.error("--annexe, --nom et --cloture ne s'emploient qu'avec une seule liasse.")
    if a.cloture and not re.fullmatch(r"\d{2}-\d{2}-\d{4}", a.cloture):
        ap.error("--cloture attend le format JJ-MM-AAAA.")
    os.makedirs(a.outdir, exist_ok=True)
    code, faits = 0, {}
    for chemin in a.pdfs:
        try:
            traiter(chemin, a, faits)
        except Exception as ex:
            code = 1
            print(f"ERREUR sur {chemin} : {ex}", file=sys.stderr)
    sys.exit(code)


if __name__ == "__main__":
    main()

"""Lecture d'un tableau CSV ou Excel : colonnes reconnues à leur titre, montants et dates à la française.

Usage : python tableau.py FICHIER    montre les titres et les premières lignes, pour vérifier la lecture
"""
import argparse
import csv
import io
import re
import sys
import unicodedata
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

ZERO = Decimal(0)


class Refus(Exception):
    """Données inexploitables : le message s'adresse à l'utilisateur."""


def norme(t):
    t = unicodedata.normalize("NFKD", str(t if t is not None else "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def lit_nombre(v):
    """Nombre exact, sans arrondi. Lève ValueError s'il est absent, illisible ou ambigu (1.234)."""
    if v is None or str(v).strip() == "":
        raise ValueError("nombre absent")
    if isinstance(v, bool):
        raise ValueError(f"nombre illisible ({v})")
    if isinstance(v, (int, float)):
        return Decimal(repr(round(v, 10)))   # 0.1 + 0.2 calculé par Excel vaut 0.30000000000000004
    brut = str(v).strip()
    t = re.sub(r"(?i)[\s\u00a0\u202f']|€|eur(os?)?$", "", brut).replace("\u2212", "-")
    if not re.fullmatch(r"[+-]?[\d.,]*\d", t):
        raise ValueError(f"nombre illisible ({brut})")
    seps = [c for c in t if c in ".,"]
    if len(set(seps)) == 2:
        if seps.count(seps[-1]) > 1:
            raise ValueError(f"nombre illisible ({brut})")
        t = t.replace("," if seps[-1] == "." else ".", "").replace(",", ".")
    elif len(seps) > 1:
        t = t.replace(seps[0], "")
    elif seps == ["."] and re.fullmatch(r"[+-]?[1-9]\d{0,2}\.\d{3}", t):
        raise ValueError(f"nombre ambigu, milliers ou décimales ? ({brut})")
    else:
        t = t.replace(",", ".")
    try:
        return Decimal(t)
    except InvalidOperation:
        raise ValueError(f"nombre illisible ({brut})") from None


def lit_date(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    t = str(v if v is not None else "").strip()
    for f in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%Y%m%d"):
        try:
            return datetime.strptime(t[:10], f).date()
        except ValueError:
            pass
    raise ValueError(f"date illisible ({t or 'vide'})")


def grille(chemin, feuille=None):
    """Lignes non vides du fichier : [(numéro de ligne, cellules)]."""
    p = Path(chemin)
    if not p.is_file():
        raise Refus(f"fichier introuvable : {chemin}")
    if p.stat().st_size > 60_000_000:
        raise Refus(f"{p.name} dépasse 60 Mo : le découper")
    if p.suffix.lower() in (".xlsx", ".xlsm"):
        import openpyxl
        try:
            wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
        except Exception:
            raise Refus(f"{p.name} n'est pas un classeur Excel lisible") from None
        if feuille and feuille not in wb.sheetnames:
            raise Refus(f"feuille « {feuille} » absente. Feuilles : {', '.join(wb.sheetnames)}")
        lignes = [list(r) for r in (wb[feuille] if feuille else wb.worksheets[0]).iter_rows(values_only=True)]
    elif p.suffix.lower() in (".csv", ".txt", ".tsv"):
        brut = p.read_bytes()
        try:
            t = brut.decode("utf-8-sig")
        except UnicodeDecodeError:
            t = brut.decode("cp1252", "replace")
        tete = t.split("\n", 1)[0]
        lignes = list(csv.reader(io.StringIO(t), delimiter=max(";\t,|", key=tete.count)))
    else:
        raise Refus(f"{p.name} : un fichier CSV ou Excel (.xlsx) est attendu")
    return [(n, r) for n, r in enumerate(lignes, 1) if any(str(c if c is not None else "").strip() for c in r)]


def lire(chemin, colonnes, obligatoires, feuille=None):
    """Rend (titres, positions, lignes). colonnes : {champ: "titre|autre titre"} ; la ligne de titres est cherchée dans les 15 premières."""
    lignes = grille(chemin, feuille)
    connus = {t: c for c, titres in colonnes.items() for t in titres.split("|")}
    meilleur, rang = {}, 0
    for k, (_, r) in enumerate(lignes[:15]):
        pos = {}
        for i, c in enumerate(r):
            champ = connus.get(norme(c))
            if champ and champ not in pos:
                pos[champ] = i
        if len(pos) > len(meilleur):
            meilleur, rang = pos, k
    absents = [c for c in obligatoires if c not in meilleur]
    if absents:
        vus = ", ".join(str(c) for c in (lignes[rang][1] if lignes else []) if c not in (None, ""))
        raise Refus(f"{Path(chemin).name} : colonne(s) introuvable(s) : {', '.join(absents)}. Titres lus : {vus or 'aucun'}")
    return lignes[rang][1], meilleur, lignes[rang + 1:]


def fr(d, decimales=2):
    """1234.5 -> « 1 234,50 »"""
    s = f"{Decimal(d):,.{decimales}f}".replace(",", "\u202f").replace(".", ",")
    return "0" + s[2:] if s.startswith("-0") and not s.strip("-0,") else s


def quantite(d):
    s = fr(d, 6).rstrip("0").rstrip(",")
    return s


def sur(v):
    """Un texte venu d'un fichier ne doit pas devenir une formule dans Excel."""
    if isinstance(v, Decimal):
        return float(v)
    return "'" + v if isinstance(v, str) and v.startswith(("=", "+", "-", "@", "\t")) else v


def feuille_excel(wb, titre, tetes, lignes, largeurs, formats=None):
    """Ajoute une feuille filtrable ; formats : {n° de colonne: format Excel}."""
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    f = wb.create_sheet(titre)
    f.append(tetes)
    for r in lignes:
        f.append([sur(x) for x in r])
    for j, larg in enumerate(largeurs, 1):
        f.column_dimensions[get_column_letter(j)].width = larg
    for c in f[1]:
        c.font, c.fill = Font(name="Calibri", bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3A5F")
        c.alignment = Alignment(wrap_text=True, vertical="center")
    for r in f.iter_rows(min_row=2):
        for c in r:
            if hasattr(c.value, "year"):
                c.number_format = "DD/MM/YYYY"
            elif isinstance(c.value, float):
                c.number_format = (formats or {}).get(c.column, "#,##0.00")
    f.freeze_panes = "A2"
    f.auto_filter.ref = f.dimensions
    f.page_setup.orientation, f.page_setup.fitToHeight, f.print_title_rows = "landscape", 0, "1:1"
    f.sheet_properties.pageSetUpPr.fitToPage = True
    return f


def main():
    p = argparse.ArgumentParser(description="Montre comment un tableau est lu.")
    p.add_argument("fichier")
    p.add_argument("--feuille", help="nom de la feuille Excel (la première par défaut)")
    a = p.parse_args()
    try:
        lignes = grille(a.fichier, a.feuille)
    except Refus as e:
        print(f"Lecture impossible : {e}.")
        sys.exit(2)
    print(f"{len(lignes)} lignes non vides. Les premières :")
    for n, r in lignes[:8]:
        print(f"  {n} : " + " | ".join(str(c if c is not None else "")[:30] for c in r[:12]))


if __name__ == "__main__":
    main()

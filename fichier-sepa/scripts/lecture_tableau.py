#!/usr/bin/env python3
"""Lit le tableau (Excel ou CSV) des virements ou des prélèvements, ou fabrique un modèle vide.

Usage : python lecture_tableau.py TABLEAU            montre ce qui est compris, colonne par colonne
        python lecture_tableau.py --modele virement|prelevement -o modele.xlsx
Les colonnes sont reconnues à leur titre, dans n'importe quel ordre. Code de sortie : 0 lu, 2 refusé.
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

COLONNES = {
    "nom": "nom|nom prenom|nom et prenom|nom du beneficiaire|nom beneficiaire|beneficiaire|titulaire|nom du debiteur|debiteur|client|nom client|fournisseur|salarie|raison sociale|nom du titulaire",
    "iban": "iban|compte iban|iban beneficiaire|iban du beneficiaire|iban debiteur|iban du debiteur|compte|n iban|numero iban",
    "bic": "bic|swift|bic swift|code bic|bic beneficiaire|bic debiteur",
    "montant": "montant|montant eur|montant ttc|montant en euros|net a payer|net a payer eur|somme|total ttc|montant a prelever|montant a virer|a payer",
    "libelle": "libelle|motif|objet|communication|libelle du virement|libelle du prelevement|motif de paiement",
    "reference": "reference|ref|reference de bout en bout|end to end|endtoendid|numero de facture|n facture|facture",
    "date": "date|echeance|date d execution|date execution|date d echeance|date de prelevement|date du virement|date de paiement",
    "rue": "rue|adresse|adresse 1|voie",
    "code_postal": "code postal|cp",
    "ville": "ville|commune|localite",
    "pays": "pays|code pays",
    "rum": "rum|mandat|reference du mandat|reference mandat|reference unique du mandat|n mandat|numero de mandat",
    "date_signature": "date de signature|date signature|date du mandat|date mandat|signature|signe le|date de signature du mandat|date signature mandat",
    "sequence": "sequence|type de sequence|seq",
    "nouvel_iban": "nouvel iban|changement de compte|changement iban|iban change",
    "ancienne_rum": "ancienne rum|ancien mandat|ancienne reference de mandat",
}
TITRES = {t: champ for champ, titres in COLONNES.items() for t in titres.split("|")}
MODELES = {
    "virement": ["Nom", "IBAN", "BIC", "Montant", "Libellé", "Référence", "Date", "Rue", "Code postal", "Ville", "Pays"],
    "prelevement": ["Nom", "IBAN", "BIC", "Montant", "Libellé", "Référence", "Date", "RUM", "Date de signature", "Séquence", "Nouvel IBAN", "Ancienne RUM", "Rue", "Code postal", "Ville", "Pays"],
}
AIDE = {
    "Nom": "Obligatoire. Titulaire du compte, tel qu'il figure sur le RIB.", "IBAN": "Obligatoire.", "BIC": "Facultatif, sauf banque hors Espace économique européen (Suisse, Royaume-Uni…).",
    "Montant": "Obligatoire, en euros, deux décimales au plus.", "Libellé": "Texte lu par l'autre partie sur son relevé, 140 caractères au plus.",
    "Référence": "Facultatif, 35 caractères au plus. Numéro de facture par exemple.", "Date": "Facultatif si la même date vaut pour tous (option --date).",
    "Rue": "Adresse : facultative, sauf banque hors Espace économique européen.", "Code postal": "", "Ville": "", "Pays": "Code à deux lettres : FR, BE, CH…",
    "RUM": "Obligatoire. Référence unique du mandat, exactement comme sur le mandat signé.", "Date de signature": "Obligatoire. Date de signature du mandat.",
    "Séquence": "RCUR (récurrent, par défaut), OOFF (une seule fois), FRST (premier), FNAL (dernier).",
    "Nouvel IBAN": "Oui si le client a changé de compte depuis le dernier prélèvement de ce mandat.", "Ancienne RUM": "Seulement si la référence du mandat a changé.",
}


class Refus(Exception):
    """Tableau inexploitable : le message s'adresse à l'utilisateur."""


def norme(titre):
    t = unicodedata.normalize("NFKD", str(titre or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def lit_montant(v):
    """Rend un Decimal au centime. Lève ValueError si la valeur est absente, ambiguë ou trop précise."""
    if v is None or str(v).strip() == "":
        raise ValueError("montant absent")
    if isinstance(v, bool):
        raise ValueError("montant illisible")
    if isinstance(v, (int, float)):
        exact = Decimal(repr(v))
        arrondi = exact.quantize(Decimal("0.01"))
        if abs(exact - arrondi) > Decimal("0.000001"):
            raise ValueError(f"montant avec plus de deux décimales ({v})")
        return arrondi
    t = re.sub(r"(?i)[\s\u00a0\u202f']|€|eur(os?)?", "", str(v))
    if not re.fullmatch(r"[+-]?[\d.,]*\d", t):
        raise ValueError(f"montant illisible ({v})")
    seps = [c for c in t if c in ".,"]
    if seps:
        fin = len(t) - max(t.rfind("."), t.rfind(",")) - 1
        if len(set(seps)) == 2:
            dernier = seps[-1]
            if seps.count(dernier) > 1:
                raise ValueError(f"montant illisible ({v})")
            t = t.replace("," if dernier == "." else ".", "").replace(",", ".")
        elif len(seps) > 1:
            t = t.replace(seps[0], "")
        elif fin == 3:
            raise ValueError(f"montant ambigu : milliers ou décimales ? ({v})")
        else:
            t = t.replace(",", ".")
    try:
        d = Decimal(t)
    except InvalidOperation:
        raise ValueError(f"montant illisible ({v})") from None
    if d != d.quantize(Decimal("0.01")):
        raise ValueError(f"montant avec plus de deux décimales ({v})")
    return d.quantize(Decimal("0.01"))


def lit_date(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    t = str(v).strip()
    for f in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(t, f).date()
        except ValueError:
            pass
    raise ValueError(f"date illisible ({v})")


def grilles(chemin):
    """Rend les feuilles du fichier : [(nom, lignes)]."""
    chemin = Path(chemin)
    if not chemin.is_file():
        raise Refus(f"fichier introuvable : {chemin}")
    if chemin.suffix.lower() in (".xlsx", ".xlsm"):
        try:
            import openpyxl
        except ImportError:
            raise Refus("la lecture d'un fichier Excel demande openpyxl (pip install openpyxl), ou enregistrez le tableau en CSV") from None
        try:
            brut = openpyxl.load_workbook(chemin, data_only=False)
            valeurs = openpyxl.load_workbook(chemin, data_only=True)
        except Exception as e:
            raise Refus(f"classeur Excel illisible ({type(e).__name__})") from None
        sortie = []
        for f in brut.worksheets:
            vals = valeurs[f.title]
            for ligne in f.iter_rows():
                for c in ligne:
                    if c.data_type == "f" and vals[c.coordinate].value is None:
                        raise Refus(f"la cellule {c.coordinate} contient une formule jamais calculée : ouvrir le fichier dans Excel, l'enregistrer, puis recommencer")
            sortie.append((f.title, [list(r) for r in vals.iter_rows(values_only=True)]))
        return sortie
    if chemin.suffix.lower() == ".xls":
        raise Refus("ancien format .xls : enregistrer le fichier en .xlsx ou en .csv")
    octets = chemin.read_bytes()
    if b"\0" in octets[:4096]:
        raise Refus("ce fichier n'est ni un classeur Excel .xlsx ni un CSV")
    try:
        texte = octets.decode("utf-8-sig")
    except UnicodeDecodeError:
        texte = octets.decode("cp1252", "replace")
    tete = "\n".join(texte.splitlines()[:10])
    sep = max(";\t,", key=tete.count)
    return [(chemin.name, [[c if c.strip() else None for c in r] for r in csv.reader(io.StringIO(texte), delimiter=sep)])]


def lire(chemin, feuille=None):
    """Rend (ordres, infos). Un ordre est un dict des champs reconnus, avec « ligne » (numéro dans le fichier)."""
    trouvees = []
    for nom, lignes in grilles(chemin):
        if feuille and norme(nom) != norme(feuille):
            continue
        for i, ligne in enumerate(lignes[:30]):
            champs = [TITRES.get(norme(c)) for c in ligne]
            if "iban" in champs and "montant" in champs:
                trouvees.append((nom, i, champs, lignes))
                break
    if not trouvees:
        raise Refus("aucune ligne de titres trouvée : il faut au moins les colonnes Nom, IBAN et Montant" + (f" dans la feuille « {feuille} »" if feuille else ""))
    if len(trouvees) > 1:
        raise Refus("plusieurs feuilles contiennent un tableau (" + ", ".join(t[0] for t in trouvees) + ") : préciser laquelle avec --feuille")
    nom, i, champs, lignes = trouvees[0]
    doubles = {c for c in champs if c and champs.count(c) > 1}
    if doubles:
        raise Refus("deux colonnes ont le même rôle : " + ", ".join(f"« {lignes[i][j]} »" for j, c in enumerate(champs) if c in doubles))
    if "nom" not in champs:
        raise Refus("colonne Nom absente : le nom du titulaire du compte est obligatoire")
    ignorees = [str(t).strip() for t, c in zip(lignes[i], champs) if c is None and t not in (None, "")]
    ordres, total = [], None
    for n, ligne in enumerate(lignes[i + 1:], i + 2):
        o = {c: ligne[j] for j, c in enumerate(champs) if c and j < len(ligne) and ligne[j] is not None and str(ligne[j]).strip()}
        if not o:
            continue
        if "iban" not in o and "montant" in o and "rum" not in o:
            # Une ligne n'est écartée comme total que si elle vaut exactement la somme des lignes lues.
            etiquettes = [norme(c) for c in ligne if isinstance(c, str) and re.search("[A-Za-z]", c)]
            est_total = any(re.fullmatch(r"(sous )?total( (general|ttc|eur|euros|des virements|des prelevements|a payer|a virer|a prelever))?", t) for t in etiquettes)
            try:
                egal = lit_montant(o["montant"]) == sum((lit_montant(x.get("montant")) for x in ordres), Decimal(0))
            except ValueError:
                egal = False
            if egal and ordres and (est_total or not etiquettes):
                total = n
                continue
            if est_total:
                raise Refus(f"la ligne {n} (total) ne correspond pas à la somme des lignes au-dessus : corriger le tableau")
        o["ligne"] = n
        ordres.append(o)
    if not ordres:
        raise Refus("le tableau ne contient aucune ligne à traiter")
    return ordres, {"feuille": nom, "ignorees": ignorees, "total": total, "colonnes": {c: str(t).strip() for c, t in zip(champs, lignes[i]) if c}}


def modele(genre, sortie):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    f, aide = wb.active, wb.create_sheet("Aide")
    f.title = "Virements" if genre == "virement" else "Prélèvements"
    for j, titre in enumerate(MODELES[genre], 1):
        c = f.cell(1, j, titre)
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3A5F")
        lettre = get_column_letter(j)
        f.column_dimensions[lettre].width = {"Nom": 32, "IBAN": 36, "Libellé": 36, "Rue": 30}.get(titre, 17)
        forme = {"Montant": "#,##0.00", "Date": "DD/MM/YYYY", "Date de signature": "DD/MM/YYYY"}.get(titre, "@")
        for i in range(2, 502):
            f.cell(i, j).number_format = forme
        aide.append([titre, AIDE[titre]])
    f.freeze_panes = "A2"
    aide.column_dimensions["A"].width, aide.column_dimensions["B"].width = 22, 90
    for r in aide.iter_rows():
        r[0].font, r[1].alignment = Font(bold=True), Alignment(wrap_text=True)
    Path(sortie).parent.mkdir(parents=True, exist_ok=True)
    wb.save(sortie)


def main():
    p = argparse.ArgumentParser(description="Lit un tableau de virements ou de prélèvements, ou crée un modèle vide.")
    p.add_argument("tableau", nargs="?")
    p.add_argument("--feuille", help="feuille à lire si le classeur en contient plusieurs")
    p.add_argument("--modele", choices=list(MODELES), help="crée un tableau vide à remplir")
    p.add_argument("-o", "--sortie", default="modele-sepa.xlsx")
    a = p.parse_args()
    if a.modele:
        modele(a.modele, a.sortie)
        print(f"Modèle créé : {a.sortie}")
        return
    if not a.tableau:
        p.error("indiquer un tableau, ou --modele")
    try:
        ordres, infos = lire(a.tableau, a.feuille)
    except Refus as e:
        sys.exit(print(f"Lecture impossible : {e}.") or 2)
    print(f"{len(ordres)} lignes lues dans « {infos['feuille']} ».")
    for champ, titre in infos["colonnes"].items():
        print(f"  {titre} : compris comme « {champ} »")
    if infos["ignorees"]:
        print("Colonnes ignorées : " + ", ".join(infos["ignorees"]))
    somme = Decimal(0)
    for o in ordres:
        try:
            somme += lit_montant(o.get("montant"))
        except ValueError as e:
            print(f"  ligne {o['ligne']} : {e}")
    print(f"Total des montants lisibles : {somme} EUR")


if __name__ == "__main__":
    main()

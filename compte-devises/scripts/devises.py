#!/usr/bin/env python3
"""Convertit en euros un compte bancaire en devises, prépare les écritures et calcule l'écart de change à la clôture.

Usage : python devises.py RELEVE.csv --devise USD --cours eurofxref-hist.csv --solde-depart 5000 --solde-depart-euros 4310,34
                          --solde-final 6605 --cloture 30/11/2025 --compte-banque 51240000 [-o sortie]
Les cours sont donnés en unités de devise pour 1 euro, comme ceux de la Banque centrale européenne.
Code de sortie : 0 fichiers créés, 2 refusé (rien n'est écrit).
"""
import argparse
import re
import sys
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from tableau import ZERO, Refus, feuille_excel, fr, grille, lire, lit_date, lit_nombre, norme

COLONNES = {
    "date": "date|date operation|date d operation|date comptable|jour", "libelle": "libelle|libelle operation|description|operation|details|motif",
    "montant": "montant|montant devise|montant en devise|amount", "debit": "debit|debit devise|sortie", "credit": "credit|credit devise|entree",
    "solde": "solde|solde devise|balance|solde en devise", "euros": "montant en euros|euros|montant eur|contre valeur|contrevaleur|contre valeur en euros|euros recus",
    "devise": "devise|currency|monnaie|code devise|devise du compte", "facture": "valeur comptable|montant comptabilise|facture en euros|montant comptabilise en euros|valeur en compta", "compte": "compte|contrepartie|compte de contrepartie|compte comptable", "piece": "piece|reference|facture|n facture|n piece",
}
CODES = set("usd jpy bgn czk dkk gbp huf pln ron sek chf isk nok try aud brl cad cny hkd idr ils inr krw mxn myr nzd php sgd thb zar aed sar qar mad tnd dzd egp xof xaf xpf rub uah vnd twd clp cop pen ars".split())
CHAMPS = ["JournalCode", "JournalLib", "EcritureNum", "EcritureDate", "CompteNum", "CompteLib", "CompAuxNum", "CompAuxLib", "PieceRef", "PieceDate", "EcritureLib", "Debit", "Credit", "EcritureLet", "DateLet", "ValidDate", "Montantdevise", "Idevise"]


def cent(d):
    return d.quantize(Decimal("0.01"), ROUND_HALF_UP)


def lire_cours(chemin, devise):
    """Fichier de la Banque centrale européenne (Date, USD, GBP…) ou tableau à deux colonnes date et cours."""
    lignes = grille(chemin)
    titres = [norme(re.sub(devise, f" {devise} ", str(c or ""), flags=re.I)) for c in lignes[0][1]]
    if "date" not in titres[0]:
        raise Refus(f"cours : la première colonne de {Path(chemin).name} doit être la date")
    col = next((i for i, t in enumerate(titres) if i and t == devise.lower()), None)
    if col is None:
        utiles = [i for i, t in enumerate(titres) if i and t]
        if len(utiles) != 1:
            raise Refus(f"cours : aucune colonne {devise} dans {Path(chemin).name}")
        col = utiles[0]
        autres = {x.upper() for x in titres[col].split() if x in CODES} | {c for m, c in (("livre", "GBP"), ("sterling", "GBP"), ("yen", "JPY"), ("yuan", "CNY")) if m in titres[col].split() and c != devise}
        if autres:
            raise Refus(f"cours : la colonne de {Path(chemin).name} est en {', '.join(sorted(autres))}, pas en {devise}")
    out = {}
    for n, r in lignes[1:]:
        v = r[col] if col < len(r) else None
        if v in (None, "") or norme(v) == "n a":
            continue
        try:
            c = lit_nombre(str(v).replace(".", ",") if re.fullmatch(r"\d+\.\d+", str(v)) else v)
            if c <= 0:
                raise ValueError("cours nul ou négatif")
            out[lit_date(r[0])] = c
        except ValueError as e:
            raise Refus(f"cours, ligne {n} : {e}") from None
    if not out:
        raise Refus("cours : fichier vide")
    return out


def cours_du(cours, jour, delai=7):
    for k in range(delai + 1):
        d = jour - timedelta(days=k)
        if d in cours:
            return cours[d], d
    raise Refus(f"aucun cours au {jour:%d/%m/%Y} ni dans les {delai} jours d'avant : compléter le fichier des cours")


def operations(chemin, cloture, dev):
    d = dev.lower()   # « Montant USD » ou « Solde en USD » valent « Montant » et « Solde »
    colonnes = {c: "|".join(y for t in titres.split("|") for y in (t, f"{t} {d}", f"{t} en {d}")) for c, titres in COLONNES.items()}
    _, pos, lignes = lire(chemin, colonnes, ["date"])
    if "montant" not in pos and not {"debit", "credit"} <= set(pos):
        raise Refus("relevé : une colonne Montant, ou deux colonnes Débit et Crédit, sont attendues")
    ops, err, hors, autres, sorties = [], [], 0, {}, []
    for _, r in lignes:
        try:
            sorties.append(lit_nombre(r[pos["debit"]]))
        except (KeyError, IndexError, ValueError):
            pass
    # Une colonne Débit toute en négatif est une convention ; mêlée de positifs, le négatif est une annulation
    signe = -1 if min(sorties, default=ZERO) < 0 and max(sorties, default=ZERO) <= 0 else 1
    for n, r in lignes:
        v = {c: (r[i] if i < len(r) else None) for c, i in pos.items()}

        x = str(v.get("devise") or "").strip().upper()
        if x and x != dev:
            autres[x] = autres.get(x, 0) + 1
            continue

        def nb(c, v=v):
            return None if v.get(c) in (None, "") or not str(v[c]).strip() else lit_nombre(v[c])
        try:
            m = nb("montant")
            if m is None:
                m = (nb("credit") or ZERO) - signe * (nb("debit") or ZERO)
            if m is None or m == 0:
                if re.search(r"solde|report|balance", norme(v.get("libelle"))):
                    continue
                raise ValueError("montant absent")
            if m != cent(m):
                raise ValueError(f"plus de deux décimales ({m})")
            o = {"ligne": n, "date": lit_date(v["date"]), "libelle": " ".join(str(v.get("libelle") or "").split()), "montant": m, "solde": nb("solde"), "euros": nb("euros"), "facture": nb("facture"),
                 "compte": re.sub(r"\.0$", "", str(v.get("compte") or "").strip()), "piece": str(v.get("piece") or "").strip()}
            for c in ("euros", "facture"):
                if o[c] is not None:
                    o[c] = abs(o[c]) * (1 if m > 0 else -1)
        except ValueError as e:
            err.append(f"ligne {n} : {e}")
            continue
        if o["date"] > cloture:
            hors += 1
            continue
        ops.append(o)
    if autres:
        raise Refus(f"le relevé mélange plusieurs devises : {', '.join(f'{n} ligne(s) en {x}' for x, n in autres.items())}. Garder seulement les lignes en {dev}, puis relancer pour chaque compte")
    if err:
        raise Refus(f"{len(err)} ligne(s) du relevé à corriger\n  - " + "\n  - ".join(err[:30]))
    if len(ops) > 1 and ops[0]["date"] > ops[-1]["date"]:
        ops.reverse()   # relevé du plus récent au plus ancien
    return ops, hors


def traiter(a):
    dev = a.devise.upper()
    if not re.fullmatch(r"[A-Z]{3}", dev) or dev == "EUR":
        raise Refus("devise : un code de trois lettres est attendu, par exemple USD, GBP ou CHF")
    comptes = {"--compte-banque": a.compte_banque, "--compte-attente": a.compte_attente, "--compte-perte": a.compte_perte, "--compte-gain": a.compte_gain}
    for k, c in comptes.items():
        if not re.fullmatch(r"\d{3,12}", c):
            raise Refus(f"{k} : numéro de compte attendu ({c})")
    cloture, points = lit_date(a.cloture), []
    cours = lire_cours(a.cours, dev)
    ops, hors = operations(a.releve, cloture, dev)
    depart, depart_eur = lit_nombre(a.solde_depart), lit_nombre(a.solde_depart_euros)
    solde = depart
    for o in ops:
        solde += o["montant"]
        if o["solde"] is not None and o["solde"] != solde:
            raise Refus(f"relevé, ligne {o['ligne']} : le solde calculé est {fr(solde)} {dev}, le relevé affiche {fr(o['solde'])}. Une opération manque avant cette ligne, ou l'ordre est faux")
    if a.solde_final is not None:
        if lit_nombre(a.solde_final) != solde:
            raise Refus(f"relevé incomplet : {fr(depart)} au départ et les opérations donnent {fr(solde)} {dev}, pas {fr(lit_nombre(a.solde_final))}")
    elif not any(o["solde"] is not None for o in ops):
        points.append("Solde final non fourni : la totalité du relevé n'est pas contrôlée.")
    ecr, livre, reprises, change = [], depart_eur, [], ZERO
    for o in ops:
        o["cours"], o["jour"] = cours_du(cours, o["date"])
        o["calcule"] = cent(o["montant"] / o["cours"])
        o["eur"] = cent(o["euros"]) if o["euros"] is not None else o["calcule"]
        if o["euros"] is not None:
            ecart = abs(o["eur"] - o["calcule"])
            if ecart > abs(o["calcule"]) * Decimal("0.05"):
                points.append(f"Ligne {o['ligne']}, {o['libelle'][:40]} : {fr(o['eur'])} € reçus ou payés, contre {fr(o['calcule'])} € au cours du jour. Écart de plus de 5 %, à vérifier.")
        elif o["jour"] != o["date"]:
            reprises.append(o)
        livre += o["eur"]
        contre = o["compte"] or a.compte_attente
        lignes = [(a.compte_banque, o["eur"], o["montant"])]
        if o["facture"] is not None:
            d = cent(o["eur"] - cent(o["facture"]))   # positif : gain
            lignes += [(contre, -cent(o["facture"]), -o["montant"]), (a.compte_gain_commercial if d > 0 else a.compte_perte_commercial, -d, None)]
            change += d
        else:
            lignes.append((contre, -o["eur"], -o["montant"]))
        ecr.append((o["date"], o["piece"] or f"{dev}-{o['date']:%Y%m%d}-{o['ligne']}", o["libelle"] or f"Opération {dev}", [x for x in lignes if x[1]]))
    cc, cj = cours_du(cours, cloture)
    valeur = cent(solde / cc)
    ecart = valeur - livre
    if ecart:
        ecr.append((cloture, f"CHANGE-{cloture:%Y%m%d}", f"Écart de change sur le compte {dev}", [(a.compte_banque, ecart, None), (a.compte_gain if ecart > 0 else a.compte_perte, -ecart, None)]))
    if reprises:
        points.append(f"{len(reprises)} opération(s) un jour sans cours (week-end ou jour férié) : dernier cours publié avant, indiqué dans le tableau.")
    if cj != cloture:
        points.append(f"Pas de cours au {cloture:%d/%m/%Y} : celui du {cj:%d/%m/%Y} est retenu pour la clôture.")
    sans = sum(not o["compte"] for o in ops)
    if sans:
        points.append(f"{sans} opération(s) sans compte de contrepartie : passées en {a.compte_attente}, à affecter.")
    if hors:
        points.append(f"{hors} opération(s) après la clôture, laissée(s) de côté.")
    vir = [o for o in ops if o["euros"] is None and re.search(r"\bvir|change|conversion|exchange|transfer", norme(o["libelle"])) and o["montant"] < 0]
    if vir:
        points.append(f"{len(vir)} sortie(s) qui ressemblent à un virement vers un compte en euros : indiquer les euros réellement reçus dans une colonne « Montant en euros ».")
    if solde < 0:
        points.append("Le compte est à découvert à la clôture.")
    if abs(ecart) > abs(valeur) * Decimal("0.1") and abs(ecart) > 100:
        points.append("L'écart de change dépasse 10 % du solde : vérifier le solde de départ en euros et le sens des cours.")
    syn = [(f"Compte en {dev} au {cloture:%d/%m/%Y}", None), (f"Solde de départ en {dev}", depart), (f"Entrées en {dev}", sum((o["montant"] for o in ops if o["montant"] > 0), ZERO)), (f"Sorties en {dev}", sum((o["montant"] for o in ops if o["montant"] < 0), ZERO)), (f"Solde final en {dev}", solde),
           ("En euros", None), ("Solde de départ en comptabilité", depart_eur), ("Opérations converties", livre - depart_eur), ("Solde en comptabilité avant clôture", livre), (f"Valeur au cours de clôture, {fr(cc, 4)}", valeur),
           ("Gain de change à la clôture" if ecart >= 0 else "Perte de change à la clôture", ecart)]
    if any(o["facture"] is not None for o in ops):
        syn.append(("Écarts de change sur factures réglées", change))
    sortie = Path(a.sortie)
    sortie.mkdir(parents=True, exist_ok=True)
    nom = f"{dev.lower()}-{cloture:%Y%m%d}"
    ecrit_txt(ecr, a, dev, sortie / f"ecritures-{nom}.txt")
    ecrit_xlsx(syn, points, ops, ecr, dev, sortie / f"compte-{nom}.xlsx")
    for k, v in syn:
        print(f"\n{k}" if v is None else f"  {k} : {fr(v)}")
    print(f"\nÀ vérifier ({len(points)})")
    print("\n".join(f"  - {x}" for x in points) or "  Rien.")
    print(f"\nFichiers : {sortie / f'ecritures-{nom}.txt'} et {sortie / f'compte-{nom}.xlsx'}")


def ecrit_txt(ecr, a, dev, chemin):
    noms = {a.compte_banque: f"Banque {dev}", a.compte_attente: "Compte d'attente", a.compte_perte: "Pertes de change", a.compte_gain: "Gains de change", a.compte_perte_commercial: "Pertes de change commerciales", a.compte_gain_commercial: "Gains de change commerciaux"}

    def m(d):
        return f"{d:.2f}".replace(".", ",")
    out = ["\t".join(CHAMPS)]
    for n, (jour, piece, lib, lignes) in enumerate(ecr, 1):
        if sum(x[1] for x in lignes):
            raise AssertionError(f"écriture {n} déséquilibrée")
        for c, v, d in lignes:
            j = f"{jour:%Y%m%d}"
            r = [a.journal, f"Banque {dev}", n, j, c, noms.get(c, c), "", "", piece, j, lib, m(max(v, ZERO)), m(max(-v, ZERO)), "", "", "", m(d) if d is not None else "", dev if d is not None else ""]
            out.append("\t".join(" ".join(str(x).split()) for x in r))
    Path(chemin).write_text("\r\n".join(out) + "\r\n", encoding="utf-8")


def ecrit_xlsx(syn, points, ops, ecr, dev, chemin):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    wb = Workbook()
    s = wb.active
    s.title, s.sheet_view.showGridLines = "Synthèse", False
    s.column_dimensions["A"].width, s.column_dimensions["B"].width = 58, 20
    for k, v in syn + [(f"Points à vérifier ({len(points)})", None)]:
        s.append([k, None if v is None else float(v)])
        c = s.cell(s.max_row, 1)
        s.cell(s.max_row, 2).number_format = "#,##0.00"
        if v is None:
            s.row_dimensions[s.max_row].height = 26
            c.font, c.alignment = Font(name="Calibri", bold=True, size=13, color="A34E00" if k.startswith("Points") else "1F3A5F"), Alignment(vertical="bottom")
    for x in points or ["Aucun."]:
        s.append([x])
        s.merge_cells(start_row=s.max_row, start_column=1, end_row=s.max_row, end_column=2)
        s.cell(s.max_row, 1).alignment = Alignment(wrap_text=True, vertical="top")
        s.row_dimensions[s.max_row].height = 15 * (1 + len(x) // 92)
    feuille_excel(wb, "Conversion", ["Ligne", "Date", "Libellé", f"Montant {dev}", "Cours", "Date du cours", "Montant en euros", "Origine", "Compte"],
                  [[o["ligne"], o["date"], o["libelle"], o["montant"], o["cours"], o["jour"], o["eur"], "montant réel" if o["euros"] is not None else "cours du jour", o["compte"] or None] for o in ops], [8, 12, 46, 14, 11, 13, 16, 14, 13], {5: "0.0000"})
    feuille_excel(wb, "Écritures", ["N°", "Date", "Compte", "Libellé", "Pièce", "Débit", "Crédit", f"Montant {dev}"],
                  [[n, e[0], c, e[2], e[1], max(v, ZERO), max(-v, ZERO), d] for n, e in enumerate(ecr, 1) for c, v, d in e[3]], [7, 12, 13, 46, 22, 13, 13, 14])
    wb.save(chemin)


def soldes(argv):
    """Un montant négatif (--solde-depart -500,00) serait pris pour une option : on le colle à la sienne."""
    out = []
    for x in argv:
        if out and re.fullmatch(r"--(solde|credit)[a-z-]*", out[-1]) and re.match(r"-\s?[\d.,]", x):
            out[-1] += "=" + x
        else:
            out.append(x)
    return out


def main():
    p = argparse.ArgumentParser(description="Convertit un compte bancaire en devises et prépare ses écritures.")
    p.add_argument("releve", help="CSV ou Excel : date, libellé, montant en devise ; et si possible solde, montant en euros, compte")
    p.add_argument("--devise", required=True)
    p.add_argument("--cours", required=True, help="fichier des cours, en unités de devise pour 1 euro")
    p.add_argument("--solde-depart", required=True, help="solde de départ en devise")
    p.add_argument("--solde-depart-euros", required=True, help="solde de départ en euros, dans la comptabilité")
    p.add_argument("--solde-final", help="solde final en devise, sur le relevé")
    p.add_argument("--cloture", required=True, help="JJ/MM/AAAA")
    p.add_argument("--compte-banque", required=True)
    p.add_argument("--compte-attente", default="47100000")
    p.add_argument("--compte-perte", default="66600000")
    p.add_argument("--compte-gain", default="76600000")
    p.add_argument("--compte-perte-commercial", default="65600000")
    p.add_argument("--compte-gain-commercial", default="75600000")
    p.add_argument("--journal", default="BQD")
    p.add_argument("-o", "--sortie", default="sortie")
    a = p.parse_args(soldes(sys.argv[1:]))
    try:
        traiter(a)
    except (Refus, ValueError) as e:
        print(f"Aucun fichier créé : {e}.")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

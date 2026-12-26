#!/usr/bin/env python3
"""Prépare un remboursement de crédit de TVA à partir du FEC : crédit en comptabilité, factures, points fragiles.

Usage : python dossier_tva.py 123456789FEC20251231.txt [--debut JJ/MM/AAAA] [--fin JJ/MM/AAAA] [--credit 4250] [-o dossier.xlsx]
Code de sortie : 0 classeur créé, 2 refusé (rien n'est écrit).
"""
import argparse
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime

from analyse import Analyse
from lecture_fec import FecIllisible, euros, jour, lire, lire_montant, piece_conventionnelle, pluriel

# Comptes 445 qui ne font pas partie du crédit : remboursement demandé, TVA en attente, factures à recevoir ou à établir
HORS_CREDIT = ("44582", "44583", "44584", "44586", "44587", "44588")
TAUX = (20, 10, 8.5, 5.5, 2.1)
FRAGILES = [
    (r"carburant|essence|gazole|gasoil|super ?95|sp ?95", "Carburant : TVA déductible en partie seulement pour une voiture de tourisme"),
    (r"voiture|vehicule de tourisme|v ?p ?neuf|peugeot|renault|citroen|dacia|volkswagen|toyota|tesla", "Véhicule : TVA non déductible s'il s'agit d'une voiture de tourisme (achat, location, entretien)"),
    (r"hotel|hebergement|airbnb|booking|ibis|novotel|b&b", "Logement : TVA non déductible s'il s'agit du dirigeant ou d'un salarié"),
    (r"cadeau", "Cadeau : TVA déductible sous un plafond par bénéficiaire et par an"),
    (r"sncf|train|taxi|uber|air france|billet d.?avion|transport de personnes", "Transport de personnes : TVA non déductible"),
]


def norme(t):
    return " ".join(unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower().split())


def blocs(x):
    """Écritures, découpées par date et par pièce quand un même numéro regroupe plusieurs factures."""
    for l in x.ecritures.values():
        par, reste = defaultdict(list), []
        for o in l:
            par[(o.date, o.piece)].append(o)
        if len(par) == 1:
            yield l
            continue
        for p in par.values():
            if sum(o.solde for o in p) == 0 and any(o.solde for o in p):
                yield p
            else:
                reste.append(p)
        if sum(map(len, reste)) > 40:   # numéro d'écriture sans signification : la pièce fait foi
            yield from reste
        elif reste:
            yield [o for p in reste for o in p]


def paiements(x):
    """Pour chaque tiers et chaque lettrage : règlements par la banque ou la caisse, [(date, montant)]."""
    out = {}
    for l in blocs(x):
        if l[0].nature == "an" or not any(o.compte[:2] in ("51", "53") for o in l):
            continue
        for o in l:
            if o.let and o.debit and o.compte[:2] == "40" and o.date:
                out.setdefault((o.tiers, o.let), []).append((o.date, o.debit))
    return out if any(o.let for o in x.lignes if o.compte[:2] == "40") else None


def facture(l, payes, fin):
    """Décrit la facture portée par une écriture qui contient de la TVA déductible."""
    tva = sum(o.solde for o in l if o.compte.startswith("4456") and not o.compte.startswith("44567"))
    # TVA due sur un achat : 4452, ou 4457 pour la sous-traitance du bâtiment et les importations
    due = -sum(o.solde for o in l if o.compte.startswith(("4452",) if any(y.compte[:2] == "70" for y in l) else ("4452", "4457")))
    base = [o for o in l if o.compte[:1] in "26" and o.compte[:2] not in ("28", "29", "68", "69")]
    tiers = max((o for o in l if o.compte[:2] == "40"), key=lambda o: abs(o.solde), default=None)
    autre = max((o for o in l if o.compte[:2] in ("51", "53", "42", "45", "46", "47", "58")), key=lambda o: abs(o.solde), default=None)
    ref = tiers or autre or l[0]
    ht = sum(o.solde for o in base)
    princ = max(base, key=lambda o: abs(o.solde), default=None)
    regle = (payes or {}).get((tiers.tiers, tiers.let), []) if tiers and tiers.let else []
    paye = max((d for d, _ in regle), default=None)
    part = sum(m for d, m in regle if d <= fin) / sum(m for _, m in regle) if regle else 0
    if not tiers and autre and autre.compte[:2] in ("51", "53"):
        paye = autre.date
    c = princ.compte if princ else ""
    nature = "Immobilisation" if c[:1] == "2" else "Service" if c[:2] in ("61", "62") or c[:3] in ("604", "605") else "Bien" if c else "Sans charge"
    return {"date": l[0].pdate or l[0].date, "compta": l[0].date, "journal": l[0].journal, "ligne": l[0].n, "nom": (tiers.alib or tiers.lib or tiers.clib) if tiers else ref.lib,
            "cle": tiers.tiers if tiers and tiers.aux else norme(ref.lib)[:18], "tiers": tiers, "piece": ref.piece or l[0].piece, "lib": ref.lib, "fnp": any(o.compte.startswith("408") for o in l) or bool(re.search(r"(?i)\bFNP\b|non parvenue", ref.lib + " " + ref.piece)), "ht": ht, "tva": tva, "due": due, "compte": c,
            "clib": princ.clib if princ else "", "nature": nature, "paye": paye, "part": part, "obs": []}


def classer(x, debut, fin, payes):
    """Rend (factures, autoliquidations, TVA reprise d'un compte d'attente)."""
    fac, auto, regul = [], [], []
    for l in blocs(x):
        o = l[0]
        if o.nature == "an" or not o.date or not debut <= o.date <= fin:
            continue
        c445 = {y.compte for y in l if y.compte.startswith("445")}
        if not any(c.startswith("4456") and not c.startswith("44567") for c in c445):
            continue
        reste = [y for y in l if not y.compte.startswith("445") and y.compte[:3] not in ("658", "758", "635", "791")]
        if any(c.startswith(("4455", "44567", "44581", "44583")) for c in c445) or (not reste and any(c.startswith("4457") for c in c445)):
            continue  # centralisation de la déclaration
        f = facture(l, payes, fin)
        if not f["tva"]:
            continue
        (auto if f["due"] else regul if not reste else fac).append(f)
    return fac, auto, regul


def examiner(fac, fin, debits):
    """Ajoute à chaque facture ses points fragiles."""
    vus, montants = {}, defaultdict(list)
    for f in fac:
        ref = norme(f["piece"])
        if f["fnp"]:
            f["obs"].append("Facture non parvenue : TVA déductible seulement une fois la facture reçue")
        elif not ref or piece_conventionnelle(f["piece"]):
            f["obs"].append("Numéro de facture absent")
        elif f["tva"] > 0:
            cle = (f["cle"], ref, f["tva"])
            if cle in vus:
                f["obs"].append(f"Même numéro et même TVA que la ligne {vus[cle]['ligne']} du FEC : déduite deux fois ?")
            vus.setdefault(cle, f)
        if f["tva"] > 0 and not f["obs"]:
            for g in montants[(f["cle"], f["ht"], f["tva"])]:
                if f["date"] and g["date"] and abs((f["date"] - g["date"]).days) <= 5:
                    f["obs"].append(f"Mêmes montants que la ligne {g['ligne']} du FEC à quelques jours près : doublon ?")
                    break
            montants[(f["cle"], f["ht"], f["tva"])].append(f)
        if f["nature"] == "Sans charge":
            f["obs"].append("TVA sans charge ni immobilisation dans l'écriture")
        elif f["ht"]:
            t = 100 * f["tva"] / f["ht"]
            if t < 0:
                f["obs"].append("TVA et montant hors taxes de sens contraire")
            elif t > 20 + max(0.3, 300 / abs(f["ht"])):
                f["obs"].append(f"TVA à {t:.1f} % du hors taxes".replace(".", ",") + " : au-dessus de 20 %, erreur ou TVA étrangère")
            elif min(abs(t - r) for r in TAUX) > max(0.3, 300 / abs(f["ht"])):
                f["taux"] = t
        texte = norme(f"{f['lib']} {f['nom']} {f['clib']}")
        for motif, dit in FRAGILES:
            if re.search(rf"\b(?:{motif})[sx]?\b", texte):
                f["obs"].append(dit)
                break
        if f["nature"] == "Service" and f["tva"] > 0 and not debits:
            if f["paye"] and f["paye"] > fin:
                f["reste"] = f["tva"] - round(f["tva"] * f["part"])
                f["obs"].append(f"Service payé en partie : {euros(f['reste'])} de TVA pour la part réglée après la période, jusqu'au {jour(f['paye'])}, sauf option du fournisseur pour les débits" if f["part"] else f"Service payé le {jour(f['paye'])}, après la période : TVA déductible au paiement, sauf option du fournisseur pour les débits")
            elif not f["paye"]:
                f["obs"].append("Service sans paiement retrouvé : TVA déductible au paiement, sauf option du fournisseur pour les débits")
        if f["date"] and f["compta"] and f["date"].year < f["compta"].year - 2:
            f["obs"].append(f"Facture du {jour(f['date'])} : délai de déduction dépassé")


def traiter(a):
    x = Analyse(lire(a.fec))

    def jj(t):
        try:
            return datetime.strptime(t, "%d/%m/%Y").date()
        except ValueError:
            raise FecIllisible(f"date « {t} » : écrire JJ/MM/AAAA") from None
    dates = [o.date for o in x.lignes if o.date]
    debut, fin = jj(a.debut) if a.debut else x.debut, jj(a.fin) if a.fin else min(x.cloture, max(dates))
    if debut > fin or fin < min(dates) or debut > max(dates):
        raise FecIllisible("aucune écriture dans la période demandée")
    if not x.cherche("4456"):
        raise FecIllisible("aucun compte de TVA déductible (4456) dans ce FEC : entreprise en franchise, exonérée, ou autre plan de comptes")
    avant = [o for o in x.lignes if o.compte.startswith("445") and o.nature != "solde" and o.date and o.date <= fin]
    credit = sum(o.solde for o in avant if not o.compte.startswith(HORS_CREDIT))
    ouverture = sum(o.solde for o in avant if not o.compte.startswith(HORS_CREDIT) and (o.date < debut or o.nature == "an"))
    demande = sum(o.solde for o in avant if o.compte.startswith("44583"))
    attente = {c: sum(o.solde for o in avant if o.compte.startswith(c)) for c in ("44586", "44587")}
    s567 = sum(o.solde for o in avant if o.compte.startswith("44567"))
    payes = paiements(x)
    fac, auto, regul = classer(x, debut, fin, payes)
    examiner(fac, fin, a.debits or payes is None)
    fac.sort(key=lambda f: -f["tva"])
    tva = sum(f["tva"] for f in fac)
    par = Counter()
    for f in fac:
        par[f["nature"]] += f["tva"]
    fragile = [f for f in fac if f["obs"]]
    collectee, taxes = 0, set()
    for l in blocs(x):
        v = {o.compte for o in l if o.compte[:2] == "70"}
        t = [o for o in l if o.compte.startswith(("4457", "44587"))]
        if v and t and not l[0].nature:
            taxes |= v
            collectee -= sum(o.solde for o in t if o.compte.startswith("4457") and o.date and debut <= o.date <= fin)
    ca = [o for o in x.lignes if o.compte[:2] == "70" and not o.nature and o.date and debut <= o.date <= fin]
    points = []
    voulu = None
    if a.credit:
        voulu, defaut = lire_montant(a.credit)
        if defaut == "illisible":
            raise FecIllisible(f"crédit illisible ({a.credit})")
        if abs(voulu - credit) >= 500:   # la déclaration s'arrondit à l'euro, ligne par ligne
            points.append(f"Crédit de la déclaration {euros(voulu)}, crédit en comptabilité {euros(credit)} : écart {euros(voulu - credit)} à expliquer avant de demander le remboursement.")
    else:
        points.append("Crédit de la dernière déclaration non fourni : relancer avec --credit pour le comparer à la comptabilité.")
    base = voulu if voulu is not None else credit
    if base <= 0:
        points.insert(0, f"Pas de crédit de TVA au {jour(fin)} en comptabilité : il y a {euros(-base)} à payer, ou la déclaration n'est pas encore comptabilisée.")
    elif base < 15000:
        points.insert(0, "Crédit sous 150 € : pas de remboursement, le reporter.")
    elif base < 76000:
        points.insert(0, "Crédit sous 760 € : pas de demande en cours d'année. Seule la demande de fin d'année est ouverte, à partir de 150 €.")
    if demande:
        points.append(f"Compte 44583 : {euros(demande)} de remboursement déjà demandé et non soldé. Vérifier qu'il n'est pas demandé une seconde fois.")
    for k, v in Counter(o.split(" : ")[0].split(", ")[0] if not o.startswith(("Même", "TVA à", "Service")) else "Doublon possible" if o.startswith("Même") else "TVA au-dessus de 20 %" if o.startswith("TVA à") else "Service non payé ou payé après la période" for f in fragile for o in f["obs"]).most_common():
        t = sum(f.get("reste", f["tva"]) if k.startswith("Service") else f["tva"] for f in fragile if any(o.startswith(k) or (k == "Doublon possible" and o.startswith("Même")) or (k.startswith("TVA au") and o.startswith("TVA à")) or (k.startswith("Service") and o.startswith("Service")) for o in f["obs"]))
        points.append(f"{k} : {pluriel(v, 'facture')}, {euros(t)} de TVA.")
    services = sum(f["tva"] for f in fac if f["nature"] == "Service")
    if payes is None and services and not a.debits:
        points.append(f"Fournisseurs non lettrés : les paiements ne peuvent pas être retrouvés. La TVA des services, {euros(services)}, se déduit au paiement, sauf option du fournisseur pour les débits.")
    if attente["44586"]:
        points.append(f"Compte 44586 : {euros(attente['44586'])} de TVA sur factures non parvenues. Elle n'est pas dans le crédit.")
    if auto and any(abs(f["tva"] - f["due"]) > 100 for f in auto):
        n = sum(abs(f["tva"] - f["due"]) > 100 for f in auto)
        points.append(f"Autoliquidation : {pluriel(n, 'écriture')} où la TVA due et la TVA déductible diffèrent.")
    sans = sum(o.credit - o.debit for o in ca if o.compte not in taxes)
    total_ca = sum(o.credit - o.debit for o in ca)
    if 0.01 * total_ca < sans <= total_ca:
        points.append(f"Comptes de vente sans aucune TVA : {euros(sans, False)} sur {euros(total_ca, False)}. Exportations et autoliquidation ouvrent droit à déduction ; des ventes exonérées le réduisent.")
    syn = [(f"Remboursement de TVA, période du {jour(debut)} au {jour(fin)}", None), ("Crédit de TVA en comptabilité à la fin", credit), ("dont compte 44567, crédit à reporter", s567)]
    if voulu is not None:
        syn += [("Crédit de la déclaration", voulu), ("Écart, dû aux arrondis de la déclaration" if 0 < abs(voulu - credit) < 500 else "Écart", voulu - credit)]
    syn += [("D'où vient le crédit", None), ("Crédit de TVA au début de la période", ouverture), ("TVA déduite sur factures", tva)]
    syn += [(f"dont {k.lower()}s" if k != "Sans charge" else "dont écritures sans charge", v) for k, v in par.most_common()]
    syn += [("TVA collectée sur les ventes", -collectee), ("Autres mouvements : paiements, remboursements, régularisations", credit - ouverture - tva + collectee),
            ("Factures", None), ("Nombre de factures avec TVA", len(fac)), ("dont à vérifier", len(fragile)), ("TVA des factures à vérifier", sum(f["tva"] for f in fragile)), ("TVA des dix plus grosses factures", sum(f["tva"] for f in fac[:10]))]
    ecrit(syn, points, fac, auto, regul, a.sortie, debut, fin)
    for k, v in syn:
        print(f"\n{k}" if v is None else f"  {k} : {v if k.startswith(('Nombre', 'dont à')) else euros(v)}")
    print("\nPlus grosses factures")
    for f in fac[:10]:
        print(f"  {jour(f['date'])}  {f['nom'][:32]:<32}  n° {f['piece'][:18]:<18}  TVA {euros(f['tva'])}" + (f"  [{f['obs'][0].split(' : ')[0]}]" if f["obs"] else ""))
    print(f"\nÀ vérifier ({len(points)})")
    print("\n".join(f"  - {p}" for p in points))
    print(f"\nFichier : {a.sortie}")


def ecrit(syn, points, fac, auto, regul, chemin, debut, fin):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb = Workbook()

    def sur(v):
        return "'" + v if isinstance(v, str) and v.startswith(("=", "+", "-", "@", "\t")) else v

    def feuille(titre, tetes, lignes, larg, total=()):
        f = wb.create_sheet(titre)
        f.append(tetes)
        for r in lignes:
            f.append([sur(c) for c in r])
        for j, l in enumerate(larg, 1):
            f.column_dimensions[get_column_letter(j)].width = l
        for c in f[1]:
            c.font, c.fill = Font(name="Calibri", bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3A5F")
            c.alignment = Alignment(wrap_text=True, vertical="center")
        for r in f.iter_rows(min_row=2):
            for c in r:
                if isinstance(c.value, float):
                    c.number_format = "#,##0.00"
                elif hasattr(c.value, "year"):
                    c.number_format = "DD/MM/YYYY"
                c.alignment = Alignment(wrap_text=isinstance(c.value, str) and len(c.value) > 40, vertical="top")
        f.auto_filter.ref = f.dimensions
        if total and lignes:
            n = f.max_row
            f.append(["Total"] + [None] * (len(tetes) - 1))
            for j in total:
                k = get_column_letter(j)
                f.cell(n + 1, j).value, f.cell(n + 1, j).number_format = f"=SUM({k}2:{k}{n})", "#,##0.00"
            for c in f[n + 1]:
                c.font = Font(name="Calibri", bold=True)
        f.freeze_panes = "A2"
        f.page_setup.orientation, f.page_setup.fitToHeight = "landscape", 0
        f.sheet_properties.pageSetUpPr.fitToPage = True
        f.print_title_rows = "1:1"
    s = wb.active
    s.title, s.sheet_view.showGridLines = "Synthèse", False
    s.column_dimensions["A"].width, s.column_dimensions["B"].width = 62, 18
    for k, v in syn + [(f"Points à vérifier ({len(points)})", None)]:
        nb = k.startswith(("Nombre", "dont à"))
        s.append([k, v if v is None or nb else v / 100])
        s.cell(s.max_row, 2).number_format = "0" if nb else "#,##0.00"
        if k.startswith("dont"):
            s.cell(s.max_row, 1).alignment = Alignment(indent=2)
        if v is None:
            s.row_dimensions[s.max_row].height = 26
            c = s.cell(s.max_row, 1)
            c.font, c.alignment = Font(name="Calibri", bold=True, size=13, color="A34E00" if k.startswith("Points") else "1F3A5F"), Alignment(vertical="bottom")
    for p in points or ["Aucun."]:
        s.append([sur(p)])
        n = s.max_row
        s.merge_cells(start_row=n, start_column=1, end_row=n, end_column=2)
        s.cell(n, 1).alignment = Alignment(wrap_text=True, vertical="top")
        s.row_dimensions[n].height = 15 * (1 + len(p) // 92)

    def lignes(l):
        return [[f["date"], f["nom"], f["piece"], f["ht"] / 100, f["tva"] / 100, (f["ht"] + f["tva"] - f["due"]) / 100, f["paye"], f["compte"], f["nature"], " ; ".join(f["obs"]) or (f"Plusieurs taux ou montant non soumis ({f['taux']:.1f} %)".replace(".", ",") if f.get("taux") else ""), f["journal"], f["ligne"]] for f in l]
    tetes, larg = ["Date", "Fournisseur", "N° de facture", "HT", "TVA", "TTC", "Payée le", "Compte", "Nature", "Observation", "Journal", "Ligne du FEC"], [12, 32, 18, 13, 12, 13, 12, 11, 15, 60, 9, 9]
    feuille("Factures", tetes, lignes(fac), larg, (4, 5, 6))
    feuille("À vérifier", tetes, lignes([f for f in fac if f["obs"]]), larg, (4, 5, 6))
    feuille("Relevé à joindre", ["Fournisseur", "Adresse (à compléter)", "Date de la facture", "Montant TTC", "TVA"], [[f["nom"], None, f["date"], (f["ht"] + f["tva"]) / 100, f["tva"] / 100] for f in fac], [36, 40, 14, 14, 13], (4, 5))
    if auto:
        feuille("Autoliquidation", tetes, lignes(auto), larg, (4, 5))
    if regul:
        feuille("TVA reprise d'attente", tetes, lignes(regul), larg, (5,))
    wb.save(chemin)


def main():
    p = argparse.ArgumentParser(description="Prépare le dossier d'un remboursement de crédit de TVA à partir du FEC.")
    p.add_argument("fec")
    p.add_argument("--debut", help="JJ/MM/AAAA, début de la période où le crédit s'est formé (début de l'exercice par défaut)")
    p.add_argument("--fin", help="JJ/MM/AAAA, fin de la période demandée")
    p.add_argument("--credit", help="crédit affiché sur la dernière déclaration")
    p.add_argument("--debits", action="store_true", help="ne pas signaler les services non payés")
    p.add_argument("-o", "--sortie", default="remboursement-tva.xlsx")
    a = p.parse_args()
    try:
        traiter(a)
    except FecIllisible as e:
        print(f"Aucun fichier créé : {e}.")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

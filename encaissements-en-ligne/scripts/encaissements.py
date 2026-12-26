#!/usr/bin/env python3
"""Transforme l'export d'une plateforme d'encaissement en écritures comptables, avec ses contrôles.

Usage : python encaissements.py EXPORT.csv --parametres parametres.json [--banque releve.csv] [-o sortie]
Écrit ecritures-….txt (18 colonnes du FEC, pour l'import) et controle-….xlsx (synthèse, écritures, opérations, virements).
Code de sortie : 0 fichiers créés, 2 refusé (rien n'est écrit, le message dit quoi corriger).
"""
import argparse
import json
import sys
from collections import OrderedDict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from lecture_export import ZERO, Refus, euros, lire, lit_date, lit_montant, norme, paires, soldes, tableau

CHAMPS = ["JournalCode", "JournalLib", "EcritureNum", "EcritureDate", "CompteNum", "CompteLib", "CompAuxNum", "CompAuxLib", "PieceRef",
          "PieceDate", "EcritureLib", "Debit", "Credit", "EcritureLet", "DateLet", "ValidDate", "Montantdevise", "Idevise"]
MODELE = {
    "journal": "STR", "journal_libelle": "Stripe", "compte_attente": "51180000",
    "ventes": {"mode": "client", "compte": "41100000"},
    "commissions": {"compte": "62780000", "tva": "autoliquidation", "taux": 20, "compte_tva_due": "44520000", "compte_tva_deductible": "44566000"},
    "compte_litiges": "46700000", "virements": "banque",
}
DELAI_BANQUE = 10


def cent(d):
    return Decimal(d).quantize(Decimal("0.01"), ROUND_HALF_UP)


def lire_parametres(chemin):
    try:
        p = json.loads(Path(chemin).read_text(encoding="utf-8"), parse_float=Decimal)
    except FileNotFoundError:
        raise Refus(f"paramètres introuvables : {chemin}. Modèle à remplir : --modele") from None
    except (ValueError, UnicodeDecodeError) as e:
        raise Refus(f"paramètres illisibles : {e}") from None
    err = []

    def compte(v, nom, debut):
        v = str(v or "")
        if not v[:1].isdigit() or not v.isalnum() or not v.startswith(debut):
            err.append(f"{nom} : un compte commençant par {' ou '.join(debut)} est attendu ({v or 'absent'})")

    def taux(v, nom):
        try:
            if not 0 <= Decimal(str(v)) <= 30:
                raise ValueError
        except Exception:
            err.append(f"{nom} : taux de TVA attendu, par exemple 20 ({v})")
    for c in ("journal", "journal_libelle"):
        if not str(p.get(c) or "").strip():
            err.append(f"{c} absent")
    compte(p.get("compte_attente"), "compte_attente", ("511", "517", "467", "58"))
    v, c = p.get("ventes") or {}, p.get("commissions") or {}
    if v.get("mode") == "client":
        compte(v.get("compte"), "ventes.compte", ("411", "419", "467", "471", "58"))
    elif v.get("mode") == "vente":
        compte(v.get("compte"), "ventes.compte", ("70", "75"))
        taux(v.get("tva"), "ventes.tva")
        if v.get("tva"):
            compte(v.get("compte_tva"), "ventes.compte_tva", ("4457", "4458"))
    else:
        err.append("ventes.mode : « client » si les ventes sont déjà facturées en comptabilité, « vente » sinon")
    compte(c.get("compte"), "commissions.compte", ("62", "61", "65"))
    if c.get("tva") == "autoliquidation":
        taux(c.get("taux"), "commissions.taux")
        compte(c.get("compte_tva_due"), "commissions.compte_tva_due", ("4452", "4457"))
        compte(c.get("compte_tva_deductible"), "commissions.compte_tva_deductible", ("4456",))
    elif c.get("tva") == "facturee":
        compte(c.get("compte_tva_deductible"), "commissions.compte_tva_deductible", ("4456",))
        try:
            c["montant_tva"] = lit_montant(c.get("montant_tva"))
            if c["montant_tva"] <= 0:
                raise ValueError
        except ValueError:
            err.append("commissions.montant_tva : recopier la TVA de la facture de la plateforme")
    elif c.get("tva") != "aucune":
        err.append("commissions.tva : « aucune », « autoliquidation » ou « facturee », d'après la facture de la plateforme")
    if p.get("virements", "banque") == "ecrire":
        compte(p.get("compte_banque"), "compte_banque", ("512",))
    elif p.get("virements", "banque") != "banque":
        err.append("virements : « banque » si le journal de banque les contient déjà, « ecrire » sinon")
    if p.get("compte_litiges"):
        compte(p["compte_litiges"], "compte_litiges", ("46", "47", "41", "65"))
    if err:
        raise Refus("paramètres à corriger\n  - " + "\n  - ".join(err))
    return p


def virements(ops):
    """Virements de la plateforme vers la banque : lignes de l'export, ou regroupement des ventes par versement."""
    out = OrderedDict()
    lignes = [o for o in ops if o["genre"] == "virement"]
    for o in lignes or [o for o in ops if o["virement"]]:
        cle = o["virement"] or o["id"] or o["ligne"]
        g = out.setdefault(cle, {"id": str(o["virement"] or o["id"]), "date": o["date"] if lignes else o["date_virement"] or o["date"], "arrivee": o["date_virement"] or o["date"], "montant": ZERO, "deduit": not lignes})
        g["montant"] += -o["net"] if lignes else o["net"]
    return [g for g in out.values() if g["montant"]]


def lire_banque(chemin):
    lignes = tableau(chemin)
    if not lignes:
        raise Refus("relevé de banque vide")
    t = [norme(c) for c in lignes[0]]

    def pos(*noms):
        return next((t.index(n) for n in noms if n in t), None)
    d, m, c, b, l = pos("date", "date operation", "date d operation"), pos("montant"), pos("credit"), pos("debit"), pos("libelle", "libelle operation", "description")
    if d is None or (m is None and c is None):
        raise Refus("relevé de banque : colonnes Date et Montant (ou Débit et Crédit) attendues")
    out, sorties = [], []
    for r in lignes[1:]:
        try:
            sorties.append(lit_montant(r[b]) if b is not None else ZERO)
        except (ValueError, IndexError):
            pass
    # Une colonne Débit toute en négatif est une convention ; mêlée de positifs, le négatif est une annulation
    signe = -1 if min(sorties, default=ZERO) < 0 and max(sorties, default=ZERO) <= 0 else 1
    for n, r in enumerate(lignes[1:], 2):
        if not any(str(x or "").strip() for x in r):
            continue
        try:
            val = lit_montant(r[m]) if m is not None else lit_montant(r[c]) - (signe * lit_montant(r[b]) if b is not None else ZERO)
            out.append({"ligne": n, "date": lit_date(r[d]), "montant": val, "libelle": str(r[l] or "") if l is not None else "", "pris": False})
        except (ValueError, IndexError) as e:
            raise Refus(f"relevé de banque, ligne {n} : {e}") from None
    if not out:
        raise Refus("relevé de banque vide")
    return out


def rapprocher(virs, banque, plateforme):
    """Complète chaque virement : statut, date et montant en banque. Rend les crédits de la plateforme restés seuls."""
    fin, nom = max(b["date"] for b in banque), norme(plateforme)
    for v in virs:
        proches = [b for b in banque if not b["pris"] and -1 <= (b["date"] - v["arrivee"]).days <= DELAI_BANQUE]
        exact = [b for b in proches if b["montant"] == v["montant"]]
        if exact:
            b = min(exact, key=lambda x: (nom not in norme(x["libelle"]), x["date"], x["ligne"]))
            v["autre"] = "" if plateforme == "Autre" or nom in norme(b["libelle"]) else b["libelle"]
            b["pris"], v["statut"], v["banque"], v["recu"] = True, "reçu", b["date"], b["montant"]
    for v in (x for x in virs if "statut" not in x):
        proches = [b for b in banque if not b["pris"] and b["montant"] > 0 and -1 <= (b["date"] - v["arrivee"]).days <= DELAI_BANQUE and nom in norme(b["libelle"])]
        if proches:
            b = min(proches, key=lambda x: abs(x["montant"] - v["montant"]))
            b["pris"], v["statut"], v["banque"], v["recu"] = True, "montant différent", b["date"], b["montant"]
        else:
            v["statut"] = "en route" if (fin - v["arrivee"]).days < DELAI_BANQUE else "introuvable"
    debut = min((v["date"] for v in virs), default=fin)
    return [b for b in banque if not b["pris"] and b["montant"] > 0 and b["date"] >= debut and plateforme != "Autre" and norme(plateforme) in norme(b["libelle"])]


def ecritures(ops, virs, p, arrete):
    """Liste d'écritures : {date, piece, libelle, lignes: [(compte, montant signé, débit positif)]}."""
    att, ven, com, out = p["compte_attente"], p["ventes"], p["commissions"], []
    nom = p["journal_libelle"]

    def ajoute(jour, libelle, piece, lignes):
        lignes = [(c, m) for c, m in lignes if m]
        if lignes:
            out.append({"date": jour, "libelle": libelle, "piece": piece, "lignes": lignes})
    groupes = OrderedDict()
    for o in ops:
        if o["genre"] in ("vente", "remboursement"):
            # Un client se lettre facture par facture ; des ventes directes se regroupent par jour
            groupes.setdefault((o["date"], o["genre"], o["ligne"] if ven["mode"] == "client" else 0), []).append(o)
        elif o["genre"] == "litige":
            if not p.get("compte_litiges"):
                raise Refus("l'export contient des litiges ou des retenues : indiquer compte_litiges dans les paramètres")
            ajoute(o["date"], f"{nom} litige ou retenue {o['libelle'] or o['id']}", o["id"], [(att, o["brut"]), (p["compte_litiges"], -o["brut"])])
    for (jour, genre, _), l in groupes.items():
        brut = sum(o["brut"] for o in l)
        lignes = [(att, brut)]
        if ven["mode"] == "client":
            lignes.append((ven["compte"], -brut))
        else:
            ht = cent(brut / (1 + Decimal(str(ven["tva"])) / 100))
            lignes += [(ven["compte"], -ht), (ven.get("compte_tva"), ht - brut)]
        seul = l[0] if len(l) == 1 else None
        quoi = {"vente": "encaissement" if ven["mode"] == "client" else "ventes", "remboursement": "remboursement"}[genre]
        lib = f"{nom} {quoi} " + (" ".join(x for x in (seul["client"], seul["libelle"]) if x) or seul["id"] if seul else f"{len(l)} opérations")
        ajoute(jour, lib, (seul["piece"] or seul["id"]) if seul else f"{norme(nom).upper().replace(' ', '')}-{jour:%Y%m%d}", lignes)
    mois = OrderedDict()
    for o in ops:
        f = o["frais"] - (o["brut"] if o["genre"] == "commission" else ZERO)
        if f:
            mois.setdefault((o["date"].year, o["date"].month), []).append((o["date"], f))
    total = ZERO
    for (a, m), l in mois.items():
        fin = min(date(a + m // 12, m % 12 + 1, 1) - timedelta(days=1), arrete)
        f = sum(x for _, x in l)
        total += f
        lignes = [(com["compte"], f), (att, -f)]
        if com["tva"] == "autoliquidation":
            t = cent(f * Decimal(str(com["taux"])) / 100)
            lignes += [(com["compte_tva_deductible"], t), (com["compte_tva_due"], -t)]
        ajoute(fin, f"{nom} commissions {m:02d}/{a}", f"FRAIS-{a}{m:02d}", lignes)
    if com["tva"] == "facturee":
        if len(mois) != 1:
            raise Refus("la TVA facturée se saisit mois par mois : limiter la période à un seul mois avec --debut et --fin")
        if com["montant_tva"] >= total:
            raise Refus(f"la TVA facturée ({euros(com['montant_tva'])}) dépasse les commissions ({euros(total)})")
        out[-1]["lignes"] = [(com["compte"], total - com["montant_tva"]), (com["compte_tva_deductible"], com["montant_tva"]), (att, -total)]
    if p.get("virements") == "ecrire":
        for v in virs:
            ajoute(v["arrivee"], f"{nom} virement vers la banque", v["id"], [(p["compte_banque"], v["montant"]), (att, -v["montant"])])
    out.sort(key=lambda e: e["date"])
    for n, e in enumerate(out, 1):
        e["num"] = n
        if sum(m for _, m in e["lignes"]):
            raise AssertionError(f"écriture {n} déséquilibrée")
    return out


def ecrit_txt(ecr, p, chemin):
    def m(d):
        return f"{d:.2f}".replace(".", ",")
    noms = {p["compte_attente"]: f"{p['journal_libelle']} encaissements", p["commissions"]["compte"]: f"Commissions {p['journal_libelle']}", p["ventes"]["compte"]: "Clients" if p["ventes"]["mode"] == "client" else "Ventes",
            p["ventes"].get("compte_tva"): "TVA collectée", p["commissions"].get("compte_tva_due"): "TVA due intracommunautaire", p["commissions"].get("compte_tva_deductible"): "TVA déductible",
            p.get("compte_banque"): "Banque", p.get("compte_litiges"): "Litiges et retenues"}
    lignes = ["\t".join(CHAMPS)]
    for e in ecr:
        for c, v in e["lignes"]:
            j = f"{e['date']:%Y%m%d}"
            r = [p["journal"], p["journal_libelle"], str(e["num"]), j, c, noms.get(c) or c, "", "", e["piece"], j, e["libelle"], m(max(v, ZERO)), m(max(-v, ZERO)), "", "", "", "", ""]
            lignes.append("\t".join(" ".join(str(x).split()) for x in r))
    Path(chemin).write_text("\r\n".join(lignes) + "\r\n", encoding="utf-8")


def ecrit_xlsx(synthese, points, ecr, ops, virs, chemin):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb, bleu = Workbook(), PatternFill("solid", fgColor="1F3A5F")

    def sur(v):  # un texte venu de l'export ne doit pas devenir une formule
        return "'" + v if isinstance(v, str) and v.startswith(("=", "+", "-", "@")) else v

    def feuille(titre, tetes, lignes, larg):
        f = wb.create_sheet(titre)
        f.append(tetes)
        for r in lignes:
            f.append([sur(float(x) if isinstance(x, Decimal) else x) for x in r])
        for j, l in enumerate(larg, 1):
            f.column_dimensions[get_column_letter(j)].width = l
            f.cell(1, j).font, f.cell(1, j).fill = Font(name="Calibri", bold=True, color="FFFFFF"), bleu
        for r in f.iter_rows(min_row=2):
            for c in r:
                if isinstance(c.value, float):
                    c.number_format = "#,##0.00"
                elif hasattr(c.value, "year"):
                    c.number_format = "DD/MM/YYYY"
        f.freeze_panes = "A2"
        f.auto_filter.ref = f.dimensions
        return f
    s = wb.active
    s.title = "Synthèse"
    s.column_dimensions["A"].width, s.column_dimensions["B"].width = 58, 22
    for k, v in synthese:
        s.append([k, float(v) if isinstance(v, Decimal) else v])
        s.cell(s.max_row, 2).number_format = "#,##0.00"
        s.cell(s.max_row, 2).alignment = Alignment(horizontal="right")
        if v is None:
            s.row_dimensions[s.max_row].height = 26
            s.cell(s.max_row, 1).alignment = Alignment(vertical="bottom")
            s.cell(s.max_row, 1).font = Font(name="Calibri", bold=True, size=13, color="1F3A5F")
    s.append([])
    s.append([f"Points à vérifier ({len(points)})"])
    s.cell(s.max_row, 1).font = Font(name="Calibri", bold=True, size=13, color="A34E00")
    for x in points or ["Aucun."]:
        s.append([x])
        s.merge_cells(start_row=s.max_row, start_column=1, end_row=s.max_row, end_column=2)
        s.cell(s.max_row, 1).alignment = Alignment(wrap_text=True, vertical="top")
        s.row_dimensions[s.max_row].height = 15 * (1 + len(x) // 78)
    s.sheet_view.showGridLines = False
    feuille("Écritures", ["N°", "Date", "Compte", "Libellé", "Pièce", "Débit", "Crédit"],
            [[e["num"], e["date"], c, e["libelle"], e["piece"], max(m, ZERO), max(-m, ZERO)] for e in ecr for c, m in e["lignes"]], [7, 12, 14, 52, 24, 13, 13])
    feuille("Opérations", ["Ligne", "Date", "Type", "Référence", "Libellé", "Brut", "Frais", "Net"],
            [[o["ligne"], o["date"], o["genre"], o["id"], " ".join(x for x in (o["client"], o["libelle"]) if x), o["brut"], o["frais"], o["net"]] for o in ops], [7, 12, 15, 26, 46, 13, 11, 13])
    feuille("Virements", ["Référence", "Départ", "Arrivée prévue", "Montant", "Situation", "Date banque", "Reçu en banque"],
            [[v["id"], v["date"], v["arrivee"], v["montant"], v.get("statut", "non rapproché"), v.get("banque"), v.get("recu")] for v in virs], [28, 13, 15, 14, 20, 14, 16])
    wb.save(chemin)


def traiter(a):
    p = lire_parametres(a.parametres)
    ops, infos = lire(a.export, paires(a.colonnes, "--colonnes"), paires(a.types, "--types"))
    debut, fin = (lit_date(x) if x else None for x in (a.debut, a.fin))

    def dedans(x):
        return not (debut and x["date"] < debut) and not (fin and x["date"] > fin)
    tous = virements(ops)
    virs = [v for v in tous if dedans(v)]
    # La banque est mouvementée à l'arrivée, la plateforme au départ du virement
    ecrits = [v for v in tous if dedans({"date": v["arrivee"]})]
    hors = [o for o in ops if not dedans(o)]
    ops = [o for o in ops if o not in hors]
    if not ops:
        raise Refus("aucune opération dans la période demandée")
    points = []
    s = {g: sum((o["brut"] for o in ops if o["genre"] == g), ZERO) for g in ("vente", "remboursement", "litige", "commission")}
    frais = sum((o["frais"] for o in ops), ZERO) - s["commission"]
    verse = sum((v["montant"] for v in virs), ZERO)
    mouvement = s["vente"] + s["remboursement"] + s["litige"] - frais - verse
    depart, final = (lit_montant(x) if x else None for x in (a.solde_depart, a.solde_final))
    if depart is not None and final is not None and depart + mouvement != final:
        raise Refus(f"le solde ne tombe pas juste : {euros(depart)} au départ et {euros(mouvement)} de mouvements donnent {euros(depart + mouvement)}, pas {euros(final)}. L'export est incomplet ou la période ne correspond pas")
    if depart is None and final is None:
        points.append("Solde de la plateforme non contrôlé : relever son solde de début et de fin de période, puis relancer avec --solde-depart et --solde-final.")
    elif depart is None:
        depart = final - mouvement
        points.append(f"Solde de départ déduit du calcul ({euros(depart)}) : le confirmer sur la plateforme.")
    ecr = ecritures(ops, ecrits, p, fin or max(o["date"] for o in ops))
    if infos["retournes"]:
        points.append(f"{infos['retournes']} commission(s) ou litige(s) écrit(s) en positif dans l'export, compté(s) en sortie d'argent. À confirmer.")
    if infos["rembourses"] and not s["remboursement"]:
        points.append(f"{infos['rembourses']} vente(s) au statut « remboursé », sans ligne de remboursement dans l'export : le remboursement n'est pas comptabilisé.")
    if p.get("virements") == "ecrire" and [v["id"] for v in virs] != [v["id"] for v in ecrits]:
        points.append("Des virements sont à cheval sur deux périodes : ils sont écrits à leur date d'arrivée en banque.")
    if hors:
        points.append(f"{len(hors)} opération(s) hors de la période, laissée(s) de côté.")
    if infos["ecartees"]:
        points.append(f"{infos['ecartees']} paiement(s) échoué(s) ou annulé(s), non comptabilisé(s).")
    if s["remboursement"]:
        points.append(f"Remboursements, {euros(-s['remboursement'])} : retrouver ou établir l'avoir correspondant.")
    if s["litige"] or any(o["genre"] == "litige" for o in ops):
        points.append(f"Litiges et retenues, {euros(s['litige'])} : les suivre un par un en {p.get('compte_litiges')}, puis solder quand ils sont tranchés.")
    if p["ventes"]["mode"] == "vente" and p["ventes"]["tva"]:
        points.append(f"Toutes les ventes sont ventilées à {p['ventes']['tva']} % : confirmer qu'aucune ne relève d'un autre taux, d'un autre pays ou d'une exonération.")
    if frais:
        points.append({"aucune": "Commissions sans TVA : vérifier que la facture de la plateforme mentionne une exonération.",
                       "autoliquidation": "Commissions en autoliquidation : vérifier la mention sur la facture de la plateforme, et la déclaration de TVA.",
                       "facturee": "TVA des commissions reprise de la facture : la garder au dossier."}[p["commissions"]["tva"]])
    if not virs:
        points.append("Aucun virement dans cet export : prendre un export qui les contient, ou les rapprocher à la main.")
    recu = None
    if a.banque and virs:
        for b in rapprocher(virs, lire_banque(a.banque), infos["plateforme"]):
            points.append(f"Reçu en banque le {b['date']:%d/%m/%Y}, {euros(b['montant'])} (« {b['libelle'][:40]} »), sans virement correspondant dans l'export.")
        for v in virs:
            if v["statut"] == "montant différent":
                points.append(f"Virement du {v['date']:%d/%m/%Y} : {euros(v['montant'])} sur la plateforme, {euros(v['recu'])} en banque le {v['banque']:%d/%m/%Y}, écart {euros(v['recu'] - v['montant'])}. Ouvrir le relevé d'origine.")
            elif v["statut"] == "reçu" and v["autre"]:
                points.append(f"Virement du {v['date']:%d/%m/%Y}, {euros(v['montant'])} : rapproché d'un crédit nommé « {v['autre'][:40]} », sans le nom de la plateforme. À confirmer.")
            elif v["statut"] == "introuvable":
                points.append(f"Virement du {v['date']:%d/%m/%Y}, {euros(v['montant'])} : introuvable en banque dans les {DELAI_BANQUE} jours.")
            elif v["statut"] == "en route":
                points.append(f"Virement du {v['date']:%d/%m/%Y}, {euros(v['montant'])} : pas encore reçu à la fin du relevé.")
        limite = fin or max(o["date"] for o in ops)
        recu = sum((v["recu"] for v in virs if v.get("recu") is not None and v["banque"] <= limite), ZERO)
    elif virs:
        points.append("Virements non rapprochés de la banque : relancer avec --banque et le relevé de la période.")
    # Les écarts d'argent d'abord, les rappels ensuite
    points.sort(key=lambda x: not x.startswith(("Virement du", "Reçu en banque", "Litiges")))
    syn = [("Période", None), (f"Du {ops[0]['date']:%d/%m/%Y} au {ops[-1]['date']:%d/%m/%Y}, {infos['plateforme']}", f"{len(ops)} opérations"), ("Mouvements de la plateforme", None)]
    if depart is not None:
        syn.append(("Solde de départ", depart))
    syn += [("Ventes encaissées, montant brut", s["vente"]), ("Remboursements", s["remboursement"]), ("Litiges et retenues", s["litige"]), ("Commissions", -frais), ("Virements vers la banque", -verse)]
    syn.append(("Solde de fin sur la plateforme", depart + mouvement) if depart is not None else ("Variation du solde", mouvement))
    syn += [("Compte d'attente", None)]
    if p.get("virements") == "ecrire":
        syn.append((f"Mouvement du {p['compte_attente']} dans ces écritures", mouvement + verse - sum((v["montant"] for v in ecrits), ZERO)))
    else:
        syn.append((f"Mouvement du {p['compte_attente']} dans ces écritures, avant la banque", mouvement + verse))
    if recu is not None:
        syn += [("Virements reçus en banque sur la période", recu), ("Virements émis, non reçus ou d'un autre montant", verse - recu)]
        if depart is not None and p.get("virements") != "ecrire":
            syn.append((f"Solde attendu du {p['compte_attente']} en fin de période", depart + mouvement + verse - recu))
    sortie = Path(a.sortie)
    sortie.mkdir(parents=True, exist_ok=True)
    nom = f"{norme(p['journal_libelle']).replace(' ', '-')}-{ops[0]['date']:%Y%m%d}-{ops[-1]['date']:%Y%m%d}"
    ecrit_txt(ecr, p, sortie / f"ecritures-{nom}.txt")
    ecrit_xlsx(syn, points, ecr, ops, virs, sortie / f"controle-{nom}.xlsx")
    print(f"{infos['plateforme']} : {len(ops)} opérations, {len(ecr)} écritures équilibrées.")
    for k, v in syn[2:]:
        print(f"\n{k}" if v is None else f"  {k} : {euros(v) if isinstance(v, Decimal) else v}")
    if points:
        print(f"\nÀ vérifier ({len(points)})")
        print("\n".join(f"  - {x}" for x in points))
    print(f"\nFichiers : {sortie / f'ecritures-{nom}.txt'} et {sortie / f'controle-{nom}.xlsx'}")


def main():
    p = argparse.ArgumentParser(description="Crée les écritures d'une plateforme d'encaissement (Stripe, SumUp, GoCardless…).")
    p.add_argument("export", nargs="?")
    p.add_argument("--parametres", help="fichier JSON des comptes et de la TVA")
    p.add_argument("--modele", action="store_true", help="affiche un modèle de paramètres à remplir")
    p.add_argument("--banque", help="relevé de banque (CSV ou Excel) pour retrouver les virements")
    p.add_argument("--debut", help="JJ/MM/AAAA")
    p.add_argument("--fin", help="JJ/MM/AAAA")
    p.add_argument("--solde-depart", help="solde de la plateforme au début de la période")
    p.add_argument("--solde-final", help="solde de la plateforme à la fin de la période")
    p.add_argument("--colonnes", help="champ=titre, séparés par des virgules, si l'export n'est pas reconnu")
    p.add_argument("--types", help="type de l'export=vente|remboursement|litige|commission|virement|ignorer")
    p.add_argument("-o", "--sortie", default="sortie")
    a = p.parse_args(soldes(sys.argv[1:]))
    if a.modele:
        print(json.dumps(MODELE, ensure_ascii=False, indent=1))
        return
    if not a.export or not a.parametres:
        p.error("indiquer l'export et --parametres (ou --modele)")
    try:
        traiter(a)
    except (Refus, ValueError) as e:
        print(f"Aucun fichier créé : {e}.")
        sys.exit(2)


if __name__ == "__main__":
    main()

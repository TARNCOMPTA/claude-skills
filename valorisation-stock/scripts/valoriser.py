#!/usr/bin/env python3
"""Valorise un stock au coût moyen pondéré et au premier entré, premier sorti, à partir des mouvements.

Usage : python valoriser.py MOUVEMENTS [--inventaire INVENTAIRE] [--debut JJ/MM/AAAA] [--fin JJ/MM/AAAA] [--methode cump|cump-periode|peps] [-o stock.xlsx]
Code de sortie : 0 classeur créé, 2 refusé (rien n'est écrit).
"""
import argparse
import re
import sys
from collections import OrderedDict
from decimal import ROUND_HALF_UP, Decimal

from tableau import ZERO, Refus, feuille_excel, fr, lire, lit_date, lit_nombre, norme, quantite, sur

COLONNES = {
    "article": "article|code article|reference|ref|code|produit|designation|libelle article", "designation": "nom|description|libelle",
    "date": "date|date mouvement|date du mouvement", "type": "type|mouvement|sens|nature|type de mouvement",
    "quantite": "quantite|qte|qty|quantites", "cout": "cout unitaire|cout|prix unitaire|pu|pu ht|prix unitaire ht|prix d achat|cout unitaire ht|prix",
}
INVENTAIRE = {
    "article": COLONNES["article"], "quantite": "quantite|qte|quantite comptee|compte|stock physique|quantite physique|inventaire|quantite inventoriee",
    "prix": "prix de vente|prix de vente ht|pv|pv ht|prix vente", "frais": "frais de vente|frais|cout de vente|frais de vente unitaires",
}
GENRES = {"initial": "initial|stock initial|stock de depart|ouverture|report|a nouveau|si", "entree": "entree|entrees|achat|achats|reception|production|e|in",
          "sortie": "sortie|sorties|vente|ventes|consommation|s|out"}
GENRES = {t: g for g, l in GENRES.items() for t in l.split("|")}
METHODES = {"cump": "coût moyen pondéré après chaque entrée", "cump-periode": "coût moyen pondéré de la période", "peps": "premier entré, premier sorti"}
CENT = Decimal("0.01")


def cent(d):
    return d.quantize(CENT, ROUND_HALF_UP)


def cle(nom):
    """« REF-1 » et « ref-1 » sont le même article."""
    return " ".join(nom.split()).casefold()


def mouvements(chemin, debut, fin):
    _, pos, lignes = lire(chemin, COLONNES, ["article", "date", "type", "quantite", "cout"])
    arts, err, hors, noms = OrderedDict(), [], 0, {}
    for n, r in lignes:
        v = {c: (r[i] if i < len(r) else None) for c, i in pos.items()}
        nom = str(v["article"] if v["article"] is not None else "").strip()
        if not nom or norme(nom).startswith("total"):
            err.append(f"ligne {n} : article absent, ou ligne de total à retirer")
            continue
        nom = noms.setdefault(cle(nom), nom)
        g = GENRES.get(norme(v["type"]))
        try:
            if not g:
                raise ValueError(f"type « {v['type'] or ''} » inconnu : initial, entrée ou sortie. Un retour client est une entrée au coût d'origine, un retour fournisseur une sortie")
            q, jour = lit_nombre(v["quantite"]), lit_date(v["date"])
            if q < 0 or (q == 0 and g != "initial"):
                raise ValueError(f"quantité {quantite(q)} : un nombre positif est attendu, le sens vient du type")
            c = None
            if g != "sortie" and q:
                c = lit_nombre(v["cout"])
                if c < 0:
                    raise ValueError("coût unitaire négatif")
        except ValueError as e:
            err.append(f"ligne {n} ({nom}) : {e}")
            continue
        if fin and jour > fin:
            hors += 1
            continue
        if debut and jour < debut and g != "initial":
            err.append(f"ligne {n} ({nom}) : mouvement du {jour:%d/%m/%Y}, avant le début de la période")
            continue
        a = arts.setdefault(nom, {"nom": str(v.get("designation") or "").strip(), "mvts": []})
        a["mvts"].append({"ligne": n, "date": jour, "genre": g, "q": q, "cout": c or ZERO})
    for nom, a in arts.items():
        # Le même jour : le stock de départ, puis les entrées, puis les sorties
        a["mvts"].sort(key=lambda m: (m["genre"] != "initial", m["date"], m["genre"] == "sortie", m["ligne"]))
        ini = [m for m in a["mvts"] if m["genre"] == "initial"]
        if ini and any(m["date"] < max(x["date"] for x in ini) for m in a["mvts"] if m["genre"] != "initial"):
            err.append(f"{nom} : un mouvement est daté avant le stock de départ")
        a["sans_initial"] = not ini
    if err:
        raise Refus(f"{len(err)} ligne(s) à corriger\n  - " + "\n  - ".join(err[:30]))
    if not arts:
        raise Refus("aucun mouvement dans la période")
    return arts, hors


def inventaire(chemin, arts):
    _, pos, lignes = lire(chemin, INVENTAIRE, ["article", "quantite"])
    cles, out, err = {cle(a): a for a in arts}, {}, []
    for n, r in lignes:
        v = {c: (r[i] if i < len(r) else None) for c, i in pos.items()}
        nom = str(v["article"] if v["article"] is not None else "").strip()
        a = cles.get(cle(nom))
        try:
            if not a:
                raise ValueError("article sans aucun mouvement : son coût est inconnu")
            if a in out:
                raise ValueError("article compté deux fois dans l'inventaire")
            q = lit_nombre(v["quantite"])
            if q < 0:
                raise ValueError("quantité comptée négative")
            prix = lit_nombre(v["prix"]) if v.get("prix") not in (None, "") else None
            frais = lit_nombre(v["frais"]) if v.get("frais") not in (None, "") else ZERO
            out[a] = {"q": q, "net": None if prix is None else prix - frais, "frais": frais if prix is not None else ZERO}
        except ValueError as e:
            err.append(f"inventaire, ligne {n} ({nom or 'vide'}) : {e}")
    if err:
        raise Refus(f"{len(err)} ligne(s) à corriger\n  - " + "\n  - ".join(err[:30]))
    return out


def calculer(a, compte, jours):
    """Complète l'article : quantités, valeur par méthode, coût des sorties, détail, durée moyenne de stockage."""
    q = val = ZERO
    lots, detail, negatif, cout_peps, moyen, avant = [], [], None, ZERO, ZERO, None
    for m in a["mvts"]:
        if avant:
            moyen += val * (m["date"] - avant).days
        avant = m["date"]
        if m["genre"] == "sortie":
            cu = val / q if q else ZERO
            v = cu * m["q"]
            q, val, reste, peps = q - m["q"], val - v, m["q"], ZERO
            if q == 0:
                val = ZERO
            while reste > 0 and lots:
                pris = min(reste, lots[0][0])
                peps += pris * lots[0][1]
                lots[0][0] -= pris
                reste -= pris
                if not lots[0][0]:
                    lots.pop(0)
            cout_peps += peps
            if q < 0 and not negatif:
                negatif = m
        else:
            v, peps = m["q"] * m["cout"], m["q"] * m["cout"]
            q, val = q + m["q"], val + v
            if m["q"]:
                lots.append([m["q"], m["cout"]])
        detail.append((m, v, q, val, val / q if q > 0 else None, peps))
    entre = {g: sum((m["q"] for m in a["mvts"] if m["genre"] == g), ZERO) for g in ("initial", "entree", "sortie")}
    vale = {g: sum((m["q"] * m["cout"] for m in a["mvts"] if m["genre"] == g), ZERO) for g in ("initial", "entree")}
    total_q, total_v = entre["initial"] + entre["entree"], vale["initial"] + vale["entree"]
    a.update(theorique=q, detail=detail, negatif=negatif, initial=vale["initial"], achats=vale["entree"], entre=entre)
    a["compte"] = compte["q"] if compte else None
    a["net"], a["frais"] = (compte["net"], compte["frais"]) if compte else (None, ZERO)
    final = a["compte"] if compte else q
    a["final"] = final
    pu = {"cump-periode": total_v / total_q if total_q else ZERO}
    a["valeurs"] = {"cump-periode": max(final, ZERO) * pu["cump-periode"], "cump": None, "peps": None}
    if not negatif:
        pu["cump"] = val / q if q else (next((d[3] / d[2] for d in reversed(detail) if d[2]), ZERO))
        a["valeurs"]["cump"] = final * pu["cump"]
        # Premier entré, premier sorti : les plus anciens manquent, il reste les plus récents
        reste, v = final, ZERO
        for lq, lc in reversed(lots):
            pris = min(reste, lq)
            v, reste = v + pris * lc, reste - pris
        dernier = next((m["cout"] for m in reversed(a["mvts"]) if m["genre"] != "sortie" and m["q"]), ZERO)
        a["valeurs"]["peps"] = v + reste * dernier
        attendu = sum((lq * lc for lq, lc in lots), ZERO)
        if abs(a["initial"] + a["achats"] - cout_peps - attendu) > CENT / 100:
            raise AssertionError("contrôle premier entré, premier sorti")
        moyen += val * max(0, (jours["fin"] - avant).days)
        sorti = a["initial"] + a["achats"] - val
        duree = max(1, (jours["fin"] - jours["debut"]).days + 1)
        a["stockage"] = moyen / sorti if sorti > 0 else None
        a["duree"] = duree
    else:
        a["stockage"], a["duree"] = None, None
    a["valeurs"] = {k: None if v is None else cent(v) for k, v in a["valeurs"].items()}


def traiter(o):
    debut, fin = (lit_date(x) if x else None for x in (o.debut, o.fin))
    arts, hors = mouvements(o.mouvements, debut, fin)
    inv = inventaire(o.inventaire, arts) if o.inventaire else {}
    toutes = [m["date"] for a in arts.values() for m in a["mvts"]]
    jours = {"debut": debut or min(toutes), "fin": fin or max(toutes)}
    points = []
    for nom, a in arts.items():
        calculer(a, inv.get(nom), jours)
    for nom, a in arts.items():
        if a["negatif"]:
            m = a["negatif"]
            points.append((0, f"{nom} : stock négatif après la sortie du {m['date']:%d/%m/%Y} (ligne {m['ligne']}). Une entrée manque ou une date est fausse : seule la moyenne de la période est donnée, à titre provisoire."))
        if o.inventaire and a["compte"] is None:
            points.append((0, f"{nom} : absent de l'inventaire. La quantité théorique, {quantite(a['theorique'])}, est retenue : vérifier s'il en reste."))
        elif a["compte"] is not None and a["compte"] != a["theorique"]:
            e = a["compte"] - a["theorique"]
            points.append((1, f"{nom} : {quantite(a['compte'])} compté(s) pour {quantite(a['theorique'])} attendu(s), écart {quantite(e)}. " + ("À expliquer : perte, vol, casse ou sortie non saisie." if e < 0 else "À expliquer : entrée non saisie ou erreur de comptage.")))
        if a["sans_initial"]:
            points.append((2, f"{nom} : pas de stock de départ. Confirmer qu'il était à zéro."))
        gratuits = [m for m in a["mvts"] if m["genre"] != "sortie" and m["q"] and not m["cout"]]
        if gratuits:
            points.append((2, f"{nom} : entrée à coût nul ligne {gratuits[0]['ligne']}. Confirmer qu'elle est gratuite."))
    voisins = {}
    for nom in arts:
        voisins.setdefault(re.sub(r"[^a-z0-9]", "", norme(nom)) or nom, []).append(nom)
    for l in voisins.values():
        if len(l) > 1:
            points.append((0, f"Codes presque identiques : {', '.join(l)}. S'il s'agit du même article, corriger le code et relancer."))
    meth = o.methode
    base = {n: a["valeurs"][meth] if meth else None for n, a in arts.items()}
    deprec = OrderedDict()
    for nom, a in arts.items():
        ref = a["valeurs"][meth] if meth else a["valeurs"]["cump"]
        if ref is None:
            ref = a["valeurs"]["cump-periode"]
        if a["net"] is not None and a["final"] > 0:
            perte = ref - cent(max(a["net"], ZERO) * a["final"])
            if perte > 0:
                deprec[nom] = perte
                points.append((1, f"{nom} : prix de vente net {fr(a['net'])} € l'unité, sous le coût de {fr(ref / a['final'])} €. Dépréciation à étudier : {fr(perte)} €."))
    if any(arts[n]["frais"] for n in deprec):
        points.append((1, "Dépréciation calculée après frais de vente, règle comptable. Le fisc n'admet pas les frais de vente non encore engagés : prévoir la réintégration."))
    if not o.inventaire:
        points.append((2, "Pas d'inventaire physique : les quantités sont théoriques. Un inventaire est obligatoire au moins une fois par an."))
    if hors:
        points.append((2, f"{hors} mouvement(s) après la fin de la période, laissé(s) de côté."))
    if meth == "cump-periode":
        longs = [n for n, a in arts.items() if a["stockage"] is not None and a["duree"] > a["stockage"]]
        if longs:
            points.append((1, f"Moyenne de la période : elle suppose une période plus courte que la durée moyenne de stockage. Ce n'est pas le cas pour {len(longs)} article(s) : {', '.join(longs[:6])}."))
    if meth and o.methode_precedente and o.methode_precedente != meth:
        points.append((0, f"Changement de méthode : {METHODES[o.methode_precedente]} l'an dernier, {METHODES[meth]} cette année. Un changement se justifie et se mentionne en annexe."))
    if not meth:
        points.append((0, "Aucune méthode retenue : reprendre celle de l'an dernier, puis relancer avec --methode."))
    points = [t for _, t in sorted(points, key=lambda x: x[0])]
    tot = {k: (None if any(a["valeurs"][k] is None for a in arts.values()) else sum((a["valeurs"][k] for a in arts.values()), ZERO)) for k in METHODES}
    initial, achats = cent(sum((a["initial"] for a in arts.values()), ZERO)), cent(sum((a["achats"] for a in arts.values()), ZERO))
    syn = [(f"Stock valorisé du {jours['debut']:%d/%m/%Y} au {jours['fin']:%d/%m/%Y}", None), ("Articles", len(arts)), ("Stock de départ", initial), ("Entrées de la période", achats), ("Stock final selon la méthode", None)]
    syn += [(METHODES[k][:1].upper() + METHODES[k][1:] + (" (retenue)" if k == meth else ""), tot[k] if tot[k] is not None else f"impossible pour {sum(a['valeurs'][k] is None for a in arts.values())} article(s)") for k in METHODES]
    if meth and tot[meth] is not None:
        syn += [("Résultat", None), ("Coût des sorties, pertes comprises", initial + achats - tot[meth]), ("Variation du stock", tot[meth] - initial), ("Dépréciation à étudier", sum(deprec.values(), ZERO))]
    ecrit(syn, points, arts, meth, deprec, o.sortie)
    for k, v in syn:
        print(f"\n{k}" if v is None else f"  {k} : {v if isinstance(v, (int, str)) else fr(v) + ' €'}")
    print("\nPar article (coût moyen, moyenne de la période, premier entré premier sorti)")
    for nom, a in list(arts.items())[:40]:
        print(f"  {nom} : {quantite(a['final'])} en stock ; " + " ; ".join("impossible" if a["valeurs"][k] is None else fr(a["valeurs"][k]) + " €" for k in METHODES))
    if len(arts) > 40:
        print(f"  … et {len(arts) - 40} autres articles, dans le classeur")
    print(f"\nÀ vérifier ({len(points)})")
    print("\n".join(f"  - {x}" for x in points[:40]) or "  Rien.")
    print(f"\nFichier : {o.sortie}")
    return base


def ecrit(syn, points, arts, meth, deprec, chemin):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    wb = Workbook()
    s = wb.active
    s.title = "Synthèse"
    s.sheet_view.showGridLines = False
    s.column_dimensions["A"].width, s.column_dimensions["B"].width = 58, 20
    for k, v in syn + [(f"Points à vérifier ({len(points)})", None)]:
        s.append([k, sur(v)])
        c, b = s.cell(s.max_row, 1), s.cell(s.max_row, 2)
        b.number_format, b.alignment = "0" if isinstance(v, int) else "#,##0.00", Alignment(horizontal="right")
        if v is None:
            s.row_dimensions[s.max_row].height = 26
            c.font, c.alignment = Font(name="Calibri", bold=True, size=13, color="A34E00" if k.startswith("Points") else "1F3A5F"), Alignment(vertical="bottom")
    for x in points or ["Aucun."]:
        s.append([sur(x)])
        s.merge_cells(start_row=s.max_row, start_column=1, end_row=s.max_row, end_column=2)
        s.cell(s.max_row, 1).alignment = Alignment(wrap_text=True, vertical="top")
        s.row_dimensions[s.max_row].height = 15 * (1 + len(x) // 92)
    q = "#,##0.######"
    feuille_excel(wb, "Articles", ["Article", "Désignation", "Départ", "Entrées", "Sorties", "Théorique", "Compté", "Écart", "Coût moyen", "Moyenne de la période", "Premier entré, premier sorti", "Valeur retenue", "Dépréciation à étudier", "Durée moyenne de stockage (jours)"],
                  [[n, a["nom"], a["entre"]["initial"], a["entre"]["entree"], a["entre"]["sortie"], a["theorique"], a["compte"], None if a["compte"] is None else a["compte"] - a["theorique"],
                    a["valeurs"]["cump"], a["valeurs"]["cump-periode"], a["valeurs"]["peps"], a["valeurs"][meth] if meth else None, deprec.get(n), None if a["stockage"] is None else cent(a["stockage"])] for n, a in arts.items()],
                  [18, 26] + [11] * 6 + [14] * 6, {j: q for j in range(3, 9)} | {14: "0"})
    feuille_excel(wb, "Détail", ["Article", "Ligne", "Date", "Mouvement", "Quantité", "Coût unitaire", "Valeur au coût moyen", "Stock", "Valeur du stock", "Coût moyen", "Valeur au premier entré, premier sorti"],
                  [[n, d[0]["ligne"], d[0]["date"], {"initial": "départ", "entree": "entrée"}.get(d[0]["genre"], "sortie"), d[0]["q"], d[0]["cout"] if d[0]["genre"] != "sortie" else None, *((d[1], d[2], d[3], d[4], d[5]) if not a["negatif"] else (None, d[2], None, None, None))]
                   for n, a in arts.items() for d in a["detail"]], [18, 8, 12, 12, 11, 13, 16, 11, 15, 13, 18], {5: q, 6: "#,##0.00##", 8: q, 10: "#,##0.00##"})
    wb.save(chemin)


def main():
    p = argparse.ArgumentParser(description="Valorise un stock : coût moyen pondéré, premier entré premier sorti.")
    p.add_argument("mouvements", help="CSV ou Excel : article, date, type (initial, entrée, sortie), quantité, coût unitaire")
    p.add_argument("--inventaire", help="CSV ou Excel : article, quantité comptée et, si possible, prix de vente et frais de vente")
    p.add_argument("--debut")
    p.add_argument("--fin")
    p.add_argument("--methode", choices=list(METHODES))
    p.add_argument("--methode-precedente", choices=list(METHODES))
    p.add_argument("-o", "--sortie", default="stock.xlsx")
    a = p.parse_args()
    try:
        traiter(a)
    except (Refus, ValueError) as e:
        print(f"Aucun fichier créé : {e}.")
        sys.exit(2)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""exercice.py — Montants d'emprunt à la clôture d'un exercice, à partir du même JSON que build_zip.py.

Usage : python3 exercice.py entree.json --debut 01/01/2025 --fin 31/12/2025 [--base 365] [--solde-capital 13182,39] [-o emprunts.csv]

Donne, par emprunt : capital remboursé, intérêts, assurance, capital restant dû et son échéancier,
intérêts courus, et la première ligne du tableau dont les intérêts paraissent faux.
Code retour : 0 = contrôles bons ; 2 = résultat donné mais à vérifier ; 1 = donnée inutilisable.
"""
import argparse
import csv
import json
import sys
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from build_zip import DonneeInvalide, date_fr, nombre

ZERO = Decimal(0)
PERIODES = {"mois": 12, "trimestre": 4, "semestre": 2, "annee": 1, "année": 1, "an": 1}


def cent(d):
    return Decimal(d).quantize(Decimal("0.01"), ROUND_HALF_UP)


def dec(v, champ):
    return Decimal(str(nombre(v, champ)))


def eur(d):
    return f"{cent(d):,.2f}".replace(",", "\u202f").replace(".", ",") + " €"


def ans_apres(d, n):
    try:
        return d.replace(year=d.year + n)
    except ValueError:
        return date(d.year + n, 2, 28)


def controler_lignes(lignes, montant, taux, periodes):
    """Première ligne dont les intérêts s'écartent du calcul, et nombre de lignes concernées."""
    crd, faux = montant, []
    for i, (jour, cap, interet, _) in enumerate(lignes, 1):
        attendu = cent(crd * taux / 100 / periodes)
        # La première échéance couvre souvent une période plus courte ou plus longue
        if i > 1 and abs(interet - attendu) > Decimal("0.02"):
            faux.append((i, jour, interet, attendu))
        crd -= cap
    return faux


def analyser(e, echeances, debut, fin, base):
    montant, taux = dec(e.get("montant"), "Montant"), dec(e.get("taux"), "Taux")
    lignes = sorted((date_fr(x.get("date"), f"Échéance {i}").date(), dec(x.get("rbt_capital"), "Capital"), dec(x.get("montant_int"), "Intérêts"), dec(x.get("montant_ass"), "Assurance"))
                    for i, x in enumerate(echeances, 1))
    if not lignes or montant <= 0:
        raise DonneeInvalide(f"emprunt {e.get('num')} : montant ou échéances absents.")
    depart = date_fr(e.get("date_souscription"), "Date de souscription").date()
    if depart > fin:
        raise DonneeInvalide(f"emprunt {e.get('num')} : souscrit le {depart:%d/%m/%Y}, après la clôture.")
    dans = [x for x in lignes if debut <= x[0] <= fin]
    apres = [x for x in lignes if x[0] > fin]

    def crd(jour):
        return montant - sum((x[1] for x in lignes if x[0] <= jour), ZERO)

    def courus(jour):
        """Intérêts dus entre la dernière échéance, jour exclu, et le jour donné."""
        if jour < depart or crd(jour) <= 0:
            return ZERO, 0, None
        avant = [x[0] for x in lignes if x[0] <= jour]
        origine = max(avant) if avant else depart
        n = (jour - origine).days
        return cent(crd(jour) * taux / 100 * n / base), n, origine
    veille = date.fromordinal(debut.toordinal() - 1)
    ic, n, origine = courus(fin)
    ic0 = courus(veille)[0]
    r = {"num": e.get("num"), "motif": e.get("motif") or "", "capital": sum((x[1] for x in dans), ZERO), "interets": sum((x[2] for x in dans), ZERO), "assurance": sum((x[3] for x in dans), ZERO),
         "crd": crd(fin), "un_an": sum((x[1] for x in apres if x[0] <= ans_apres(fin, 1)), ZERO), "cinq_ans": sum((x[1] for x in apres if ans_apres(fin, 1) < x[0] <= ans_apres(fin, 5)), ZERO),
         "courus": ic, "jours": n, "origine": origine, "courus_debut": ic0, "alertes": []}
    r["plus"] = r["crd"] - r["un_an"] - r["cinq_ans"]
    r["charge"] = r["interets"] + ic - ic0
    total = sum((x[1] for x in lignes), ZERO)
    if abs(total - montant) > Decimal("0.02"):
        r["alertes"].append(f"le capital remboursé sur toute la durée ({eur(total)}) ne correspond pas au montant emprunté ({eur(montant)})")
    periodes = PERIODES.get(str(e.get("type_remboursement") or "Mois").strip().lower())
    if taux and periodes:
        faux = controler_lignes(lignes, montant, taux, periodes)
        if len(faux) > max(3, len(lignes) // 4):
            r["alertes"].append(f"les intérêts ne suivent pas le taux de {taux} % sur {len(faux)} lignes : taux variable, calcul en jours exacts ou taux mal lu ?".replace(".", ","))
        elif faux:
            i, jour, lu, attendu = faux[0]
            r["alertes"].append(f"ligne {i} du {jour:%d/%m/%Y} : {eur(lu)} d'intérêts dans le tableau, {eur(attendu)} par le calcul. Première ligne fausse, {len(faux)} en tout")
    elif not taux:
        r["alertes"].append("taux absent : intérêts courus non calculés")
    if apres and ic:
        suivant = apres[0]
        prorata = cent(suivant[2] * n / max(1, (suivant[0] - origine).days))
        if abs(prorata - ic) > max(Decimal("0.05"), ic * Decimal("0.05")):
            r["alertes"].append(f"intérêts courus : {eur(ic)} par le taux, {eur(prorata)} au prorata de l'échéance suivante. Vérifier le taux ou le mode de calcul du contrat")
    if any(x[1] == 0 for x in dans):
        r["alertes"].append("différé : des échéances de l'exercice ne remboursent pas de capital")
    return r


def main():
    p = argparse.ArgumentParser(description="Montants d'emprunt à la clôture d'un exercice.")
    p.add_argument("json_path")
    p.add_argument("--debut", required=True, help="JJ/MM/AAAA")
    p.add_argument("--fin", required=True, help="JJ/MM/AAAA, date de clôture")
    p.add_argument("--base", type=int, choices=(360, 365), default=365, help="jours par an pour les intérêts courus, selon le contrat")
    p.add_argument("--solde-capital", help="solde du compte 164 en comptabilité, à comparer")
    p.add_argument("--solde-interets", help="solde du compte d'intérêts 661 en comptabilité, à comparer")
    p.add_argument("-o", "--sortie", help="tableau CSV à écrire")
    a = p.parse_args()
    try:
        debut, fin = date_fr(a.debut, "Début").date(), date_fr(a.fin, "Fin").date()
        if debut >= fin:
            raise DonneeInvalide("la fin de l'exercice précède son début.")
        try:
            with open(a.json_path, encoding="utf-8") as f:
                data = json.load(f)
            emprunts = data["emprunts"]
            par = {str(e.get("num")): [x for x in data["echeances"] if str(x.get("num")) == str(e.get("num"))] for e in emprunts}
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            raise DonneeInvalide(f"fichier JSON illisible ou incomplet ({e}).") from None
        res = [analyser(e, par[str(e.get("num"))], debut, fin, a.base) for e in emprunts]
        soldes = [(k, dec(v, k) if v else None) for k, v in (("compte 164", a.solde_capital), ("compte 661", a.solde_interets))]
    except DonneeInvalide as e:
        print(f"[ERREUR] {e}")
        return 1
    alerte = False
    print(f"Exercice du {debut:%d/%m/%Y} au {fin:%d/%m/%Y}")
    for r in res:
        print(f"\nEmprunt {r['num']} {r['motif']}")
        for k, v in (("Capital remboursé", r["capital"]), ("Intérêts des échéances", r["interets"]), ("Assurance", r["assurance"]), ("Capital restant dû à la clôture", r["crd"]), ("  à moins d'un an", r["un_an"]),
                     ("  de un à cinq ans", r["cinq_ans"]), ("  à plus de cinq ans", r["plus"]), ("Intérêts courus à la clôture", r["courus"]), ("Intérêts courus à l'ouverture, à reprendre", r["courus_debut"]), ("Charge d'intérêts de l'exercice", r["charge"])):
            print(f"  {k} : {eur(v)}")
        if r["courus"]:
            print(f"  Calcul des intérêts courus : {eur(r['crd'])} × taux × {r['jours']} jours / {a.base}, depuis le {r['origine']:%d/%m/%Y}")
        for x in r["alertes"]:
            alerte = True
            print(f"  [ALERTE] {x}")
    tot = {"compte 164": sum((r["crd"] for r in res), ZERO), "compte 661": sum((r["charge"] for r in res), ZERO)}
    for k, v in soldes:
        if v is not None:
            e = cent(abs(v) - tot[k])
            print(f"\n{k} : {eur(abs(v))} en comptabilité, {eur(tot[k])} d'après le tableau, " + ("concordance." if not e else f"écart {eur(e)}."))
            alerte = alerte or bool(e)
    if a.sortie:
        with open(a.sortie, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["Emprunt", "Motif", "Capital remboursé", "Intérêts", "Assurance", "Capital restant dû", "À moins d'un an", "De un à cinq ans", "À plus de cinq ans", "Intérêts courus à la clôture", "Intérêts courus à l'ouverture", "Charge d'intérêts", "Alertes"])
            for r in res:
                w.writerow([r["num"], "'" + r["motif"] if r["motif"][:1] and r["motif"][0] in "=+-@" else r["motif"], *(f"{cent(r[k]):.2f}".replace(".", ",") for k in ("capital", "interets", "assurance", "crd", "un_an", "cinq_ans", "plus", "courus", "courus_debut", "charge")), " ; ".join(r["alertes"])])
        print(f"\nTableau : {a.sortie}")
    print("\nStatut : " + ("à vérifier." if alerte else "contrôles bons."))
    return 2 if alerte else 0


if __name__ == "__main__":
    sys.exit(main())

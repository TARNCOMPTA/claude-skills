#!/usr/bin/env python3
"""Contrôle complet d'un FEC : forme du fichier et cohérence de la comptabilité.

    python controle_fec.py 123456789FEC20251231.txt -o sortie
    python controle_fec.py 123456789FEC20251231.txt --precedent 123456789FEC20241231.txt --forme SARL --nom "Société X" -o sortie

Produit dans le dossier de sortie la synthèse PDF, le classeur Excel (lignes à voir, balance) et le JSON.
Sortie : 0 = rien à corriger, 1 = au moins un point à corriger, 2 = demande refusée ou fichier illisible.
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

import controles_comptes  # noqa: F401 (inscrit les contrôles des comptes)
from analyse import Analyse
from controles_ecritures import FAMILLES, executer, trier
from lecture_fec import (A_CORRIGER, A_VERIFIER, CHAMPS, CHAMPS_TRESORERIE, INFO, FecIllisible, euros, jour, lire,
                         lire_date, nombre, pluriel)

BOFIP = "BOI-CF-IOR-60-40-20"
FORME = [("F01", "Nom du fichier : SIREN, FEC, date de clôture", "LPF A47 A-1"),
         ("F02", "Encodage admis", "LPF A47 A-1"),
         ("F03", "Séparateur : tabulation ou barre |", "LPF A47 A-1"),
         ("F04", "Les 18 colonnes, dans l'ordre et bien nommées", "LPF A47 A-1"),
         ("F05", "Même nombre de colonnes sur chaque ligne", "LPF A47 A-1"),
         ("F06", "Champs obligatoires remplis", f"LPF A47 A-1 ; {BOFIP}"),
         ("F07", "Dates au format AAAAMMJJ", "LPF A47 A-1"),
         ("F08", "Montants : virgule, deux décimales, sans séparateur de milliers", "LPF A47 A-1"),
         ("F09", "Comptes commençant par trois chiffres du plan comptable", f"{BOFIP} § 130"),
         ("F10", "Un montant au débit ou au crédit", f"{BOFIP} § 260"),
         ("F11", "Comptes auxiliaires avec leur libellé", f"{BOFIP} § 160"),
         ("F12", "Lettrage et date de lettrage", f"{BOFIP} § 240"),
         ("F13", "Références de pièce exploitables", f"{BOFIP} § 180 et 190"),
         ("F14", "Libellés lisibles et uniques", f"{BOFIP} § 90")]
# Ce qui touche au fichier remis à l'administration ; le reste touche aux comptes
FICHIER = {"E01", "E02", "E03", "E04", "E05", "E06", "E08", "O01"}
FORMES = ["SARL", "EURL", "SAS", "SASU", "SA", "SCI", "SNC", "EI", "ASSOCIATION"]
LIMITES = ["Le FEC ne contient ni les factures, ni les relevés de banque, ni les déclarations de TVA : ces rapprochements restent à faire.",
           "Un point « à vérifier » est un signal, pas une erreur prouvée. Un contrôle sans anomalie ne prouve pas que le compte est juste.",
           "Une facture oubliée des deux côtés, une vente jamais saisie ou une charge personnelle au libellé neutre ne se voient pas dans un FEC.",
           "Avant une remise à l'administration, passer aussi le fichier dans l'outil officiel Test Compta Demat de la DGFiP."]


def de_forme(c):
    return c["code"][0] == "F" or c["code"] in FICHIER


def descriptif(x, constats):
    """Ce qu'il faut expliquer dans la notice remise avec le fichier (BOFiP, § 390)."""
    codes = {(c["code"], c["niveau"]) for c in constats}
    r = [{"unique": "Numérotation des écritures : une seule suite pour tout le fichier.",
          "journal": "Numérotation des écritures : une suite propre à chaque journal.",
          "aucune": "Numérotation des écritures : absente du fichier, à expliquer."}[x.numerotation]]
    if x.an:
        l = x.an[0]
        r.append(f"À-nouveaux : journal {l.journal} (« {l.jlib} »)" + (", dont le numéro n'est pas le premier de l'exercice." if ("O01", INFO) in codes else "."))
    if any(c["code"] == "F13" for c in constats):
        r.append("Références de pièce conventionnelles (zéro, « sans référence »…) : dire dans quels cas le logiciel les utilise.")
    if any(c["code"] == "F12" and c["niveau"] == INFO for c in constats):
        r.append("Date de lettrage : non fournie par le logiciel.")
    validation = {o.vdate for o in x.lignes if o.vdate}
    if len(validation) == 1:
        r.append(f"ValidDate : date unique ({jour(next(iter(validation)))}), dire à quoi elle correspond (clôture de l'exercice, export…).")
    plus = [c for c in x.fec.colonnes if c not in CHAMPS + CHAMPS_TRESORERIE + ["Montant", "Sens"]] if len(x.fec.colonnes) > len(CHAMPS) else []
    if plus:
        r.append("Colonnes ajoutées après les colonnes obligatoires : " + ", ".join(plus[:8]) + ".")
    r.append("Codes des journaux, règles de codification des comptes, logiciel et version utilisés.")
    return r


def controler(chemin, precedent=None, forme="", nom="", cloture=None, debut=None, aujourdhui=None, seuil=5000):
    """Lance tous les contrôles et renvoie le résultat sous forme de dictionnaire."""
    aujourdhui = aujourdhui or date.today()
    x = Analyse(lire(chemin), cloture=cloture, debut=debut, aujourdhui=aujourdhui)
    x.forme = {"EURL": "SARL", "SASU": "SAS"}.get(forme, forme)
    x.precedent = None
    if precedent:
        avant = Analyse(lire(precedent), aujourdhui=aujourdhui)
        if avant.fec.siren and x.fec.siren and avant.fec.siren != x.fec.siren:
            raise FecIllisible(f"les deux FEC ne sont pas de la même entreprise (SIREN {avant.fec.siren} et {x.fec.siren})")
        if avant.cloture and x.debut and abs((x.debut - avant.cloture).days - 1) > 5:
            raise FecIllisible(f"le FEC précédent se termine le {jour(avant.cloture)}, alors que celui-ci commence le {jour(x.debut)} : les deux exercices doivent se suivre")
        x.precedent = avant
    faits, constats = executer(x, seuil=seuil)
    rang = [A_CORRIGER, A_VERIFIER, INFO]
    etats = {}
    for c in x.fec.constats:
        etats[c["code"]] = min(etats.get(c["code"], INFO), c["niveau"], key=rang.index)
    for c in x.fec.constats:
        c.setdefault("exemples", [])
        c["source"] = c["source"] or next((s for k, _, s in FORME if k == c["code"]), "")
    faits = [{"code": k, "famille": "forme", "titre": t, "source": s, "etat": etats.get(k, "ok"), "note": ""} for k, t, s in FORME] + faits
    constats = trier(x.fec.constats + constats, x)
    avant = {lib: v for lib, v, _ in x.precedent.chiffres()} if x.precedent else {}
    citees = {n for c in constats for n in c["lignes"][:500]}
    par_n = {o.n: o for o in x.lignes if o.n in citees}
    compte_niveau = lambda sel: {n: sum(c["niveau"] == n for c in constats if sel(c)) for n in (A_CORRIGER, A_VERIFIER, INFO)}
    return {
        "fichier": x.fec.nom, "precedent": x.precedent.fec.nom if x.precedent else "", "nom": nom, "siren": x.fec.siren or "", "forme": forme,
        "debut": jour(x.debut), "cloture": jour(x.cloture), "en_cours": x.en_cours, "date": jour(aujourdhui), "seuil": seuil,
        "nb_lignes": len(x.fec.lignes), "nb_ecritures": len(x.ecritures) if x.numerotation != "aucune" else None,
        "total_debit": sum(o.debit for o in x.lignes), "total_credit": sum(o.credit for o in x.lignes),
        "bilan_fichier": compte_niveau(de_forme), "bilan_comptes": compte_niveau(lambda c: not de_forme(c)),
        "chiffres": [[lib, v, ouv if ouv is not None else avant.get(lib)] for lib, v, ouv in x.chiffres()],
        "familles": FAMILLES, "constats": [dict(c, fichier=de_forme(c)) for c in constats], "controles": faits,
        "descriptif": descriptif(x, constats), "limites": LIMITES,
        "balance": [[c, x.libelles[c], *x.comptes[c]] for c in x.cherche("")],
        "lignes": {str(n): [o.journal, o.num, jour(o.date), o.compte, x.libelles.get(o.compte, ""), o.aux, o.alib, o.piece, jour(o.pdate), o.lib, o.debit, o.credit, o.let] for n, o in par_n.items()}}


def texte(r):
    """Résumé affiché à l'écran."""
    s = [f"FEC {r['fichier']} : exercice du {r['debut']} au {r['cloture']}, {nombre(r['nb_lignes'])} lignes"]
    for cle, nom in (("bilan_fichier", "Fichier"), ("bilan_comptes", "Comptabilité")):
        b = r[cle]
        s.append(f"{nom} : " + (f"{pluriel(b[A_CORRIGER], 'point')} à corriger, {b[A_VERIFIER]} à vérifier" if b[A_CORRIGER] else
                                f"rien à corriger, {pluriel(b[A_VERIFIER], 'point')} à vérifier" if b[A_VERIFIER] else "aucune anomalie relevée"))
    for c in r["constats"]:
        if c["niveau"] != INFO:
            s.append(f"  [{'À CORRIGER' if c['niveau'] == A_CORRIGER else 'À VÉRIFIER'}] {c['code']} {c['titre']}" + (f" — {euros(c['montant'])}" if c["montant"] else ""))
    etats = [f["etat"] for f in r["controles"]]
    s.append(f"{len(etats)} contrôles : {etats.count('ok')} sans anomalie, {etats.count('sans objet')} sans objet, {len(etats) - etats.count('ok') - etats.count('sans objet')} avec constat.")
    return "\n".join(s)


def main():
    p = argparse.ArgumentParser(description="Contrôle la forme et la cohérence comptable d'un FEC, puis écrit la synthèse.")
    p.add_argument("fichier", help="FEC à contrôler (.txt ou .csv)")
    p.add_argument("--precedent", help="FEC de l'exercice précédent : active le contrôle des à-nouveaux et des variations")
    p.add_argument("--forme", choices=FORMES, default="", help="forme juridique : adapte les règles sur les associés et le capital")
    p.add_argument("--nom", default="", help="nom de l'entreprise à écrire sur la synthèse")
    p.add_argument("--cloture", help="date de clôture JJ/MM/AAAA, si le nom du fichier est faux")
    p.add_argument("--debut", help="premier jour de l'exercice JJ/MM/AAAA")
    p.add_argument("--date", help="date du contrôle JJ/MM/AAAA (aujourd'hui par défaut)")
    p.add_argument("--seuil", type=float, default=50, help="montant en euros sous lequel un point passe en simple information (50)")
    p.add_argument("-o", "--sortie", default=".", help="dossier où écrire la synthèse")
    a = p.parse_args()
    try:
        dates = {}
        for k in ("cloture", "debut", "date"):
            v = getattr(a, k)
            dates[k] = lire_date(v)[0] if v else None
            if v and not dates[k]:
                raise FecIllisible(f"date « {v} » incomprise pour --{k}, attendu JJ/MM/AAAA")
        r = controler(a.fichier, a.precedent, a.forme, a.nom, dates["cloture"], dates["debut"], dates["date"], int(a.seuil * 100))
    except FecIllisible as e:
        print(f"Contrôle impossible : {e}.", file=sys.stderr)
        return 2
    print(texte(r))
    dossier = Path(a.sortie)
    dossier.mkdir(parents=True, exist_ok=True)
    base = dossier / f"controle-{Path(r['fichier']).stem}"
    base.with_name(base.name + ".json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        import rapport
        rapport.pdf(r, base.with_name(base.name + ".pdf"))
        rapport.excel(r, base.with_name(base.name + ".xlsx"))
        print(f"Synthèse : {base}.pdf\nDétail   : {base}.xlsx")
    except ImportError as e:
        print(f"Synthèse non mise en page : bibliothèque manquante ({e.name}). Résultats dans {base}.json", file=sys.stderr)
    return 1 if any(c["niveau"] == A_CORRIGER for c in r["constats"]) else 0


if __name__ == "__main__":
    sys.exit(main())

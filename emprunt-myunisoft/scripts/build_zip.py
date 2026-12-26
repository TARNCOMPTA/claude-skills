#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_zip.py — Génère un ZIP d'import emprunt normé pour MyUnisoft.

Entrée  : un fichier JSON décrivant le(s) emprunt(s) et les échéances
          (voir references/format_myunisoft.md pour le schéma).
Sortie  : un fichier .zip contenant deux CSV :
            - Emprunts_<NomDossier>.csv
            - Echéances_<NomDossier>.csv
          + un rapport de contrôle de cohérence affiché en sortie.

Contraintes de format reproduites à l'identique du modèle MyUnisoft :
  - séparateur de colonnes : ;
  - décimales : virgule, zéros de fin supprimés (1,5 / 30000 / 35,8)
  - dates : JJ/MM/AAAA
  - encodage du CONTENU des CSV : ISO-8859-1 (latin-1)
  - fins de ligne : CRLF (\\r\\n)
  - encodage des NOMS de fichiers dans le ZIP : CP850 (OEM), sans drapeau UTF-8
    (le "é" de "Echéances" => octet 0x82, comme dans le modèle d'origine)

Usage :
    python3 build_zip.py entree.json [-o sortie.zip]

Code retour : 0 = contrôles bons ; 2 = ZIP produit mais à vérifier ;
1 = donnée inutilisable, aucun ZIP produit.
"""

import argparse
import json
import sys
import unicodedata
import zipfile
from datetime import datetime
from pathlib import Path

# --- En-têtes EXACTS attendus par MyUnisoft (ne pas modifier) -----------------
HEADER_EMPRUNTS = (
    "Num;Motif;CompteCapital;CompteInteret;CompteAssurance;Montant;"
    "DateSouscription;Echeance1;TypeOrganisme;Organisme;EcheanceConstante;"
    "TypeRemboursement;Taux;Duree;AssuranceConstante;AssuranceMtTx"
)
HEADER_ECHEANCES = "Num;Date;RbtCapital;MontantInt;MontantAss"

CRLF = "\r\n"


# --- Encodage des noms de fichiers en CP850 sans drapeau UTF-8 ----------------
class _CP850ZipInfo(zipfile.ZipInfo):
    """Force l'encodage du nom de fichier en CP850 (OEM) sans positionner le
    drapeau UTF-8 (bit 0x800), pour coller au comportement des ZIP Windows
    historiques attendus par MyUnisoft."""

    def _encodeFilenameFlags(self):
        return self.filename.encode("cp850", errors="replace"), self.flag_bits & ~0x800


class DonneeInvalide(Exception):
    """Donnée d'entrée inutilisable : le ZIP n'est pas produit."""


# Caractères absents du latin-1, remplacés par leur équivalent plutôt que par « ? »
EQUIVALENTS = str.maketrans({"\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-",
                             "\u2014": "-", "\u2026": "...", "\u0153": "oe", "\u0152": "OE", "\u20ac": "EUR",
                             "\u202f": " ", "\u00a0": " "})


def nombre(v, champ):
    """Nombre du JSON (12.5, "12,5", "1 234,56") -> float. Vide -> 0."""
    if v in (None, ""):
        return 0.0
    if isinstance(v, str):
        v = "".join(v.split()).replace("\u202f", "").replace("€", "").replace(",", ".")
    try:
        return float(v)
    except (TypeError, ValueError):
        raise DonneeInvalide(f"{champ} : montant illisible « {v} ».")


def date_fr(v, champ):
    """Date au format JJ/MM/AAAA, ou AAAA-MM-JJ qui est convertie."""
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(str(v).strip(), fmt)
        except ValueError:
            continue
    raise DonneeInvalide(f"{champ} : date illisible « {v} » (attendu JJ/MM/AAAA).")


# --- Formatage des nombres « à la française » ---------------------------------
def fr_num(value, decimals=2):
    """Formate un nombre en chaîne française : virgule décimale, zéros de fin
    supprimés. Ex : 30000 -> '30000', 1.5 -> '1,5', 35.80 -> '35,8'."""
    if value is None or value == "":
        return ""
    s = f"{nombre(value, 'Montant'):.{decimals}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s.replace(".", ",")


def texte(value):
    """Champ texte : on neutralise les ';' (qui casseraient le CSV) et on
    nettoie les retours à la ligne."""
    if value is None:
        return ""
    s = str(value).translate(EQUIVALENTS)
    return s.replace(";", " ").replace("\r", " ").replace("\n", " ").strip()


def slug_dossier(nom):
    """Nettoie le nom de dossier pour le nom de fichier : on retire les accents
    et caractères problématiques pour rester portable, on garde lettres,
    chiffres, espaces, tirets et underscores."""
    if not nom:
        return "Dossier"
    nfkd = unicodedata.normalize("NFKD", str(nom))
    sans_accent = "".join(c for c in nfkd if not unicodedata.combining(c))
    out = []
    for c in sans_accent:
        if c.isalnum() or c in " -_":
            out.append(c)
        else:
            out.append(" ")
    return " ".join("".join(out).split()) or "Dossier"


# --- Construction des contenus CSV --------------------------------------------
def build_emprunts_csv(emprunts):
    lignes = [HEADER_EMPRUNTS]
    for e in emprunts:
        ligne = ";".join([
            str(int(e["num"])),
            texte(e.get("motif", "")),
            texte(e.get("compte_capital", "")),
            texte(e.get("compte_interet", "")),
            texte(e.get("compte_assurance", "")),
            fr_num(e.get("montant", "")),
            texte(e.get("date_souscription", "")),
            texte(e.get("echeance1", "")),
            texte(e.get("type_organisme", "Organisme de crédit")),
            texte(e.get("organisme", "")),
            texte(e.get("echeance_constante", "Oui")),
            texte(e.get("type_remboursement", "Mois")),
            fr_num(e.get("taux", ""), decimals=4),
            str(int(e["duree"])) if e.get("duree") not in (None, "") else "",
            texte(e.get("assurance_constante", "Oui")),
            fr_num(e.get("assurance_mt_tx", "")),
        ])
        lignes.append(ligne)
    return CRLF.join(lignes) + CRLF


def build_echeances_csv(echeances):
    lignes = [HEADER_ECHEANCES]
    for ec in echeances:
        ligne = ";".join([
            str(int(ec["num"])),
            texte(ec.get("date", "")),
            fr_num(ec.get("rbt_capital", "")),
            fr_num(ec.get("montant_int", "")),
            fr_num(ec.get("montant_ass", "")),
        ])
        lignes.append(ligne)
    return CRLF.join(lignes) + CRLF


# --- Lecture et mise en forme des données ------------------------------------
def preparer(emprunts, echeances):
    """Vérifie que chaque donnée est lisible, met les dates en JJ/MM/AAAA et classe
    les échéances par emprunt puis par date. Lève DonneeInvalide sinon."""
    if not isinstance(emprunts, list) or not emprunts:
        raise DonneeInvalide("aucun emprunt dans le JSON (clé « emprunts »).")
    if not isinstance(echeances, list) or not echeances:
        raise DonneeInvalide("aucune échéance dans le JSON (clé « echeances »).")
    vus = set()
    for i, e in enumerate(emprunts, 1):
        nom = f"Emprunt {i}"
        manque = [c for c in ("num", "compte_capital", "compte_interet", "montant", "date_souscription", "echeance1")
                  if e.get(c) in (None, "")]
        if manque:
            raise DonneeInvalide(f"{nom} : il manque {', '.join(manque)}.")
        e["num"] = int(nombre(e["num"], f"{nom}, num"))
        if e["num"] in vus:
            raise DonneeInvalide(f"deux emprunts portent le n°{e['num']}.")
        vus.add(e["num"])
        for c in ("montant", "taux", "duree", "assurance_mt_tx"):
            nombre(e.get(c), f"{nom}, {c}")
        if e.get("duree") not in (None, ""):
            e["duree"] = int(nombre(e["duree"], f"{nom}, duree"))
        for c in ("date_souscription", "echeance1"):
            e[c] = date_fr(e[c], f"{nom}, {c}").strftime("%d/%m/%Y")
    for i, ec in enumerate(echeances, 1):
        nom = f"Échéance {i}"
        if ec.get("num") in (None, "") or ec.get("rbt_capital") in (None, ""):
            raise DonneeInvalide(f"{nom} : il manque num ou rbt_capital (mettre 0 pour un différé).")
        ec["num"] = int(nombre(ec["num"], f"{nom}, num"))
        for c in ("rbt_capital", "montant_int", "montant_ass"):
            nombre(ec.get(c), f"{nom}, {c}")
        d = date_fr(ec.get("date"), f"{nom}, date")
        ec["date"], ec["_date"] = d.strftime("%d/%m/%Y"), d
    echeances.sort(key=lambda x: (x["num"], x["_date"]))


# --- Contrôles de cohérence ---------------------------------------------------
PERIODES = {"mois": 12, "trim": 4, "seme": 2, "anné": 1, "anne": 1}


def controle_lignes(e, ech):
    """Points à vérifier ligne par ligne : signe, date en double, intérêts éloignés
    du calcul (capital restant dû x taux / période), signe d'une valeur mal lue."""
    points = []
    dates = [x["date"] for x in ech]
    for d in sorted({d for d in dates if dates.count(d) > 1}):
        points.append(f"deux échéances au {d}")
    par_an = PERIODES.get(str(e.get("type_remboursement") or "Mois").lower()[:4])
    taux, restant = nombre(e.get("taux"), "taux"), nombre(e["montant"], "montant")
    for i, x in enumerate(ech):
        cap, inte = nombre(x["rbt_capital"], "capital"), nombre(x.get("montant_int"), "intérêts")
        if cap < 0 or inte < 0:
            points.append(f"montant négatif au {x['date']}")
        # La 1re échéance porte souvent des intérêts intercalaires : non comparée
        if i and par_an and taux:
            prevu = restant * taux / 100 / par_an
            if abs(inte - prevu) > max(1.0, 0.1 * prevu):
                points.append(f"intérêts du {x['date']} : {inte:.2f} lus, environ {prevu:.2f} attendus")
        restant -= cap
    return points


def controles(emprunts, echeances):
    rapport = []
    ok = True
    nums_emprunts = {int(e["num"]) for e in emprunts}

    # Échéances orphelines
    nums_ech = {int(ec["num"]) for ec in echeances}
    orphelins = nums_ech - nums_emprunts
    if orphelins:
        ok = False
        rapport.append(f"  [ERREUR] Échéances rattachées à un emprunt inexistant : {sorted(orphelins)}")

    for e in emprunts:
        num = int(e["num"])
        motif = e.get("motif", "")
        ech = [ec for ec in echeances if int(ec["num"]) == num]
        montant = nombre(e.get("montant"), "montant")
        somme_cap = sum(nombre(ec.get("rbt_capital"), "capital") for ec in ech)
        somme_int = sum(nombre(ec.get("montant_int"), "intérêts") for ec in ech)
        somme_ass = sum(nombre(ec.get("montant_ass"), "assurance") for ec in ech)
        nb = len(ech)
        duree = e.get("duree")

        rapport.append(f"  Emprunt n°{num} — {motif}")
        rapport.append(f"    Montant emprunté         : {montant:,.2f} €".replace(",", " "))
        rapport.append(f"    Capital remboursé (somme): {somme_cap:,.2f} €".replace(",", " "))
        ecart = somme_cap - montant
        tol = max(1.0, 0.01 * nb)
        if abs(ecart) <= tol:
            rapport.append(f"    -> Écart capital/montant : {ecart:+.2f} € (OK, tolérance ±{tol:.2f})")
        else:
            ok = False
            rapport.append(f"    -> [ALERTE] Écart capital/montant : {ecart:+.2f} € (> tolérance ±{tol:.2f})")
            rapport.append(f"       Vérifier la dernière échéance ou un capital restant dû non amorti.")

        rapport.append(f"    Total intérêts           : {somme_int:,.2f} €".replace(",", " "))
        rapport.append(f"    Total assurance          : {somme_ass:,.2f} €".replace(",", " "))
        rapport.append(f"    Nombre d'échéances       : {nb}")

        if duree not in (None, "") and e.get("type_remboursement", "Mois").lower().startswith("mois"):
            if int(duree) != nb:
                ok = False
                rapport.append(f"    -> [ALERTE] Durée déclarée ({duree}) ≠ nb d'échéances ({nb}).")
            else:
                rapport.append(f"    -> Durée cohérente avec le nombre d'échéances.")

        # 1re échéance vs Echeance1
        if ech:
            premiere = ech[0].get("date", "")
            attendue = e.get("echeance1", "")
            if attendue and premiere and premiere != attendue:
                ok = False
                rapport.append(f"    -> [ALERTE] 1re échéance ({premiere}) ≠ Echeance1 déclarée ({attendue}).")

        points = controle_lignes(e, ech)
        for p in points[:10]:
            rapport.append(f"    -> [ALERTE] {p}.")
        if len(points) > 10:
            rapport.append(f"    -> [ALERTE] et {len(points) - 10} autre(s) ligne(s) à relire.")
        if points:
            ok = False

        if montant <= 0:
            ok = False
            rapport.append(f"    -> [ERREUR] Montant emprunté nul ou négatif.")
        rapport.append("")

    return ok, rapport


# --- Programme principal ------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="Génère le ZIP d'import emprunt MyUnisoft.")
    ap.add_argument("json", help="Fichier JSON décrivant emprunt(s) et échéances.")
    ap.add_argument("-o", "--output", help="Chemin du ZIP de sortie.")
    args = ap.parse_args()

    try:
        data = json.loads(Path(args.json).read_text(encoding="utf-8"))
    except (OSError, ValueError) as ex:
        sys.exit(f"ERREUR : fichier JSON illisible ({ex}).")
    nom_dossier = slug_dossier(data.get("nom_dossier", "Dossier"))
    emprunts = data.get("emprunts", [])
    echeances = data.get("echeances", [])

    try:
        preparer(emprunts, echeances)
    except DonneeInvalide as ex:
        sys.exit(f"ERREUR : {ex} Aucun ZIP produit.")

    csv_emprunts = build_emprunts_csv(emprunts)
    csv_echeances = build_echeances_csv(echeances)

    # Noms de fichiers (le "é" de Echéances sera encodé CP850 dans le ZIP)
    nom_fic_emprunts = f"Emprunts_{nom_dossier}.csv"
    nom_fic_echeances = f"Echéances_{nom_dossier}.csv"

    out = args.output or f"Import_emprunt_{nom_dossier}.zip"
    out_path = Path(out)

    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for nom, contenu in [
            (nom_fic_emprunts, csv_emprunts),
            (nom_fic_echeances, csv_echeances),
        ]:
            zi = _CP850ZipInfo(nom)
            zi.compress_type = zipfile.ZIP_DEFLATED
            # encodage du CONTENU en latin-1 (caractères non encodables remplacés)
            zf.writestr(zi, contenu.encode("latin-1", errors="replace"))

    ok, rapport = controles(emprunts, echeances)

    print("=" * 64)
    print("  RAPPORT DE CONTRÔLE — Import emprunt MyUnisoft")
    print(f"  Dossier : {data.get('nom_dossier', 'Dossier')}")
    print("=" * 64)
    print("\n".join(rapport))
    print("-" * 64)
    print(f"  Fichiers générés dans le ZIP :")
    print(f"    - {nom_fic_emprunts}")
    print(f"    - {nom_fic_echeances}")
    print(f"  ZIP : {out_path.resolve()}")
    if ok:
        print("  STATUT : ✓ Contrôles OK — prêt à importer dans MyUnisoft.")
    else:
        print("  STATUT : ⚠ Anomalies détectées — vérifier avant import (voir ci-dessus).")
    print("=" * 64)

    # code retour : 0 si OK, 2 si points à vérifier (le ZIP est généré)
    sys.exit(0 if ok else 2)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Génère un fichier ASCII séquentiel QuadraIMMO (import immobilisations MyUnisoft)
à partir d'un JSON décrivant le dossier et ses immobilisations.

Usage :
    python3 build_immo_quadra.py entree.json -o "IMMO_<Dossier>.txt"

Le fichier produit :
  - est à POSITIONS FIXES (chaque enregistrement fait 480 caractères) ;
  - encode les montants en centimes, cadrés à droite, complétés de zéros ;
  - encode les dates au format JJMMAA ;
  - encode les taux ×100 sur 5 caractères (5 % -> 00500 ; 33,33 % -> 03333) ;
  - est écrit en latin-1 (ISO-8859-1), fins de ligne CRLF.

Il exécute aussi des contrôles de cohérence et affiche un rapport.

Code retour : 0 = contrôles bons ; 2 = fichier produit mais à vérifier ;
1 = donnée inutilisable, aucun fichier produit.
"""

import argparse
import json
import sys
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

# ---------------------------------------------------------------------------
# Constantes de format
# ---------------------------------------------------------------------------

ENCODING = "latin-1"
NEWLINE = "\r\n"
IMMO_LEN = 480          # longueur totale d'un enregistrement immobilisation
CONST_LEN = 180         # longueur totale de l'enregistrement constantes (ID)

# ---------------------------------------------------------------------------
# Aides de formatage de champs
# ---------------------------------------------------------------------------


# Caractères absents du latin-1, remplacés par leur équivalent
EQUIVALENTS = str.maketrans({"\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-",
                             "\u2014": "-", "\u2026": "...", "\u0153": "oe", "\u0152": "OE", "\u20ac": "EUR",
                             "\u202f": " ", "\u00a0": " "})


def nombre(value, champ="Montant"):
    """Nombre du JSON (25000, 25000.5, "25 000,50") -> Decimal. Vide -> 0."""
    if value is None or value == "":
        return Decimal(0)
    s = "".join(str(value).split()).replace("\u202f", "").replace("€", "").replace("%", "").replace(",", ".")
    try:
        d = Decimal(s)
        if d.is_finite():
            return d
    except InvalidOperation:
        pass
    raise ValueError(f"{champ} illisible : {value!r}")


def txt(value, length):
    """Texte cadré à gauche, complété d'espaces, tronqué à `length`."""
    s = "" if value is None else str(value).translate(EQUIVALENTS)
    s = s.encode(ENCODING, errors="replace").decode(ENCODING)
    # neutraliser retours et caractères de séparation parasites
    s = s.replace("\n", " ").replace("\r", " ").replace("\t", " ")
    return s[:length].ljust(length)


def montant_centimes(value, length=13):
    """Montant (euros) -> centimes, cadré à droite, complété de zéros.
    Exemple : 2002,50 -> 0000000200250. None/absence -> zéros."""
    cents = int((nombre(value) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    if cents < 0:
        # QuadraIMMO ne gère pas de signe : écrire 0 cacherait une erreur.
        raise ValueError(f"Montant négatif impossible dans ce format : {value}")
    s = str(cents)
    if len(s) > length:
        raise ValueError(f"Montant trop grand pour {length} car. : {value}")
    return s.zfill(length)


def date_jjmmaa(value, blank_if_empty=True):
    """Accepte 'JJ/MM/AAAA', 'JJ-MM-AAAA', 'JJMMAA', 'AAAA-MM-JJ' ou datetime.
    Renvoie 6 caractères JJMMAA. Vide -> 6 espaces (ou '000000')."""
    if value is None or value == "":
        return ("      " if blank_if_empty else "000000")
    if isinstance(value, datetime):
        return value.strftime("%d%m%y")
    s = str(value).strip()
    for fmt in ("%d%m%y", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d.%m.%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).strftime("%d%m%y")
        except ValueError:
            continue
    raise ValueError(f"Date non reconnue : {value!r}")


def taux5(pct):
    """Taux en % -> ×100 sur 5 caractères. 5 -> 00500 ; 33,33 -> 03333."""
    if pct is None or pct == "":
        return "00000"
    v = int((nombre(pct, "Taux") * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return str(v).zfill(5)


def duree3(years):
    """Durée en années sur 3 caractères. 20 -> 020."""
    if years is None or years == "":
        return "000"
    return str(int(round(nombre(years, "Durée")))).zfill(3)


def annees3(n):
    if n is None or n == "":
        return "000"
    return str(int(round(nombre(n, "Années amorties")))).zfill(3)


def coef_old(coef):
    """Coefficient dégressif ancienne zone (3 car.). 2,5 -> 025 ; 2 -> 020."""
    if coef is None or coef == "":
        return "000"
    return str(int(round(nombre(coef, "Coefficient") * 10))).zfill(3)


def coef_new(coef):
    """Coefficient dégressif nouvelle zone 2 décimales (3 car.). 2,25 -> 225."""
    if coef is None or coef == "":
        return "000"
    return str(int(round(nombre(coef, "Coefficient") * 100))).zfill(3)


def quantite5(q):
    if q is None or q == "":
        q = 1
    return str(int(round(nombre(q, "Quantité")))).zfill(5)


def cv3(v):
    if v is None or v == "":
        return "000"
    return str(int(round(nombre(v, "Puissance")))).zfill(3)


def co2_4(v):
    if v is None or v == "":
        return "0000"
    return str(int(round(nombre(v, "CO2")))).zfill(4)


def on(value, default="N"):
    """Champ O/N sur 1 caractère."""
    if value is None or value == "":
        return default
    s = str(value).strip().upper()
    return "O" if s in ("O", "OUI", "Y", "YES", "1", "TRUE") else "N"


# ---------------------------------------------------------------------------
# Placement à position fixe
# ---------------------------------------------------------------------------


def place(buf, start1, length, s):
    """Écrit `s` (déjà dimensionné à `length`) à la position `start1` (1-indexée)."""
    s = txt_exact(s, length)
    i = start1 - 1
    buf[i:i + length] = list(s)


def txt_exact(s, length):
    """Garantit une chaîne d'exactement `length` caractères."""
    s = "" if s is None else str(s)
    if len(s) < length:
        return s.ljust(length)
    return s[:length]


# ---------------------------------------------------------------------------
# Construction des enregistrements
# ---------------------------------------------------------------------------


def build_constantes(c):
    """Enregistrement constantes du dossier (facultatif). Débute par 'ID'."""
    buf = [" "] * CONST_LEN
    place(buf, 1, 2, "ID")
    place(buf, 3, 30, txt(c.get("nom_dossier"), 30))
    place(buf, 33, 30, txt(c.get("ad1"), 30))
    place(buf, 63, 30, txt(c.get("ad2"), 30))
    place(buf, 93, 30, txt(c.get("cp_ville"), 30))
    place(buf, 123, 20, txt(c.get("siret"), 20))
    place(buf, 143, 6, txt(c.get("rcom"), 6))
    place(buf, 149, 4, txt(c.get("naf"), 4))
    place(buf, 153, 6, date_jjmmaa(c.get("debut_ex_n")))
    place(buf, 159, 6, date_jjmmaa(c.get("fin_ex_n")))
    place(buf, 165, 6, date_jjmmaa(c.get("debut_ex_n1")))
    place(buf, 171, 6, date_jjmmaa(c.get("fin_ex_n1")))
    place(buf, 177, 2, txt(str(c.get("nb_mois_n", "")).zfill(2) if c.get("nb_mois_n") else "", 2))
    place(buf, 179, 2, txt(str(c.get("nb_mois_n1", "")).zfill(2) if c.get("nb_mois_n1") else "", 2))
    return "".join(buf)


def normalize_immo(im, index):
    """Complète les valeurs par défaut et champs dérivés d'une immobilisation."""
    r = dict(im)

    # N° d'immobilisation auto-incrémenté si absent
    if not r.get("num_immo"):
        r["num_immo"] = str(index + 1).zfill(5)
    else:
        r["num_immo"] = str(r["num_immo"]).zfill(5)

    valeur = nombre(r.get("valeur_ht"), "Valeur HT")

    # Base d'amortissement = valeur HT par défaut
    if r.get("base_amort") in (None, ""):
        r["base_amort"] = valeur

    # Type d'amortissement économique par défaut : Linéaire
    r["type_eco"] = (r.get("type_eco") or "L").upper()[:1]

    # Durée / taux économiques : dériver l'un de l'autre
    duree_eco = r.get("duree_eco")
    taux_eco = r.get("taux_eco")
    if r["type_eco"] != "N":
        if taux_eco in (None, "") and nombre(duree_eco, "Durée") > 0:
            taux_eco = round(100 / nombre(duree_eco), 2)
        if nombre(duree_eco, "Durée") == 0 and nombre(taux_eco, "Taux") > 0:
            duree_eco = int(round(100 / nombre(taux_eco)))
    r["duree_eco"] = duree_eco
    r["taux_eco"] = taux_eco

    # Volet fiscal : recopie de l'économique si non renseigné
    r.setdefault("type_fiscal", None)
    if not r.get("type_fiscal"):
        # recopie du type économique (y compris N = non amortissable)
        r["type_fiscal"] = r["type_eco"]
    r["type_fiscal"] = str(r["type_fiscal"]).upper()[:1]
    if r.get("duree_fiscal") in (None, ""):
        r["duree_fiscal"] = r["duree_eco"]
    if r.get("taux_fiscal") in (None, ""):
        r["taux_fiscal"] = r["taux_eco"]
    if r.get("coef_deg_fiscal") in (None, ""):
        r["coef_deg_fiscal"] = r.get("coef_deg_eco")
    if r.get("amort_ant_fiscal") in (None, ""):
        r["amort_ant_fiscal"] = r.get("amort_ant_eco", 0)
    if r.get("dotation_fiscal") in (None, ""):
        r["dotation_fiscal"] = r.get("dotation_eco", 0)

    amort_ant = nombre(r.get("amort_ant_eco"), "Amortissements antérieurs")
    dotation = nombre(r.get("dotation_eco"), "Dotation")

    # VNC = valeur - (amort antérieurs + dotation) par défaut
    if r.get("vnc") in (None, ""):
        r["vnc"] = max(valeur - amort_ant - dotation, Decimal(0))

    # État par défaut
    if not r.get("etat"):
        if r.get("date_cession"):
            r["etat"] = "C"   # cédée, même si elle est totalement amortie
        elif valeur > 0 and (amort_ant + dotation) >= valeur - Decimal("0.01"):
            r["etat"] = "A"   # amortie
        else:
            r["etat"] = "E"   # en cours
    r["etat"] = str(r["etat"]).upper()[:1]

    return r


def build_immo(r):
    """Construit un enregistrement immobilisation (480 caractères)."""
    buf = [" "] * IMMO_LEN

    place(buf, 1, 8, txt(r.get("compte"), 8))
    place(buf, 9, 5, txt_exact(str(r.get("num_immo")).zfill(5), 5))
    place(buf, 14, 30, txt(r.get("libelle"), 30))
    place(buf, 44, 30, txt(r.get("libelle2"), 30))
    place(buf, 74, 6, date_jjmmaa(r.get("date_acquisition")))
    place(buf, 80, 6, date_jjmmaa(r.get("date_mise_service")))
    place(buf, 86, 13, montant_centimes(r.get("valeur_ht")))
    place(buf, 99, 1, (r.get("etat") or "E")[:1])
    place(buf, 100, 5, quantite5(r.get("quantite")))
    # Volet ECONOMIQUE
    place(buf, 105, 3, duree3(r.get("duree_eco")))
    place(buf, 108, 3, annees3(r.get("annees_amorties_eco")))
    place(buf, 111, 13, montant_centimes(r.get("amort_ant_eco")))
    place(buf, 124, 1, (r.get("type_eco") or "L")[:1])
    place(buf, 125, 5, taux5(r.get("taux_eco")))
    place(buf, 130, 3, coef_old(r.get("coef_deg_eco")))
    place(buf, 133, 6, date_jjmmaa(r.get("date_cession")))
    place(buf, 139, 13, montant_centimes(r.get("prix_cession")))
    place(buf, 152, 13, montant_centimes(r.get("dotation_eco")))
    # Volet FISCAL
    place(buf, 165, 1, (r.get("type_fiscal") or "L")[:1])
    place(buf, 166, 3, duree3(r.get("duree_fiscal")))
    place(buf, 169, 5, taux5(r.get("taux_fiscal")))
    place(buf, 174, 3, coef_old(r.get("coef_deg_fiscal")))
    place(buf, 177, 3, annees3(r.get("annees_amorties_fiscal")))
    place(buf, 180, 13, montant_centimes(r.get("amort_ant_fiscal")))
    place(buf, 193, 13, montant_centimes(r.get("dotation_fiscal")))
    # Fournisseur / TP
    place(buf, 206, 30, txt(r.get("fournisseur"), 30))
    place(buf, 236, 1, on(r.get("taxe_pro"), default="O"))
    place(buf, 237, 13, montant_centimes(r.get("base_tp")))
    place(buf, 250, 13, montant_centimes(r.get("maximum_fiscal")))
    place(buf, 263, 5, txt(r.get("service"), 5))
    place(buf, 268, 13, montant_centimes(r.get("montant_tva")))
    # Coefficients dégressifs 2 décimales
    place(buf, 281, 3, coef_new(r.get("coef_deg_eco_2dec")))
    place(buf, 284, 3, coef_new(r.get("coef_deg_fiscal_2dec")))
    # DFI (régime agricole)
    place(buf, 287, 13, montant_centimes(r.get("dfi_montant")))
    place(buf, 300, 13, montant_centimes(r.get("dfi_amort_ant")))
    place(buf, 313, 13, montant_centimes(r.get("dfi_dotation")))
    # Zones diverses / analytique
    place(buf, 326, 10, txt(r.get("bureau"), 10))
    place(buf, 336, 10, txt(r.get("famille"), 10))
    place(buf, 346, 10, txt(r.get("centre_analytique"), 10))
    place(buf, 356, 10, txt(r.get("nature_analytique"), 10))
    place(buf, 366, 6, txt(r.get("num_ensemble"), 6))
    place(buf, 372, 10, txt(r.get("zone_libre_1"), 10))
    place(buf, 382, 10, txt(r.get("zone_libre_2"), 10))
    place(buf, 392, 10, txt(r.get("zone_libre_3"), 10))
    place(buf, 402, 13, montant_centimes(r.get("vnc")))
    # Véhicule (optionnel)
    veh = r.get("vehicule") or {}
    place(buf, 415, 10, txt(veh.get("immatriculation"), 10))
    place(buf, 425, 6, date_jjmmaa(veh.get("date_immat")))
    place(buf, 431, 6, date_jjmmaa(veh.get("date_mise_service")))
    place(buf, 437, 6, date_jjmmaa(veh.get("date_cession")))
    place(buf, 443, 4, co2_4(veh.get("co2")))
    place(buf, 447, 3, cv3(veh.get("puissance_cv")))
    place(buf, 450, 1, on(veh.get("gpl")))
    place(buf, 451, 1, on(veh.get("non_polluant")))
    place(buf, 452, 1, on(veh.get("hybride")))
    # Base d'amortissement / TVA
    place(buf, 453, 13, montant_centimes(r.get("base_amort")))
    place(buf, 466, 8, txt(r.get("compte_fournisseur"), 8))
    place(buf, 474, 2, txt(r.get("code_tva"), 2))
    place(buf, 476, 5, taux5(r.get("taux_tva")))

    return "".join(buf)


# ---------------------------------------------------------------------------
# Contrôles de cohérence
# ---------------------------------------------------------------------------


def jour(value):
    """Date lue, ou None si elle est absente."""
    s = date_jjmmaa(value).strip()
    return datetime.strptime(s, "%d%m%y") if s else None


def controles(immos):
    lignes = []
    nums = []
    for i, r in enumerate(immos):
        tag = f"#{i + 1} ({r.get('libelle') or r.get('num_immo')})"
        valeur = nombre(r.get("valeur_ht"))
        amort = nombre(r.get("amort_ant_eco"))
        dot = nombre(r.get("dotation_eco"))
        vnc = nombre(r.get("vnc"))

        if valeur <= 0:
            lignes.append(f"[ERREUR] {tag} : valeur HT nulle ou absente.")
        if not r.get("compte"):
            lignes.append(f"[ERREUR] {tag} : compte d'immobilisation absent.")
        elif not str(r.get("compte")).startswith("2"):
            lignes.append(f"[INFO]   {tag} : compte {r.get('compte')} hors classe 2 (à vérifier).")
        if len(str(r.get("compte") or "")) > 8:
            lignes.append(f"[ERREUR] {tag} : compte {r['compte']} de plus de 8 caractères, coupé dans le fichier.")
        if len(str(r.get("num_immo"))) > 5:
            lignes.append(f"[ERREUR] {tag} : n° d'immobilisation {r['num_immo']} de plus de 5 caractères, coupé dans le fichier.")
        if not r.get("date_mise_service"):
            lignes.append(f"[ALERTE] {tag} : date de mise en service absente.")
        achat, service, cession = (jour(r.get(c)) for c in ("date_acquisition", "date_mise_service", "date_cession"))
        if achat and service and service < achat:
            lignes.append(f"[INFO]   {tag} : mise en service avant l'acquisition.")
        if cession and (achat or service) and cession < (achat or service):
            lignes.append(f"[ALERTE] {tag} : cession avant l'acquisition.")
        if cession and r.get("etat") != "C":
            lignes.append(f"[ALERTE] {tag} : date de cession fournie mais état « {r.get('etat')} ».")
        if amort + dot > valeur + Decimal("0.01") and valeur > 0:
            lignes.append(
                f"[ALERTE] {tag} : amort. antérieurs + dotation ({amort + dot:.2f}) "
                f"> valeur HT ({valeur:.2f})."
            )
        # cohérence VNC
        vnc_theo = max(valeur - amort - dot, Decimal(0))
        if abs(vnc - vnc_theo) > Decimal("0.02"):
            lignes.append(
                f"[INFO]   {tag} : VNC fournie ({vnc:.2f}) ≠ valeur - amort - dotation "
                f"({vnc_theo:.2f})."
            )
        # cohérence taux linéaire / durée
        t = r.get("type_eco")
        duree = r.get("duree_eco")
        taux = r.get("taux_eco")
        if t == "L" and nombre(duree) > 0 and nombre(taux) > 0:
            # Une annuité linéaire pleine est un maximum : au-delà, cumul et dotation sont souvent confondus
            pleine = nombre(r.get("base_amort")) / nombre(duree)
            if dot > pleine + 1:
                lignes.append(f"[ALERTE] {tag} : dotation {dot:.2f} supérieure à une annuité pleine "
                              f"({pleine:.2f}). Cumul et dotation confondus ?")
            attendu = round(100 / nombre(duree), 2)
            if abs(nombre(taux) - attendu) > Decimal("0.5"):
                lignes.append(
                    f"[INFO]   {tag} : taux linéaire {taux}% ≠ 100/durée "
                    f"({attendu}% pour {duree} ans)."
                )
        nums.append(str(r.get("num_immo")))

    doublons = {n for n in nums if nums.count(n) > 1}
    if doublons:
        lignes.append(f"[ALERTE] N° d'immobilisation en double : {', '.join(sorted(doublons))}.")

    if not any(l.startswith("[ERREUR]") or l.startswith("[ALERTE]") for l in lignes):
        lignes.insert(0, "[OK]     Contrôles de cohérence passés (aucune erreur bloquante).")
    return lignes


# ---------------------------------------------------------------------------
# Programme principal
# ---------------------------------------------------------------------------


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("json_path", help="Fichier JSON d'entrée.")
    ap.add_argument("-o", "--output", default=None, help="Fichier de sortie (.txt).")
    args = ap.parse_args()

    try:
        with open(args.json_path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as ex:
        sys.exit(f"ERREUR : fichier JSON illisible ({ex}).")

    nom_dossier = data.get("nom_dossier", "DOSSIER")
    immos_in = data.get("immobilisations", [])
    if not immos_in:
        sys.exit("Aucune immobilisation dans le JSON (clé 'immobilisations').")

    immos, lignes = [], []
    # Enregistrement constantes uniquement si demandé (dossier non existant)
    if data.get("constantes"):
        c = dict(data["constantes"])
        c.setdefault("nom_dossier", nom_dossier)
        lignes.append(build_constantes(c))
    for i, im in enumerate(immos_in):
        try:
            r = normalize_immo(im, i)
            lignes.append(build_immo(r))
            immos.append(r)
        except ValueError as ex:
            sys.exit(f"ERREUR : immobilisation {i + 1} ({im.get('libelle', '?')}) : {ex}. Aucun fichier produit.")
    rapport = controles(immos)

    # Nom de fichier
    out = args.output
    if not out:
        safe = "".join(ch for ch in nom_dossier.upper() if ch.isalnum() or ch in " -_").strip().replace(" ", "_")
        out = f"IMMO_{safe}.txt"

    content = NEWLINE.join(lignes) + NEWLINE
    with open(out, "w", encoding=ENCODING, newline="") as f:
        f.write(content)

    # Rapport
    print("=" * 64)
    print(f"Fichier QuadraIMMO généré : {out}")
    print(f"Dossier          : {nom_dossier}")
    print(f"Immobilisations  : {len(immos)}")
    total = sum(nombre(r.get("valeur_ht")) for r in immos)
    print(f"Total valeur HT  : {total:,.2f} €".replace(",", " ").replace(".", ","))
    print(f"Encodage         : {ENCODING} | fins de ligne CRLF | 480 car./ligne")
    print("-" * 64)
    print("Contrôles de cohérence :")
    for l in rapport:
        print("  " + l)
    print("=" * 64)
    sys.exit(2 if any(l.startswith(("[ERREUR]", "[ALERTE]")) for l in rapport) else 0)


if __name__ == "__main__":
    main()

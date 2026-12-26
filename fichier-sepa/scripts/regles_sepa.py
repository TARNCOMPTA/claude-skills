#!/usr/bin/env python3
"""Règles communes : IBAN, BIC, ICS, caractères admis, jours bancaires.

Usage : python regles_sepa.py IBAN_OU_ICS [IBAN_OU_ICS ...]
Dit pour chaque valeur si elle est valide. Code de sortie : 0 tout est valide, 1 sinon.
Un IBAN valide peut quand même appartenir à quelqu'un d'autre : la clé ne vérifie que la frappe.
"""
import argparse
import re
import sys
import unicodedata
from datetime import date, timedelta

# Longueur de l'IBAN par pays de la zone SEPA (liste EPC409-09, longueurs du registre IBAN)
LONGUEURS = dict(AT=20, BE=16, BG=22, HR=21, CY=28, CZ=24, DK=18, EE=20, FI=18, FR=27, DE=22, GR=27, HU=28, IS=26, IE=22, IT=27, LV=21, LI=21, LT=20, LU=20,
                 MT=31, NL=18, NO=15, PL=28, PT=25, RO=24, SK=24, SI=19, ES=24, SE=24,
                 AL=28, AD=24, CH=21, GB=22, GI=23, MC=27, MD=24, ME=22, MK=19, RS=22, SM=27, VA=22)
# Pays SEPA hors Espace économique européen : adresse et BIC obligatoires
HORS_EEE = {"AL", "AD", "CH", "GB", "GI", "MC", "MD", "ME", "MK", "RS", "SM", "VA"}
MONTANT_MAX = 999_999_999.99

ADMIS = re.compile(r"[A-Za-z0-9/\-?:().,'+ ]*")
REMPLACE = {"&": " et ", "œ": "oe", "Œ": "OE", "æ": "ae", "Æ": "AE", "ß": "ss", "ø": "o", "Ø": "O", "ł": "l", "Ł": "L", "đ": "d", "’": "'", "‘": "'", "`": "'",
            "–": "-", "—": "-", "_": "-", "°": " ", "º": " ", "€": " EUR ", ";": ",", "@": "(a)", "\u00a0": " ", "\u202f": " "}


def serre(valeur):
    """Retire espaces et tirets d'un identifiant bancaire, et le préfixe « IBAN »."""
    v = re.sub(r"[\s\u00a0\u202f.\-]", "", str(valeur or "")).upper()
    return v[4:] if v.startswith("IBAN") else v


def mod97(texte):
    return int("".join(str(int(c, 36)) for c in texte)) % 97


def erreur_iban(iban):
    """Rend None si l'IBAN est valide, sinon la raison."""
    if not iban:
        return "IBAN absent"
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]+", iban):
        return f"IBAN illisible ({iban})"
    if iban[:2] not in LONGUEURS:
        return f"IBAN hors zone SEPA ({iban[:2]})"
    if len(iban) != LONGUEURS[iban[:2]]:
        return f"IBAN de {len(iban)} caractères au lieu de {LONGUEURS[iban[:2]]} ({iban})"
    if mod97(iban[4:] + iban[:4]) != 1:
        return f"clé de l'IBAN fausse, faute de frappe probable ({iban})"
    return None


def cle_rib_fausse(iban):
    """Second contrôle des IBAN français et monégasques : la clé RIB (2 derniers chiffres)."""
    if iban[:2] not in ("FR", "MC"):
        return False
    table = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "12345678912345678923456789")
    c = iban[4:].translate(table)
    if not c.isdigit():
        return False
    banque, guichet, compte, cle = int(c[:5]), int(c[5:10]), int(c[10:21]), int(c[21:23])
    return cle != 97 - (89 * banque + 15 * guichet + 3 * compte) % 97


def bic_valide(bic):
    return bool(re.fullmatch(r"[A-Z]{4}[A-Z]{2}[A-Z0-9]{2}([A-Z0-9]{3})?", bic))


def erreur_ics(ics):
    """Identifiant créancier SEPA : pays, clé, code activité (hors clé), identifiant national."""
    if not ics:
        return "identifiant créancier SEPA (ICS) absent"
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{3}[A-Z0-9]{1,28}", ics):
        return f"ICS illisible ({ics})"
    if ics[:2] == "FR" and len(ics) != 13:
        return f"ICS français de {len(ics)} caractères au lieu de 13 ({ics})"
    if mod97(ics[7:] + ics[:4]) != 1:
        return f"clé de l'ICS fausse ({ics})"
    return None


def nettoie(texte):
    """Texte réduit au jeu de caractères admis par les banques (sans accents ni symboles)."""
    t = "".join(REMPLACE.get(c, c) for c in str(texte or ""))
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = "".join(c if ADMIS.fullmatch(c) else " " for c in t)
    return re.sub(r"\s+", " ", t).strip()


def erreur_reference(ref, nom="référence"):
    """Règles EPC des références et identifiants : caractères, 35 au plus, pas de / au bord ni //."""
    if len(ref) > 35:
        return f"{nom} de plus de 35 caractères ({ref})"
    if not ADMIS.fullmatch(ref):
        return f"{nom} avec un caractère non admis ({ref})"
    if ref.startswith("/") or ref.endswith("/") or "//" in ref:
        return f"{nom} : « / » au début, à la fin ou doublé ({ref})"
    return None


def paques(an):
    a, b, c = an % 19, an // 100, an % 100
    d = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    e = (32 + 2 * (b % 4) + 2 * (c // 4) - d - c % 4) % 7
    f = d + e - 7 * ((a + 11 * d + 22 * e) // 451) + 114
    return date(an, f // 31, f % 31 + 1)


def ouvre(jour):
    """Jour d'ouverture du système européen de paiement (calendrier TARGET)."""
    p = paques(jour.year)
    return jour.weekday() < 5 and (jour.month, jour.day) not in {(1, 1), (5, 1), (12, 25), (12, 26)} and jour not in (p - timedelta(days=2), p + timedelta(days=1))


def ouvre_suivant(jour):
    while not ouvre(jour):
        jour += timedelta(days=1)
    return jour


def groupe(iban):
    return " ".join(iban[i:i + 4] for i in range(0, len(iban), 4))


def euros(montant):
    return f"{montant:,.2f}".replace(",", " ").replace(".", ",") + " €"


def main():
    p = argparse.ArgumentParser(description="Vérifie la clé d'IBAN ou d'identifiants créanciers SEPA (ICS).")
    p.add_argument("valeurs", nargs="+", metavar="IBAN_OU_ICS")
    code = 0
    for brut in p.parse_args().valeurs:
        v = serre(brut)
        est_ics = len(v) == 13 and v[:2] == "FR" or "ZZZ" in v[4:7]
        erreur = erreur_ics(v) if est_ics else erreur_iban(v)
        if not erreur and not est_ics and cle_rib_fausse(v):
            erreur = "clé RIB fausse"
        print(f"{'ICS' if est_ics else 'IBAN'} {v if est_ics else groupe(v)} : {erreur or 'valide'}")
        code = 1 if erreur else code
    sys.exit(code)


if __name__ == "__main__":
    main()

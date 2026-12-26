#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
verifie_cfonb120.py — Contrôle indépendant d'un fichier CFONB 120 (« EBICS »)
et affichage lisible de son contenu. À lancer systématiquement sur tout fichier
généré AVANT de le livrer, et utilisable aussi pour inspecter un fichier reçu
d'une banque.

Usage : python3 verifie_cfonb120.py fichier.txt
Sortie : liste des relevés et mouvements décodés + résultat des contrôles.
Code retour 0 si tout est conforme, 1 sinon.

Contrôles effectués :
  - enregistrements de 120 caractères exactement, jeu de caractères autorisé ;
  - structure 01 (ancien solde) ... 04/05 ... 07 (nouveau solde) par relevé ;
  - montants décodables (dernier caractère { A-I pour crédit, } J-R pour débit) ;
  - dates JJMMAA valides ; cohérence banque/guichet/compte dans chaque relevé ;
  - ÉQUATION : ancien solde + somme des mouvements = nouveau solde.
"""
import argparse
import re
import sys
from datetime import datetime
from decimal import Decimal

CODE_CREDIT = "{ABCDEFGHI"
CODE_DEBIT = "}JKLMNOPQR"
CHARS_OK = re.compile(r"^[A-Z0-9 *\-./(){}]*$")

erreurs = []


def erreur(msg):
    erreurs.append(msg)


def decode_montant(z, ou):
    """Zone de 14 caractères -> centimes signés."""
    corps, dernier = z[:-1], z[-1]
    if not corps.isdigit():
        erreur("%s : zone montant illisible « %s »" % (ou, z))
        return 0
    if dernier in CODE_CREDIT:
        return int(corps + str(CODE_CREDIT.index(dernier)))
    if dernier in CODE_DEBIT:
        return -int(corps + str(CODE_DEBIT.index(dernier)))
    erreur("%s : dernier caractère du montant « %s » hors table de codage" % (ou, dernier))
    return 0


def decode_date(z, ou):
    try:
        return datetime.strptime(z, "%d%m%y").date()
    except ValueError:
        erreur("%s : date JJMMAA invalide « %s »" % (ou, z))
        return None


def eur(centimes):
    return Decimal(centimes) / 100


def lit_enregistrements(chemin):
    with open(chemin, "rb") as f:
        brut = f.read()
    texte = brut.decode("ascii", errors="replace")
    if "�" in texte:
        erreur("le fichier contient des octets non ASCII")
    lignes = [l for l in texte.replace("\r\n", "\n").replace("\r", "\n").split("\n") if l != ""]
    if len(lignes) == 1 and len(lignes[0]) > 120 and len(lignes[0]) % 120 == 0:
        # flux continu sans séparateur : découpage tous les 120 caractères
        l = lignes[0]
        lignes = [l[i:i + 120] for i in range(0, len(l), 120)]
    return lignes


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("fichier", help="fichier CFONB 120 à contrôler")
    chemin = p.parse_args().fichier
    try:
        lignes = lit_enregistrements(chemin)
    except OSError as ex:
        sys.exit("Fichier illisible : %s" % ex)
    if not lignes:
        print("Fichier vide.")
        sys.exit(1)

    releves, courant = [], None
    for n, l in enumerate(lignes, 1):
        ou = "ligne %d" % n
        if len(l) != 120:
            erreur("%s : %d caractères au lieu de 120" % (ou, len(l)))
            continue
        if not CHARS_OK.match(l):
            erreur("%s : caractères hors jeu autorisé (A-Z 0-9 espace * - . / ( ) { })" % ou)
        code, banque, guichet, compte = l[0:2], l[2:7], l[11:16], l[21:32]
        if code == "01":
            if courant is not None:
                erreur("%s : enregistrement 01 sans 07 pour le relevé précédent" % ou)
            courant = dict(banque=banque, guichet=guichet, compte=compte,
                           devise=l[16:19], date_si=decode_date(l[34:40], ou),
                           si=decode_montant(l[90:104], ou), mouvements=[])
        elif code == "04":
            if courant is None:
                erreur("%s : mouvement 04 sans enregistrement 01 préalable" % ou)
                continue
            if (banque, guichet, compte) != (courant["banque"], courant["guichet"], courant["compte"]):
                erreur("%s : coordonnées bancaires différentes de l'enregistrement 01" % ou)
            courant["mouvements"].append(dict(
                cib=l[32:34], date=decode_date(l[34:40], ou),
                date_valeur=decode_date(l[42:48], ou),
                libelle=l[48:79].rstrip(), centimes=decode_montant(l[90:104], ou),
                complements=[]))
        elif code == "05":
            if courant is None or not courant["mouvements"]:
                erreur("%s : complément 05 sans mouvement 04 préalable" % ou)
                continue
            qualif, info = l[45:48].strip(), l[48:118].rstrip()
            courant["mouvements"][-1]["complements"].append(
                info if qualif in ("LIB", "") else "[%s] %s" % (qualif, info))
        elif code == "07":
            if courant is None:
                erreur("%s : enregistrement 07 sans 01" % ou)
                continue
            courant["date_sf"] = decode_date(l[34:40], ou)
            courant["sf"] = decode_montant(l[90:104], ou)
            releves.append(courant)
            courant = None
        else:
            # Autres codes : tolérés par les intégrateurs, signalés seulement.
            print("Note : %s ignorée (code enregistrement « %s »)." % (ou, code))
    if courant is not None:
        erreur("relevé sans enregistrement 07 (nouveau solde) final")

    for i, r in enumerate(releves, 1):
        print("Relevé %d — banque %s guichet %s compte %s (%s)" %
              (i, r["banque"], r["guichet"], r["compte"].strip(), r["devise"]))
        print("  Ancien solde  %s : %+10.2f" % (r["date_si"], eur(r["si"])))
        debits = credits = 0
        for m in r["mouvements"]:
            c = m["centimes"]
            debits += -c if c < 0 else 0
            credits += c if c > 0 else 0
            print("  %s  %-2s %-31s %+10.2f" % (m["date"], m["cib"], m["libelle"], eur(c)))
            for comp in m["complements"]:
                print("      %s" % comp)
        print("  Nouveau solde %s : %+10.2f   (%d mvts, débits %.2f / crédits %.2f)" %
              (r.get("date_sf"), eur(r.get("sf", 0)), len(r["mouvements"]),
               eur(debits), eur(credits)))
        total = sum(m["centimes"] for m in r["mouvements"])
        if r["si"] + total != r.get("sf"):
            erreur("relevé %d : équation NON vérifiée — %.2f + %.2f = %.2f, "
                   "or nouveau solde lu = %.2f (écart %+.2f)" %
                   (i, eur(r["si"]), eur(total), eur(r["si"] + total),
                    eur(r.get("sf", 0)), eur(r.get("sf", 0) - r["si"] - total)))
        else:
            print("  Équation vérifiée : ancien solde + mouvements = nouveau solde")
        if r["date_si"] and r.get("date_sf") and r["date_si"] > r["date_sf"]:
            erreur("relevé %d : dates de solde incohérentes" % i)
        for m in r["mouvements"]:
            if m["date"] and r["date_si"] and r.get("date_sf") and \
               not (r["date_si"] < m["date"] <= r["date_sf"]):
                print("  AVERTISSEMENT : mouvement du %s hors période du relevé" % m["date"])

    if not releves:
        erreur("aucun relevé complet (01 ... 07) trouvé dans le fichier")
    print()
    if erreurs:
        print("NON CONFORME — %d erreur(s) :" % len(erreurs))
        for e in erreurs:
            print("  ✗", e)
        sys.exit(1)
    print("CONFORME — fichier CFONB 120 valide (%d relevé(s), %d enregistrement(s))."
          % (len(releves), len(lignes)))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Épreuve des contrôles : un FEC fictif sain, dans lequel on injecte une erreur à la fois.

    python tests/test_controles.py              vérifie que chaque erreur est détectée, et que le FEC sain ne déclenche rien
    python tests/test_controles.py --ecrire D   écrit dans D les FEC fictifs utilisés comme exemples

L'entreprise, les tiers et les montants sont inventés.
"""
import argparse
import copy
import sys
import tempfile
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from controle_fec import FORME, controler  # noqa: E402
from controles_ecritures import REGISTRE  # noqa: E402
from lecture_fec import CHAMPS, INFO, FecIllisible  # noqa: E402

SIREN = "123456782"
SEULE_INFO = {"C03", "F12", "F13", "K06", "P09", "T06"}   # points signalés sans être une anomalie
JOURNAUX = {"AN": "A-nouveaux", "VE": "Ventes", "AC": "Achats", "BQ": "Banque", "CA": "Caisse", "PA": "Paie", "OD": "Opérations diverses"}
LIB = {"101000": "Capital", "106100": "Réserve légale", "106800": "Autres réserves", "120000": "Résultat de l'exercice", "164000": "Emprunt banque",
       "215400": "Matériel industriel", "281540": "Amortissement matériel", "370000": "Stock de marchandises", "401000": "Fournisseurs", "408100": "Factures non parvenues",
       "411000": "Clients", "421000": "Personnel, rémunérations dues", "431000": "Urssaf", "444000": "État, impôt sur les bénéfices", "445510": "TVA à décaisser",
       "445660": "TVA déductible", "445710": "TVA collectée 20 %", "455100": "Compte courant gérant", "486000": "Charges constatées d'avance", "512000": "Banque", "530000": "Caisse",
       "580000": "Virements internes", "603700": "Variation de stock", "606100": "Électricité", "606400": "Fournitures de bureau", "607000": "Achats de marchandises",
       "613200": "Locations immobilières", "625700": "Réceptions", "626000": "Téléphone", "641100": "Salaires", "645100": "Cotisations Urssaf", "661100": "Intérêts d'emprunt",
       "681120": "Dotations aux amortissements", "695000": "Impôt sur les bénéfices", "151100": "Provision pour litige", "471000": "Compte d'attente", "606300": "Petit équipement", "625100": "Voyages et déplacements", "671200": "Pénalités et amendes", "707000": "Ventes de marchandises"}
TIERS = {"C001": "BOULANGERIE FICTIVE", "C002": "GARAGE IMAGINAIRE", "C003": "MAIRIE DE NULLEPART", "C004": "HOTEL INVENTE", "F001": "GROSSISTE FICTIF", "F002": "SCI DU BAIL FICTIF",
         "F003": "TELECOM FICTIF", "F004": "ENERGIE FICTIVE", "F005": "PAPETERIE FICTIVE"}


def ligne(cpt, m, aux="", let=""):
    """Montant en centimes, positif au débit."""
    return {"cpt": cpt, "clib": LIB.get(cpt, cpt), "aux": aux, "alib": TIERS.get(aux, aux), "m": m, "let": let}


def ecriture(j, d, piece, lib, *lignes, valide=None):
    v = valide or (date(d.year + d.month // 12, d.month % 12 + 1, 1) + timedelta(days=14))
    return {"j": j, "jlib": JOURNAUX[j], "d": d, "piece": piece, "pdate": d, "lib": lib, "v": v, "l": list(lignes)}


def soldes(ecritures):
    s = defaultdict(int)
    for e in ecritures:
        for o in e["l"]:
            s[(o["cpt"], o["aux"])] += o["m"]
    return s


def exercice(an, ouverture, croissance=100):
    """Une année complète d'une petite SARL de négoce, clôture comprise. ouverture : {(compte, auxiliaire): solde}."""
    E, lettre = [], iter(f"{a}{b}{c}" for a in "ABC" for b in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    jour1 = date(an, 1, 1)
    E.append(ecriture("AN", jour1, "AN", "A nouveaux", *[ligne(c, m, a) for (c, a), m in sorted(ouverture.items()) if m], valide=date(an, 1, 2)))
    o = defaultdict(int, ouverture)
    a_payer, a_recevoir = [], []
    for (c, a), m in sorted(ouverture.items()):
        if c == "411000" and m:
            a_recevoir.append((a, m, "Solde anterieur", None))
        if c == "401000" and m:
            a_payer.append((a, -m, "Solde anterieur", None))
    # Extournes des régularisations de l'ouverture
    if o[("408100", "")]:
        E.append(ecriture("OD", jour1, "EXT1", "Extourne facture non parvenue", ligne("408100", -o[("408100", "")]), ligne("606100", o[("408100", "")])))
        E.append(ecriture("OD", jour1, "EXT2", "Extourne charge constatee d'avance", ligne("486000", -o[("486000", "")]), ligne("613200", o[("486000", "")])))
    dus = {"421000": -o[("421000", "")], "431000": -o[("431000", "")], "445510": -o[("445510", "")]}
    n = 0
    for mois in range(1, 13):
        def j(k, mm=mois):
            return date(an, mm, k)
        for i, (a, ttc, ref, l) in enumerate(a_recevoir):
            let = l or next(lettre)
            E.append(ecriture("BQ", j(8 + i % 9), f"REM{mois:02d}{i + 1}", f"Virement {TIERS[a]}", ligne("512000", ttc), ligne("411000", -ttc, a, let if l else "")))
        for i, (a, ttc, ref, l) in enumerate(a_payer):
            E.append(ecriture("BQ", j(12 + i % 9), f"VIR{mois:02d}{i + 1}", f"Reglement {TIERS[a]}", ligne("401000", ttc, a, l or ""), ligne("512000", -ttc)))
        a_recevoir, a_payer = [], []
        for c, lib, k in (("421000", "Salaires", 5), ("431000", "Urssaf", 15), ("445510", "TVA", 20)):
            if dus[c] > 0:
                E.append(ecriture("BQ", j(k), f"PRL{mois:02d}{c[:3]}", f"Paiement {lib}", ligne(c, dus[c]), ligne("512000", -dus[c])))
        for k in (5, 14, 23):
            n += 1
            a, ht = f"C00{n % 4 + 1}", (310_000 + 1_700 * ((n * 7) % 11) + 900 * mois) * croissance // 100
            l, tva = next(lettre), round(ht * 0.2)
            E.append(ecriture("VE", j(k), f"F{an}-{n:04d}", f"Facture {TIERS[a]}", ligne("411000", ht + tva, a, l if mois < 12 else ""), ligne("707000", -ht), ligne("445710", -tva)))
            a_recevoir.append((a, ht + tva, f"F{an}-{n:04d}", l))
        for a, c, ht, k in (("F001", "607000", 410_000 + 2_300 * mois, 9), ("F002", "613200", 90_000, 1), ("F003", "626000", 4_500 + mois * 10, 18), ("F004", "606100", 21_000 + 350 * mois, 25), ("F005", "606400", 3_200 + 45 * mois, 27)):
            l, tva = next(lettre), round(ht * 0.2)
            E.append(ecriture("AC", j(k), f"{a}-{an}{mois:02d}", f"{TIERS[a]} facture {mois:02d}/{an}", ligne(c, ht), ligne("445660", tva), ligne("401000", -ht - tva, a, l if mois < 12 else "")))
            a_payer.append((a, ht + tva, "", l))
        E.append(ecriture("PA", j(28), f"PAIE{mois:02d}", f"Paie {mois:02d}/{an}", ligne("641100", 210_000), ligne("645100", 75_000), ligne("421000", -165_000), ligne("431000", -120_000)))
        dus = {"421000": 165_000, "431000": 120_000}
        E.append(ecriture("BQ", j(10), f"PRET{mois:02d}", "Echeance emprunt", ligne("164000", 50_000), ligne("661100", 6_000 - 100 * mois), ligne("512000", -56_000 + 100 * mois)))
        E.append(ecriture("BQ", j(2), f"RET{mois:02d}", "Retrait especes", ligne("580000", 10_000), ligne("512000", -10_000)))
        E.append(ecriture("CA", j(2), f"RET{mois:02d}", "Retrait especes", ligne("530000", 10_000), ligne("580000", -10_000)))
        E.append(ecriture("CA", j(17), f"TK{mois:02d}", "Cafe et boissons clients", ligne("625700", 6_000 + 100 * mois), ligne("530000", -6_000 - 100 * mois)))
        s = soldes([e for e in E if e["d"].month == mois and e["j"] in ("VE", "AC")])
        col, ded = -s[("445710", "")], s[("445660", "")]
        dus["445510"] = col - ded
        E.append(ecriture("OD", j(28), f"CA3-{mois:02d}", f"TVA {mois:02d}/{an}", ligne("445710", col), ligne("445660", -ded), ligne("445510", ded - col)))
        if mois == 5 and o[("444000", "")]:
            E.append(ecriture("BQ", j(15), "IS", "Solde impot societes", ligne("444000", -o[("444000", "")]), ligne("512000", o[("444000", "")])))
        if mois == 6 and o[("120000", "")]:
            r = -o[("120000", "")]
            leg = max(0, min(r // 20, 200_000 + o[("106100", "")]))
            E.append(ecriture("OD", j(20), "AGO", "Affectation du resultat", ligne("120000", r), *([ligne("106100", -leg)] if leg else []), ligne("106800", leg - r)))
    fin = date(an, 12, 31)
    inventaire = date(an + 1, 2, 20)
    s = soldes(E)
    stock = 900_000 + 45_000 * (an - 2023)
    E += [ecriture("OD", fin, "INV1", "Dotation materiel", ligne("681120", 400_000), ligne("281540", -400_000), valide=inventaire),
          ecriture("OD", fin, "INV2", "Annulation stock initial", ligne("603700", s[("370000", "")]), ligne("370000", -s[("370000", "")]), valide=inventaire),
          ecriture("OD", fin, "INV3", "Stock final", ligne("370000", stock), ligne("603700", -stock), valide=inventaire),
          ecriture("OD", fin, "INV4", "Facture non parvenue energie", ligne("606100", 23_000), ligne("408100", -23_000), valide=inventaire),
          ecriture("OD", fin, "INV5", "Loyer d'avance", ligne("486000", 30_000), ligne("613200", -30_000), valide=inventaire)]
    b = -sum(m for (c, _), m in soldes(E).items() if c[0] in "67")
    impot = round((min(b, 4_250_000) * 0.15 + max(0, b - 4_250_000) * 0.25) / 100) * 100
    E.append(ecriture("OD", fin, "INV6", "Impot societes", ligne("695000", impot), ligne("444000", -impot), valide=inventaire))
    return E


def suivante(E):
    """Bilan de clôture repris en ouverture."""
    r, s = defaultdict(int), soldes(E)
    for (c, a), m in s.items():
        r[("120000", "") if c[0] in "67" else (c, a)] += m
    return {k: v for k, v in r.items() if v}


def texte(E, sep="\t"):
    """Le FEC au format de l'article A47 A-1, écritures numérotées dans l'ordre de validation."""
    L = [sep.join(CHAMPS)]
    for n, e in enumerate(sorted(E, key=lambda e: (e["v"], e["d"])), 1):
        for o in e["l"]:
            f = f"{abs(o['m']) // 100},{abs(o['m']) % 100:02d}"
            L.append(sep.join([e["j"], e["jlib"], str(e.get("num", n)), f"{e.get('d2', {}).get(o['cpt'], e['d']):%Y%m%d}", o["cpt"], o["clib"], o["aux"], o["alib"], e["piece"], f"{e['pdate']:%Y%m%d}", e["lib"],
                               f if o["m"] > 0 else "0,00", f if o["m"] < 0 else "0,00", o["let"], f"{e['v']:%Y%m%d}" if o["let"] else "", f"{e['v']:%Y%m%d}", "", ""]))
    return "\r\n".join(L) + "\r\n"


def societe():
    """Deux exercices enchaînés de l'entreprise fictive : (2024, 2025)."""
    o = {("101000", ""): -2_000_000, ("106100", ""): -120_000, ("106800", ""): -1_400_000, ("164000", ""): -3_000_000, ("215400", ""): 4_000_000, ("281540", ""): -800_000, ("370000", ""): 900_000,
         ("455100", ""): -500_000, ("530000", ""): 30_000}
    o[("512000", "")] = -sum(o.values())
    a = exercice(2024, o)
    return a, exercice(2025, suivante(a), 103)


# -- Erreurs injectées -----------------------------------------------------------------------
def trouver(E, piece):
    return next(e for e in E if e["piece"] == piece)


def ajout(*lignes, j="OD", d=date(2025, 6, 10), piece="X1", lib="Ecriture ajoutee"):
    """Mutation : ajoute une écriture."""
    return lambda E: E.append(ecriture(j, d, piece, lib, *[ligne(*l) for l in lignes]))


def ouvrir(**comptes):
    """Mutation : ajoute des soldes à l'ouverture, équilibrés par la banque."""
    def f(E):
        an = trouver(E, "AN")
        for c, m in comptes.items():
            an["l"] += [ligne(c[1:], m), ligne("512000", -m)]
    return f


def change(piece, **k):
    return lambda E: trouver(E, piece).update(k)


def compte_devient(ancien, nouveau, piece=None):
    def f(E):
        for e in E:
            if piece is None or e["piece"] == piece:
                for o in e["l"]:
                    if o["cpt"] == ancien:
                        o.update(cpt=nouveau, clib=nouveau)
    return f


def retire(*pieces):
    def f(E):
        E[:] = [e for e in E if e["piece"] not in pieces]
    return f


def suite(*fs):
    def f(E):
        for g in fs:
            g(E)
    return f


def solde_gestion(E):
    s = soldes(E)
    E.append(ecriture("OD", date(2025, 12, 31), "CLO", "Cloture", *[ligne(c, -m) for (c, _), m in s.items() if c[0] in "67"], ligne("120000", sum(m for (c, _), m in s.items() if c[0] in "67")), valide=date(2026, 2, 21)))


def lignes_t(f):
    """Mutation du texte : f reçoit la liste des lignes découpées, en-tête compris."""
    def g(t):
        L = [x.split("\t") for x in t.split("\r\n") if x]
        f(L)
        return "\r\n".join("\t".join(x) for x in L) + "\r\n"
    return g


def champ(i, v, lignes=slice(1, None)):
    def f(L):
        for x in L[lignes]:
            x[i] = v(x[i]) if callable(v) else v
    return lignes_t(f)


def permute(L):
    for x in L:
        x[4], x[5] = x[5], x[4]


T = "texte"
MUTATIONS = [
    ("E01", "montant modifié", T, champ(11, "9999,00", slice(5, 6))),
    ("E02", "écriture déséquilibrée", T, champ(11, "9999,00", slice(5, 6))),
    ("E03", "trou de numérotation", T, lignes_t(lambda L: [x.__setitem__(2, str(int(x[2]) + 7)) for x in L[1:] if int(x[2]) > 100])),
    ("E04", "deux dates dans une écriture", None, change("AGO", d2={"120000": date(2025, 6, 2)})),
    ("E05", "date hors exercice", None, change("TK05", d=date(2027, 5, 17))),
    ("E06", "validation tardive", T, champ(15, "20270315")),
    ("E07", "libellé en suspens", None, change("TK05", lib="Achat ??? facture manquante")),
    ("E08", "écriture de solde des comptes 6 et 7", None, solde_gestion),
    ("O01", "à-nouveaux absents", None, retire("AN")),
    ("O02", "ouverture différente de la clôture", None, ouvrir(c106800=-300_000)),
    ("T01", "caisse créditrice", None, ajout(("606400", 48_000), ("625700", 47_000), ("530000", -95_000), j="CA", lib="Achats divers en especes")),
    ("T02", "paiement de 1 500 € en espèces", None, suite(ajout(("530000", 200_000), ("512000", -200_000), j="CA", d=date(2025, 6, 9)), ajout(("606400", 150_000), ("530000", -150_000), j="CA"))),
    ("T03", "apport en espèces du gérant", None, ajout(("530000", 300_000), ("455100", -300_000), j="CA")),
    ("T04", "virement interne non soldé", None, lambda E: E.remove(next(e for e in E if e["piece"] == "RET12" and e["j"] == "CA"))),
    ("T05", "relevé de banque non saisi", None, lambda E: E.__setitem__(slice(None), [e for e in E if not (e["j"] == "BQ" and e["d"].month == 8)])),
    ("T06", "banque à découvert", None, ajout(("164000", 9_000_000), ("512000", -9_000_000), j="BQ")),
    ("T07", "remises de chèques créditrices", None, ajout(("512000", 80_000), ("511200", -80_000), j="BQ")),
    ("R01", "fournisseur payé en trop", None, ajout(("401000", 70_000, "F003"), ("512000", -70_000), j="BQ", lib="Virement TELECOM FICTIF")),
    ("R02", "client créditeur", None, ajout(("512000", 900_000), ("411000", -900_000, "C001"), j="BQ")),
    ("R03", "créance ancienne", None, lambda E: trouver(E, "AN")["l"].extend([ligne("411000", 90_000, "C009"), ligne("512000", -90_000)])),
    ("R04", "lettrage déséquilibré", None, lambda E: [o.update(m=o["m"] + (20_000 if o["m"] > 0 else -20_000)) for o in trouver(E, "F2025-0005")["l"] if o["cpt"] != "445710"]),
    ("R05", "facture saisie deux fois", None, lambda E: E.append(copy.deepcopy(trouver(E, "F001-202506")))),
    ("R06", "fournisseur payé deux fois", None, suite(retire("F003-202512"), lambda E: E.append(dict(copy.deepcopy(next(e for e in E if e["lib"].startswith("Reglement TELECOM") and e["d"].month == 7)), piece="VIR99", d=date(2025, 7, 25))))),
    ("R07", "débiteur divers dormant", None, ouvrir(c467000=150_000)),
    ("R08", "client douteux non déprécié", None, ajout(("416000", 120_000), ("411000", -120_000, "C002"))),
    ("V01", "taux de TVA collectée impossible", None, lambda E: [o.update(m=o["m"] + (-50_000 if o["cpt"] == "445710" else 50_000 if o["aux"] else 0)) for o in trouver(E, "F2025-0009")["l"]]),
    ("V02", "TVA déduite trop forte", None, ajout(("606400", 10_000), ("445660", 21_000), ("401000", -31_000, "F005"), j="AC", lib="PAPETERIE FICTIVE ramettes")),
    ("V03", "TVA déductible créditrice", None, ajout(("445510", 90_000), ("445660", -90_000))),
    ("V04", "TVA déduite sur un hôtel", None, ajout(("625100", 60_000), ("445660", 12_000), ("401000", -72_000, "F005"), j="AC", lib="HOTEL DE LA GARE")),
    ("V05", "autoliquidation incomplète", None, ajout(("607000", 100_000), ("401000", -80_000, "F001"), ("445200", -20_000), j="AC")),
    ("P01", "charge créditrice", None, ajout(("401000", 90_000, "F003"), ("622600", -90_000))),
    ("P02", "matériel en charges", None, ajout(("606300", 140_000), ("445660", 28_000), ("401000", -168_000, "F005"), j="AC", lib="PERCEUSE A COLONNE")),
    ("P03", "amende en charges", None, ajout(("671200", 13_500), ("512000", -13_500), j="BQ", lib="AMENDE STATIONNEMENT")),
    ("P04", "cadeaux de plus de 3 000 €", None, ajout(("623400", 420_000), ("401000", -420_000, "F005"), j="AC", lib="COFFRETS CLIENTS")),
    ("P05", "un mois de loyer oublié", None, retire("F002-202509")),
    ("P06", "facture datée de l'exercice suivant", None, change("F002-202512", pdate=date(2026, 1, 9))),
    ("P07", "facture de vente manquante", None, retire("F2025-0017")),
    ("P08", "transfert de charges (79)", None, ajout(("512000", 25_000), ("791000", -25_000), j="BQ")),
    ("P09", "poste en forte hausse", None, ajout(("622600", 600_000), ("401000", -600_000, "F005"), j="AC")),
    ("P10", "marge en chute", None, lambda E: [o.update(m=3 * o["m"]) for e in E if e["piece"] == "INV2" for o in e["l"]]),
    ("I01", "aucune dotation", None, retire("INV1")),
    ("I02", "dotation et amortissement différents", None, lambda E: trouver(E, "INV1")["l"].__setitem__(1, ligne("215400", -400_000))),
    ("I03", "cession sans plus-value", None, ajout(("512000", 150_000), ("215400", -150_000), j="BQ")),
    ("I04", "immobilisation en cours oubliée", None, ouvrir(c231000=800_000)),
    ("I05", "emprunt débiteur", None, ajout(("164500", 90_000), ("512000", -90_000), j="BQ")),
    ("S01", "salaires sans cotisations", None, compte_devient("645100", "648000")),
    ("S02", "dette de l'ouverture jamais payée", None, ouvrir(c437000=-64_000)),
    ("S03", "organisme social débiteur", None, ajout(("437000", 33_000), ("512000", -33_000), j="BQ")),
    ("K01", "compte courant débiteur", None, ajout(("455100", 900_000), ("512000", -900_000), j="BQ", lib="Virement au gerant")),
    ("K02", "résultat non affecté", None, retire("AGO")),
    ("K03", "réserve légale non dotée", None, suite(compte_devient("106100", "106800"))),
    ("K04", "capitaux propres trop faibles", None, ajout(("671800", 9_000_000), ("401000", -9_000_000, "F001"), d=date(2025, 12, 30))),
    ("K05", "impôt oublié", None, retire("INV6")),
    ("K06", "intérêts de compte courant trop élevés", None, ajout(("661500", 200_000), ("455100", -200_000), d=date(2025, 12, 30))),
    ("C01", "compte d'attente non soldé", None, ajout(("471000", 61_000), ("512000", -61_000), j="BQ", lib="Prelevement a identifier")),
    ("C02", "extourne oubliée", None, retire("EXT1")),
    ("C03", "aucune régularisation", None, lambda E: (retire("INV4", "INV5", "EXT1", "EXT2")(E), trouver(E, "AN")["l"].__setitem__(slice(None), [dict(o, cpt="467000") if o["cpt"] in ("408100", "486000") else o for o in trouver(E, "AN")["l"]]))),
    ("C04", "stock non mis à jour", None, retire("INV2", "INV3")),
    ("C05", "provision jamais revue", None, ouvrir(c151100=-500_000)),
    ("C06", "charges absentes", None, lambda E: [o.update(cpt="467000") for e in E for o in e["l"] if o["cpt"][0] == "6"]),
    ("F01", "nom de fichier", "nom", "FEC client 2025.txt"),
    ("F02", "encodage UTF-16", "octets", lambda t: t.encode("utf-16")),
    ("F03", "séparateur point-virgule", T, lambda t: t.replace("\t", ";")),
    ("F04", "colonnes inversées", T, lignes_t(permute)),
    ("F05", "ligne tronquée", T, lignes_t(lambda L: L[30].__delitem__(slice(14, None)))),
    ("F06", "PieceRef vide", T, champ(8, "", slice(20, 60))),
    ("F07", "dates JJ/MM/AAAA", T, champ(3, lambda v: f"{v[6:]}/{v[4:6]}/{v[:4]}")),
    ("F08", "montants avec un point", T, champ(11, lambda v: v.replace(",", "."))),
    ("F09", "compte alphabétique", T, champ(4, "FOURN", slice(40, 42))),
    ("F10", "débit et crédit sur une ligne", T, lignes_t(lambda L: L[50].__setitem__(slice(11, 13), ["10,00", "10,00"]))),
    ("F11", "auxiliaire sans libellé", T, champ(7, "")),
    ("F12", "date de lettrage oubliée", T, champ(14, "", slice(1, 400))),
    ("F13", "pièces conventionnelles", T, champ(8, "0000")),
    ("F14", "accents abîmés", T, lambda t: t.replace("Opérations", "OpÃ©rations")),
]


def ecrire(dossier, contenu, nom=None, an=2025):
    p = Path(dossier) / (nom or f"{SIREN}FEC{an}1231.txt")
    p.write_bytes(contenu if isinstance(contenu, bytes) else contenu.encode("utf-8"))
    return p


def eprouver():
    a, b = societe()
    jour, rates = date(2026, 3, 1), []
    with tempfile.TemporaryDirectory() as d:
        avant = ecrire(d, texte(a), an=2024)

        def codes(contenu, nom=None):
            r = controler(ecrire(d, contenu, nom), avant, "SARL", aujourdhui=jour)
            return {c["code"]: c["niveau"] for c in r["constats"]}
        sain = codes(texte(b))
        if any(n != INFO for n in sain.values()):
            rates.append(f"le FEC sain déclenche {sain}")
        for code, quoi, genre, m in MUTATIONS:
            if genre is None:
                E = copy.deepcopy(b)
                m(E)
                trouve = codes(texte(E))
            elif genre == "nom":
                trouve = codes(texte(b), m)
            else:
                trouve = codes(m(texte(b)))
            if code not in trouve or (code in sain and trouve[code] == sain[code]):
                rates.append(f"{code} non détecté ({quoi}) ; vu : {trouve}")
            elif trouve[code] == INFO and code not in SEULE_INFO:
                rates.append(f"{code} seulement en information ({quoi})")
        for quoi, contenu in (("fichier vide", ""), ("texte quelconque", "Bonjour,\r\nvoici le fichier\r\n"), ("PDF", b"%PDF-1.7\n\x00\x01")):
            try:
                controler(ecrire(d, contenu), aujourdhui=jour)
                rates.append(f"{quoi} accepté")
            except FecIllisible:
                pass
    prevus = {k for k, *_ in FORME} | {c[0] for c in REGISTRE}
    rates += [f"{c} n'a pas d'épreuve" for c in sorted(prevus - {m[0] for m in MUTATIONS})]
    print("\n".join(rates) or f"FEC sain : aucun faux signal. {len(MUTATIONS)} erreurs injectées, {len(MUTATIONS)} détectées ; {len(prevus)} contrôles éprouvés.")
    return 1 if rates else 0


def exemples(dossier):
    """FEC fictifs : l'exercice 2024, l'exercice 2025 sain, et le même avec des erreurs."""
    a, b = societe()
    d = Path(dossier)
    d.mkdir(parents=True, exist_ok=True)
    for sous in ("sain", "erreurs"):
        (d / sous).mkdir(exist_ok=True)
    ecrire(d, texte(a), an=2024)
    ecrire(d / "sain", texte(b))
    choix = {"T01", "R01", "R05", "V02", "V04", "P02", "P03", "P05", "P07", "K01", "C01", "C05", "E07"}
    for code, _, genre, m in MUTATIONS:
        if code in choix and genre is None:
            m(b)
    ecrire(d / "erreurs", texte(b))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--ecrire", metavar="DOSSIER", help="écrit les FEC fictifs d'exemple au lieu de lancer l'épreuve")
    a = p.parse_args()
    sys.exit(exemples(a.ecrire) if a.ecrire else eprouver())

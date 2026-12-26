#!/usr/bin/env python3
"""
CA3 (PDF « formulaire EDI » 3310-CA3) -> fichier d'import TVA MyUnisoft (.xlsx)

Format de sortie (modèle MyUnisoft « Modele_import_CA3_M ») — feuille « TVA » :
    NODOSSIER | ETAT    | ZONE | VALEUR | PERIODE
    000123    | 3310CA3 | FP   | 4235   | 202610

ZONE  = code PEDI de la case CA3, partie AVANT le slash (« FP/MOA » -> « FP »).
VALEUR = montant en euros entiers, tel qu'imprimé sur la CA3.
PERIODE = AAAAMM (CA3 mensuelle).

Usage :
    python3 ca3_vers_myunisoft.py PDF_DOSSIER_OU_ZIP [...] --lister
    python3 ca3_vers_myunisoft.py PDF_DOSSIER_OU_ZIP [...] --dossier 000123 -o import_tva.xlsx
    python3 ca3_vers_myunisoft.py *.pdf --dossiers "123456789=000123,987654321=000456" -o import.xlsx
Options :
    --lister                  affiche fichier, nom, SIREN et période, sans rien produire
    --dossier CODE            n° de dossier MyUnisoft (un seul SIREN dans le lot)
    --dossiers "SIREN=CODE,…" n° de dossier par SIREN
    --accepter-neant          une CA3 sans aucun montant (néant) n'est plus bloquante
    --rapport FICHIER        rapport de contrôle (défaut : <sortie>_controle.txt)
    --json                   imprime aussi le détail extrait en JSON
Code retour : 0 = OK, 1 = anomalie bloquante (fichier non produit), 2 = produit avec alertes.
"""
import argparse, csv, json, os, re, shutil, sys, tempfile, zipfile
from collections import OrderedDict, defaultdict

import pdfplumber

# Table de correspondance ligne CA3 / code Medoc -> ZONE (code PEDI avant le slash).
# Source : formulaire 3310CA3 MyUnisoft (version valide au 01/01/2026), colonne « Code PEDI ».
TABLE_ZONES = """\
ligne;libelle;code_medoc;colonne;zone;remarque
A1;Ventes, prestations de services;0979;montant;CA;
A2;Autres opérations imposables;0981;montant;CB;
A3;Achats de prestations de services auprès d'un assujetti non établi en France (283-2);0044;montant;KH;
A4;Importations (autres que produits pétroliers);0056;montant;DK;
A5;Sorties de régime fiscal suspensif;0051;montant;KV;
B1;Mises à la consommation de produits pétroliers;0048;montant;CH;
B2;Acquisitions intracommunautaires;0031;montant;CC;
B3;Achats d'électricité, gaz, chaleur, froid imposables en France;0030;montant;CF;
B4;Achats de biens/PS auprès d'un assujetti non établi en France (283-1);0040;montant;CG;
B5;Régularisations (opérations taxées);0036;montant;CE;
E1;Exportations hors UE;0032;montant;DA;
E2;Autres opérations non imposables;0033;montant;DB;
E3;Ventes à distance B to C taxables dans un autre État membre;0047;montant;DH;
E4;Importations (autres que produits pétroliers);0052;montant;KW;
E5;Sorties de régime fiscal suspensif;0053;montant;KX;
E6;Importations placées sous régime fiscal suspensif;0054;montant;KY;
F1;Acquisitions intracommunautaires (non taxées);0055;montant;KZ;
F2;Livraisons intracommunautaires B to B;0034;montant;DC;
F3;Livraisons d'électricité, gaz, chaleur, froid non imposables;0029;montant;DF;
F4;Mises à la consommation de produits pétroliers;0049;montant;DJ;
F5;Importations de produits pétroliers sous régime suspensif;0050;montant;LA;
F6;Achats en franchise;0037;montant;DD;
F7;Ventes par un assujetti non établi en France (283-1);0043;montant;DG;
F8;Régularisations (opérations non taxées);0039;montant;DE;
F9;Opérations internes entre membres d'un assujetti unique;0061;montant;LR;
08;Taux normal 20 %;0207;base;FP;
08;Taux normal 20 %;0207;taxe;GP;
09;Taux réduit 5,5 %;0105;base;FB;
09;Taux réduit 5,5 %;0105;taxe;GB;
9B;Taux réduit 10 %;0151;base;FR;
9B;Taux réduit 10 %;0151;taxe;GR;
9D;Nouveau taux métropole;;base;FG;pas de code Medoc : non lu automatiquement
9D;Nouveau taux métropole;;taxe;FH;pas de code Medoc : non lu automatiquement
10;DOM taux normal 8,5 %;0201;base;FM;
10;DOM taux normal 8,5 %;0201;taxe;GM;
11;DOM taux réduit 2,1 %;0100;base;FN;
11;DOM taux réduit 2,1 %;0100;taxe;GN;
12;Nouveau taux DOM;;base;FJ;pas de code Medoc : non lu automatiquement
12;Nouveau taux DOM;;taxe;FK;pas de code Medoc : non lu automatiquement
T1;DOM 1,75 %;1120;base;BQ;
T1;DOM 1,75 %;1120;taxe;CQ;
T2;DOM 1,05 %;1110;base;BP;
T2;DOM 1,05 %;1110;taxe;CP;
TC;Corse 13 %;1090;base;NN;
TC;Corse 13 %;1090;taxe;NP;
T3;Corse 10 %;1081;base;BS;
T3;Corse 10 %;1081;taxe;CS;
T4;Corse 2,10 %;1050;base;BF;
T4;Corse 2,10 %;1050;taxe;MC;
T5;Corse 0,90 %;1040;base;BE;
T5;Corse 0,90 %;1040;taxe;MA;
T6;France continentale 2,10 %;1010;base;MF;
T6;France continentale 2,10 %;1010;taxe;ME;
T7;Retenue de TVA sur droits d'auteur;0990;base;MG;
T7;Retenue de TVA sur droits d'auteur;0990;taxe;MD;
13;Anciens taux;0900;base;FC;
13;Anciens taux;0900;taxe;GC;
P1;Produits pétroliers 20 %;0208;base;GS;
P1;Produits pétroliers 20 %;0208;taxe;GT;
P2;Produits pétroliers 13 %;0152;base;GU;
P2;Produits pétroliers 13 %;0152;taxe;GV;
I1;Importations 20 %;0210;base;LB;
I1;Importations 20 %;0210;taxe;LC;
I2;Importations 10 %;0211;base;LD;
I2;Importations 10 %;0211;taxe;LE;
I3;Importations 8,5 %;0212;base;LF;
I3;Importations 8,5 %;0212;taxe;LG;
I4;Importations 5,5 %;0213;base;LH;
I4;Importations 5,5 %;0213;taxe;LJ;
I5;Importations 2,1 %;0214;base;LK;
I5;Importations 2,1 %;0214;taxe;LL;
I6;Importations 1,05 %;0215;base;LM;
I6;Importations 1,05 %;0215;taxe;LN;
15;TVA antérieurement déduite à reverser;0600;montant;GG;
15a;dont TVA sur les produits pétroliers;;montant;GA;lu par libellé
15b;dont TVA sur les produits importés hors produits pétroliers;;montant;LQ;lu par libellé
5B;Sommes à ajouter, y compris acompte congés;0602;montant;KS;
16;Total de la TVA brute due (08 à 5B);;montant;GH;lu par libellé
17;Dont TVA sur acquisitions intracommunautaires;0035;montant;GJ;
18;Dont TVA sur opérations à destination de Monaco;0038;montant;GK;
19;TVA déductible - Immobilisations;0703;montant;HA;
20;TVA déductible - Autres biens et services;0702;montant;HB;
21;Autre TVA à déduire;0059;montant;HC;
21a;dont régularisation TVA produits pétroliers;;montant;HK;lu par libellé
21b;dont régularisation TVA produits importés;;montant;LP;lu par libellé
21c;dont TVA collectée sur autres produits ou PS / déductible;;montant;HH;lu par libellé
22;Report du crédit ligne 27 de la déclaration précédente;8001;montant;HD;
2C;Sommes à imputer, y compris acompte congés;0603;montant;KU;
23;Total TVA déductible (19 à 2C);;montant;HG;lu par libellé
22A;Coefficient de taxation unique (si différent de 100);;montant;HE;exporté seulement si différent de 100
24;Dont TVA déductible sur importations;0710;montant;HF;
2E;Dont TVA déductible sur produits pétroliers;0711;montant;HL;
25;Crédit de TVA (23 - 16);0705;montant;JA;
TD;TVA due (16 - 23);8900;montant;KA;
26;Remboursement de crédit demandé (3519);8002;montant;JB;
AA;Crédit transféré à la tête de groupe (CA3G);8005;montant;KJ;
27;Crédit à reporter (25 - 26);8003;montant;JC;
28;TVA nette due (TD - X5);8901;montant;ND;
29;Taxes assimilées (annexe 3310 A);9979;montant;KB;
AB;Total acquitté par la tête de groupe (CA3G);9991;montant;KL;
32;Total à payer (28 + 29 + Z5 - AB);9992;montant;KE;
X1;Accise électricité - crédit imputé sur TVA;8100;montant;MJ;accise : à vérifier au premier cas réel
X2;Accise gaz naturels - crédit imputé sur TVA;8101;montant;MK;accise : à vérifier au premier cas réel
X3;Accise charbons - crédit imputé sur TVA;8102;montant;ML;accise : à vérifier au premier cas réel
XA;Accise autres produits énergétiques - crédit imputé;8105;montant;NW;accise : à vérifier au premier cas réel
Y1;Accise électricité - reliquat à rembourser;8110;montant;MP;accise : à vérifier au premier cas réel
Y2;Accise gaz naturels - reliquat à rembourser;8111;montant;MQ;accise : à vérifier au premier cas réel
Y3;Accise charbons - reliquat à rembourser;8112;montant;MR;accise : à vérifier au premier cas réel
YA;Accise autres produits - reliquat à rembourser;8115;montant;NX;accise : à vérifier au premier cas réel
Z1;Accise électricité - taxe due;8120;montant;NG;accise : à vérifier au premier cas réel
Z2;Accise gaz naturels - taxe due;8121;montant;NH;accise : à vérifier au premier cas réel
Z3;Accise charbons - taxe due;8122;montant;NJ;accise : à vérifier au premier cas réel
ZB;Accise gazole non routier agricole - taxe due;8125;montant;NY;accise : à vérifier au premier cas réel
M1;Majoration accise électricité - crédit imputé;8200;montant;XR;accise : à vérifier au premier cas réel
M2;Majoration accise gaz - crédit imputé;8201;montant;XV;accise : à vérifier au premier cas réel
M3;Majoration accise charbons - crédit imputé;8202;montant;XZ;accise : à vérifier au premier cas réel
M4;Majoration accise électricité - reliquat;8210;montant;XS;accise : à vérifier au premier cas réel
M5;Majoration accise gaz - reliquat;8211;montant;XW;accise : à vérifier au premier cas réel
M6;Majoration accise charbons - reliquat;8212;montant;YA;accise : à vérifier au premier cas réel
M7;Majoration accise électricité - taxe due;8220;montant;XT;accise : à vérifier au premier cas réel
M8;Majoration accise gaz - taxe due;8221;montant;XX;accise : à vérifier au premier cas réel
M9;Majoration accise charbons - taxe due;8222;montant;YB;accise : à vérifier au premier cas réel
X5;Crédit d'accise imputé sur la TVA (report X4);8103;montant;MN;accise : à vérifier au premier cas réel
Y5;Remboursement reliquat accise demandé (report Y4);8113;montant;MT;accise : à vérifier au premier cas réel
Y6;Reliquat accise transféré à la tête de groupe;8114;montant;MH;accise : à vérifier au premier cas réel
Z5;Total accise due (report Z4);8123;montant;NC;accise : à vérifier au premier cas réel
"""

MOIS = {"JAN": 1, "JANV": 1, "JANVIER": 1, "FEV": 2, "FÉV": 2, "FEVR": 2, "FÉVR": 2, "FEVRIER": 2,
        "FÉVRIER": 2, "MAR": 3, "MARS": 3, "AVR": 4, "AVRIL": 4, "MAI": 5, "JUIN": 6, "JUIL": 7,
        "JUILLET": 7, "AOUT": 8, "AOÛT": 8, "SEP": 9, "SEPT": 9, "SEPTEMBRE": 9, "OCT": 10,
        "OCTOBRE": 10, "NOV": 11, "NOVEMBRE": 11, "DEC": 12, "DÉC": 12, "DECEMBRE": 12, "DÉCEMBRE": 12}

TAUX = {"0207": .20, "0105": .055, "0151": .10, "0201": .085, "0100": .021, "1120": .0175,
        "1110": .0105, "1090": .13, "1081": .10, "1050": .021, "1040": .009, "1010": .021,
        "0208": .20, "0152": .13, "0210": .20, "0211": .10, "0212": .085, "0213": .055,
        "0214": .021, "0215": .0105}

# Lignes sans code Medoc sur la CA3 Quadra : repérées par libellé.
# (zone, mots qui doivent se suivre sur la ligne, dernier mot du libellé après lequel lire le montant)
LIBELLES = [
    ("GH", ["Total", "de", "la", "TVA", "brute"], "5B)"),
    ("HG", ["Total", "TVA", "déductible"], "2C)"),
    ("GA", ["dont", "TVA", "sur", "les", "produits", "pétroliers"], None),
    ("LQ", ["dont", "TVA", "sur", "les", "produits", "importés"], None),
]

# Zones refusées par l'import MyUnisoft (« Le champ est interdit dans un import ») : taxes et totaux
# calculés par MyUnisoft. Elles restent lues pour les contrôles mais ne sont pas exportées.
ZONES_INTERDITES = {"GP", "GB", "GR", "FH", "GM", "GN", "FK", "CQ", "CP", "NP", "CS", "MC", "MA",
                    "ME", "MD", "GC", "GT", "GV", "LC", "LE", "LG", "LJ", "LL", "LN",
                    # totaux calculés : lignes 16, 23, 25, TD, 27, 28, 32
                    "GH", "HG", "JA", "KA", "JC", "ND", "KE"}

NUM = re.compile(r"^\d+$")


def charger_table():
    import io
    lignes = list(csv.DictReader(io.StringIO(TABLE_ZONES), delimiter=";"))
    par_medoc = defaultdict(dict)       # medoc -> {colonne: zone}
    ordre, info = [], {}
    for l in lignes:
        z = l["zone"].strip()
        ordre.append(z)
        info[z] = l
        if l["code_medoc"].strip():
            par_medoc[l["code_medoc"].strip()][l["colonne"].strip()] = z
    return par_medoc, ordre, info


def grouper_nombres(mots):
    """Regroupe des mots numériques consécutifs en montants (séparateur de milliers = espace)."""
    groupes, cur = [], None
    for w in mots:
        if cur and w["x0"] - cur["x1"] < 12 and len(w["text"]) == 3 and len(cur["dernier"]) <= 3:
            cur["txt"] += w["text"]; cur["x1"] = w["x1"]; cur["dernier"] = w["text"]
        else:
            if cur: groupes.append(cur)
            cur = {"txt": w["text"], "x0": w["x0"], "x1": w["x1"], "dernier": w["text"]}
    if cur: groupes.append(cur)
    for g in groupes:
        g["val"] = int(g["txt"])
    return groupes


def meme_ligne(a, b, tol=5.5):
    return abs((a["top"] + a["bottom"]) / 2 - (b["top"] + b["bottom"]) / 2) < tol


def nombres_apres(mots, ancre, codes_connus, x_min=None):
    """Mots numériques sur la ligne de l'ancre, à droite, jusqu'au prochain code ou mot texte."""
    x_min = ancre["x1"] if x_min is None else x_min
    rangee = sorted([w for w in mots if meme_ligne(w, ancre) and w["x0"] > x_min], key=lambda w: w["x0"])
    pris = []
    for w in rangee:
        t = w["text"]
        if NUM.match(t) and len(t) == 4 and t in codes_connus:
            break
        if not NUM.match(t):
            if re.fullmatch(r"\.+", t):   # pointillés de remplissage
                continue
            break
        pris.append(w)
    return grouper_nombres(pris)


def lire_pdf(chemin, par_medoc):
    res = {"fichier": os.path.basename(chemin), "valeurs": OrderedDict(), "alertes": [], "erreurs": []}
    with pdfplumber.open(chemin) as pdf:
        texte1 = pdf.pages[0].extract_text(layout=True) or ""
        if "3310-CA3" not in texte1 and "3310 CA3" not in texte1:
            res["erreurs"].append("Ce PDF ne ressemble pas à une CA3 3310 (mention 3310-CA3 absente).")
        m = re.search(r"P[ÉE]RIODE DE D[ÉE]CLARATION\s+([A-ZÉÛ]+)\.?\s+(\d{4})", texte1)
        if m and m.group(1) in MOIS:
            res["periode"] = f"{m.group(2)}{MOIS[m.group(1)]:02d}"
        else:
            res["periode"] = None
            res["erreurs"].append("Période introuvable ou non mensuelle (attendu : « PÉRIODE DE DÉCLARATION MOIS AAAA »).")
        m = re.search(r"F\s*R\s*((?:\d\s*){11})((?:\d\s*){5})?", texte1)
        if m:
            d = re.sub(r"\s", "", m.group(1))
            res["tva_intra"] = "FR" + d
            res["siren"] = d[2:]
            if m.group(2):
                res["siret"] = res["siren"] + re.sub(r"\s", "", m.group(2))
        else:
            res["siren"] = None
            res["alertes"].append("Numéro de TVA intracommunautaire / SIREN non lu.")
        mots1 = pdf.pages[0].extract_words()
        res["nom"] = ""
        for i, w in enumerate(mots1):
            if w["text"] == "l'établissement" and i and mots1[i - 1]["text"] == "de":
                nom = [x["text"] for x in mots1 if w["top"] - 14 < x["top"] < w["top"] + 2 and x["x0"] > w["x1"] + 100]
                res["nom"] = " ".join(nom)
                break

        # un PDF = une déclaration : sinon les montants de plusieurs mois se mélangeraient
        periodes = set()
        for page in pdf.pages:
            for mm in re.finditer(r"P[ÉE]RIODE DE D[ÉE]CLARATION\s+([A-ZÉÛ]+)\.?\s+(\d{4})", page.extract_text(layout=True) or ""):
                periodes.add((mm.group(1), mm.group(2)))
        if len(periodes) > 1:
            res["erreurs"].append("Plusieurs périodes dans le même PDF : le découper en un fichier par déclaration.")
        res["texte_vide"] = not texte1.strip()

        codes_connus = set(par_medoc)
        for page in pdf.pages:
            mots = page.extract_words()
            # colonnes « Base hors taxe » / « Taxe due »
            col_base = col_taxe = None
            for i, w in enumerate(mots):
                if w["text"] == "Base" and i + 2 < len(mots) and mots[i + 1]["text"] == "hors":
                    col_base = mots[i + 2]["x1"]
                if w["text"] == "Taxe" and i + 1 < len(mots) and mots[i + 1]["text"] == "due":
                    col_taxe = mots[i + 1]["x1"]
            for w in mots:
                code = w["text"]
                if code not in codes_connus:
                    continue
                cols = par_medoc[code]
                groupes = nombres_apres(mots, w, codes_connus)
                if not groupes:
                    continue
                if "montant" in cols:
                    if len(groupes) > 1:
                        res["alertes"].append(f"Code {code} : plusieurs montants lus {[g['val'] for g in groupes]}, seul le 1er est retenu.")
                    poser(res, cols["montant"], groupes[0]["val"])
                else:
                    if len(groupes) == 2:
                        poser(res, cols["base"], groupes[0]["val"]); poser(res, cols["taxe"], groupes[1]["val"])
                    elif len(groupes) == 1 and col_base and col_taxe:
                        g = groupes[0]
                        cible = "base" if abs(g["x1"] - col_base) < abs(g["x1"] - col_taxe) else "taxe"
                        poser(res, cols[cible], g["val"])
                        res["alertes"].append(f"Code {code} : un seul montant ({g['val']}), affecté en {cible} d'après sa colonne.")
                    else:
                        res["erreurs"].append(f"Code {code} : montants base/taxe ambigus {[g['val'] for g in groupes]}.")
            # lignes repérées par libellé
            textes = [w["text"] for w in mots]
            for zone, seq, fin in LIBELLES:
                for i in range(len(mots) - len(seq) + 1):
                    if textes[i:i + len(seq)] == seq:
                        x_min = mots[i + len(seq) - 1]["x1"]
                        if fin:
                            for w2 in mots[i:i + 15]:
                                if w2["text"] == fin and meme_ligne(w2, mots[i]):
                                    x_min = w2["x1"]; break
                        g = nombres_apres(mots, mots[i], codes_connus, x_min=x_min)
                        if g:
                            poser(res, zone, g[-1]["val"])
            # coefficient de taxation (22A) : valeur imprimée à gauche du « % » ; n'exporter que si ≠ 100
            for w in mots:
                if w["text"] != "coefficient":
                    continue
                pcts = [x for x in mots if x["text"] == "%" and 0 <= x["top"] - w["top"] < 15 and x["x0"] > w["x1"]]
                if not pcts:
                    continue
                pct = pcts[0]
                for x in mots:
                    if NUM.match(x["text"]) and abs(x["top"] - pct["top"]) < 15 and pct["x0"] - 90 < x["x0"] and x["x1"] <= pct["x0"] + 5:
                        if int(x["text"]) != 100:
                            poser(res, "HE", int(x["text"]))
                            res["alertes"].append(f"Coefficient de taxation 22A = {x['text']} % (différent de 100).")
    return res


def poser(res, zone, val):
    if zone in res["valeurs"] and res["valeurs"][zone] != val:
        res["alertes"].append(f"Zone {zone} lue deux fois avec des montants différents ({res['valeurs'][zone]} / {val}).")
    res["valeurs"][zone] = val


def controler(res, info, accepter_neant=False):
    if res.get("texte_vide"):
        res["erreurs"][:] = ["PDF sans texte (scan ou photo) : fournir la CA3 générée par le logiciel."]
        return
    v = res["valeurs"]; g = lambda z: v.get(z, 0)
    E, A = res["erreurs"], res["alertes"]
    # bases x taux
    for medoc, taux in TAUX.items():
        zb = zt = None
        for z, l in info.items():
            if l["code_medoc"] == medoc:
                if l["colonne"] == "base": zb = z
                if l["colonne"] == "taxe": zt = z
        if zb in v or zt in v:
            calc = g(zb) * taux
            if abs(calc - g(zt)) > 1 + taux:
                E.append(f"Ligne {info[zt]['ligne']} : base {g(zb)} x {taux:.2%} = {calc:.0f} ≠ taxe {g(zt)}.")
    taxes = sum(g(z) for z, l in info.items() if l["colonne"] == "taxe") + g("GG") + g("KS")
    if g("GH") != taxes:
        E.append(f"Ligne 16 : total TVA brute lu {g('GH')} ≠ somme des lignes 08 à 5B {taxes}.")
    ded = g("HA") + g("HB") + g("HC") + g("HD") + g("KU")
    if g("HG") != ded:
        E.append(f"Ligne 23 : total TVA déductible lu {g('HG')} ≠ somme des lignes 19 à 2C {ded}.")
    t16, t23 = g("GH"), g("HG")
    if t16 > t23:
        if g("KA") != t16 - t23: E.append(f"Ligne TD : {g('KA')} ≠ 16 - 23 = {t16 - t23}.")
        if g("JA"): E.append("Crédit (ligne 25) servi alors que la TVA brute dépasse la TVA déductible.")
    elif t23 > t16:
        if g("JA") != t23 - t16: E.append(f"Ligne 25 : crédit {g('JA')} ≠ 23 - 16 = {t23 - t16}.")
        if g("KA"): E.append("TVA due (ligne TD) servie alors que la déclaration est créditrice.")
    if "JA" in v and g("JC") != g("JA") - g("JB") - g("KJ"):
        E.append(f"Ligne 27 : crédit à reporter {g('JC')} ≠ 25 - 26 - AA = {g('JA') - g('JB') - g('KJ')}.")
    if "KA" in v and g("ND") != g("KA") - g("MN"):
        E.append(f"Ligne 28 : {g('ND')} ≠ TD - X5 = {g('KA') - g('MN')}.")
    if ("ND" in v or "KB" in v) and g("KE") != g("ND") + g("KB") + g("NC") - g("KL"):
        E.append(f"Ligne 32 : total à payer {g('KE')} ≠ 28 + 29 + Z5 - AB = {g('ND') + g('KB') + g('NC') - g('KL')}.")
    bases = sum(g(z) for z, l in info.items() if l["colonne"] == "base")
    if g("CA") + g("CB") and bases and g("CA") + g("CB") != bases:
        A.append(f"Info : A1+A2 = {g('CA') + g('CB')} ≠ total des bases taxables {bases} (peut être normal).")
    for z in v:
        if "accise" in info.get(z, {}).get("remarque", ""):
            A.append(f"Zone accise {z} = {v[z]} : correspondance non encore validée sur un cas réel, vérifier dans MyUnisoft.")
    if "KS" in v: A.append(f"Ligne 5B (somme à ajouter) = {g('KS')} : vérifier l'imputation ultérieure en 2C.")
    if "KU" in v: A.append(f"Ligne 2C (somme à imputer) = {g('KU')}.")
    if not v:
        if accepter_neant:
            A.append("Aucun montant lu : traitée comme néant, absente du fichier d'import.")
        else:
            E.append("Aucun montant lu : vérifier la CA3 ; si elle est bien néant, relancer avec --accepter-neant.")


def collecter(entrees, tmp):
    """PDF à traiter à partir de fichiers, dossiers ou ZIP. Les noms internes des ZIP ne servent
    jamais de chemin d'écriture."""
    fichiers = []
    for e in entrees:
        if os.path.isdir(e):
            fichiers += collecter(sorted(os.path.join(e, f) for f in os.listdir(e)
                                         if f.lower().endswith((".pdf", ".zip"))), tmp)
        elif e.lower().endswith(".zip"):
            with zipfile.ZipFile(e) as z:
                for i in z.infolist():
                    nom = os.path.basename(i.filename)
                    if i.is_dir() or i.filename.startswith("__MACOSX/") or not nom.lower().endswith(".pdf"):
                        continue
                    if i.file_size > 20 * 1024 * 1024:
                        sys.exit(f"Erreur : {nom} dépasse 20 Mo dans le ZIP.")
                    cible = os.path.join(tempfile.mkdtemp(dir=tmp), nom)
                    with z.open(i) as src, open(cible, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                    fichiers.append(cible)
        else:
            fichiers.append(e)
    return fichiers


def lire_sans_planter(chemin, par_medoc):
    try:
        return lire_pdf(chemin, par_medoc)
    except Exception as ex:  # PDF corrompu ou protégé : signalé, le reste du lot est contrôlé
        return {"fichier": os.path.basename(chemin), "valeurs": {}, "alertes": [], "texte_vide": False,
                "erreurs": [f"PDF illisible ({type(ex).__name__})."], "siren": None, "periode": None,
                "nom": "", "illisible": True}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("entrees", nargs="+")
    ap.add_argument("-o", "--sortie", default="import_tva_myunisoft.xlsx")
    ap.add_argument("--dossier")
    ap.add_argument("--dossiers", default="")
    ap.add_argument("--rapport")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--lister", action="store_true")
    ap.add_argument("--accepter-neant", action="store_true")
    a = ap.parse_args()

    par_medoc, ordre, info = charger_table()
    corresp = {}
    for paire in filter(None, re.split(r"[,;]\s*", a.dossiers)):
        siren, sep, code = paire.partition("=")
        siren, code = re.sub(r"\D", "", siren)[:9], code.strip()
        if not sep or len(siren) != 9 or not code:
            ap.error(f"--dossiers : « {paire} » n'est pas au format SIREN=CODE.")
        corresp[siren] = code

    with tempfile.TemporaryDirectory() as tmp:
        fichiers = collecter(a.entrees, tmp)
        if not fichiers:
            sys.exit("Erreur : aucun PDF trouvé.")
        decls = [lire_sans_planter(f, par_medoc) for f in fichiers]

    if a.lister:
        for r in decls:
            print(f"{r['fichier']} | {r.get('nom')} | SIREN {r.get('siren')} | {r.get('periode')}")
        return

    # --dossier seul ne doit jamais verser deux sociétés dans le même dossier
    sirens = {r.get("siren") for r in decls if r.get("siren")}
    if a.dossier and len(sirens - set(corresp)) > 1:
        ap.error(f"--dossier avec plusieurs SIREN ({', '.join(sorted(sirens))}) : utiliser --dossiers.")

    for r in decls:
        if not r.get("illisible"):
            controler(r, info, a.accepter_neant)
        r["nodossier"] = corresp.get(r.get("siren")) or a.dossier
        if not r["nodossier"]:
            r["erreurs"].append(f"NODOSSIER inconnu pour SIREN {r.get('siren')} ({r.get('nom')}).")

    # doublons et chaînage des crédits
    vus = {}
    for r in decls:
        k = (r.get("siren"), r.get("periode"))
        if None in k:
            continue
        if k in vus: r["erreurs"].append(f"Doublon : même SIREN et période que {vus[k]}.")
        vus[k] = r["fichier"]
    par_siren = defaultdict(list)
    for r in decls:
        if r.get("periode"): par_siren[r.get("siren")].append(r)
    for lst in par_siren.values():
        lst.sort(key=lambda r: r["periode"])
        for prec, cour in zip(lst, lst[1:]):
            y, m = int(prec["periode"][:4]), int(prec["periode"][4:])
            suiv = f"{y + (m == 12)}{(m % 12) + 1:02d}"
            if cour["periode"] == prec["periode"]:
                continue  # doublon, déjà signalé
            if cour["periode"] != suiv:
                cour["alertes"].append(f"Mois manquant entre {prec['periode']} et {cour['periode']}.")
                continue
            jc, hd = prec["valeurs"].get("JC", 0), cour["valeurs"].get("HD", 0)
            if jc != hd:
                cour["erreurs"].append(f"Report de crédit ligne 22 = {hd} ≠ ligne 27 du mois précédent = {jc}.")

    # rapport
    lignes = []
    nb_err = sum(len(r["erreurs"]) for r in decls)
    nb_al = sum(len(r["alertes"]) for r in decls)
    for r in sorted(decls, key=lambda r: (r.get("siren") or "", r.get("periode") or "")):
        v = r["valeurs"]
        etat = "ERREUR" if r["erreurs"] else ("alerte" if r["alertes"] else "OK")
        sit = (f"TVA due {v.get('KA')}" if v.get("KA") else
               f"crédit {v.get('JA')}" if v.get("JA") else "néant / équilibrée")
        lignes.append(f"[{etat}] {r['fichier']} | {r.get('nom')} | SIREN {r.get('siren')} | {r.get('periode')} "
                      f"| NODOSSIER {r.get('nodossier')} | {len(v)} zones | {sit}")
        for e in r["erreurs"]: lignes.append(f"    ✗ {e}")
        for e in r["alertes"]: lignes.append(f"    ⚠ {e}")
    rapport = "\n".join(lignes) + f"\n\n{len(decls)} déclaration(s), {nb_err} erreur(s), {nb_al} alerte(s)."
    chemin_rapport = a.rapport or os.path.splitext(a.sortie)[0] + "_controle.txt"
    with open(chemin_rapport, "w", encoding="utf-8") as f: f.write(rapport + "\n")
    print(rapport)
    if a.json:
        print(json.dumps(decls, ensure_ascii=False, indent=1))
    if nb_err:
        print(f"\nFichier d'import NON produit : corriger les erreurs ci-dessus. Rapport : {chemin_rapport}")
        if os.path.exists(a.sortie):
            print(f"Attention : {a.sortie} existe déjà et date d'un passage précédent, ne pas l'importer.")
        sys.exit(1)

    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook(); ws = wb.active; ws.title = "TVA"
    ws.append(["NODOSSIER", "ETAT", "ZONE", "VALEUR", "PERIODE"])
    rang = {z: i for i, z in enumerate(ordre)}
    n = 0
    for r in sorted(decls, key=lambda r: (r["nodossier"], r["periode"])):
        for z, val in sorted(r["valeurs"].items(), key=lambda kv: rang.get(kv[0], 999)):
            if val == 0 or z in ZONES_INTERDITES:
                continue
            ws.append([str(r["nodossier"]), "3310CA3", z, int(val), str(r["periode"])])
            n += 1
    for row in ws.iter_rows(min_row=2):
        row[0].number_format = row[4].number_format = "@"
    for c in ws[1]: c.font = Font(bold=True)
    for col, w in zip("ABCDE", (12, 10, 8, 12, 10)): ws.column_dimensions[col].width = w
    wb.save(a.sortie)
    print(f"\n{n} ligne(s) écrite(s) dans {a.sortie}. Rapport : {chemin_rapport}")
    sys.exit(2 if nb_al else 0)


if __name__ == "__main__":
    main()

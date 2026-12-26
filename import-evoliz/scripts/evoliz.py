#!/usr/bin/env python3
"""
Remplit le modèle d'import officiel Evoliz (clients ou articles) à partir d'exports CSV.

    python3 evoliz.py essai DOSSIER              modèles et exports fictifs, pour essayer
    python3 evoliz.py entetes MODELE.xlsx
    python3 evoliz.py clients  MODELE.xlsx export.csv [...] -o sortie.xlsx
    python3 evoliz.py articles MODELE.xlsx export.csv [...] -o sortie.xlsx
Options :
    --config cfg.json            {"source": {champ: colonne CSV}, "cible": {champ: en-tête du modèle},
                                  "unites": {code: libellé}, "tva": {code: taux}, "services": [familles]}
    --pros-incomplets garder|particulier|exclure   (défaut : garder, et signaler)
    --tout-particulier           tous les clients en « Particulier »
Code retour : 0 = OK, 2 = fichier produit avec points à vérifier, 1 = erreur, aucun fichier.
"""
import argparse, csv, io, json, os, re, sys, unicodedata, zipfile

import openpyxl

UNITES = ["Gramme", "Heure", "Jour", "Kilogramme", "Kilomètre", "Litre", "Lot", "Mètre", "Mètre carré",
          "Mètre cube", "Mètre linéaire", "Personne", "Tonne", "Unité", "Année", "Mois", "Minute", "Seconde",
          "Image", "Kilomètre carré", "Hectare", "Paire", "Dizaine", "Centaine", "Millier", "Millilitre",
          "Groupe", "Hectolitre", "Forfait", "Stère", "Milligramme"]
CODES_UNITES = {"M2": "Mètre carré", "UNI": "Unité", "U": "Unité", "M": "Mètre", "M3": "Mètre cube",
                "ML": "Mètre linéaire", "TON": "Tonne", "T": "Tonne", "KM2": "Kilomètre carré", "HR": "Heure",
                "H": "Heure", "J": "Jour", "KG": "Kilogramme", "L": "Litre", "KM": "Kilomètre", "FOR": "Forfait"}

# champ -> motifs d'en-tête du modèle (normalisé), du plus précis au plus large
CIBLES = {
    "clients": {"code": [r"^code$", r"^code( client)?$"], "nom": [r"societe.*nom", r"^nom$", r"raison sociale"],
                "type": [r"^type( de client)?$", r"^type"], "forme": [r"forme juridique"], "siren": [r"\bsiren\b"],
                "tva_intra": [r"tva.*intra"], "adresse": [r"^adresse$", r"^adresse(?!.*(mail|compl))"],
                "complement": [r"complement"], "cp": [r"code postal"], "ville": [r"^ville"],
                "pays": [r"iso ?2", r"code pays"], "siret": [r"\bsiret\b"], "telephone": [r"^telephone", r"telephone"],
                "portable": [r"portable", r"mobile"], "commentaire": [r"commentaire"]},
    "articles": {"reference": [r"^reference$", r"^reference"], "nature": [r"^nature"],
                 "designation": [r"^designation"], "unite": [r"^unite"],
                 "pu_ht": [r"^(pu|prix unitaire)( de vente)? ?ht", r"pu ht(?!.*achat)"],
                 "tva": [r"^(taux (de )?)?tva( ?\(?%\)?)?$"], "saisie": [r"saisi"],
                 "prix_achat": [r"achat.*ht"]},
}
SOURCES = {
    "clients": {"code": "CodeTiers", "nom": "Nom", "particulier": "Particulier", "adresse": "Adresse1",
                "complement": "Adresse2", "cp": "CodePostal", "ville": "Ville", "pays": "CodePays",
                "siret": "SIRET", "telephone": "Tel1", "email": "Email"},
    "articles": {"reference": "CodeArticle", "designation": "Libelle1", "note": "BlocNote", "unite": "Mesure",
                 "tva": "FamilleTVA", "famille": "FamilleComptableArt", "pu_ht": "PVHT", "prix_achat": "PANet"},
}
OBLIGATOIRES = {"clients": ["code", "nom", "type"], "articles": ["reference", "designation"]}


def norm(t):
    t = str(t or "").split("\n")[0].replace("*", " ")
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", t).strip()


def ouvrir_modele(chemin):
    if chemin.lower().endswith(".xls"):
        sys.exit("Erreur : modèle au format .xls. L'ouvrir dans Excel ou LibreOffice et l'enregistrer en .xlsx, "
                 "sans rien modifier, puis relancer.")
    try:
        return openpyxl.load_workbook(chemin)
    except (OSError, KeyError, ValueError, zipfile.BadZipFile, openpyxl.utils.exceptions.InvalidFileException) as ex:
        sys.exit(f"Erreur : modèle {chemin} illisible ({ex}).")


# Jeu d'essai : en-têtes reconstitués, données inventées. À ne jamais importer dans Evoliz.
ESSAI = {
    "modele-clients-essai.xlsx": ["Code *", "Société / Nom *", "Type *", "Forme juridique", "SIREN", "SIRET",
                                  "TVA intracommunautaire", "Adresse", "Complément d'adresse", "Code postal", "Ville",
                                  "Code pays (ISO 2)", "Téléphone", "Portable", "Commentaire"],
    "modele-articles-essai.xlsx": ["Référence *", "Nature", "Désignation *", "Unité", "PU HT", "TVA", "Saisie",
                                   "Prix d'achat HT"],
    "clients-essai.csv": "CodeTiers;Nom;Particulier;Adresse1;Adresse2;CodePostal;Ville;CodePays;SIRET;Tel1;Email\n"
                         "C001;EXEMPLE SARL;0;1 rue Fictive;;01000;VILLE;FR;12345678200010;0100000000;contact@exemple.fr\n"
                         "C002;Mme MODÈLE;1;2 rue Fictive;Bât. B;31000;VILLE;FR;;0600000000;\n",
    "articles-essai.csv": "CodeArticle;Libelle1;BlocNote;Mesure;FamilleTVA;FamilleComptableArt;PVHT;PANet\n"
                          "A001;Pose de carrelage;Hors fourniture;M2;INTER;SERPOSE;45,50;\n"
                          "A002;Carrelage gris;;M2;NORMA;MARCH;1 030,00;18,20\n",
}


def creer_essai(dossier):
    os.makedirs(dossier, exist_ok=True)
    chemins = [os.path.join(dossier, n) for n in ESSAI]
    if any(os.path.exists(c) for c in chemins):
        sys.exit(f"Erreur : {dossier} contient déjà un jeu d'essai.")
    for chemin, contenu in zip(chemins, ESSAI.values()):
        if isinstance(contenu, list):
            wb = openpyxl.Workbook()
            wb.active.append(contenu)
            wb.save(chemin)
        else:
            with open(chemin, "w", encoding="utf-8") as f:
                f.write(contenu)
        print(chemin)
    print("Jeu d'essai fictif, à ne pas importer dans Evoliz : pour un vrai dossier, télécharger le modèle officiel.")


def colonnes(ws, mode, forcees):
    entetes = {c.column: norm(c.value) for c in ws[1] if c.value}
    trouve, erreurs = {}, []
    for champ, motifs in CIBLES[mode].items():
        if champ in forcees:
            motifs = ["^" + re.escape(norm(forcees[champ])) + "$"]
        for m in motifs:
            hits = [i for i, e in entetes.items() if re.search(m, e)]
            if len(hits) == 1:
                trouve[champ] = hits[0]
                break
        else:
            if champ in forcees or champ in OBLIGATOIRES[mode]:
                erreurs.append(champ)
    if erreurs:
        sys.exit(f"Erreur : colonne(s) introuvable(s) ou ambiguë(s) dans le modèle : {', '.join(erreurs)}. "
                 "Lancer « entetes » et préciser \"cible\" dans --config.")
    return trouve


def lire_csv(chemin):
    try:
        with open(chemin, "rb") as f:
            brut = f.read()
    except OSError as ex:
        sys.exit(f"Erreur : export {chemin} illisible ({ex}).")
    try:
        texte = brut.decode("utf-8-sig")
    except UnicodeDecodeError:
        texte = brut.decode("cp1252", errors="replace")
    sep = max(";,\t", key=texte.split("\n", 1)[0].count)
    lecteur = csv.DictReader(io.StringIO(texte, newline=""), delimiter=sep)
    lignes = [{k.strip(): (v or "").strip() for k, v in l.items() if k} for l in lecteur]
    return [l for l in lignes if any(l.values())]


def luhn(n):
    s = sum(sum(divmod(int(c) * (1 + i % 2), 10)) for i, c in enumerate(reversed(n)))
    return s % 10 == 0 or n.startswith("356000000")  # La Poste : clé particulière


def nombre(v):
    if not v:
        return None
    # "1 234,56 €", espaces insécables compris
    return round(float("".join(v.split()).replace("€", "").replace(",", ".")), 4)


def client(l, src, a, avis):
    g = lambda k: l.get(src.get(k, ""), "")
    code, nom = g("code"), g("nom")
    qui = f"{code} {nom}".strip()
    if not code or not nom:
        avis.append(f"Exclu (code ou nom vide) : {qui or l}")
        return None
    r = {"code": code, "nom": nom, "adresse": g("adresse"), "complement": g("complement"), "cp": g("cp"),
         "ville": g("ville"), "pays": g("pays").upper() or "FR", "commentaire": g("email")}
    if r["pays"] == "FR" and re.fullmatch(r"\d{4}", r["cp"]):
        r["cp"] = "0" + r["cp"]
        avis.append(f"{qui} : code postal complété en {r['cp']}, à vérifier.")
    tel = re.sub(r"[^\d+]", "", g("telephone"))
    if tel.startswith("0033"):
        tel = "+33" + tel[4:]
    if len(tel) == 9 and tel[0] != "0" and r["pays"] == "FR":
        tel = "0" + tel
    r["portable" if tel.startswith(("06", "07", "+336", "+337")) else "telephone"] = tel
    brut = g("siret")
    siret = re.sub(r"\s", "", brut)
    if siret and not siret.strip("0"):
        siret = ""  # zéros de remplissage d'un ancien logiciel
    if siret:
        if re.fullmatch(r"\d{14}", siret):
            r["siret"], r["siren"] = siret, siret[:9]
            r["tva_intra"] = f"FR{(12 + 3 * (int(siret[:9]) % 97)) % 97:02d}{siret[:9]}"
            if not luhn(siret):
                avis.append(f"{qui} : SIRET {siret} à clé invalide, à vérifier.")
        else:
            avis.append(f"{qui} : SIRET inexploitable « {brut} » (notation scientifique d'Excel ?), laissé vide.")
    particulier = a.tout_particulier or g("particulier") in ("1", "Oui", "oui", "true")
    if not particulier and "siret" not in r:
        if a.pros_incomplets == "exclure":
            avis.append(f"Exclu (professionnel sans SIRET) : {qui}")
            return None
        if a.pros_incomplets == "particulier":
            particulier = True
            avis.append(f"{qui} : professionnel sans SIRET passé en Particulier, à corriger dans Evoliz.")
        else:
            avis.append(f"{qui} : professionnel sans SIRET, Evoliz refusera probablement la ligne.")
    r["type"] = "Particulier" if particulier else "Professionnel"
    return r


def article(l, src, cfg, avis):
    g = lambda k: l.get(src.get(k, ""), "")
    ref, des = g("reference"), g("designation")
    if not ref or not des:
        avis.append(f"Exclu (référence ou désignation vide) : {ref or des or '?'}")
        return None
    r = {"reference": ref, "designation": des + ("\n" + g("note") if g("note") else ""), "saisie": "PU HT"}
    r["nature"] = "Service" if g("famille").startswith(tuple(cfg.get("services", ["SER"]))) else "Produit"
    u = g("unite")
    if u:
        table = {**CODES_UNITES, **{k.upper(): v for k, v in cfg.get("unites", {}).items()}}
        lib = table.get(u.upper()) or next((x for x in UNITES if norm(x) == norm(u)), None)
        if lib:
            r["unite"] = lib
        else:
            avis.append(f"{ref} : unité « {u} » inconnue, laissée vide (compléter \"unites\").")
    t = g("tva")
    if t:
        table = {"NORMA": 20, "INTER": 10, **cfg.get("tva", {})}
        if t in table:
            r["tva"] = table[t]
        else:
            avis.append(f"{ref} : code TVA « {t} » inconnu, laissé vide (compléter \"tva\").")
    for k in ("pu_ht", "prix_achat"):
        try:
            r[k] = nombre(g(k))
        except ValueError:
            avis.append(f"{ref} : montant illisible « {g(k)} », laissé vide.")
    return r


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["essai", "entetes", "clients", "articles"])
    ap.add_argument("modele", help="modèle .xlsx téléchargé d'Evoliz (ou dossier, pour « essai »)")
    ap.add_argument("exports", nargs="*")
    ap.add_argument("-o", "--sortie")
    ap.add_argument("--config")
    ap.add_argument("--pros-incomplets", choices=["garder", "particulier", "exclure"], default="garder")
    ap.add_argument("--tout-particulier", action="store_true")
    a = ap.parse_args()
    if a.mode == "essai":
        creer_essai(a.modele)
        return
    wb = ouvrir_modele(a.modele)
    ws = wb.active
    if a.mode == "entetes":
        for c in ws[1]:
            print(c.column_letter, repr(c.value))
        return
    if not a.exports or not a.sortie:
        ap.error("indiquer au moins un export CSV et -o.")
    if any(c.value not in (None, "") for row in ws.iter_rows(min_row=2) for c in row):
        sys.exit("Erreur : le modèle contient déjà des lignes, repartir d'un modèle vierge.")
    cfg = {}
    if a.config:
        try:
            with open(a.config, encoding="utf-8") as f:
                cfg = json.load(f)
        except (OSError, ValueError) as ex:
            sys.exit(f"Erreur : --config illisible ({ex}).")
    if os.path.exists(a.sortie) and os.path.samefile(a.sortie, a.modele):
        sys.exit("Erreur : la sortie écraserait le modèle vierge, choisir un autre nom.")
    cols = colonnes(ws, a.mode, cfg.get("cible", {}))
    src = {**SOURCES[a.mode], **cfg.get("source", {})}
    avis, lignes, vus = [], [], {}
    cle = "code" if a.mode == "clients" else "reference"
    for f in a.exports:
        data = lire_csv(f)
        manquantes = [src[c] for c in OBLIGATOIRES[a.mode] if c in src and data and src[c] not in data[0]]
        if not data or manquantes:
            sys.exit(f"Erreur : {f} vide ou sans les colonnes {manquantes}. En-têtes lus : {list(data[0]) if data else []}")
        for l in data:
            r = client(l, src, a, avis) if a.mode == "clients" else article(l, src, cfg, avis)
            if not r:
                continue
            if r[cle] in vus:
                if vus[r[cle]] != r:
                    avis.append(f"Doublon {r[cle]} avec des données différentes : seule la 1re ligne est gardée.")
                continue
            vus[r[cle]] = r
            lignes.append(r)
    if not lignes:
        sys.exit("Erreur : aucune ligne exploitable.\n  " + "\n  ".join(avis[:20]))
    # Même SIRET sous deux codes : le client serait créé deux fois dans Evoliz
    par_siret = {}
    for r in lignes:
        if r.get("siret"):
            par_siret.setdefault(r["siret"], []).append(r["code"])
    avis += [f"SIRET {s} présent sous plusieurs codes : {', '.join(c)}." for s, c in par_siret.items() if len(c) > 1]
    for n, r in enumerate(lignes, 2):
        for champ, col in cols.items():
            v = r.get(champ)
            if v in (None, ""):
                continue
            cell = ws.cell(row=n, column=col, value=v)
            if isinstance(v, str):
                cell.data_type, cell.number_format = "s", "@"  # jamais interprété comme formule
    absentes = sorted({k for r in lignes for k, v in r.items() if v not in (None, "") and k not in cols})
    if absentes:
        avis.append(f"Sans colonne dans le modèle, non repris : {', '.join(absentes)}.")
    wb.save(a.sortie)
    print(f"{len(lignes)} ligne(s) écrite(s) dans {a.sortie}")
    if avis:
        rapport = os.path.splitext(a.sortie)[0] + "_a_verifier.txt"
        with open(rapport, "w", encoding="utf-8") as f:
            f.write("\n".join(avis) + "\n")
        print(f"{len(avis)} point(s) à vérifier ({rapport}) :", *avis[:20], sep="\n  ")
        sys.exit(2)


if __name__ == "__main__":
    main()

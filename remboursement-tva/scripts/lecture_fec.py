#!/usr/bin/env python3
"""Lit un fichier des écritures comptables (FEC) et contrôle sa forme.

Règles : article A47 A-1 du livre des procédures fiscales et BOI-CF-IOR-60-40-20.
La lecture est tolérante (mauvais séparateur, encodage, dates mal écrites…) : chaque
écart devient un constat, et les contrôles comptables peuvent quand même se faire.

    python lecture_fec.py 123456789FEC20251231.txt

Sortie : 0 = forme conforme, 1 = au moins un écart à la norme, 2 = fichier illisible.
Bibliothèque standard uniquement.
"""
import argparse
import re
import sys
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

CHAMPS = ["JournalCode", "JournalLib", "EcritureNum", "EcritureDate", "CompteNum", "CompteLib",
          "CompAuxNum", "CompAuxLib", "PieceRef", "PieceDate", "EcritureLib", "Debit", "Credit",
          "EcritureLet", "DateLet", "ValidDate", "Montantdevise", "Idevise"]
# Champs ajoutés pour les comptabilités de trésorerie (BA puis BNC)
CHAMPS_TRESORERIE = ["DateRglt", "ModeRglt", "NatOp", "IdClient"]
# Toujours remplis, quel que soit le régime
OBLIGATOIRES = ["JournalCode", "JournalLib", "EcritureNum", "EcritureDate", "CompteNum", "CompteLib",
                "PieceRef", "PieceDate", "EcritureLib", "ValidDate"]
# « À blanc si non utilisé » pour les BNC et BA tenus en trésorerie
FACULTATIFS_TRESORERIE = {"JournalCode", "JournalLib", "CompteNum", "CompteLib"}
SYNONYMES = {"ecritureletr": "EcritureLet", "lettrage": "EcritureLet", "datelettrage": "DateLet",
             "libelle": "EcritureLib", "numecriture": "EcritureNum", "validationdate": "ValidDate"}
A_CORRIGER, A_VERIFIER, INFO = "corriger", "verifier", "info"
MAX_TAILLE = 600 * 1024 * 1024


class FecIllisible(Exception):
    """Le fichier n'est pas un FEC, ou rien ne peut en être tiré."""


class Ligne:
    """Une ligne du fichier. Les montants sont en centimes (entiers), les dates en date ou None."""
    __slots__ = ("n", "journal", "jlib", "num", "date", "compte", "clib", "aux", "alib", "piece",
                 "pdate", "lib", "debit", "credit", "let", "dlet", "vdate", "cle", "nature")

    @property
    def solde(self):
        return self.debit - self.credit

    @property
    def tiers(self):
        return (self.compte, self.aux)


class Fec:
    """Contenu du fichier et constats de forme."""

    def __init__(self, chemin):
        self.chemin = Path(chemin)
        self.nom = self.chemin.name
        self.lignes, self.constats = [], []
        self.siren = self.cloture_nom = None
        self.separateur = self.encodage = ""
        self.colonnes = []
        self.tresorerie = False

    def constat(self, code, niveau, titre, detail, action="", lignes=(), nb=None, source="", montant=None):
        lignes = list(lignes)
        self.constats.append({"code": code, "famille": "forme", "niveau": niveau, "titre": titre,
                              "detail": detail, "action": action, "source": source, "montant": montant,
                              "nb": nb if nb is not None else len(lignes), "lignes": lignes[:2000]})


def pluriel(n, mot, mots=None):
    return f"{nombre(n)} {mot if abs(n) < 2 else (mots or mot + 's')}"


def nombre(n):
    return f"{n:,}".replace(",", "\u202f")


def euros(c, decimales=True):
    """1234567 centimes -> « 12 345,67 € » (espaces fines insécables)."""
    if not decimales:
        c = int(round(c / 100)) * 100
    signe = "-" if c < 0 else ""
    c = abs(int(c))
    s = f"{c // 100:,}".replace(",", "\u202f")
    return f"{signe}{s},{c % 100:02d}\u00a0€" if decimales else f"{signe}{s}\u00a0€"


def jour(d):
    return d.strftime("%d/%m/%Y") if d else "—"


def lire_date(t):
    """Renvoie (date ou None, conforme ?). Un champ vide est conforme : l'absence est contrôlée à part."""
    t = t.strip()
    if not t or not t.strip("0/-. "):
        return None, not t
    m = re.fullmatch(r"(\d{4})(\d\d)(\d\d)", t)
    if m:
        a, mo, j = map(int, m.groups())
        try:
            return date(a, mo, j), 1900 <= a <= 2099
        except ValueError:
            return None, False
    m = re.match(r"(\d{4})[-/.](\d\d)[-/.](\d\d)(?:[ T].*)?$", t)
    m = m and (m[1], m[2], m[3])
    if not m:
        k = re.fullmatch(r"(\d\d)[-/.]?(\d\d)[-/.]?(\d{4})", t)
        m = k and (k[3], k[2], k[1])
    if m:
        try:
            return date(*map(int, m)), False
        except ValueError:
            pass
    return None, False


MONTANT_OK = re.compile(r"[+-]?\d+(?:,\d+)?|\d+(?:,\d+)?[+-]")


def lire_montant(t):
    """Renvoie (centimes, anomalie) ; anomalie : '', 'point', 'milliers', 'decimales' ou 'illisible'."""
    t = t.strip()
    if not t:
        return 0, ""
    defaut = "" if MONTANT_OK.fullmatch(t) else "point"
    b = t.replace("€", "").strip()
    if re.search(r"\d[\s\u00a0\u202f]+\d", b):
        defaut = "milliers"
    b = re.sub(r"[\s\u00a0\u202f']", "", b)
    if b[-1:] in "+-" and b[:1] not in "+-":
        b = b[-1] + b[:-1]
    if "," in b and "." in b:
        defaut = "milliers"
        b = b.replace("." if b.rfind(",") > b.rfind(".") else ",", "")
    m = re.fullmatch(r"([+-]?)(\d*)(?:[.,](\d*))?(?:[eE]([+-]?\d{1,2}))?", b)
    if not m or not (m[2] or m[3]):
        return 0, "illisible"
    if m[4]:
        return int(round(float(b.replace(",", ".")) * 100)), "point"
    frac = m[3] or ""
    c = int(m[2] or 0) * 100 + int((frac + "00")[:2])
    if len(frac) > 2:
        if int(frac[2]) >= 5:
            c += 1
        if frac[2:].strip("0"):
            defaut = defaut or "decimales"
    return (-c if m[1] == "-" else c), defaut


def decoder(brut):
    """Texte et nom de l'encodage. Seuls ASCII, UTF-8 et ISO 8859-15 sont admis."""
    if brut[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return brut.decode("utf-16", "replace"), "UTF-16"
    if brut[:3] == b"\xef\xbb\xbf":
        return brut[3:].decode("utf-8", "replace"), "UTF-8 avec marque d'ordre (BOM)"
    try:
        t = brut.decode("ascii")
        return t, "ASCII"
    except UnicodeDecodeError:
        pass
    try:
        return brut.decode("utf-8"), "UTF-8"
    except UnicodeDecodeError:
        pass
    if re.search(rb"[\x80-\x9f]", brut):
        return brut.decode("cp1252", "replace"), "Windows-1252"
    return brut.decode("iso-8859-15"), "ISO 8859-15"


def siren_valide(s):
    total = 0
    for i, c in enumerate(reversed(s)):
        v = int(c) * (2 if i % 2 else 1)
        total += v - 9 if v > 9 else v
    return total % 10 == 0


def controle_nom(fec):
    m = re.fullmatch(r"(\d{9})FEC(\d{8})(?:[_-]?\d{1,3})?\.(txt|csv|xml)", fec.nom, re.I)
    if m:
        fec.siren = m[1]
        fec.cloture_nom, _ = lire_date(m[2])
        if m[1].strip("0") and not siren_valide(m[1]):
            fec.constat("F01", A_VERIFIER, "Le SIREN du nom de fichier paraît faux",
                        f"La clé de contrôle du numéro {m[1]} n'est pas bonne.", "Vérifier le SIREN et renommer le fichier.",
                        nb=1, source="LPF A47 A-1, IX")
        return
    m = re.search(r"(\d{9})?.*?FEC.*?((?:19|20)\d{6})", fec.nom, re.I)
    if m:
        fec.siren = m[1]
        fec.cloture_nom, _ = lire_date(m[2])
    attendu = f"{fec.siren or 'SIREN'}FEC{fec.cloture_nom.strftime('%Y%m%d') if fec.cloture_nom else 'AAAAMMJJ'}"
    fec.constat("F01", A_CORRIGER, "Nom du fichier non conforme",
                f"Le fichier s'appelle « {fec.nom} ». Le nom attendu est le SIREN, « FEC », puis la date de clôture : {attendu}.txt.",
                "Renommer le fichier avant de le remettre.", nb=1, source="LPF A47 A-1, IX")


def separateur(entete):
    for s in ("\t", "|", ";", ","):
        if entete.count(s) >= 10:
            return s
    return ""


def lire(chemin):
    """Lit le fichier et renvoie un Fec. Lève FecIllisible si ce n'est pas un FEC."""
    fec = Fec(chemin)
    if not fec.chemin.is_file():
        raise FecIllisible(f"fichier introuvable : {chemin}")
    taille = fec.chemin.stat().st_size
    if taille == 0:
        raise FecIllisible("le fichier est vide")
    if taille > MAX_TAILLE:
        raise FecIllisible("fichier de plus de 600 Mo : le découper avant de le contrôler")
    brut = fec.chemin.read_bytes()
    if brut[:4] == b"PK\x03\x04" or brut[:5] == b"%PDF-":
        raise FecIllisible("c'est un classeur, une archive ou un PDF : un FEC est un fichier texte")
    if brut.lstrip()[:5].lower() == b"<?xml" or brut.lstrip()[:1] == b"<":
        raise FecIllisible("FEC au format XML : exporter la version texte (.txt) depuis le logiciel comptable")
    controle_nom(fec)
    texte, fec.encodage = decoder(brut)
    del brut
    lignes = re.split(r"\r\r\n|\r\n|\n|\r", texte)
    del texte
    while lignes and not lignes[-1].strip():
        lignes.pop()
    entete = lignes[0] if lignes else ""
    sep = fec.separateur = separateur(entete)
    if not sep:
        raise FecIllisible("la première ligne ne contient pas les noms des 18 champs d'un FEC, séparés par une tabulation ou « | »")
    if fec.encodage in ("UTF-16", "Windows-1252"):
        fec.constat("F02", A_CORRIGER, "Encodage non admis", f"Le fichier est en {fec.encodage}. Seuls ASCII, ISO 8859-15 et UTF-8 sont admis.",
                    "Réexporter ou convertir le fichier en UTF-8.", nb=1, source="LPF A47 A-1, XII")
    if sep not in "\t|":
        fec.constat("F03", A_CORRIGER, "Séparateur de colonnes non admis",
                    f"Les colonnes sont séparées par « {sep} ». Seules la tabulation et la barre « | » sont admises.",
                    "Réexporter le fichier avec un séparateur admis.", nb=1, source="LPF A47 A-1, VI")
    index = entetes(fec, [c.strip().strip('"') for c in entete.split(sep)])
    corps(fec, lignes, sep, index)
    if not fec.lignes:
        raise FecIllisible("aucune ligne d'écriture exploitable dans ce fichier")
    controles_lignes(fec)
    return fec


def entetes(fec, colonnes):
    """Position de chaque champ ; signale les absents, l'ordre et les noms approchants."""
    index, approches = {}, []
    connus = {c.lower(): c for c in CHAMPS + ["Montant", "Sens"] + CHAMPS_TRESORERIE}
    for i, c in enumerate(colonnes):
        cle = re.sub(r"[\s_]", "", c.lower())
        champ = connus.get(c.lower()) or connus.get(cle) or SYNONYMES.get(cle)
        if champ and champ not in index:
            index[champ] = i
            if champ.lower() != c.lower():
                approches.append(f"{c} → {champ}")
    while colonnes and not colonnes[-1]:
        colonnes.pop()
    fec.colonnes = colonnes
    fec.tresorerie = any(c in index for c in CHAMPS_TRESORERIE)
    sens = "Montant" in index and "Sens" in index and not ("Debit" in index and "Credit" in index)
    attendus = [("Montant" if c == "Debit" else "Sens" if c == "Credit" else c) if sens else c for c in CHAMPS]
    absents = [c for c in attendus if c not in index]
    if len(absents) > 9 or "CompteNum" in absents or any(c in absents for c in attendus[11:13]):
        raise FecIllisible("il manque des colonnes indispensables : " + ", ".join(absents))
    if absents:
        fec.constat("F04", A_CORRIGER, pluriel(len(absents), "colonne obligatoire absente", "colonnes obligatoires absentes"),
                    "Manquent : " + ", ".join(absents) + ". Une colonne non utilisée doit exister, même vide.",
                    "Réexporter le fichier depuis le logiciel comptable.", nb=len(absents), source="LPF A47 A-1, VII")
    if approches:
        fec.constat("F04", A_CORRIGER, "Noms de colonnes à rectifier", "Noms lus dans le fichier : " + ", ".join(approches) + ".",
                    "Reprendre exactement les noms de l'arrêté.", nb=len(approches), source="LPF A47 A-1, VII")
    ordre = [index[c] for c in attendus if c in index]
    if ordre != sorted(ordre) or (not absents and ordre != list(range(18))):
        fec.constat("F04", A_CORRIGER, "Colonnes dans le mauvais ordre",
                    "Les 18 informations obligatoires doivent venir en premier et dans l'ordre de l'arrêté.",
                    "Réexporter le fichier depuis le logiciel comptable.", nb=1, source="LPF A47 A-1, VII")
    return index


def corps(fec, lignes, sep, index):
    """Convertit chaque ligne et rassemble les écarts de format."""
    largeur = len(fec.colonnes)
    vides, larges, mal_datees, mal_chiffrees, sens_faux = [], [], defaultdict(list), defaultdict(list), []
    pos = [index.get(c, -1) for c in CHAMPS]
    p_montant, p_sens = index.get("Montant", -1), index.get("Sens", -1)
    avec_sens = pos[11] < 0 or pos[12] < 0
    dates, montants, partage = {}, {}, {}
    guillemets = 0

    def vdate(t, champ, n):
        r = dates.get(t)
        if r is None:
            r = dates[t] = lire_date(t)
        if not r[1]:
            mal_datees[champ].append((n, t))
        return r[0]

    def vmontant(t, n):
        r = montants.get(t)
        if r is None:
            r = lire_montant(t)
            if len(montants) < 200_000:
                montants[t] = r
        if r[1]:
            mal_chiffrees[r[1]].append((n, t))
        return r[0]

    for n, brute in enumerate(lignes[1:], 2):
        if not brute.strip():
            vides.append(n)
            continue
        c = brute.split(sep)
        if len(c) != largeur and len([x for x in c[largeur:] if x.strip()]) + max(0, largeur - len(c)):
            larges.append(n)
            if len(c) < 13:
                continue
        c = [x.strip() for x in c]
        if c[0][:1] == '"' and c[0][-1:] == '"':
            guillemets += 1
            c = [x[1:-1].replace('""', '"') if x[:1] == '"' and x[-1:] == '"' else x for x in c]
        v = [c[p] if 0 <= p < len(c) else "" for p in pos]
        o = Ligne()
        o.n, o.nature = n, ""
        o.journal, o.jlib, o.num, o.compte, o.clib, o.aux, o.alib, o.let = (
            partage.setdefault(x, x) for x in (v[0], v[1], v[2], v[4], v[5], v[6], v[7], v[13]))
        o.piece, o.lib = v[8], v[10]
        o.date, o.pdate = vdate(v[3], "EcritureDate", n), vdate(v[9], "PieceDate", n)
        o.dlet, o.vdate = vdate(v[14], "DateLet", n), vdate(v[15], "ValidDate", n)
        if avec_sens:
            m = vmontant(c[p_montant] if p_montant < len(c) else "", n)
            s = c[p_sens].upper() if p_sens < len(c) else ""
            o.debit, o.credit = (m, 0) if s in ("D", "+1", "1") else (0, m) if s in ("C", "-1") else (0, 0)
            if s not in ("D", "C", "+1", "-1"):
                sens_faux.append(n)
        else:
            o.debit, o.credit = vmontant(v[11], n), vmontant(v[12], n)
        fec.lignes.append(o)
    if vides:
        fec.constat("F05", A_CORRIGER, pluriel(len(vides), "ligne vide", "lignes vides") + " dans le fichier",
                    "L'outil de l'administration signale chaque ligne vide.", "Supprimer ces lignes.", vides)
    if larges:
        fec.constat("F05", A_CORRIGER, pluriel(len(larges), "ligne n'a pas", "lignes n'ont pas") + " le bon nombre de colonnes",
                    f"L'en-tête annonce {largeur} colonnes. Le plus souvent, un libellé contient le séparateur ou un retour à la ligne.",
                    "Corriger le libellé dans le logiciel puis réexporter.", larges, source="LPF A47 A-1, VI")
    if guillemets:
        fec.constat("F05", A_VERIFIER, "Valeurs entourées de guillemets", "Les guillemets feront partie des valeurs lues par l'administration.",
                    "Réexporter sans guillemets.", nb=guillemets)
    for champ, l in mal_datees.items():
        fec.constat("F07", A_CORRIGER, f"Dates mal écrites dans {champ}",
                    f"{pluriel(len(l), 'date')} hors du format AAAAMMJJ ou {'impossible' if len(l) < 2 else 'impossibles'} (exemple ligne {l[0][0]} : « {l[0][1]} »).",
                    "Corriger les dates ou le paramétrage de l'export.", [x[0] for x in l], source="LPF A47 A-1, VI")
    textes = {"point": ("Montants mal écrits", A_CORRIGER, "la virgule doit séparer les décimales, sans autre signe"),
              "milliers": ("Montants avec séparateur de milliers", A_CORRIGER, "aucun séparateur de milliers n'est admis"),
              "decimales": ("Montants avec plus de deux décimales", A_VERIFIER, "ils sont arrondis au centime pour les contrôles"),
              "illisible": ("Montants illisibles", A_CORRIGER, "ils sont comptés pour zéro dans les contrôles")}
    for k, l in mal_chiffrees.items():
        titre, niveau, regle = textes[k]
        fec.constat("F08", niveau, titre, f"{pluriel(len(l), 'montant')} (exemple ligne {l[0][0]} : « {l[0][1]} ») : {regle}.",
                    "Corriger le format des nombres dans l'export.", [x[0] for x in l], source="LPF A47 A-1, VI")
    if sens_faux:
        fec.constat("F08", A_CORRIGER, "Sens débit ou crédit inconnu", "Seuls D et C, ou +1 et -1, sont admis dans la colonne Sens.",
                    "Corriger l'export.", sens_faux, source="BOI-CF-IOR-60-40-20 § 230")


CONVENTION = re.compile(r"(?i)0*|[-./*xn? ]+|na|n/a|nc|néant|neant|ran|an|a[ -]?nouveaux?|sans|aucune?|divers|od|report.*")


def piece_conventionnelle(ref):
    """Vrai si la référence ne désigne aucune pièce (0000, RAN, « - »…)."""
    return bool(CONVENTION.fullmatch(ref.strip()))


def controles_lignes(fec):
    """Contrôles de forme qui portent sur le contenu des champs."""
    L = fec.lignes
    vides = {c: [] for c in OBLIGATOIRES}
    attr = dict(JournalCode="journal", JournalLib="jlib", EcritureNum="num", EcritureDate="date", CompteNum="compte",
                CompteLib="clib", PieceRef="piece", PieceDate="pdate", EcritureLib="lib", ValidDate="vdate")
    dates_fausses = {c["titre"].split()[-1]: set(c["lignes"]) for c in fec.constats if c["code"] == "F07"}
    absents = {c for x in fec.constats if x["titre"].endswith(("absente", "absentes")) for c in re.findall(r"\w+", x["detail"])}
    compte_faux, doubles, nuls, aux_seul, let_sans_date, date_sans_let, nb_let, conv = [], [], [], [], [], [], 0, 0
    for o in L:
        for champ, a in attr.items():
            if not getattr(o, a):
                vides[champ].append(o.n)
        if o.compte and not re.match(r"[1-9]\d\d", o.compte):
            compte_faux.append(o)
        if o.debit and o.credit:
            doubles.append(o.n)
        elif not o.debit and not o.credit:
            nuls.append(o.n)
        if o.aux and not o.alib:
            aux_seul.append(o.n)
        if o.let:
            nb_let += 1
            if not o.dlet:
                let_sans_date.append(o.n)
        elif o.dlet:
            date_sans_let.append(o.n)
        if o.piece and piece_conventionnelle(o.piece):
            conv += 1
    for champ, l in vides.items():
        l = [n for n in l if n not in dates_fausses.get(champ, ())]
        if not l or champ in absents:
            continue
        tous = len(l) == len(L)
        if fec.tresorerie and champ in FACULTATIFS_TRESORERIE:
            fec.constat("F06", INFO, f"{champ} vide", f"{pluriel(len(l), 'ligne')} : admis pour une comptabilité de trésorerie si la donnée n'existe pas.",
                        "", l, source="LPF A47 A-1, VIII")
            continue
        detail = "sur toutes les lignes" if tous else f"sur {pluriel(len(l), 'ligne')} ({part(len(l), len(L))})"
        plus, action = "", "Compléter la donnée dans le logiciel puis réexporter."
        if champ in ("PieceRef", "PieceDate"):
            plus = " Une valeur conventionnelle est admise quand il n'y a pas de pièce, si elle est expliquée dans le descriptif."
        elif champ == "ValidDate":
            plus = " Une écriture sans date de validation est encore un brouillard : la comptabilité n'est pas définitive."
            action = "Valider (clôturer) les écritures puis réexporter le fichier."
        fec.constat("F06", A_CORRIGER, f"{champ} non rempli", f"Ce champ obligatoire est vide {detail}.{plus}", action, l,
                    source="LPF A47 A-1, VII ; BOI-CF-IOR-60-40-20 § 70")
    if compte_faux:
        ex = ", ".join(sorted({o.compte for o in compte_faux})[:4])
        fec.constat("F09", A_CORRIGER, "Numéros de compte hors plan comptable", f"Les trois premiers caractères doivent être des chiffres du plan comptable (exemples : {ex}).",
                    "Corriger le compte ou sa correspondance dans l'export.", [o.n for o in compte_faux], source="LPF A47 A-1, VII ; BOI-CF-IOR-60-40-20 § 130")
    if doubles:
        fec.constat("F10", A_CORRIGER, "Débit et crédit remplis sur la même ligne", f"{pluriel(len(doubles), 'ligne concernée', 'lignes concernées')}. Une ligne est au débit ou au crédit, l'autre côté valant zéro.",
                    "Scinder la ligne en deux.", doubles, source="BOI-CF-IOR-60-40-20 § 210")
    if nuls:
        fec.constat("F10", A_VERIFIER, pluriel(len(nuls), "ligne sans montant", "lignes sans montant"), "Débit et crédit valent zéro. C'est admis seulement si l'opération est enregistrée en devise.",
                    "Supprimer ces lignes ou retrouver le montant.", nuls, source="BOI-CF-IOR-60-40-20 § 260")
    if aux_seul:
        fec.constat("F11", A_CORRIGER, "Comptes auxiliaires sans libellé", f"{pluriel(len(aux_seul), 'ligne')} avec un CompAuxNum mais sans CompAuxLib.",
                    "Donner un nom à ces tiers.", aux_seul, source="BOI-CF-IOR-60-40-20 § 160")
    if let_sans_date and len(let_sans_date) == nb_let:
        fec.constat("F12", INFO, "Lettrage sans date", f"Aucune des {pluriel(nb_let, 'ligne lettrée', 'lignes lettrées')} n'a de DateLet : c'est une limite de l'export du logiciel, pas une erreur de saisie.",
                    "Demander à l'éditeur si la date peut être exportée ; sinon l'indiquer dans le descriptif.", nb=nb_let, source="BOI-CF-IOR-60-40-20 § 70 et 240")
    elif let_sans_date or date_sans_let:
        l = let_sans_date + date_sans_let
        fec.constat("F12", A_VERIFIER, "Lettrage et date de lettrage incohérents", f"{pluriel(len(let_sans_date), 'ligne lettrée', 'lignes lettrées')} sans date, {pluriel(len(date_sans_let), 'date')} sans lettrage.",
                    "Refaire le lettrage de ces lignes.", l, source="BOI-CF-IOR-60-40-20 § 240")
    if conv > 0.05 * len(L):   # les à-nouveaux seuls restent sous ce seuil
        ex = Counter(o.piece for o in L if o.piece and piece_conventionnelle(o.piece)).most_common(3)
        fec.constat("F13", INFO, "Références de pièce sans signification", f"{nombre(conv)} lignes sur {nombre(len(L))} ({part(conv, len(L))}) ont une référence conventionnelle ("
                    + ", ".join(f"« {k} »" for k, _ in ex) + ") : le lien avec la pièce justificative n'est pas direct.",
                    "Expliquer cette convention dans le descriptif et pouvoir retrouver la pièce autrement (date, tiers, GED).", nb=conv, source="BOI-CF-IOR-60-40-20 § 180")
    libelles(fec)


def part(n, total):
    p = 100 * n / total
    return "moins de 1 %" if p < 1 else f"{p:.0f} %" if p <= 99 or n == total else "plus de 99 %"


def libelles(fec):
    """Un code doit garder le même libellé ; un libellé doit dire quelque chose."""
    comptes, journaux, abimes, pauvres = defaultdict(set), defaultdict(set), [], []
    for o in fec.lignes:
        comptes[o.compte].add(o.clib)
        journaux[o.journal].add(o.jlib)
        if re.search(r"Ã[©¨ª ®´»¢§\xa0]|Â[°«» ]|ï¿½|\ufffd", o.lib + o.clib + o.jlib):
            abimes.append(o.n)
        if re.fullmatch(r"(?i)(libell[ée] (par )?d[ée]faut|sans libell[ée]|[\W_\d]{0,3}|ecriture|écriture)", o.lib):
            pauvres.append(o.n)
    multi = [k for k, v in comptes.items() if len(v) > 1]
    jmulti = [k for k, v in journaux.items() if len(v) > 1]
    if multi or jmulti:
        x = multi + jmulti
        fec.constat("F14", A_VERIFIER, "Un même code porte plusieurs libellés", ("Comptes : " + ", ".join(multi[:5]) + ("…" if len(multi) > 5 else "") + ". " if multi else "")
                    + ("Journaux : " + ", ".join(jmulti[:5]) + ". " if jmulti else "") + "Un code ne doit désigner qu'une chose.",
                    "Harmoniser les libellés, ou séparer les comptes.", nb=len(x))
    vagues = sorted({(k, next(iter(v))) for k, v in journaux.items() if len(next(iter(v)).strip()) < 3 or next(iter(v)).strip() == k})
    if vagues:
        fec.constat("F14", INFO, "Libellés de journaux peu parlants", "Journaux " + ", ".join(f"{k} (« {l} »)" for k, l in vagues[:6]) + ".",
                    "Donner un nom complet (achats, ventes, banque…).", nb=len(vagues), source="BOI-CF-IOR-60-40-20 § 90")
    if abimes:
        fec.constat("F14", A_VERIFIER, "Accents abîmés", f"{pluriel(len(abimes), 'ligne')} avec des caractères du type « Ã© » : le fichier a été converti deux fois.",
                    "Réexporter le fichier sans passer par un tableur.", abimes)
    if len(pauvres) > 5:
        fec.constat("F14", INFO, "Libellés d'écriture vides de sens", f"{pluriel(len(pauvres), 'ligne')} avec un libellé par défaut.", "Préciser les libellés à la saisie.", pauvres)


def resume(fec):
    """Texte court du contrôle de forme."""
    sep = {"\t": "tabulation", "|": "barre |"}.get(fec.separateur, f"« {fec.separateur} »")
    s = [f"Fichier : {fec.nom}", f"{nombre(len(fec.lignes))} lignes, {len(fec.colonnes)} colonnes, séparateur {sep}, encodage {fec.encodage}"]
    noms = {A_CORRIGER: "À CORRIGER", A_VERIFIER: "À VÉRIFIER", INFO: "INFORMATION"}
    for niv in (A_CORRIGER, A_VERIFIER, INFO):
        for c in fec.constats:
            if c["niveau"] == niv:
                s.append(f"[{noms[niv]}] {c['code']} {c['titre']} : {c['detail']}")
    faux = sum(c["niveau"] == A_CORRIGER for c in fec.constats)
    s.append(f"Forme non conforme : {pluriel(faux, 'point')} à corriger." if faux else "Forme conforme à l'article A47 A-1 du LPF pour les points contrôlés.")
    return "\n".join(s)


def main():
    p = argparse.ArgumentParser(description="Contrôle la forme d'un FEC (article A47 A-1 du LPF).")
    p.add_argument("fichier", help="fichier FEC (.txt ou .csv)")
    a = p.parse_args()
    try:
        fec = lire(a.fichier)
    except FecIllisible as e:
        print(f"Fichier refusé : {e}.", file=sys.stderr)
        return 2
    print(resume(fec))
    return 1 if any(c["niveau"] == A_CORRIGER for c in fec.constats) else 0


if __name__ == "__main__":
    sys.exit(main())

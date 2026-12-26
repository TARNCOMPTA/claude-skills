#!/usr/bin/env python3
"""Calculs d'un dossier prévisionnel, mois par mois, avec contrôles de cohérence.

Usage :
    python calculs.py <hypotheses.json> [--json resultats.json]

Affiche une synthèse, les valeurs par défaut retenues, les points d'attention et le
résultat des contrôles. Ne produit pas de PDF : voir generate_previsionnel.py.
Le format des hypothèses est décrit dans references/structure_hypotheses.md.

Codes de sortie : 0 réussi, 2 hypothèses refusées, 3 contrôle de cohérence en échec.

Tous les flux mensuels sont des euros entiers. L'arrondi porte sur le cumul, si bien que
les totaux annuels sont justes et que le bilan équilibre exactement.
"""
import argparse
import json
import math
import sys
from datetime import date

# Règles fiscales, vérifiées en décembre 2026 (CGI art. 219 I-b, 287 et 1668)
TAUX_IS = 25.0
TAUX_IS_REDUIT = 15.0
PLAFOND_IS_REDUIT = 42500
CA_MAX_IS_REDUIT = 10_000_000
SEUIL_ACOMPTES_IS = 3000
CA_MAX_TVA_TRIMESTRIELLE = 1_000_000
# Sociétés tenues de doter la réserve légale (C. com. art. L232-10)
FORMES_RESERVE_LEGALE = {"SARL", "EURL", "SELARL", "SELARLU", "SAS", "SASU", "SELAS", "SELASU", "SA", "SCA"}

MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


class HypothesesInvalides(Exception):
    """Hypothèses refusées. `erreurs` contient une phrase par problème."""

    def __init__(self, erreurs):
        super().__init__("\n".join(erreurs))
        self.erreurs = erreurs


class ControleEchoue(Exception):
    pass


# ── Outils numériques ────────────────────────────────────────────

def arrondi(x):
    return math.floor(x + 0.5 + 1e-9)


def fmt(n):
    """1234567 -> « 1 234 567 » (espaces insécables)."""
    return f"{arrondi(n):,}".replace(",", "\u00a0")


def pct(x, decimales=1):
    return f"{x:.{decimales}f}".replace(".", ",") + "\u00a0%"


def cumul(serie):
    out, s = [], 0
    for x in serie:
        s += x
        out.append(s)
    return out


def entiers(serie):
    """Arrondit une suite sans dérive : la somme arrondie suit la somme exacte."""
    out, exact, fait = [], 0.0, 0
    for x in serie:
        exact += x
        r = arrondi(exact)
        out.append(r - fait)
        fait = r
    return out


def part(serie, taux):
    return entiers([x * taux / 100 for x in serie])


def decale(serie, jours):
    """Règlement différé : 45 jours = moitié le mois suivant, moitié celui d'après."""
    k, f = jours // 30, (jours % 30) / 30
    a = lambda m: serie[m] if m >= 0 else 0
    return entiers([(1 - f) * a(m - k) + f * a(m - k - 1) for m in range(len(serie))])


def additionne(series, n):
    out = [0] * n
    for s in series:
        for i, x in enumerate(s):
            out[i] += x
    return out


# ── Lecture et contrôle des hypothèses ───────────────────────────

class Lecteur:
    """Lit les hypothèses, réunit toutes les erreurs et note les valeurs par défaut."""

    def __init__(self, n):
        self.n = n
        self.erreurs = []
        self.defauts = []

    def erreur(self, ou, quoi):
        self.erreurs.append(f"{ou} : {quoi}")

    def champs(self, obj, ou, permis):
        if not isinstance(obj, dict):
            self.erreur(ou, "un objet { } est attendu")
            return {}
        for c in obj:
            if c not in permis:
                self.erreur(ou, f"champ inconnu « {c} » (acceptés : {', '.join(permis)})")
        return obj

    def liste(self, h, cle):
        v = h.get(cle, [])
        if not isinstance(v, list):
            self.erreur(cle, "une liste [ ] est attendue")
            return []
        return v

    def est_nombre(self, v):
        return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)

    def nombre(self, obj, cle, ou, mini=0, maxi=1e10, defaut=None, note=True, entier=False):
        v = obj.get(cle)
        if v is None:
            if defaut is None:
                self.erreur(ou, f"« {cle} » manque")
                return mini
            if note:
                self.defauts.append(f"{ou} : {cle} = {defaut}")
            return defaut
        if not self.est_nombre(v):
            self.erreur(ou, f"« {cle} » doit être un nombre, sans espace ni symbole (reçu : {v!r})")
            return mini
        if v < mini or v > maxi:
            self.erreur(ou, f"« {cle} » = {v} est hors limites ({mini} à {maxi:g})")
            return mini
        if entier and v != int(v):
            self.erreur(ou, f"« {cle} » doit être un nombre entier (reçu : {v})")
            return mini
        return int(v) if entier else v

    def texte(self, obj, cle, ou, requis=True):
        v = obj.get(cle)
        if v is None or v == "":
            if requis:
                self.erreur(ou, f"« {cle} » manque")
            return ""
        if not isinstance(v, str):
            self.erreur(ou, f"« {cle} » doit être un texte")
            return ""
        return v.strip()

    def choix(self, obj, cle, ou, valeurs, defaut=None):
        v = obj.get(cle)
        if v is None and defaut is not None:
            self.defauts.append(f"{ou} : {cle} = {defaut}")
            return defaut
        if v not in valeurs:
            self.erreur(ou, f"« {cle} » doit valoir {' ou '.join(valeurs)} (reçu : {v!r})")
            return valeurs[0]
        return v

    def oui_non(self, obj, cle, ou, defaut):
        v = obj.get(cle)
        if v is None:
            self.defauts.append(f"{ou} : {cle} = {'oui' if defaut else 'non'}")
            return defaut
        if not isinstance(v, bool):
            self.erreur(ou, f"« {cle} » doit valoir true ou false")
            return defaut
        return v

    def serie(self, obj, cle, ou, mini=0, maxi=1e10, evolution=None, constant=True, defaut=None):
        """Une valeur par exercice : liste, ou première valeur avec un taux d'évolution."""
        v = obj.get(cle)
        if v is None and defaut is not None:
            return [defaut] * self.n
        if v is None:
            self.erreur(ou, f"« {cle} » manque")
            return [mini] * self.n
        evo = obj.get(evolution) if evolution else None
        if isinstance(v, list):
            if evo is not None:
                self.erreur(ou, f"donner une liste dans « {cle} » ou un taux dans « {evolution} », pas les deux")
            if len(v) != self.n:
                self.erreur(ou, f"« {cle} » doit contenir {self.n} valeurs, une par exercice (reçu : {len(v)})")
                return [mini] * self.n
            for x in v:
                if not self.est_nombre(x) or x < mini or x > maxi:
                    self.erreur(ou, f"« {cle} » contient une valeur refusée : {x!r}")
                    return [mini] * self.n
            return list(v)
        base = self.nombre(obj, cle, ou, mini, maxi)
        if evo is None:
            if self.n > 1 and not constant:
                self.erreur(ou, f"préciser l'évolution de « {cle} » : une liste de {self.n} valeurs, ou « {evolution} » en %")
            elif self.n > 1 and base and evolution:
                self.defauts.append(f"{ou} : {cle} sans évolution d'un exercice à l'autre")
            return [base] * self.n
        taux = evo if isinstance(evo, list) else [evo] * (self.n - 1)
        if len(taux) != self.n - 1 or not all(self.est_nombre(t) and -100 <= t <= 1000 for t in taux):
            self.erreur(ou, f"« {evolution} » doit être un taux en %, ou {self.n - 1} taux")
            return [base] * self.n
        out = [base]
        for t in taux:
            out.append(out[-1] * (1 + t / 100))
        return out


def lire(h):
    """Contrôle les hypothèses. Rend un dictionnaire normalisé ou lève HypothesesInvalides."""
    if not isinstance(h, dict):
        raise HypothesesInvalides(["Le fichier doit contenir un objet JSON { }."])
    d = h.get("dossier") if isinstance(h.get("dossier"), dict) else {}
    n = d.get("exercices", 3)
    if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= 5:
        raise HypothesesInvalides(["dossier : « exercices » doit être un nombre entier de 1 à 5"])
    L = Lecteur(n)
    M = 12 * n
    L.champs(h, "hypothèses", ["dossier", "client", "cabinet", "introduction", "procedure", "investissements",
                                "apports", "subventions", "emprunts", "activites", "achats", "frais_generaux",
                                "impots_taxes", "salaires", "dirigeants", "dividendes", "ouverture", "passif_plan"])
    if not isinstance(h.get("dossier"), dict):
        L.erreur("dossier", "ce bloc manque")
    L.champs(d, "dossier", ["type", "date_debut", "exercices", "regime", "taux_is_reduit", "tva"])
    out = {"n": n, "M": M}
    out["type"] = L.choix(d, "type", "dossier", ["creation", "reprise", "financement", "continuation"])
    out["regime"] = L.choix(d, "regime", "dossier", ["IS", "IR"])
    out["tva"] = L.choix(d, "tva", "dossier", ["mensuelle", "trimestrielle", "franchise"])
    out["is_reduit"] = L.oui_non(d, "taux_is_reduit", "dossier", True) if out["regime"] == "IS" else False
    try:
        debut = date.fromisoformat(L.texte(d, "date_debut", "dossier"))
        if debut.day != 1:
            L.erreur("dossier", "« date_debut » doit être le premier jour d'un mois")
    except ValueError:
        L.erreur("dossier", "« date_debut » doit s'écrire AAAA-MM-JJ")
        debut = date(2000, 1, 1)
    out["debut"] = debut

    c = L.champs(h.get("client", {}), "client", ["nom", "forme", "dirigeant", "adresse", "activite", "siren", "naf", "email", "telephone"])
    out["client"] = {k: L.texte(c, k, "client", k in ("nom", "forme", "activite")) for k in
                     ("nom", "forme", "dirigeant", "adresse", "activite", "siren", "naf", "email", "telephone")}
    cab = L.champs(h.get("cabinet", {}), "cabinet", ["nom", "adresse", "ville", "telephone", "email", "site"])
    out["cabinet"] = {k: L.texte(cab, k, "cabinet", False) for k in cab}

    def paragraphes(v, ou):
        v = [v] if isinstance(v, str) else v
        if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
            L.erreur(ou, "une liste de paragraphes est attendue")
            return []
        return [x.strip() for x in v if x.strip()]
    out["introduction"] = paragraphes(h.get("introduction", []), "introduction")
    out["procedure"] = paragraphes(h.get("procedure", []), "procedure")

    franchise = out["tva"] == "franchise"

    def tva(o, ou, defaut=20):
        if franchise:
            if o.get("tva"):
                L.erreur(ou, "pas de TVA en franchise : saisir les montants TTC et retirer « tva »")
            return 0
        return L.nombre(o, "tva", ou, 0, 20, defaut)

    def mois(o, ou, cle="mois", defaut=1, maxi=M):
        return L.nombre(o, cle, ou, 1, maxi, defaut, note=False, entier=True)

    def nom(o, cle, i, bloc):
        v = o.get("libelle", o.get("poste", o.get("nom"))) if isinstance(o, dict) else None
        return f"{bloc} n° {i + 1}" + (f" ({v})" if isinstance(v, str) and v else "")

    out["investissements"] = []
    for i, o in enumerate(L.liste(h, "investissements")):
        ou = nom(o, "libelle", i, "investissement")
        o = L.champs(o, ou, ["libelle", "montant_ht", "duree_ans", "mois", "tva", "nature"])
        if "duree_ans" not in o:
            L.erreur(ou, "« duree_ans » manque (0 pour un bien non amortissable : fonds de commerce, terrain, dépôt de garantie)")
        nature = L.choix(o, "nature", ou, ["corporelle", "incorporelle", "financiere"], "corporelle") if "nature" in o else "corporelle"
        out["investissements"].append({
            "libelle": L.texte(o, "libelle", ou), "montant": arrondi(L.nombre(o, "montant_ht", ou)),
            "duree": L.nombre(o, "duree_ans", ou, 0, 50, 0, note=False), "mois": mois(o, ou), "tva": tva(o, ou, 0 if nature == "financiere" else 20), "nature": nature})

    out["apports"] = []
    for i, o in enumerate(L.liste(h, "apports")):
        ou = nom(o, "libelle", i, "apport")
        o = L.champs(o, ou, ["libelle", "type", "montant", "mois", "remboursements"])
        a = {"libelle": L.texte(o, "libelle", ou), "type": L.choix(o, "type", ou, ["capital", "compte_courant", "exploitant"]),
             "montant": arrondi(L.nombre(o, "montant", ou)), "mois": mois(o, ou),
             "remboursements": [arrondi(x) for x in L.serie(o, "remboursements", ou, defaut=0)]}
        if a["type"] == "exploitant" and out["regime"] == "IS":
            L.erreur(ou, "le type « exploitant » est réservé au régime IR")
        if any(a["remboursements"]):
            if a["type"] != "compte_courant":
                L.erreur(ou, "seul un compte courant peut être remboursé")
            verse = 0
            for y, r in enumerate(a["remboursements"]):
                verse += r
                if r and a["mois"] > 12 * (y + 1) or verse > a["montant"]:
                    L.erreur(ou, "les remboursements dépassent l'apport")
                    break
        out["apports"].append(a)

    out["subventions"] = []
    for i, o in enumerate(L.liste(h, "subventions")):
        ou = nom(o, "libelle", i, "subvention")
        o = L.champs(o, ou, ["libelle", "type", "montant", "mois", "duree_ans"])
        t = L.choix(o, "type", ou, ["investissement", "exploitation"])
        out["subventions"].append({"libelle": L.texte(o, "libelle", ou), "type": t, "montant": arrondi(L.nombre(o, "montant", ou)),
                                   "mois": mois(o, ou), "duree": L.nombre(o, "duree_ans", ou, 0.5, 50) if t == "investissement" else 0})

    out["emprunts"] = []
    for i, o in enumerate(L.liste(h, "emprunts")):
        ou = nom(o, "libelle", i, "emprunt")
        o = L.champs(o, ou, ["libelle", "montant", "taux", "duree_mois", "differe_mois", "mois", "assurance_mensuelle", "existant"])
        existant = o.get("existant", False)
        if not isinstance(existant, bool):
            L.erreur(ou, "« existant » doit valoir true ou false")
        if existant and "mois" in o:
            L.erreur(ou, "un emprunt existant n'a pas de « mois » de déblocage")
        e = {"libelle": L.texte(o, "libelle", ou), "montant": arrondi(L.nombre(o, "montant", ou, 1)),
             "taux": L.nombre(o, "taux", ou, 0, 25), "duree": L.nombre(o, "duree_mois", ou, 1, 480, entier=True),
             "differe": L.nombre(o, "differe_mois", ou, 0, 120, 0, note=False, entier=True),
             "mois": 0 if existant else mois(o, ou), "existant": bool(existant),
             "assurance": L.nombre(o, "assurance_mensuelle", ou, 0, 1e6, 0)}
        if e["differe"] >= e["duree"]:
            L.erreur(ou, "le différé doit être plus court que la durée")
        out["emprunts"].append(e)

    out["activites"] = []
    if not L.liste(h, "activites"):
        L.erreur("activites", "au moins une activité est nécessaire")
    for i, o in enumerate(L.liste(h, "activites")):
        ou = nom(o, "libelle", i, "activité")
        o = L.champs(o, ou, ["libelle", "type", "ca", "croissance", "taux_marge", "tva", "tva_sur", "delai_client_jours", "saisonnalite"])
        t = L.choix(o, "type", ou, ["marchandises", "production", "services"])
        if t == "services" and "taux_marge" not in o:
            marge = 100
        else:
            marge = L.nombre(o, "taux_marge", ou, 0, 100)
        s = o.get("saisonnalite")
        if s is None:
            L.defauts.append(f"{ou} : chiffre d'affaires réparti également sur 12 mois")
            s = [1] * 12
        elif not (isinstance(s, list) and len(s) == 12 and all(L.est_nombre(x) and x >= 0 for x in s) and sum(s) > 0):
            L.erreur(ou, "« saisonnalite » doit contenir 12 poids positifs, un par mois de l'exercice")
            s = [1] * 12
        out["activites"].append({
            "libelle": L.texte(o, "libelle", ou), "type": t, "marge": marge, "saison": s, "tva": tva(o, ou),
            "ca": [arrondi(x) for x in L.serie(o, "ca", ou, evolution="croissance", constant=False)],
            "encaissements": L.choix(o, "tva_sur", ou, ["debits", "encaissements"]) == "encaissements" if "tva_sur" in o else t == "services",
            "delai": L.nombre(o, "delai_client_jours", ou, 0, 180, entier=True)})

    achete = any(a["marge"] < 100 for a in out["activites"])
    o = L.champs(h.get("achats", {}), "achats", ["tva", "delai_fournisseurs_jours", "delai_frais_jours", "stock_jours"])
    out["achats"] = {
        "tva": tva(o, "achats") if achete else 0,
        "delai": L.nombre(o, "delai_fournisseurs_jours", "achats", 0, 180, None if achete else 0, note=False, entier=True),
        "delai_frais": L.nombre(o, "delai_frais_jours", "achats", 0, 180, 30, entier=True),
        "stock": L.nombre(o, "stock_jours", "achats", 0, 720, None if achete else 0, note=False)}

    out["frais"] = []
    for i, o in enumerate(L.liste(h, "frais_generaux")):
        ou = nom(o, "libelle", i, "frais généraux")
        o = L.champs(o, ou, ["libelle", "montant", "croissance", "pct_ca", "tva", "variable"])
        f = {"libelle": L.texte(o, "libelle", ou), "tva": tva(o, ou), "pct_ca": None}
        if "pct_ca" in o:
            if "montant" in o:
                L.erreur(ou, "donner « montant » ou « pct_ca », pas les deux")
            f.update(pct_ca=L.nombre(o, "pct_ca", ou, 0, 100), montants=None, variable=True)
        else:
            v = o.get("variable", False)
            if not isinstance(v, bool):
                L.erreur(ou, "« variable » doit valoir true ou false")
            f.update(montants=[arrondi(x) for x in L.serie(o, "montant", ou, evolution="croissance")], variable=bool(v))
        out["frais"].append(f)

    out["impots"] = []
    for i, o in enumerate(L.liste(h, "impots_taxes")):
        ou = nom(o, "libelle", i, "impôts et taxes")
        o = L.champs(o, ou, ["libelle", "montant", "croissance", "mois_paiement"])
        out["impots"].append({"libelle": L.texte(o, "libelle", ou), "mois": mois(o, ou, "mois_paiement", 12, 12),
                              "montants": [arrondi(x) for x in L.serie(o, "montant", ou, evolution="croissance")]})

    out["salaires"] = []
    for i, o in enumerate(L.liste(h, "salaires")):
        ou = nom(o, "poste", i, "salaire")
        o = L.champs(o, ou, ["poste", "effectif", "brut_mensuel", "augmentation", "charges_patronales", "charges_salariales", "mois_debut"])
        out["salaires"].append({
            "poste": L.texte(o, "poste", ou), "effectif": L.serie(o, "effectif", ou, 0, 1000),
            "brut": L.serie(o, "brut_mensuel", ou, 0, 1e6, evolution="augmentation"),
            "patronales": L.nombre(o, "charges_patronales", ou, 0, 100), "salariales": L.nombre(o, "charges_salariales", ou, 0, 50),
            "mois": mois(o, ou, "mois_debut")})

    out["dirigeants"] = []
    for i, o in enumerate(L.liste(h, "dirigeants")):
        ou = nom(o, "nom", i, "dirigeant")
        o = L.champs(o, ou, ["nom", "remuneration", "taux_cotisations"])
        out["dirigeants"].append({"nom": L.texte(o, "nom", ou), "remuneration": [arrondi(x) for x in L.serie(o, "remuneration", ou)],
                                  "taux": L.serie(o, "taux_cotisations", ou, 0, 100)})
    out["dividendes"] = [arrondi(x) for x in L.serie(h, "dividendes", "dividendes", defaut=0)]
    if any(out["dividendes"]) and out["regime"] == "IR":
        L.erreur("dividendes", "pas de dividendes au régime IR : utiliser « dirigeants » pour les prélèvements")

    p = h.get("passif_plan")
    out["plan"] = None
    if p is not None:
        p = L.champs(p, "passif_plan", ["libelle", "montant", "echeances"])
        out["plan"] = {"libelle": L.texte(p, "libelle", "passif_plan"), "montant": arrondi(L.nombre(p, "montant", "passif_plan")),
                       "echeances": [arrondi(x) for x in L.serie(p, "echeances", "passif_plan")]}
        if sum(out["plan"]["echeances"]) > out["plan"]["montant"]:
            L.erreur("passif_plan", "les échéances dépassent le passif à apurer")
        if "ouverture" not in h:
            L.erreur("passif_plan", "le bilan d'« ouverture » est nécessaire")
    if out["type"] == "continuation" and p is None:
        L.erreur("passif_plan", "nécessaire pour un plan de continuation")

    CLES = ["immobilisations_nettes", "stocks", "creances", "tresorerie", "capital", "reserve_legale", "reserves", "comptes_courants",
            "fournisseurs", "dettes_fiscales_sociales"]
    o = L.champs(h.get("ouverture", {}), "ouverture", CLES + ["dotations", "deficit_reportable", "is_precedent"])
    ouv = {k: arrondi(L.nombre(o, k, "ouverture", -1e10 if k in ("reserves", "tresorerie") else 0, 1e10, 0, note=False)) for k in CLES}
    ouv["dotations"] = [arrondi(x) for x in L.serie(o, "dotations", "ouverture", defaut=0)]
    ouv["deficit"] = arrondi(L.nombre(o, "deficit_reportable", "ouverture", 0, 1e10, 0, note=False))
    ouv["is_precedent"] = arrondi(L.nombre(o, "is_precedent", "ouverture", 0, 1e10, 0, note=False))
    ouv["emprunts"] = sum(e["montant"] for e in out["emprunts"] if e["existant"])
    ouv["plan"] = out["plan"]["montant"] if out["plan"] else 0
    ouv["actif"] = ouv["immobilisations_nettes"] + ouv["stocks"] + ouv["creances"] + max(0, ouv["tresorerie"])
    ouv["passif"] = (ouv["capital"] + ouv["reserve_legale"] + ouv["reserves"] + ouv["comptes_courants"] + ouv["fournisseurs"]
                     + ouv["dettes_fiscales_sociales"] + ouv["emprunts"] + ouv["plan"] + max(0, -ouv["tresorerie"]))
    if sum(ouv["dotations"]) > ouv["immobilisations_nettes"]:
        L.erreur("ouverture", "les dotations dépassent la valeur nette des immobilisations")
    if ouv["actif"] != ouv["passif"]:
        L.erreur("ouverture", f"le bilan d'ouverture n'équilibre pas : actif {fmt(ouv['actif'])} €, passif {fmt(ouv['passif'])} €"
                 " (emprunts existants et passif du plan compris)")
    out["ouverture"] = ouv
    out["existe"] = "ouverture" in h or ouv["passif"] > 0

    capital = ouv["capital"] + sum(a["montant"] for a in out["apports"] if a["type"] == "capital")
    if out["regime"] == "IS" and not capital:
        L.erreur("apports", "aucun apport en capital pour une société à l'IS")
    if L.erreurs:
        raise HypothesesInvalides(L.erreurs)
    out["defauts"] = L.defauts
    return out


# ── Moteur ───────────────────────────────────────────────────────

def echeancier(e, M):
    """Capital, intérêts, assurance et capital restant dû, mois par mois."""
    t = e["taux"] / 1200
    crd = float(e["montant"])
    capital, interets, assurance = [0.0] * M, [0.0] * M, [0.0] * M
    k = e["duree"] - e["differe"]
    annuite = crd / k if t == 0 else crd * t / (1 - (1 + t) ** -k)
    for r in range(1, e["duree"] + 1):
        i = crd * t
        c = 0.0 if r <= e["differe"] else (crd if r == e["duree"] else annuite - i)
        m = e["mois"] + r - 1  # première échéance le mois suivant le déblocage
        if m < M:
            capital[m], interets[m], assurance[m] = c, i, e["assurance"]
        crd -= c
    capital = entiers(capital)
    debloque = [e["montant"] if (m + 1 == e["mois"]) else 0 for m in range(M)]
    dette, solde = [], e["montant"] if e["existant"] else 0
    for m in range(M):
        solde += debloque[m] - capital[m]
        dette.append(solde)
    return {"libelle": e["libelle"], "capital": capital, "interets": entiers(interets), "assurance": entiers(assurance),
            "debloque": debloque, "dette": dette, "echeance": annuite}


def lineaire(montant, debut, duree_ans, M):
    """Étalement linéaire au prorata des mois, à partir du mois d'acquisition."""
    nb = max(1, round(duree_ans * 12))
    return entiers([montant / nb if debut - 1 <= m < debut - 1 + nb else 0 for m in range(M)])


def calculer(h):
    """Déroule les hypothèses lues par `lire`. Rend les tableaux du dossier."""
    n, M = h["n"], h["M"]
    an = lambda s: [sum(s[12 * y:12 * y + 12]) for y in range(n)]
    fin = lambda s: [s[12 * y + 11] for y in range(n)]
    zero = lambda: [0] * M
    mois_civil = [(h["debut"].month - 1 + m) % 12 + 1 for m in range(M)]
    ouv = h["ouverture"]
    IS = h["regime"] == "IS"

    # Ventes, achats consommés, stocks
    ventes, conso_m, conso_p = [], zero(), zero()
    encaisse, tva_fact, tva_exig = zero(), zero(), zero()
    for a in h["activites"]:
        s = []
        for y in range(n):
            s += entiers([a["ca"][y] * p / sum(a["saison"]) for p in a["saison"]])
        t = part(s, a["tva"])
        cash_t = decale(t, a["delai"])
        encaisse = additionne([encaisse, decale(s, a["delai"]), cash_t], M)
        tva_fact = additionne([tva_fact, t], M)
        tva_exig = additionne([tva_exig, cash_t if a["encaissements"] else t], M)
        c = part(s, 100 - a["marge"])
        if a["type"] == "marchandises":
            conso_m = additionne([conso_m, c], M)
        else:
            conso_p = additionne([conso_p, c], M)
        ventes.append({"libelle": a["libelle"], "type": a["type"], "mensuel": s, "annuel": an(s), "tva": a["tva"], "marge": a["marge"]})
    ca = additionne([v["mensuel"] for v in ventes], M)
    conso = additionne([conso_m, conso_p], M)
    stock, achats, niveau = [], [], ouv["stocks"]
    for m in range(M):
        cible = arrondi(an(conso)[m // 12] * h["achats"]["stock"] / 360)
        achat = max(0, conso[m] + cible - niveau)
        niveau += achat - conso[m]
        achats.append(achat)
        stock.append(niveau)
    if any(s < 0 for s in stock):
        raise ControleEchoue("stock négatif")
    tva_achats = part(achats, h["achats"]["tva"])
    paye_achats = additionne([decale(achats, h["achats"]["delai"]), decale(tva_achats, h["achats"]["delai"])], M)

    # Frais généraux
    frais, tva_frais, paye_frais, frais_var = [], zero(), zero(), zero()
    for f in h["frais"]:
        s = part(ca, f["pct_ca"]) if f["pct_ca"] is not None else [x for y in range(n) for x in entiers([f["montants"][y] / 12] * 12)]
        t = part(s, f["tva"])
        tva_frais = additionne([tva_frais, t], M)
        paye_frais = additionne([paye_frais, decale(s, h["achats"]["delai_frais"]), decale(t, h["achats"]["delai_frais"])], M)
        if f["variable"]:
            frais_var = additionne([frais_var, s], M)
        frais.append({"libelle": f["libelle"], "mensuel": s, "annuel": an(s), "variable": f["variable"]})
    emprunts = [echeancier(e, M) for e in h["emprunts"]]
    capital_e = additionne([e["capital"] for e in emprunts], M)
    interets = additionne([e["interets"] for e in emprunts], M)
    assurance = additionne([e["assurance"] for e in emprunts], M)
    debloque = additionne([e["debloque"] for e in emprunts], M)
    if any(assurance):
        frais.append({"libelle": "Assurance des emprunts", "mensuel": assurance, "annuel": an(assurance), "variable": False})
    externes = additionne([f["mensuel"] for f in frais], M)
    impots, lignes_impots = zero(), []
    for t in h["impots"]:
        s = [t["montants"][m // 12] if m % 12 + 1 == t["mois"] else 0 for m in range(M)]
        impots = additionne([impots, s], M)
        lignes_impots.append({"libelle": t["libelle"], "annuel": an(s)})

    # Personnel et dirigeants
    bruts, patronales, salariales, postes = zero(), zero(), zero(), []
    for s in h["salaires"]:
        b = entiers([s["effectif"][m // 12] * s["brut"][m // 12] if m + 1 >= s["mois"] else 0 for m in range(M)])
        p, q = part(b, s["patronales"]), part(b, s["salariales"])
        bruts, patronales, salariales = additionne([bruts, b], M), additionne([patronales, p], M), additionne([salariales, q], M)
        postes.append({"libelle": s["poste"], "annuel": an(b), "charges": an(p), "taux": s["patronales"],
                       "effectif": [s["effectif"][y] if s["mois"] <= 12 * (y + 1) else 0 for y in range(n)]})
    nets = [b - q for b, q in zip(bruts, salariales)]
    charges_dues = [p + q for p, q in zip(patronales, salariales)]
    charges_payees = [0] + charges_dues[:-1]
    remun, cotis, dirigeants = zero(), zero(), []
    for g in h["dirigeants"]:
        r = [x for y in range(n) for x in entiers([g["remuneration"][y] / 12] * 12)]
        q = entiers([r[m] * g["taux"][m // 12] / 100 for m in range(M)])
        remun, cotis = additionne([remun, r], M), additionne([cotis, q], M)
        dirigeants.append({"libelle": g["nom"], "annuel": an(r), "charges": an(q)})
    cotis_payees, du = zero(), 0  # par trimestre civil, le mois suivant
    for m in range(M):
        if m and mois_civil[m] % 3 == 1:
            cotis_payees[m], du = du, 0
        du += cotis[m]
    charge_dirigeant = remun if IS else zero()
    prelevements = zero() if IS else remun

    # Investissements, amortissements, subventions
    invest, tva_immo, dap, immos = zero(), zero(), zero(), []
    if ouv["immobilisations_nettes"]:
        s = [x for y in range(n) for x in entiers([ouv["dotations"][y] / 12] * 12)]
        dap = additionne([dap, s], M)
        immos.append({"libelle": "Immobilisations existantes (valeur nette)", "montant": ouv["immobilisations_nettes"], "duree": None,
                      "dotations": an(s), "nature": "existante", "mois": 0, "annuel": [0] * n})
    for i in h["investissements"]:
        a = [i["montant"] if m + 1 == i["mois"] else 0 for m in range(M)]
        s = lineaire(i["montant"], i["mois"], i["duree"], M) if i["duree"] else zero()
        invest, dap = additionne([invest, a], M), additionne([dap, s], M)
        tva_immo = additionne([tva_immo, part(a, i["tva"])], M)
        immos.append({"libelle": i["libelle"], "montant": i["montant"], "duree": i["duree"], "dotations": an(s),
                      "nature": i["nature"], "mois": i["mois"], "annuel": an(a)})
    sub_exp, sub_inv, quote = zero(), zero(), zero()
    for s in h["subventions"]:
        a = [s["montant"] if m + 1 == s["mois"] else 0 for m in range(M)]
        if s["type"] == "exploitation":
            sub_exp = additionne([sub_exp, a], M)
        else:
            sub_inv = additionne([sub_inv, a], M)
            quote = additionne([quote, lineaire(s["montant"], s["mois"], s["duree"], M)], M)

    # Résultat avant impôt, puis impôt sur les sociétés
    avant = [ca[m] + sub_exp[m] + quote[m] - conso[m] - externes[m] - impots[m] - bruts[m] - patronales[m]
             - charge_dirigeant[m] - cotis[m] - dap[m] - interets[m] for m in range(M)]
    impot, is_paye = zero(), zero()
    deficit, detail_is = ouv["deficit"], []
    if IS:
        mois_cloture = mois_civil[11]
        solde_dans = 5 if mois_cloture == 12 else 4
        precedent = ouv["is_precedent"]
        for y in range(n):
            base = an(avant)[y]
            impute = 0
            if base < 0:
                deficit -= base
                taxable = 0
            else:
                impute = min(deficit, base if base <= 1_000_000 else 1_000_000 + (base - 1_000_000) // 2)
                deficit -= impute
                taxable = base - impute
            reduit = h["is_reduit"] and an(ca)[y] <= CA_MAX_IS_REDUIT
            bas = min(taxable, PLAFOND_IS_REDUIT) if reduit else 0
            montant = arrondi(bas * TAUX_IS_REDUIT / 100) + arrondi((taxable - bas) * TAUX_IS / 100)
            impot[12 * y + 11] = montant
            verses = 0
            if precedent > SEUIL_ACOMPTES_IS:
                echeances = [m for m in range(12 * y, 12 * y + 12) if mois_civil[m] % 3 == 0]
                for m, x in zip(echeances, entiers([precedent / 4] * 4)):
                    is_paye[m] += x
                    verses += x
            quand = 12 * (y + 1) + solde_dans - 1
            if quand < M:
                is_paye[quand] += montant - verses
            detail_is.append({"avant": base, "impute": impute, "taxable": taxable, "reduit": bas, "impot": montant, "deficit": deficit, "acomptes": verses})
            precedent = montant
    resultat = [avant[m] - impot[m] for m in range(M)]

    # TVA : déclarée chaque mois ou chaque trimestre civil, payée le mois suivant
    deductible = [a + b + c for a, b, c in zip(tva_achats, tva_frais, tva_immo)]
    tva_due, tva_credit, tva_payee, credit, periode = zero(), zero(), zero(), 0, 0
    for m in range(M):
        periode += tva_exig[m] - deductible[m]
        if h["tva"] != "trimestrielle" or mois_civil[m] % 3 == 0:
            solde = periode - credit
            tva_due[m], credit, periode = max(0, solde), max(0, -solde), 0
            if m + 1 < M:
                tva_payee[m + 1] = tva_due[m]
        tva_credit[m] = credit

    # Capitaux propres : affectation à l'ouverture de l'exercice suivant
    capital = [ouv["capital"] + x for x in cumul([sum(a["montant"] for a in h["apports"] if a["type"] != "compte_courant" and a["mois"] == m + 1) for m in range(M)])]
    cca_plus = [sum(a["montant"] for a in h["apports"] if a["type"] == "compte_courant" and a["mois"] == m + 1) for m in range(M)]
    cca_moins = [sum(a["remboursements"][m // 12] for a in h["apports"]) if m % 12 == 11 else 0 for m in range(M)]
    dividendes = [h["dividendes"][m // 12] if m % 12 == 5 else 0 for m in range(M)]
    legale, report = zero(), zero()
    l, r = ouv["reserve_legale"], ouv["reserves"]
    dote = h["client"]["forme"].upper().replace(".", "").strip() in FORMES_RESERVE_LEGALE and IS
    for y in range(n):
        if y:
            precedent = an(resultat)[y - 1]
            dotation = 0
            if dote:
                dotation = max(0, min(arrondi(max(0, precedent + min(0, r)) * 0.05), capital[12 * y - 1] // 10 - l))
            l, r = l + dotation, r + precedent - dotation
        if h["dividendes"][y] > max(0, r):
            raise HypothesesInvalides([f"dividendes : {fmt(h['dividendes'][y])} € demandés la {y + 1}e année, {fmt(max(0, r))} € distribuables"])
        for m in range(12 * y, 12 * y + 12):
            r -= dividendes[m] + prelevements[m]
            legale[m], report[m] = l, r

    # Trésorerie, ligne par ligne
    un = lambda x: [x if m == 0 else 0 for m in range(M)]
    apport_capital = [capital[m] - (capital[m - 1] if m else ouv["capital"]) for m in range(M)]
    plan = [h["plan"]["echeances"][m // 12] if h["plan"] and m % 12 == 11 else 0 for m in range(M)]
    recettes = [("Encaissements clients TTC", encaisse), ("Créances à l'ouverture", un(ouv["creances"])),
                ("Apports en capital" if IS else "Apports de l'exploitant", apport_capital), ("Apports en comptes courants", cca_plus),
                ("Emprunts débloqués", debloque), ("Subventions", [a + b for a, b in zip(sub_exp, sub_inv)])]
    depenses = [("Achats TTC", paye_achats), ("Frais généraux TTC", paye_frais), ("Assurance des emprunts", assurance),
                ("Impôts et taxes", impots), ("Salaires nets", nets), ("Charges sociales des salariés", charges_payees),
                ("Rémunération du dirigeant" if IS else "Prélèvements de l'exploitant", remun), ("Cotisations du dirigeant", cotis_payees),
                ("TVA payée", tva_payee), ("Impôt sur les sociétés", is_paye),
                ("Investissements TTC", [a + b for a, b in zip(invest, tva_immo)]),
                ("Remboursements d'emprunts", capital_e), ("Intérêts d'emprunts", interets), ("Dividendes", dividendes),
                ("Remboursements de comptes courants", cca_moins), ("Échéances du plan", plan),
                ("Dettes à l'ouverture", un(ouv["fournisseurs"] + ouv["dettes_fiscales_sociales"]))]
    entrees, sorties = additionne([s for _, s in recettes], M), additionne([s for _, s in depenses], M)
    tresorerie = [ouv["tresorerie"] + x for x in cumul([e - s for e, s in zip(entrees, sorties)])]

    # Bilan à la fin de chaque mois, sans utiliser la trésorerie pour l'équilibrer
    brut = [ouv["immobilisations_nettes"] + x for x in cumul(invest)]
    amort = cumul(dap)
    clients = [a + b - c for a, b, c in zip(cumul(ca), cumul(tva_fact), cumul(encaisse))]
    fournisseurs = [a + b + c + d - e - f for a, b, c, d, e, f in zip(cumul(achats), cumul(tva_achats),
                    cumul([x - y for x, y in zip(externes, assurance)]), cumul(tva_frais), cumul(paye_achats), cumul(paye_frais))]
    solde_tva = [a - b - c for a, b, c in zip(cumul(tva_fact), cumul(deductible), cumul(tva_payee))]
    sociales = [a - b + c - d for a, b, c, d in zip(cumul(charges_dues), cumul(charges_payees), cumul(cotis), cumul(cotis_payees))]
    solde_is = [a - b for a, b in zip(cumul(impot), cumul(is_paye))]
    subventions = [a - b for a, b in zip(cumul(sub_inv), cumul(quote))]
    cca = [ouv["comptes_courants"] + a - b for a, b in zip(cumul(cca_plus), cumul(cca_moins))]
    dette = additionne([e["dette"] for e in emprunts], M)
    reste_plan = [ouv["plan"] - x for x in cumul(plan)]
    en_cours = [sum(resultat[12 * (m // 12):m + 1]) for m in range(M)]
    plus, moins = (lambda s: [max(0, x) for x in s]), (lambda s: [max(0, -x) for x in s])
    actif = [("Immobilisations brutes", brut), ("Amortissements", [-x for x in amort]), ("Stocks", stock), ("Créances clients", clients),
             ("Crédit de TVA", moins(solde_tva)), ("Créance d'impôt sur les sociétés", moins(solde_is)), ("Trésorerie", plus(tresorerie))]
    passif = [("Capital" if IS else "Capital et apports de l'exploitant", capital), ("Réserve légale", legale),
              ("Autres réserves et report à nouveau" if IS else "Résultats antérieurs moins prélèvements", report),
              ("Résultat de l'exercice", en_cours), ("Subventions d'investissement", subventions), ("Emprunts", dette),
              ("Comptes courants d'associés", cca), ("Passif du plan de continuation", reste_plan), ("Dettes fournisseurs", fournisseurs),
              ("TVA à payer", plus(solde_tva)), ("Dettes sociales", sociales), ("Impôt sur les sociétés à payer", plus(solde_is)),
              ("Découvert bancaire", moins(tresorerie))]
    total_actif, total_passif = additionne([s for _, s in actif], M), additionne([s for _, s in passif], M)

    # Tableaux annuels
    A = {k: an(v) for k, v in {
        "ca": ca, "conso_m": conso_m, "conso_p": conso_p, "conso": conso, "externes": externes, "impots": impots, "bruts": bruts,
        "patronales": patronales, "remun": charge_dirigeant, "cotis": cotis, "dap": dap, "interets": interets, "sub_exp": sub_exp,
        "quote": quote, "impot": impot, "resultat": resultat, "avant": avant, "invest": invest, "capital_e": capital_e, "debloque": debloque,
        "prelevements": prelevements, "dividendes": dividendes, "cca_plus": cca_plus, "cca_moins": cca_moins, "sub_inv": sub_inv,
        "apport_capital": apport_capital, "plan": plan, "frais_var": frais_var, "assurance": assurance}.items()}
    Y = range(n)
    A["ventes_m"] = [sum(v["annuel"][y] for v in ventes if v["type"] == "marchandises") for y in Y]
    A["production"] = [A["ca"][y] - A["ventes_m"][y] for y in Y]
    A["marge_m"] = [A["ventes_m"][y] - A["conso_m"][y] for y in Y]
    A["marge"] = [A["ca"][y] - A["conso"][y] for y in Y]
    A["va"] = [A["marge"][y] - A["externes"][y] for y in Y]
    A["personnel"] = [A["bruts"][y] + A["patronales"][y] + A["remun"][y] + A["cotis"][y] for y in Y]
    A["ebe"] = [A["va"][y] + A["sub_exp"][y] - A["impots"][y] - A["personnel"][y] for y in Y]
    A["rex"] = [A["ebe"][y] + A["quote"][y] - A["dap"][y] for y in Y]
    A["caf"] = [A["resultat"][y] + A["dap"][y] - A["quote"][y] for y in Y]
    B = {"stock": fin(stock), "clients": fin(clients), "fournisseurs": fin(fournisseurs), "tva": fin(solde_tva), "sociales": fin(sociales), "is": fin(solde_is)}
    A["bfr"] = [B["stock"][y] + B["clients"][y] - B["fournisseurs"][y] - B["tva"][y] - B["sociales"][y] - B["is"][y] for y in Y]
    bfr0 = ouv["stocks"] + ouv["creances"] - ouv["fournisseurs"] - ouv["dettes_fiscales_sociales"]
    A["var_bfr"] = [A["bfr"][y] - (A["bfr"][y - 1] if y else bfr0) for y in Y]
    A["ressources"] = [A["caf"][y] + A["apport_capital"][y] + A["cca_plus"][y] + A["debloque"][y] + A["sub_inv"][y] for y in Y]
    A["emplois"] = [A["invest"][y] + A["capital_e"][y] + A["dividendes"][y] + A["prelevements"][y] + A["cca_moins"][y] + A["plan"][y] + A["var_bfr"][y] for y in Y]
    A["tresorerie"] = fin(tresorerie)
    A["variables"] = [A["conso"][y] + A["frais_var"][y] for y in Y]
    A["fixes"] = [A["externes"][y] - A["frais_var"][y] + A["impots"][y] + A["personnel"][y] + A["dap"][y] + A["interets"][y] - A["sub_exp"][y] - A["quote"][y] for y in Y]
    A["mcv"] = [A["ca"][y] - A["variables"][y] for y in Y]
    # Seuil financier : ce qu'il faut vendre pour payer aussi le capital des emprunts (et vivre, à l'IR)
    A["fixes_fin"] = [A["fixes"][y] - A["dap"][y] + A["quote"][y] + A["capital_e"][y] + A["prelevements"][y] + A["plan"][y] for y in Y]
    seuil = lambda fixes, y: arrondi(max(0, fixes[y]) * A["ca"][y] / A["mcv"][y]) if A["mcv"][y] > 0 else None
    A["seuil"], A["seuil_fin"] = [seuil(A["fixes"], y) for y in Y], [seuil(A["fixes_fin"], y) for y in Y]
    A["point_mort"] = [arrondi(360 * A["seuil"][y] / A["ca"][y]) if A["ca"][y] and A["seuil"][y] is not None else None for y in Y]
    capitaux = [capital[12 * y + 11] + legale[12 * y + 11] + report[12 * y + 11] + A["resultat"][y] + subventions[12 * y + 11] for y in Y]
    A["capitaux_propres"], A["dette"], A["cca"] = capitaux, fin(dette), fin(cca)
    A["frng"] = [capitaux[y] + A["dette"][y] + A["cca"][y] + fin(reste_plan)[y] - fin(brut)[y] + fin(amort)[y] for y in Y]
    A["total_bilan"] = fin(total_actif)
    A["annuites"] = [A["capital_e"][y] + A["interets"][y] for y in Y]

    res = {"n": n, "M": M, "h": h, "A": A, "B": B, "ventes": ventes, "frais": frais, "lignes_impots": lignes_impots, "postes": postes,
           "dirigeants": dirigeants, "immos": immos, "emprunts": emprunts, "detail_is": detail_is, "an": an, "fin": fin,
           "mois": [f"{MOIS[mois_civil[m] - 1]} {(h['debut'].year + (h['debut'].month - 1 + m) // 12) % 100:02d}" for m in range(M)],
           "exercices": [str(h["debut"].year + y) if h["debut"].month == 1 else f"{h['debut'].year + y}-{h['debut'].year + y + 1}" for y in Y],
           "recettes": recettes, "depenses": depenses, "entrees": entrees, "sorties": sorties, "tresorerie": tresorerie,
           "actif": actif, "passif": passif, "total_actif": total_actif, "total_passif": total_passif, "ca_mensuel": ca,
           "tva": {"exigible": tva_exig, "biens": [a + b for a, b in zip(tva_achats, tva_frais)], "immo": tva_immo, "due": tva_due, "credit": tva_credit, "payee": tva_payee}}
    res["controles"] = controler(res)
    res["alertes"] = alertes(res)
    return res


def controler(r):
    """Vérifie les égalités comptables. Lève ControleEchoue au premier écart."""
    A, n, M = r["A"], r["n"], r["M"]
    ouv = r["h"]["ouverture"]
    faits = []

    def verifie(nom, ecarts):
        for ou, e in ecarts:
            if abs(e) > 0:
                raise ControleEchoue(f"{nom} : écart de {fmt(e)} € ({ou})")
        faits.append(nom)
    verifie("Bilan équilibré chaque mois", [(r["mois"][m], r["total_actif"][m] - r["total_passif"][m]) for m in range(M)])
    verifie("Plan de financement égal à la variation de trésorerie",
            [(r["exercices"][y], A["ressources"][y] - A["emplois"][y] - A["tresorerie"][y] + (A["tresorerie"][y - 1] if y else ouv["tresorerie"])) for y in range(n)])
    verifie("Fonds de roulement moins besoin en fonds de roulement égal à la trésorerie",
            [(r["exercices"][y], A["frng"][y] - A["bfr"][y] - A["tresorerie"][y]) for y in range(n)])
    verifie("Résultat des soldes de gestion égal à celui du bilan",
            [(r["exercices"][y], A["rex"][y] - A["interets"][y] - A["impot"][y] - A["resultat"][y]) for y in range(n)])
    t = r["tva"]
    verifie("TVA collectée moins TVA déductible égale à la TVA due et au crédit",
            [("total", sum(t["exigible"]) - sum(t["biens"]) - sum(t["immo"]) - sum(t["due"]) + t["credit"][-1]
              - (sum(t["exigible"][m] - t["biens"][m] - t["immo"][m] for m in range(derniere_declaration(r) + 1, M))))])
    verifie("Amortissements inférieurs aux immobilisations", [(i["libelle"], max(0, sum(i["dotations"]) - i["montant"])) for i in r["immos"]])
    return faits


def derniere_declaration(r):
    """Dernier mois couvert par une déclaration de TVA dans l'horizon du dossier."""
    if r["h"]["tva"] != "trimestrielle":
        return r["M"] - 1
    debut = r["h"]["debut"].month
    return max((m for m in range(r["M"]) if (debut + m) % 3 == 0), default=-1)


def alertes(r):
    """Points qu'un relecteur doit regarder. N'empêche pas de produire le dossier."""
    A, h, n, out = r["A"], r["h"], r["n"], []
    bas = min(r["tresorerie"])
    if bas < 0:
        negatifs = [m for m in range(r["M"]) if r["tresorerie"][m] < 0]
        out.append(f"Trésorerie négative dès {r['mois'][negatifs[0]]}, au plus bas {fmt(bas)} € en {r['mois'][r['tresorerie'].index(bas)]} : financement à revoir.")
    for y in range(n):
        ex = r["exercices"][y]
        if y and A["ca"][y - 1] and A["ca"][y] / A["ca"][y - 1] > 1.5:
            out.append(f"{ex} : chiffre d'affaires en hausse de {pct(100 * A['ca'][y] / A['ca'][y - 1] - 100, 0)}, à justifier.")
        if A["annuites"][y] and A["caf"][y] - A["prelevements"][y] < A["capital_e"][y] + A["plan"][y]:
            out.append(f"{ex} : la capacité d'autofinancement ({fmt(A['caf'][y] - A['prelevements'][y])} €{' après prélèvements' if any(A['prelevements']) else ''}) ne couvre pas les remboursements ({fmt(A['capital_e'][y] + A['plan'][y])} €).")
        capital = r["passif"][0][1][12 * y + 11]
        if h["regime"] == "IS" and A["capitaux_propres"][y] < capital / 2:
            out.append(f"{ex} : capitaux propres inférieurs à la moitié du capital.")
        if h["tva"] == "trimestrielle" and A["ca"][y] > CA_MAX_TVA_TRIMESTRIELLE:
            out.append(f"{ex} : chiffre d'affaires au-delà d'un million d'euros, la TVA devient mensuelle.")
        if A["seuil"][y] is None:
            out.append(f"{ex} : pas de marge sur coûts variables, aucun seuil de rentabilité.")
    if h["tva"] == "franchise":
        out.append("Franchise de TVA : vérifier que le chiffre d'affaires reste sous le seuil en vigueur.")
    if h["regime"] == "IR":
        out.append("Régime IR : l'impôt personnel de l'exploitant n'est pas chiffré, il est à payer sur ses prélèvements.")
    if not h["introduction"]:
        out.append("Aucune introduction : le dossier sera produit sans présentation du projet.")
    return out


# ── Ligne de commande ────────────────────────────────────────────

def charger(chemin):
    """Lit le fichier, contrôle les hypothèses et calcule. Lève HypothesesInvalides."""
    try:
        with open(chemin, encoding="utf-8-sig") as f:
            brut = json.load(f)
    except OSError as e:
        raise HypothesesInvalides([f"Fichier illisible : {e.strerror} ({chemin})"]) from e
    except (json.JSONDecodeError, UnicodeDecodeError, RecursionError) as e:
        raise HypothesesInvalides([f"JSON mal écrit : {e}"]) from e
    return calculer(lire(brut))


def rapport(r):
    A = r["A"]
    lignes = [f"{r['h']['client']['nom']} : prévisionnel sur {r['n']} exercice{'s' if r['n'] > 1 else ''}", ""]
    for nom, cle in [("Chiffre d'affaires", "ca"), ("Marge globale", "marge"), ("Excédent brut d'exploitation", "ebe"), ("Résultat net", "resultat"),
                     ("Capacité d'autofinancement", "caf"), ("Besoin en fonds de roulement", "bfr"), ("Trésorerie de clôture", "tresorerie"), ("Total du bilan", "total_bilan")]:
        lignes.append(f"{nom:<32}" + "".join(f"{fmt(x):>14}" for x in A[cle]))
    lignes.insert(2, f"{'':<32}" + "".join(f"{e:>14}" for e in r["exercices"]))
    bas = min(r["tresorerie"])
    lignes += ["", f"Trésorerie la plus basse : {fmt(bas)} € ({r['mois'][r['tresorerie'].index(bas)]})", "", "Contrôles réussis :"]
    lignes += [f"  - {c}" for c in r["controles"]]
    if r["h"]["defauts"]:
        lignes += ["", "Valeurs par défaut retenues, à faire confirmer :"] + [f"  - {d}" for d in r["h"]["defauts"]]
    if r["alertes"]:
        lignes += ["", "Points d'attention :"] + [f"  - {a}" for a in r["alertes"]]
    return "\n".join(lignes)


def lancer(action):
    """Exécute une commande et traduit les refus en messages et codes de sortie."""
    try:
        action()
    except HypothesesInvalides as e:
        print("Hypothèses refusées, rien n'a été produit :", file=sys.stderr)
        for x in e.erreurs:
            print(f"  - {x}", file=sys.stderr)
        sys.exit(2)
    except ControleEchoue as e:
        print(f"Contrôle de cohérence en échec, rien n'a été produit : {e}", file=sys.stderr)
        sys.exit(3)


def main():
    p = argparse.ArgumentParser(description="Calcule un dossier prévisionnel et vérifie sa cohérence.")
    p.add_argument("hypotheses", help="fichier JSON des hypothèses")
    p.add_argument("--json", metavar="FICHIER", help="enregistre aussi les tableaux annuels et la trésorerie mensuelle")
    a = p.parse_args()

    def action():
        r = charger(a.hypotheses)
        print(rapport(r))
        if a.json:
            with open(a.json, "w", encoding="utf-8") as f:
                json.dump({"exercices": r["exercices"], "annuel": r["A"], "mois": r["mois"], "tresorerie": r["tresorerie"],
                           "controles": r["controles"], "alertes": r["alertes"], "defauts": r["h"]["defauts"]}, f, ensure_ascii=False, indent=1)
    lancer(action)


if __name__ == "__main__":
    main()

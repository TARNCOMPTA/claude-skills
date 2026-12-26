#!/usr/bin/env python3
"""Complète une liste d'entreprises (SIREN, SIRET, adresse, activité, état) avec l'annuaire public de l'État.

Usage : python completer.py LISTE.xlsx [-o liste-completee.xlsx]
        python completer.py LISTE.xlsx --verifier              contrôle les numéros, sans Internet
Interroge https://recherche-entreprises.api.gouv.fr, service public et gratuit. Aucune donnée n'est inventée.
Code de sortie : 0 classeur créé, 2 liste refusée, 3 annuaire injoignable (rien n'est écrit).
"""
import argparse
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from tableau import Refus, feuille_excel, lire, norme

SOURCE = "https://recherche-entreprises.api.gouv.fr/search"
COLONNES = {
    "nom": "nom|raison sociale|denomination|societe|entreprise|client|fournisseur|nom de la societe|nom de l entreprise|nom client|nom fournisseur|tiers|enseigne",
    "numero": "siren|siret|numero|n siren|n siret|numero siren|numero siret|siren siret|siret siren|no siren|no siret|numero de siret|numero de siren|n tva|tva intracommunautaire|numero de tva",
    "cp": "code postal|cp|code postal siege", "ville": "ville|commune|localite",
}
FORMES = {"1000": "Entrepreneur individuel", "5202": "SNC", "5498": "EURL", "5499": "SARL", "5510": "SA", "5599": "SA à conseil d'administration", "5699": "SA à directoire",
          "5710": "SAS", "5720": "SASU", "6540": "SCI", "6599": "Société civile", "5410": "SARL", "5485": "SELARL", "5785": "SELAS", "6220": "GIE", "6533": "GAEC",
          "6597": "SCEA", "6598": "EARL", "6589": "SCM", "6585": "SCP", "7210": "Commune", "9220": "Association déclarée", "9230": "Association d'utilité publique", "6521": "SCPI", "6317": "Coopérative agricole", "5460": "SARL coopérative"}
VIDES = set("sarl sas sasu eurl sa sci snc scp selarl selas earl gaec scea ei eirl ets etablissements societe ste entreprise cie compagnie groupe france et de du des la le les l d en au aux monsieur madame m mme mr".split())
NOUVELLES = ["Résultat", "Remarque", "SIREN", "SIRET du siège", "Dénomination officielle", "Forme juridique", "Code d'activité", "Adresse du siège", "Code postal du siège", "Commune du siège",
             "Date de création", "État", "Date de cessation", "N° de TVA calculé", "Date de la recherche"]


class Injoignable(Exception):
    pass


def cle_ok(n):
    if n.startswith("356000000") and len(n) == 14 and n != "35600000000048":
        return sum(map(int, n)) % 5 == 0   # établissements de La Poste
    s = 0
    for i, c in enumerate(reversed(n)):
        v = int(c) * (2 if i % 2 else 1)
        s += v - 9 if v > 9 else v
    return s % 10 == 0


def lit_numero(v):
    """Rend (SIREN ou SIRET ou "", remarque, faux ?)."""
    if v is None or str(v).strip() == "":
        return "", "", False
    if isinstance(v, float) and v == int(v):
        v = int(v)
    t = str(v).strip()
    if re.fullmatch(r"[\d.,]+[eE]\+?\d+", t):
        return "", f"numéro abîmé par Excel ({t}) : le retrouver dans le fichier d'origine", True
    m = re.fullmatch(r"(?i)\s*FR\s*([0-9A-Z]{2})\s*((?:\d\s*){9})", t)
    if m:
        t = re.sub(r"\D", "", m[2])
        if cle_ok(t) and m[1].isdigit() and int(m[1]) != (12 + 3 * (int(t) % 97)) % 97:
            return t, f"SIREN tiré du numéro de TVA, dont la clé {m[1]} est fausse", False
        return (t, "SIREN tiré du numéro de TVA", False) if cle_ok(t) else ("", f"numéro de TVA faux ({v})", True)
    n = re.sub(r"[\s\u00a0\u202f.\-]", "", t)
    if not n.isdigit():
        return "", f"numéro illisible ({t})", True
    for long in (9, 14):
        if len(n) == long:
            return (n, "", False) if cle_ok(n) else ("", f"numéro faux ({n}) : la clé de contrôle ne correspond pas", True)
    for long in (9, 14):
        if long - 3 <= len(n) < long and cle_ok(n.zfill(long)):
            return n.zfill(long), f"{long - len(n)} zéro(s) rétabli(s) au début", False
    return "", f"numéro faux ({n}) : {len(n)} chiffres au lieu de 9 ou 14", True


class Annuaire:
    """Interroge l'annuaire, une seule fois par question. Avec un fichier de réponses, n'utilise pas Internet."""

    def __init__(self, reponses=None):
        self.memoire, self.enregistre, self.suivant, self.verrou = {}, None, 0.0, threading.Lock()
        if reponses:
            try:
                self.enregistre = json.loads(Path(reponses).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                raise Refus(f"fichier de réponses illisible : {reponses}") from None

    def cherche(self, **q):
        cle = urllib.parse.urlencode(sorted(q.items()))
        if cle not in self.memoire:
            self.memoire[cle] = self.enregistre.get(cle, {"results": [], "total_results": 0}) if self.enregistre is not None else self._appel(cle)
        return self.memoire[cle]

    def _appel(self, cle):
        for essai in range(4):
            with self.verrou:   # le service limite à 7 questions par seconde
                depart = max(time.time(), self.suivant)
                self.suivant = depart + 0.2
            time.sleep(max(0.0, depart - time.time()))
            try:
                r = urllib.request.Request(f"{SOURCE}?{cle}", headers={"Accept": "application/json", "User-Agent": "liste-entreprises/1.0"})
                with urllib.request.urlopen(r, timeout=10) as f:
                    return json.load(f)
            except urllib.error.HTTPError as e:
                if e.code in (400, 404):
                    return {"results": [], "total_results": 0}
                attente = int(e.headers.get("Retry-After") or 0) if e.headers else 0
                time.sleep(min(20, max(attente, 2 ** essai)))
            except (OSError, ValueError):
                time.sleep(2 ** essai)
        raise Injoignable


def mots(t):
    return {m for m in norme(t).split() if m not in VIDES and len(m) > 1}


def ressemble(donne, r):
    """Vrai si le nom donné et un des noms officiels partagent un mot significatif, ou les mêmes initiales."""
    s = r.get("siege") or {}
    officiels = [r.get("nom_complet"), r.get("nom_raison_sociale"), r.get("sigle"), s.get("nom_commercial"), *(s.get("liste_enseignes") or [])]
    officiels += [y for e in r.get("matching_etablissements") or [] for y in [e.get("nom_commercial"), *(e.get("liste_enseignes") or [])]]
    a = mots(donne)
    tous = set().union(*(mots(o) for o in officiels if o)) if any(officiels) else set()
    colle = "".join(norme(donne).split())
    return not a or bool(a & tous) or any(colle and colle == "".join(norme(o).split()) for o in officiels if o)


def meme_nom(donne, r):
    a = mots(donne)
    return bool(a) and any(o and mots(o) == a for o in (r.get("nom_raison_sociale"), r.get("sigle"), re.sub(r"\(.*?\)", "", r.get("nom_complet") or "")))


def commune(t):
    """« ST-JUERY CEDEX » et « Saint-Juéry » sont la même commune ; « Albi » et « Albias », non."""
    return " ".join({"st": "saint", "ste": "sainte"}.get(m, m) for m in norme(t).split() if m != "cedex" and not re.fullmatch(r"\d+(e|er|eme)?", m))


def fiche(r):
    s = r.get("siege") or {}
    siren, ferme = r.get("siren") or "", r.get("etat_administratif") == "C"

    def jour(t):
        try:
            return date.fromisoformat(t)
        except (TypeError, ValueError):
            return None
    nature = str(r.get("nature_juridique") or "")
    adresse = s.get("adresse") or ""
    if s.get("code_postal") and s["code_postal"] in adresse:
        adresse = adresse[:adresse.rindex(s["code_postal"])].strip()
    return [siren, s.get("siret"), r.get("nom_raison_sociale") or r.get("nom_complet"), FORMES.get(nature, f"code {nature}" if nature else None), r.get("activite_principale"), adresse or None, s.get("code_postal"),
            s.get("libelle_commune"), jour(r.get("date_creation")), "Cessée" if ferme else "En activité" if r.get("etat_administratif") == "A" else None, jour(r.get("date_fermeture")),
            f"FR{(12 + 3 * (int(siren) % 97)) % 97:02d}{siren}" if siren.isdigit() and r.get("nature_juridique") else None]


def chercher(an, num, nom, cp, ville):
    """Rend (résultat, remarques, réponse retenue, candidats)."""
    rem = []
    if num:
        rep = an.cherche(q=num, per_page=5)
        r = next((x for x in rep.get("results") or [] if x.get("siren") == num[:9]), None)
        if not r and len(num) == 14:
            r = next((x for x in an.cherche(q=num[:9], per_page=5).get("results") or [] if x.get("siren") == num[:9]), None)
            if r:
                rem.append("SIRET inconnu, entreprise trouvée par son SIREN")
        if not r:
            return "introuvable", ["numéro valide, mais absent de l'annuaire : entreprise non diffusible, étrangère ou très récente"], None, []
        if len(num) == 14 and num != (r.get("siege") or {}).get("siret"):
            e = next((x for x in r.get("matching_etablissements") or [] if x.get("siret") == num), None)
            if e:
                rem.append(("établissement fermé : " if e.get("etat_administratif") == "F" else "établissement secondaire : ") + (e.get("adresse") or num))
        if nom and not ressemble(nom, r):
            rem.insert(0, "nom différent : vérifier que c'est la bonne entreprise")
        if (r.get("siege") or {}).get("statut_diffusion_etablissement") == "P":
            rem.append("diffusion partielle : l'entreprise a masqué des informations")
        return "trouvé", rem, r, []
    if not nom:
        return "rien à chercher", ["ni nom ni numéro valide"], None, []
    q = {"q": nom, "per_page": 25}
    cp = re.sub(r"\D", "", str(cp or "").split(".")[0])
    if cp:
        q["code_postal"] = cp.zfill(5)
    elif ville:
        q["q"] = f"{nom} {ville}"
    rep = an.cherche(**q)
    res, total = rep.get("results") or [], rep.get("total_results") or 0
    if ville and not cp:
        ici = [r for r in res if commune(ville) in [commune(e.get("libelle_commune")) for e in [r.get("siege") or {}, *(r.get("matching_etablissements") or [])]]]
        if res and not ici:
            return "introuvable", ["aucune réponse pour ce nom dans cette commune ; ailleurs, voir la feuille Possibilités"], None, res[:5]
        res = ici
    exacts = [r for r in res if meme_nom(nom, r)]
    actifs = [r for r in exacts if r.get("etat_administratif") == "A"]
    lieu = bool(cp or ville)
    choix = exacts if len(exacts) == 1 else actifs if len(actifs) == 1 else []
    if len(choix) == 1 and lieu and total <= 25:
        siege = choix[0].get("siege") or {}
        ailleurs = cp and siege.get("code_postal") != cp.zfill(5) or ville and commune(ville) != commune(siege.get("libelle_commune"))
        return "trouvé par le nom", ["à confirmer : aucun numéro n'était donné"] + (["siège dans une autre commune"] if ailleurs else []), choix[0], []
    if not res:
        return "introuvable", ["aucune réponse pour ce nom" + (" dans cette commune" if lieu else "")], None, []
    return "plusieurs possibilités", [f"{total} réponse(s)" + ("" if lieu else ", ajouter le code postal") + " : choisir dans la feuille Possibilités"], None, (exacts or res)[:5]


def traiter(a):
    titres, pos, lignes = lire(a.liste, COLONNES, [])
    if "nom" not in pos and "numero" not in pos:
        raise Refus(f"aucune colonne de nom, de SIREN ou de SIRET reconnue. Titres lus : {', '.join(str(t) for t in titres if t)}")
    if not lignes:
        raise Refus("la liste est vide")
    if len(lignes) > 5000:
        raise Refus(f"{len(lignes)} lignes : au-delà de 5 000, utiliser le fichier complet de l'INSEE ou découper la liste")
    # Une liste peut avoir une colonne SIREN et une colonne SIRET
    autres = [i for i, t in enumerate(titres) if norme(t) in COLONNES["numero"].split("|")]
    autres.sort(key=lambda i: "siret" not in norme(titres[i]))
    an = None if a.verifier else Annuaire(a.reponses)

    def examiner(ligne):
        _, r = ligne

        def val(c):
            i = pos.get(c)
            v = r[i] if i is not None and i < len(r) else None
            return "" if v is None else str(v).strip()
        essais = [x for x in (lit_numero(r[i] if i < len(r) else None) for i in autres) if x[0] or x[1]]
        num, dit, faux = next((x for x in essais if x[0]), essais[0] if essais else ("", "", False))
        rem, f, cand = [dit] if dit else [], None, []
        sirens = {x[0][:9] for x in essais if x[0]}
        if len(sirens) > 1:
            rem.append("SIREN et SIRET de deux entreprises différentes")
        if faux:
            etat = "numéro faux"
            if an and val("nom"):
                try:   # le nom peut donner une piste, jamais une réponse
                    _, _, piste, cand = chercher(an, "", val("nom"), val("cp"), val("ville"))
                    cand = [piste] if piste else cand
                    rem += ["piste par le nom dans la feuille Possibilités"] if cand else []
                except Injoignable:
                    pass
        elif a.verifier:
            etat = "numéro valide" if num else "sans numéro"
        else:
            try:
                etat, plus, f, cand = chercher(an, num, val("nom"), val("cp"), val("ville"))
                rem += plus
            except Injoignable:
                etat, rem = "source indisponible", rem + ["à relancer"]
        return etat, rem, f, cand, num, val("nom")
    if a.verifier or a.reponses:
        resultats = [examiner(x) for x in lignes]
    else:
        with ThreadPoolExecutor(4) as equipe:
            resultats = list(equipe.map(examiner, lignes))
    if resultats and all(x[0] in ("source indisponible", "numéro faux", "rien à chercher") for x in resultats) and any(x[0] == "source indisponible" for x in resultats):
        raise Injoignable
    sorties, possibles, vus = [], [], {}
    for (n, r), (etat, rem, f, cand, num, nom) in zip(lignes, resultats):
        siren = f["siren"] if f else num[:9]
        if siren:
            if siren in vus:
                rem.append(f"déjà ligne {vus[siren]}")
            vus.setdefault(siren, n)
        base = [(r[i] if i < len(r) else None) for i in range(len(titres))]
        infos = fiche(f) if f else [siren or None] + [None] * 11
        sorties.append((base, etat, " ; ".join(rem), infos))
        for c in cand:
            x = fiche(c)
            possibles.append([n, nom, x[2], x[0], x[4], x[5], x[6], x[7], x[9]])
    compte = Counter(s[1] for s in sorties)
    cesse = sum(s[3][9] == "Cessée" for s in sorties)
    doubles = sum("déjà ligne" in s[2] for s in sorties)
    print(f"{len(sorties)} lignes : " + ", ".join(f"{v} {k}" for k, v in compte.most_common()) + ".")
    print(f"Entreprises cessées : {cesse}. Doublons : {doubles}. Nom différent : {sum('nom différent' in s[2] for s in sorties)}.")
    for (n, _), s in zip(lignes, sorties):
        if s[2]:
            print(f"  ligne {n} : {s[1]} ; {s[2]}")
    if a.verifier:
        return
    from openpyxl import Workbook
    wb = Workbook()
    wb.remove(wb.active)
    jour = date.today()
    # Les numéros restent du texte, pour garder les zéros du début
    feuille_excel(wb, "Liste", [str(t) if t is not None else "" for t in titres] + NOUVELLES, [b + [e, r or None] + i + [jour] for b, e, r, i in sorties],
                  [18] * len(titres) + [20, 44, 12, 17, 36, 22, 11, 34, 9, 22, 12, 12, 12, 16, 12])
    if possibles:
        feuille_excel(wb, "Possibilités", ["Ligne de la liste", "Nom cherché", "Dénomination officielle", "SIREN", "Code d'activité", "Adresse", "Code postal", "Commune", "État"], possibles, [10, 26, 36, 12, 11, 34, 9, 22, 12])
    wb.save(a.sortie)
    print(f"Fichier : {a.sortie}")


def main():
    p = argparse.ArgumentParser(description="Complète une liste d'entreprises avec l'annuaire public de l'État.")
    p.add_argument("liste", help="CSV ou Excel avec un nom, un SIREN ou un SIRET, et si possible le code postal")
    p.add_argument("--verifier", action="store_true", help="contrôle seulement les numéros, sans Internet")
    p.add_argument("--reponses", help="fichier de réponses déjà enregistrées, pour travailler sans Internet")
    p.add_argument("-o", "--sortie", default="liste-completee.xlsx")
    a = p.parse_args()
    try:
        traiter(a)
    except Refus as e:
        print(f"Aucun fichier créé : {e}.")
        return 2
    except Injoignable:
        print("Aucun fichier créé : l'annuaire des entreprises ne répond pas, ou Internet est bloqué ici. Ne rien compléter de mémoire.")
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())

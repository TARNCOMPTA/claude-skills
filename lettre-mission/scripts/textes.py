"""
Textes du contrat : catalogue des prestations, articles de la lettre, tableau de
répartition et conditions générales.

Usage :
    python3 textes.py IS [--paie]     liste des prestations possibles et de leurs codes

Utilisé aussi par genere_lettre.py. Les sources de chaque clause sont dans
references/sources.md. Dans les textes, **…** met en gras.
"""
import argparse

REGIMES = {
    "IS": {"nom": "Impôt sur les sociétés", "liasse": "n° 2065 et ses annexes"},
    "BIC": {"nom": "Impôt sur le revenu, bénéfices industriels et commerciaux", "liasse": "n° 2031 et ses annexes"},
    "BNC": {"nom": "Impôt sur le revenu, bénéfices non commerciaux", "liasse": "n° 2035 et ses annexes"},
    "SCI": {"nom": "Impôt sur le revenu, revenus fonciers", "liasse": "n° 2072"},
}
TOUS = list(REGIMES)
PCG = "règles du plan comptable général"
REFERENTIEL = {"IS": PCG, "BIC": PCG, "SCI": PCG,
               "BNC": "règles de tenue d'une comptabilité de recettes et de dépenses (article 99 du Code général des impôts)"}
# Sociétés commerciales par la forme : seules concernées par une clause de tribunal.
# Les sociétés d'exercice libéral relèvent des tribunaux civils (article L. 721-5 du Code de commerce).
FORMES_COMMERCIALES = {"SARL", "EURL", "SAS", "SASU", "SA", "SNC", "SCA"}

SUR_DEVIS = "Sur devis accepté au préalable"
CAB = "Compris"

# cadre -> (titre, {ligne: (libellé, prise en charge, régimes, au programme courant)})
CATALOGUE = {
    "comptabilite": ("Comptabilité et comptes annuels", {
        "ventes": ("Enregistrement des ventes et suivi des comptes clients", CAB, ["IS", "BIC", "SCI"], True),
        "achats": ("Enregistrement des achats et suivi des comptes fournisseurs", CAB, ["IS", "BIC", "SCI"], True),
        "recettes_depenses": ("Tenue du livre-journal des recettes et des dépenses", CAB, ["BNC"], True),
        "banque": ("Enregistrement et rapprochement de la banque", CAB, TOUS, True),
        "caisse": ("Enregistrement de la caisse", CAB, ["IS", "BIC", "BNC"], False),
        "revision": ("Révision de la comptabilité tenue par vos soins", CAB, TOUS, False),
        "comptes_annuels": ("Présentation des comptes annuels", "{rapport}", TOUS, True),
    }),
    "fiscalite": ("Fiscalité", {
        "liasse": ("Déclaration de résultat {liasse}", CAB, TOUS, True),
        "tva": ("Déclarations de TVA", CAB, TOUS, False),
        "acomptes_is": ("Acomptes et solde d'impôt sur les sociétés", CAB, ["IS"], True),
        "cfe": ("Cotisation foncière des entreprises : déclaration et contrôle de l'avis", CAB, TOUS, False),
        "das2": ("Déclaration des honoraires et commissions versés (DAS2)", CAB, ["IS", "BIC", "BNC"], False),
        "revenus": ("Déclaration de revenus n° 2042 {personne}", CAB, TOUS, False),
        "controle_fiscal": ("Assistance en cas de contrôle fiscal", SUR_DEVIS, TOUS, False),
    }),
    "gestion": ("Gestion et conseil", {
        "rdv_bilan": ("Rendez-vous de présentation des comptes", "1 fois par an", TOUS, True),
        "situation": ("Situation intermédiaire", "{situation}", TOUS, False),
        "tableau_bord": ("Tableau de bord", "{tableau_bord}", TOUS, False),
        "logiciel": ("Accès au logiciel du cabinet", "Compris", TOUS, False),
        "facturation_electronique": ("Aide au choix et au paramétrage de la plateforme de facturation électronique", CAB, TOUS, False),
        "previsionnel": ("Prévisionnel ou plan de financement", SUR_DEVIS, TOUS, False),
    }),
    "juridique": ("Secrétariat juridique annuel", {
        "assemblee": ("Approbation des comptes : convocation, rapport, procès-verbal", CAB, ["IS", "BIC", "SCI"], True),
        "depot_comptes": ("Dépôt des comptes au greffe", CAB, ["IS"], True),
        "registres": ("Mise à jour des registres obligatoires", CAB, ["IS", "BIC", "SCI"], False),
        "actes": ("Autres actes : statuts, transfert, changement de dirigeant…", SUR_DEVIS, ["IS", "BIC", "SCI"], False),
    }),
    "social": ("Social et paie", {
        "bulletins": ("Bulletins de paie", CAB, TOUS, True),
        "dsn": ("Déclarations sociales nominatives (DSN)", CAB, TOUS, True),
        "mouvements": ("Entrées et sorties de salariés : déclaration d'embauche, solde de tout compte", CAB, TOUS, False),
        "contrats": ("Contrats de travail et avenants", SUR_DEVIS, TOUS, False),
    }),
}


def lettre(x):
    """Articles numérotés de la lettre. x : contexte préparé par genere_lettre.py."""
    ei = x["personne_physique"]
    comptes = "votre comptabilité et votre déclaration" if x["regime"] == "BNC" else "vos comptes"
    A = []

    A.append(("Notre mission", [
        "Vous nous confiez une **mission de présentation des comptes**. Nous la réalisons selon la norme professionnelle "
        "NP 2300, le code de déontologie des professionnels de l'expertise comptable (décret n° 2012-432 du 30 mars 2012) "
        "et les autres règles professionnelles fixées par le Conseil national de l'Ordre.",
        "À partir des informations que vous nous donnez, nous vérifions que les comptes, pris dans leur ensemble, sont "
        "**cohérents et vraisemblables**. C'est une assurance de niveau modéré : cette mission **n'est ni un audit, ni un "
        f"examen limité**. Les comptes sont présentés selon les {x['referentiel']}.",
        "Nos travaux comprennent notamment :",
        ["la prise de connaissance de votre entreprise et de son organisation comptable ;",
         "le contrôle de la régularité en la forme de la comptabilité, avec des contrôles par épreuves sur les pièces ;",
         "la préparation des écritures d'inventaire à partir des éléments que vous nous communiquez ;",
         "l'examen de la cohérence et de la vraisemblance des comptes, par comparaison et analyse des variations ;",
         "les échanges avec vous sur les points à éclaircir."]]))

    rapport = (
        "Vos comptes étant contrôlés par un commissaire aux comptes, notre mission se conclut en principe par un compte rendu "
        "de travaux, sans attestation : l'assurance sur les comptes est donnée par le commissaire aux comptes."
        if x["cac"] else
        "À la fin de nos travaux, nous vous remettons une **attestation**, à laquelle les comptes sont joints. Elle se prononce "
        "sur leur cohérence et leur vraisemblance d'ensemble. Elle peut comporter des observations ; si les incertitudes sont "
        "trop importantes, nous pouvons refuser d'attester.")
    A.append(("Ce que la mission ne comprend pas", [
        "Notre mission **n'a pas pour objectif de déceler les erreurs, les actes illégaux ou les autres irrégularités**, comme "
        "une fraude ou un détournement. Elle ne comprend pas :",
        ["le contrôle de la réalité et de l'exhaustivité des opérations ;",
         "le contrôle physique de vos actifs à la clôture : stocks, immobilisations, espèces en caisse ;",
         "l'appréciation de vos procédures de contrôle interne."],
        rapport]))

    A.append(("Vos responsabilités et les nôtres", [
        f"**Vous** êtes responsable de {comptes}, y compris vis-à-vis des tiers. Vous répondez de la fiabilité, de "
        "l'exhaustivité et de l'exactitude des informations que vous nous transmettez, ainsi que de votre contrôle interne.",
        "**Nous** mettons en œuvre les travaux prévus par la norme et cette lettre, avec une obligation de moyens, et nous "
        "avons envers vous un devoir d'information et de conseil.",
        "Le partage détaillé des tâches figure en annexe 1."]))

    A.append(("Durée", [x["duree"]] + ([
        "**Information sur la reconduction** : chaque année, nous vous rappelons par un courrier ou un courriel dédié, entre "
        "trois mois et un mois avant la date limite, que vous pouvez refuser la reconduction. La date limite y figure dans un encadré. Sans ce rappel, vous pouvez mettre fin au contrat "
        "gratuitement et à tout moment après la reconduction."] if x["protege"] else [])))

    A.append(("Prestations et honoraires", [
        f"Les honoraires ci-dessous couvrent un exercice{x['mois_exercice']}. Les prestations qui n'y figurent pas ne sont pas "
        "comprises : elles font l'objet d'un accord écrit avant leur réalisation.",
        x["tableau_honoraires"]]))

    paiement = [f"Facturation {x['periodicite']}, règlement {x['mode']}, à {x['delai']} jours au plus tard après la date de facture."]
    if x["echeances"]:
        paiement[0] += f" Au titre des honoraires forfaitaires de l'exercice : {x['echeances']}."
    if x["conditions"]:
        paiement.append(x["conditions"])
    paiement.append("Les dépenses engagées pour votre compte (frais de greffe, annonces légales…) sont refacturées à leur coût réel, "
                    "sur justificatif.")
    paiement.append(
        f"**Révision** : les honoraires sont révisés chaque année, au début de chaque exercice, selon la formule P1 = P0 × (I1 / I0). "
        f"P0 est le dernier prix, I0 la dernière valeur de l'indice publiée à la signature ou à la dernière révision, I1 la dernière "
        f"valeur publiée au jour de la révision. L'indice est : {x['indice']}. Le nouveau montant vous est communiqué par écrit."
        if x["indice"] else
        "**Révision** : toute évolution des honoraires fait l'objet d'un accord écrit entre nous.")
    A.append(("Facturation et règlement", paiement))

    equipe = f"La mission est réalisée sous la responsabilité de **{x['signataire']}**, expert-comptable."
    if x["collaborateur"]:
        equipe += f" Votre interlocuteur habituel est **{x['collaborateur']}**."
    A.append(("Votre équipe", [equipe + " Nous pouvons nous faire assister par d'autres collaborateurs du cabinet."]))

    if x["mandat"]:
        A.append(("Mandat", [
            "Vous nous donnez mandat, pour la durée de cette lettre et dans la limite des prestations retenues, de transmettre en "
            f"votre nom {x['mandat']}. Vous pouvez y mettre fin à tout moment par écrit. Vous restez responsable du "
            "paiement des sommes dues, dans les délais."]))

    pieces = (["une pièce d'identité en cours de validité ;", "un justificatif d'immatriculation de votre activité ;"] if ei else
              ["un extrait d'immatriculation récent et les statuts à jour ;",
               "la pièce d'identité en cours de validité du représentant légal ;",
               "l'identité des bénéficiaires effectifs, avec un justificatif ;"])
    if x["reprise"]:
        pieces.append("les comptes, le fichier des écritures comptables et le tableau des immobilisations du dernier exercice ;")
        pieces.append("les coordonnées de votre précédent expert-comptable, que nous devons informer avant de commencer ;")
    pieces[-1] = pieces[-1].rstrip(" ;") + "."
    A.append(("Avant de commencer", [
        "La loi nous impose de vérifier votre identité avant toute relation d'affaires (articles L. 561-5 et L. 561-8 du Code monétaire "
        "et financier). **La mission ne débute qu'une fois ces documents reçus** :", pieces]))

    if x["particulieres"]:
        A.append(("Conditions particulières", list(x["particulieres"])))

    A.append(("Votre accord", [
        "Le contrat est formé de cette lettre et de ses deux annexes : le tableau de répartition des travaux et les conditions "
        "générales. En cas de contradiction, la lettre l'emporte. En signant, vous reconnaissez avoir reçu et accepté l'ensemble. "
        "Un exemplaire signé est à nous retourner."]))
    return A


def repartition(x):
    """[(section, [(travail, 'cabinet' | 'client' | 'les deux')])] déduit des prestations retenues."""
    a = x["a"]                       # a("cadre", "ligne") -> prestation retenue
    q = lambda *k: "cabinet" if a(*k) else "client"
    bnc, r = x["regime"] == "BNC", x["regime"]
    S = []
    courant = ([("Tenue du livre-journal des recettes et des dépenses", q("comptabilite", "recettes_depenses"))] if bnc else
               [("Enregistrement des ventes", q("comptabilite", "ventes")), ("Enregistrement des achats", q("comptabilite", "achats"))])
    S.append(("Comptabilité courante", [
        ("Établissement des factures de vente et relance des clients", "client"),
        ("Transmission des pièces, complètes et classées, dans les délais convenus", "client"), *courant,
        ("Enregistrement et rapprochement de la banque", q("comptabilite", "banque")),
        *([] if r == "SCI" else [("Enregistrement de la caisse", q("comptabilite", "caisse"))]),
        ("Conservation des pièces justificatives pendant les délais légaux", "client")]))
    S.append(("Comptes annuels", [
        *([] if bnc or r == "SCI" else [("Inventaire physique et valorisation des stocks", "client")]),
        ("Liste des impayés, litiges, engagements et événements importants", "client"),
        ("Tableau des immobilisations et des amortissements", "cabinet"),
        ("Écritures d'inventaire", "cabinet"),
        ("Justification des soldes et contrôle de cohérence", "cabinet"),
        ("Établissement des comptes annuels", "cabinet"),
        ("Arrêté des comptes" if not x["personne_physique"] else "Validation des comptes", "client"),
        ("Production du fichier des écritures comptables (FEC)", "cabinet")]))
    fisc = [("Déclaration de résultat " + REGIMES[r]["liasse"], q("fiscalite", "liasse"))]
    if x["tva"]:
        fisc.append(("Déclarations de TVA", q("fiscalite", "tva")))
    if r == "IS":
        fisc.append(("Acomptes et solde d'impôt sur les sociétés", q("fiscalite", "acomptes_is")))
    fisc += [("Cotisation foncière des entreprises", q("fiscalite", "cfe")),
             *([] if r == "SCI" else [("Déclaration des honoraires versés (DAS2)", q("fiscalite", "das2"))]),
             (f"Déclaration de revenus n° 2042 {x['personne']}", q("fiscalite", "revenus")),
             ("Déclarations liées aux échanges avec l'étranger", "client"),
             ("Choix de la plateforme de facturation électronique",
              "les deux" if a("gestion", "facturation_electronique") else "client"),
             ("Paiement des impôts et taxes aux échéances", "client")]
    S.append(("Fiscalité", fisc))
    if a("social") or x["salaries"]:
        S.append(("Social et paie", [
            ("Transmission des éléments de paie : heures, absences, primes", "client" if a("social", "bulletins") else None),
            ("Bulletins de paie", q("social", "bulletins")), ("Déclarations sociales nominatives (DSN)", q("social", "dsn")),
            ("Déclarations d'embauche et soldes de tout compte", q("social", "mouvements")),
            ("Contrats de travail, registre du personnel, document unique, médecine du travail", "client"),
            ("Paiement des salaires et des cotisations", "client")]))
    if not x["personne_physique"]:
        S.append(("Juridique", [
            ("Approbation des comptes : convocation, rapport, procès-verbal", q("juridique", "assemblee")),
            *([("Dépôt des comptes au greffe", q("juridique", "depot_comptes"))] if r == "IS" else []),
            ("Mise à jour des registres obligatoires", q("juridique", "registres")),
            ("Tenue de l'assemblée et signature des actes", "client")]))
    S = [(t, [l for l in ls if l[1]]) for t, ls in S]
    # Choix propres au dossier : ils remplacent une ligne existante ou s'ajoutent à la fin
    choix = dict(x["repartition"])
    S = [(t, [(l, choix.pop(l, qui)) for l, qui in ls]) for t, ls in S]
    return S + ([("Particularités du dossier", list(choix.items()))] if choix else [])


def conditions_generales(x):
    """Articles des conditions générales. Les clauses réservées aux professionnels sont écartées si x['protege']."""
    G, pro = [], not x["protege"]
    G.append(("1. Objet", [
        "Ces conditions s'appliquent à la mission décrite dans la lettre. " +
        ("Vous déclarez contracter en qualité de professionnel, pour les besoins de votre activité." if pro else
         "Vous contractez en qualité de non-professionnel ; les règles du Code de la consommation applicables aux "
         "non-professionnels s'appliquent.")]))
    G.append(("2. Nos obligations", [
        "Nous respectons le code de déontologie de la profession, la norme de management de la qualité, la norme relative à la lutte "
        "contre le blanchiment et le financement du terrorisme et les normes propres à la mission.",
        "Nous sommes tenus au **secret professionnel** (article 21 de l'ordonnance n° 45-2138 du 19 septembre 1945) et à un devoir de "
        "discrétion. Nous n'adressons vos documents à un tiers qu'avec votre accord ou lorsque la loi ou un mandat le prévoit.",
        "À la fin de la mission, nous vous restituons les documents qui vous appartiennent."]))
    G.append(("3. Vos obligations", [
        "Vous vous engagez à :",
        ["nous transmettre dans les délais convenus des documents et des informations complets et exacts ;",
         "réaliser les tâches qui vous reviennent dans le tableau de répartition ;",
         "nous signaler sans attendre tout événement important : litige, contrôle, nouvel engagement, changement de situation ;",
         "relire les documents que nous vous remettons et nous signaler toute erreur ou omission ;",
         "nous confirmer par écrit, si nous le demandons, que les informations fournies sont complètes ;",
         "conserver vos pièces et sauvegarder vos données informatiques ;",
         "respecter notre indépendance."],
        "Vous restez responsable du respect des lois et des échéances qui vous incombent."]))
    if pro:
        G.append(("4. Retard de paiement et contestation", [
            "Toute somme non payée à l'échéance entraîne, sans rappel, des pénalités de retard au taux de la Banque centrale européenne "
            "(opération de refinancement la plus récente) majoré de 10 points, et une indemnité forfaitaire de recouvrement de 40 euros. Si nos frais "
            "de recouvrement sont supérieurs, un complément peut être demandé sur justificatif (articles L. 441-10 et D. 441-5 du Code de "
            "commerce). Il n'y a pas d'escompte pour paiement anticipé.",
            "Une contestation de facture se fait par écrit, avec son motif. Elle ne dispense pas de régler la partie non contestée."]))
    else:
        G.append(("4. Retard de paiement et contestation", [
            "Toute somme non payée à l'échéance entraîne, après mise en demeure, des intérêts au taux légal.",
            "Une contestation de facture se fait par écrit, avec son motif."]))
    resp = ["Nos travaux sont couverts par une assurance de responsabilité civile professionnelle, conformément à l'article 17 de "
            f"l'ordonnance du 19 septembre 1945, souscrite auprès de : {x['assureur']}.",
            "Nous ne répondons pas des conséquences d'une information fausse, incomplète ou tardive de votre part, ni de la faute d'un tiers "
            "que nous n'avons pas choisi."]
    if x["plafond"]:
        resp.append(f"**Notre responsabilité est limitée à {x['plafond']}** pour l'ensemble des dommages nés d'une même mission annuelle. Cette limite ne "
                    "joue pas en cas de faute lourde ou intentionnelle.")
    if x["prescription"]:
        resp.append(f"**Toute action en responsabilité se prescrit par {x['prescription']}** à compter du jour où vous avez connu, ou auriez dû "
                    "connaître, les faits permettant de l'exercer (article 2254 du Code civil).")
    resp.append("Informez-nous sans délai de tout événement pouvant mettre en cause notre responsabilité, afin que nous puissions "
                "agir et prévenir notre assureur.")
    G.append(("5. Responsabilité et assurance", resp))
    G.append(("6. Suspension", [
        "Si l'une des parties ne respecte pas une obligation essentielle, par exemple si les honoraires ne sont pas payés ou si les documents "
        "ne sont pas transmis, l'autre peut suspendre l'exécution du contrat quinze jours après une mise en demeure restée sans effet. "
        "Les délais de remise de nos travaux sont prolongés d'autant.",
        "En cas de force majeure, les obligations sont suspendues pendant la durée de l'empêchement."]))
    fin = ["Chaque partie peut mettre fin au contrat en cas de manquement grave de l'autre, trente jours après une mise en demeure restée sans effet.",
           "Nous exerçons notre mission jusqu'à son terme. Nous pouvons l'interrompre pour un motif juste et raisonnable, comme la perte de "
           "confiance, en veillant à ne pas vous porter préjudice. Nous devons y mettre fin en cas de conflit d'intérêts, d'atteinte à "
           "notre indépendance ou si votre identification est impossible."]
    if x["rupture"]:
        fin.append(f"**Si vous mettez fin au contrat avant son terme, hors faute de notre part**, vous réglez les travaux réalisés et une indemnité "
                   f"égale à {x['rupture']} des honoraires annuels hors taxes de l'exercice en cours. Si nous y mettons fin avant son terme, hors faute "
                   "de votre part et hors obligation légale ou déontologique, nous vous devons la même indemnité.")
    else:
        fin.append("En cas de fin anticipée, vous réglez les seuls travaux réalisés.")
    G.append(("7. Fin du contrat", fin))
    donnees = "l'identité et les coordonnées de vos dirigeants, associés, clients et fournisseurs, et les données des pièces comptables"
    if x["paie"]:
        donnees += " ; pour la paie, les données d'identification, d'emploi, de rémunération et le numéro de sécurité sociale de vos salariés"
    G.append(("8. Données personnelles", [
        "**Pour les traitements que nous réalisons sur vos instructions**, " + ("notamment la paie, " if x["paie"] else "") +
        "vous êtes responsable de traitement et nous sommes sous-traitant, au sens de l'article 28 du règlement (UE) 2016/679 (RGPD). "
        f"Objet : l'exécution de la mission. Durée : celle du contrat. Nature : collecte, enregistrement, calcul, transmission et conservation. Données : {donnees}. "
        "Nous nous engageons à :",
        ["traiter ces données uniquement sur vos instructions écrites, dont cette lettre fait partie, y compris pour un transfert hors de "
         "l'Union européenne, et vous signaler une instruction qui nous paraît illégale ;",
         "garantir la confidentialité et la sécurité des données, et l'engagement de confidentialité des personnes qui y accèdent ;",
         "recourir à d'autres sous-traitants (éditeurs de logiciels, hébergeurs) tenus aux mêmes obligations. Vous nous y autorisez de façon "
         "générale ; nous en tenons la liste à votre disposition et vous informons de tout changement, auquel vous pouvez vous opposer ;",
         "vous aider à répondre aux demandes des personnes concernées et à respecter vos obligations de sécurité ;",
         "vous informer sans délai de toute violation de données, avec les éléments utiles à sa notification ;",
         "au terme du contrat, vous restituer ou supprimer les données, à votre choix, sauf celles que la loi nous oblige à conserver ;",
         "tenir à votre disposition les informations prouvant le respect de ces obligations et permettre des audits."],
        "**Pour les traitements que nous décidons au titre de nos propres obligations** (dossier de travail, facturation, lutte contre le blanchiment), nous "
        "sommes responsable de traitement. Les documents d'identification sont conservés cinq ans après la fin de nos relations (article "
        "L. 561-12 du Code monétaire et financier).",
        "Vous informez vos salariés et les autres personnes concernées. Chacun peut exercer ses droits d'accès, de rectification, d'effacement, "
        f"de limitation et d'opposition en écrivant à {x['email']}, et saisir la CNIL."]))
    lit = ["En cas de désaccord sur la mission ou les honoraires, nous vous proposons d'abord la conciliation ou l'arbitrage du président du "
           "conseil régional de l'Ordre (article 159 du décret du 30 mars 2012).",
           "Le contrat est soumis au droit français."]
    lit.append(f"**À DÉFAUT D'ACCORD, LE LITIGE EST PORTÉ DEVANT : {x['tribunal'].upper()}.**" if x["tribunal"] else
               "À défaut d'accord, le tribunal compétent est désigné par les règles de droit commun.")
    G.append(("9. Désaccord et droit applicable", lit))
    return G


def lister(regime, paie):
    print(f"Prestations possibles pour le régime {regime} (* = proposées par défaut)")
    for cid, (titre, lignes) in CATALOGUE.items():
        dispo = {k: v for k, v in lignes.items() if regime in v[2]}
        if not dispo or (cid == "social" and not paie) or (cid == "juridique" and regime == "BIC"):
            continue
        print(f"\n{titre} [{cid}]")
        for code, (lib, val, _, defaut) in dispo.items():
            lib = lib.format(liasse=REGIMES[regime]["liasse"], personne="").strip()
            print(f"  {'*' if defaut else ' '} {code:<25} {lib}" + ("" if val == CAB or "{" in val else f" ({val.lower()})"))
    if regime == "BIC":
        print("\nSecrétariat juridique [juridique] : seulement si le client est une société (assemblee, registres, actes).")
    if not paie:
        print("\nPaie : relancer avec --paie si le client a des salariés.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("regime", type=str.upper, choices=TOUS)
    ap.add_argument("--paie", action="store_true")
    args = ap.parse_args()
    lister(args.regime, args.paie)

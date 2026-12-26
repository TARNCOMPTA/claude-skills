# Structure de `mission.json`

`genere_lettre.py modele REGIME mission.json` crée un fichier vide au bon format. Exemple complet, avec des données inventées :

```json
{
  "regime": "IS",
  "date": "04/01/2027",
  "reference": "LM-2027-001",
  "client": {
    "societe": "MENUISERIE EXEMPLE", "civilite": "Madame", "prenom": "Dominique", "nom": "MODÈLE",
    "qualite": "Gérante", "siren": "123 456 782", "adresse": "12 rue Fictive", "cp_ville": "00000 VILLE-EXEMPLE",
    "statut": "professionnel"
  },
  "entite": {
    "activite": "Menuiserie bois", "forme_juridique": "SARL", "regime_tva": "Réel normal",
    "debut_exercice": "01/01/2027", "cloture": "31/12/2027",
    "reprise": true, "salaries": true, "commissaire_aux_comptes": false
  },
  "collaborateur": "Alex FICTIF",
  "prestations": {
    "comptabilite": {"lignes": ["ventes", "achats", "banque", "comptes_annuels"],
                     "honoraires": {"type": "annuel", "montant_ht": 2400}},
    "gestion": {"lignes": ["rdv_bilan", {"libelle": "Suivi de la trésorerie", "valeur": "Chaque mois"}],
                "honoraires": {"type": "inclus"}},
    "social": {"lignes": ["bulletins", "dsn"],
               "honoraires": {"type": "unitaire", "prix_ht": 22.5, "unite": "bulletin", "quantite": 36}}
  },
  "paiement": {"periodicite": "mensuelle", "mode": "par prélèvement", "delai_jours": 15, "conditions": ""},
  "repartition": [{"travail": "Suivi des emprunts", "qui": "les deux"}],
  "conditions_particulieres": []
}
```

## Champs

| Champ | Obligatoire | Précisions |
|---|---|---|
| `regime` | oui | `IS`, `BIC`, `BNC` ou `SCI` (impôt sur le revenu, déclaration n° 2072). Une SCI à l'IS se traite en `IS` |
| `date` | non | Date de la lettre, JJ/MM/AAAA. Aujourd'hui par défaut |
| `client.nom`, `adresse`, `cp_ville` | oui | Pour une société, `nom` est celui du représentant |
| `client.societe`, `qualite` | en IS et SCI | Absents pour un entrepreneur individuel |
| `client.siren` | conseillé | Le chiffre de contrôle est vérifié |
| `client.statut` | oui | `professionnel` ou `non-professionnel` |
| `entite.forme_juridique`, `regime_tva` | oui | « Franchise » ou « Exonéré » masque les lignes de TVA |
| `entite.debut_exercice`, `cloture` | oui | 24 mois au maximum |
| `entite.reprise` | non | Ajoute la demande des éléments du confrère précédent |
| `entite.salaries` | non | Affiche le partage des tâches sociales même sans mission de paie |
| `entite.referentiel` | non | Remplace « règles du plan comptable général » si un autre référentiel s'applique |
| `lieu` | non | Ville du cabinet par défaut |
| `situation`, `tableau_bord` | non | Rythme affiché : « Trimestrielle », « Mensuel »… |

## Honoraires

Un cadre de prestations porte **un** honoraire.

| `type` | Champs | Calcul sur l'exercice |
|---|---|---|
| `annuel` | `montant_ht` | montant |
| `mensuel` | `montant_ht` | montant × nombre de mois de l'exercice |
| `unitaire` | `prix_ht`, `unite`, `quantite` | prix × quantité prévue sur l'exercice |
| `inclus` | aucun | 0, « Compris » |

L'échéancier ne porte que sur les forfaits : une prestation à l'unité est facturée selon les quantités réelles.

## Répartition des travaux

Elle est déduite des prestations. Pour changer une ligne, reprendre son texte exact dans `travail` et indiquer `qui` : `cabinet`, `client` ou `les deux`.
Un texte nouveau est ajouté dans « Particularités du dossier ».

## Erreurs fréquentes

| Message | Cause |
|---|---|
| montant manquant ou invalide | L'honoraire n'a pas été donné : le demander |
| prestation inconnue | Code mal écrit : le message propose le plus proche |
| ne concerne pas le régime | Exemple : `acomptes_is` pour un BNC |
| Déclarations de TVA retenues, mais… | Le client est en franchise ou exonéré |
| texte à compléter resté dans le fichier | Un `[…]`, `XXX` ou `TODO` a été oublié |
| délai de 0 à 60 jours | Maximum légal entre professionnels |

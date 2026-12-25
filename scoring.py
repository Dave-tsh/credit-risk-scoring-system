"""Couche d'intelligence artificielle et règles métier du scoring de crédit."""

import joblib
import pandas as pd


OBJECTIFS_PRET = {
    "PERSONAL": "Personnel",
    "EDUCATION": "Éducation",
    "MEDICAL": "Médical",
    "VENTURE": "Entreprise",
    "HOMEIMPROVEMENT": "Amélioration logement",
    "DEBTCONSOLIDATION": "Consolidation dettes",
}

TYPES_LOGEMENT = {
    "RENT": "Location",
    "OWN": "Propriétaire",
    "MORTGAGE": "Hypothèque",
    "OTHER": "Autre",
}

DEFAUTS_HISTORIQUE = {"N": "Non", "Y": "Oui"}

TYPES_PIECE = [
    "Carte d'électeur",
    "Passeport",
    "Permis de conduire",
    "Carte d'identité nationale",
]

NIVEAUX_SOLVABILITE = ["Excellente", "Bonne", "Moyenne", "Faible", "Très faible"]
DECISION_FAVORABLE = "Crédit recommandé"
DECISION_RISQUEE = "Crédit risqué"

# Champ : (libellé, minimum, maximum)
CHAMPS_NUMERIQUES = {
    "age_client": ("Âge du client", 18, 100),
    "revenu_annuel": ("Revenu annuel", 1, None),
    "anciennete_emploi": ("Ancienneté emploi", 0, 60),
    "montant_pret": ("Montant du prêt demandé", 1, None),
    "taux_interet": ("Taux d'intérêt", 0, 100),
    "anciennete_historique_credit": ("Ancienneté historique crédit", 0, 80),
}

CHAMPS_LISTE = {
    "type_logement": ("Type de logement", TYPES_LOGEMENT),
    "objectif_pret": ("Objectif du prêt", OBJECTIFS_PRET),
    "defaut_historique": ("Défaut de paiement enregistré", DEFAUTS_HISTORIQUE),
}


class ModeleScoring:
    """Charge le Random Forest sauvegardé par le notebook et calcule la probabilité de défaut."""

    def __init__(self, chemin):
        artefact = joblib.load(chemin)
        self.modele = artefact["model"]
        self.seuil = float(artefact["threshold"])
        self.encodeurs = artefact["encodeurs"]
        self.variables = artefact["features"]

    def probabilite_defaut(self, donnees):
        ligne = {variable: donnees[variable] for variable in self.variables}
        for colonne, encodeur in self.encodeurs.items():
            ligne[colonne] = int(encodeur.transform([ligne[colonne]])[0])
        return float(self.modele.predict_proba(pd.DataFrame([ligne]))[0][1])


def verifier_recevabilite(formulaire):
    """Retourne (données du contrôle, erreurs de saisie, motifs d'irrecevabilité)."""
    controle = {
        champ: formulaire.get(champ, "")
        for champ in ("possede_compte", "type_piece_identite", "piece_valide", "dossier_complet")
    }
    questions_sans_reponse = any(
        controle[champ] not in ("oui", "non")
        for champ in ("possede_compte", "piece_valide", "dossier_complet")
    )
    if questions_sans_reponse or controle["type_piece_identite"] not in TYPES_PIECE:
        return controle, ["Veuillez répondre à toutes les questions du contrôle de recevabilité."], []

    motifs = []
    if controle["possede_compte"] == "non":
        motifs.append("Le client ne possède pas de compte dans la banque.")
    if controle["piece_valide"] == "non":
        motifs.append("La pièce d'identité présentée n'est pas valide.")
    if controle["dossier_complet"] == "non":
        motifs.append("Le dossier de crédit est incomplet.")
    return controle, [], motifs


def valider_demande(formulaire):
    """Contrôle les champs saisis et retourne (données converties, erreurs)."""
    donnees, erreurs = {}, []

    donnees["nom_client"] = formulaire.get("nom_client", "").strip()
    if not donnees["nom_client"]:
        erreurs.append("Le nom du client est obligatoire.")

    for champ, (libelle, minimum, maximum) in CHAMPS_NUMERIQUES.items():
        try:
            valeur = float(formulaire.get(champ, "").strip().replace(",", "."))
        except ValueError:
            erreurs.append(f"{libelle} : veuillez saisir un nombre.")
            continue
        # La double comparaison rejette aussi « nan » et « inf ».
        if not minimum <= valeur <= (maximum if maximum is not None else 1e12):
            limite = f"compris entre {minimum} et {maximum}" if maximum else f"supérieur ou égal à {minimum}"
            erreurs.append(f"{libelle} : le nombre doit être {limite}.")
            continue
        donnees[champ] = valeur

    for champ, (libelle, valeurs) in CHAMPS_LISTE.items():
        valeur = formulaire.get(champ, "")
        if valeur not in valeurs:
            erreurs.append(f"{libelle} : veuillez sélectionner une valeur.")
        donnees[champ] = valeur

    if not erreurs:
        donnees["age_client"] = int(donnees["age_client"])
        donnees["ratio_pret_revenu"] = donnees["montant_pret"] / donnees["revenu_annuel"]
        donnees["grade_pret"] = calculer_grade_pret(
            donnees["ratio_pret_revenu"], donnees["defaut_historique"], donnees["taux_interet"]
        )
    return donnees, erreurs


def calculer_grade_pret(ratio_pret_revenu, defaut_historique, taux_interet):
    if defaut_historique == "Y":
        return "D"
    if ratio_pret_revenu <= 0.15 and taux_interet <= 10:
        return "A"
    if ratio_pret_revenu <= 0.25 and taux_interet <= 13:
        return "B"
    if ratio_pret_revenu <= 0.35 and taux_interet <= 16:
        return "C"
    if ratio_pret_revenu <= 0.45 and taux_interet <= 20:
        return "D"
    return "E"


def calculer_credit_score(probabilite):
    return round((1 - probabilite) * 1000)


def calculer_solvabilite(credit_score):
    if credit_score >= 800:
        return "Excellente"
    if credit_score >= 700:
        return "Bonne"
    if credit_score >= 600:
        return "Moyenne"
    if credit_score >= 500:
        return "Faible"
    return "Très faible"


def obtenir_classe_solvabilite(solvabilite):
    return {
        "Excellente": "faible",
        "Bonne": "faible",
        "Moyenne": "moyen",
        "Faible": "eleve",
        "Très faible": "eleve",
    }.get(solvabilite, "moyen")


def construire_recommandation(decision, solvabilite):
    if decision == DECISION_FAVORABLE:
        return "Accorder le crédit sous réserve de la validation habituelle des pièces justificatives."
    if solvabilite in ("Moyenne", "Faible"):
        return "Demander une analyse complémentaire et renforcer les garanties avant décision finale."
    return "Soumettre le dossier au comité de crédit et exiger des garanties supplémentaires."


def construire_interpretation(probabilite, credit_score, solvabilite, decision):
    introduction = (
        f"Le modèle estime une probabilité de défaut de {probabilite * 100:.2f} %, correspondant à un "
        f"Credit Score de {credit_score}/1000 et à une solvabilité {solvabilite.lower()}. "
    )
    if decision == DECISION_RISQUEE:
        return introduction + (
            "Ce dossier doit faire l'objet d'une vérification renforcée des garanties, des revenus et de "
            "l'historique de remboursement."
        )
    if solvabilite in ("Moyenne", "Faible"):
        return introduction + (
            "L'octroi peut être envisagé après vérification documentaire et confirmation de la capacité "
            "de remboursement."
        )
    return introduction + (
        "Les indicateurs sont compatibles avec une décision favorable, sous réserve des contrôles habituels."
    )

"""Couche de persistance : tables des utilisateurs et des évaluations."""

from datetime import datetime

from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy

import scoring


db = SQLAlchemy()


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    nom_complet = db.Column(db.Text, nullable=False)
    username = db.Column(db.Text, unique=True, nullable=False, index=True)
    password_hash = db.Column(db.Text, nullable=False)
    role = db.Column(db.Text, nullable=False, default="agent")
    date_creation = db.Column(db.DateTime, nullable=False, default=datetime.now)
    actif = db.Column(db.Boolean, nullable=False, default=True)

    evaluations = db.relationship(
        "Evaluation",
        back_populates="agent",
        lazy=True,
        foreign_keys="Evaluation.agent_id",
    )

    @property
    def is_active(self):
        return bool(self.actif)

    @property
    def is_admin(self):
        return self.role == "admin"

    @property
    def initiales(self):
        mots = [mot for mot in self.nom_complet.split() if mot]
        return "".join(mot[0].upper() for mot in mots[:2]) or "U"


class Evaluation(db.Model):
    __tablename__ = "evaluations"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    date_evaluation = db.Column(db.DateTime, nullable=False, default=datetime.now)
    agent_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True, index=True)

    # Contrôle de recevabilité (vide pour les évaluations antérieures à cette étape)
    possede_compte = db.Column(db.Boolean)
    type_piece_identite = db.Column(db.Text)
    piece_valide = db.Column(db.Boolean)
    dossier_complet = db.Column(db.Boolean)

    # Informations du client et du prêt
    nom_client = db.Column(db.Text, nullable=False)
    age_client = db.Column(db.Integer)
    revenu_annuel = db.Column(db.Float)
    type_logement = db.Column(db.Text)
    anciennete_emploi = db.Column(db.Float)
    objectif_pret = db.Column(db.Text)
    montant_pret = db.Column(db.Float)
    taux_interet = db.Column(db.Float)
    ratio_pret_revenu = db.Column(db.Float)
    grade_pret = db.Column(db.Text)
    defaut_historique = db.Column(db.Text)
    anciennete_historique_credit = db.Column(db.Float)

    # Résultat
    probabilite_defaut = db.Column(db.Float)
    credit_score = db.Column(db.Integer)
    solvabilite = db.Column(db.Text)
    decision = db.Column(db.Text)
    rapport_pdf = db.Column(db.Text)

    agent = db.relationship("User", back_populates="evaluations", foreign_keys=[agent_id])

    @property
    def evaluation_id(self):
        return f"EV-{self.id:04d}" if self.id is not None else "EV-NOUVEAU"

    @property
    def date(self):
        return self.date_evaluation.strftime("%d/%m/%Y %H:%M")

    @property
    def risk_probability(self):
        return round(float(self.probabilite_defaut or 0) * 100, 2)

    @property
    def evalue_par(self):
        return self.agent.nom_complet if self.agent else "Agent inconnu"

    @property
    def logement_libelle(self):
        return scoring.TYPES_LOGEMENT.get(self.type_logement, self.type_logement)

    @property
    def objectif_libelle(self):
        return scoring.OBJECTIFS_PRET.get(self.objectif_pret, self.objectif_pret)

    @property
    def recevabilite_libelle(self):
        return "Dossier recevable" if self.dossier_complet else "Non renseignée"

    @property
    def risk_class(self):
        return scoring.obtenir_classe_solvabilite(self.solvabilite)

    # La recommandation suit la décision enregistrée : un changement de seuil
    # ne modifie donc pas les dossiers déjà évalués.
    @property
    def recommandation(self):
        return scoring.construire_recommandation(self.decision, self.solvabilite)

    @property
    def interpretation(self):
        return scoring.construire_interpretation(
            float(self.probabilite_defaut or 0),
            int(self.credit_score or 0),
            self.solvabilite or "Moyenne",
            self.decision,
        )

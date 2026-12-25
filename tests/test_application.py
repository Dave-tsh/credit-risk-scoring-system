"""Tests fonctionnels de l'application (tableau 12 du mémoire).

Lancement depuis le dossier du projet : python -m unittest discover tests
Les tests utilisent une base temporaire : database.db n'est jamais modifiée.
"""

import os
import re
import sys
import tempfile
import unittest

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RACINE)
os.environ["DATABASE_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["INITIAL_ADMIN_PASSWORD"] = "MotDePasseTest1"

from flask import g  # noqa: E402
from flask.testing import FlaskClient  # noqa: E402

import app as application  # noqa: E402
import scoring  # noqa: E402
from models import Evaluation, User, db  # noqa: E402

RECEVABLE = {
    "possede_compte": "oui", "type_piece_identite": "Carte d'électeur",
    "piece_valide": "oui", "dossier_complet": "oui",
}
CAS_PRATIQUE = {
    "nom_client": "David", "age_client": "21", "revenu_annuel": "9600", "type_logement": "OWN",
    "anciennete_emploi": "5", "objectif_pret": "EDUCATION", "taux_interet": "11.14",
    "montant_pret": "1000", "defaut_historique": "N", "anciennete_historique_credit": "2",
}
CAS_RISQUE = {**CAS_PRATIQUE, "nom_client": "Risque", "montant_pret": "8000", "type_logement": "RENT",
              "defaut_historique": "Y", "taux_interet": "16"}


class ClientIsole(application.app.test_client_class or FlaskClient):
    """Oublie l'utilisateur mémorisé par Flask-Login dans le contexte partagé des tests."""

    def open(self, *args, **kwargs):
        g.pop("_login_user", None)
        return super().open(*args, **kwargs)


application.app.test_client_class = ClientIsole


class TestApplication(unittest.TestCase):
    def setUp(self):
        self.contexte = application.app.app_context()
        self.contexte.push()
        self.addCleanup(self.contexte.pop)
        User.query.filter_by(role="agent").delete()
        Evaluation.query.delete()
        db.session.commit()
        self.admin = self.connecter("admin", "MotDePasseTest1")

    def poster(self, client, url, donnees=None, page="/", suivre=True):
        jeton = re.search(r'name="csrf_token" value="(\w+)"', client.get(page).get_data(as_text=True))
        with client.session_transaction() as session:
            valeur = jeton.group(1) if jeton else session.get("csrf_token", "")
        return client.post(url, data={**(donnees or {}), "csrf_token": valeur}, follow_redirects=suivre)

    def connecter(self, username, password):
        client = application.app.test_client()
        self.derniere = self.poster(
            client, "/login", {"username": username, "password": password}, page="/login"
        ).get_data(as_text=True)
        return client

    def creer_agent(self, username="agent1", password="Agent-1234"):
        self.poster(self.admin, "/users",
                    {"nom_complet": "Agent " + username, "username": username, "password": password})
        return self.connecter(username, password)

    def evaluer(self, client, cas):
        self.poster(client, "/", RECEVABLE)
        return self.poster(client, "/predict", cas, page="/evaluation/new").get_data(as_text=True)

    def test_authentification(self):
        self.assertIn("Tableau de bord global", self.derniere)
        self.connecter("admin", "faux")
        self.assertIn("incorrect", self.derniere)
        anonyme = application.app.test_client()
        for url in ("/", "/dashboard", "/history", "/users", "/evaluation/new", "/report/1"):
            self.assertIn("/login", anonyme.get(url).headers["Location"])
        self.assertEqual(anonyme.get("/inconnue").status_code, 404)

    def test_post_sans_jeton_csrf_refuse(self):
        self.admin.post("/users", data={"nom_complet": "X", "username": "x", "password": "12345678"})
        self.assertIsNone(User.query.filter_by(username="x").first())

    def test_recevabilite(self):
        for champ in ("possede_compte", "piece_valide", "dossier_complet"):
            page = self.poster(self.admin, "/", {**RECEVABLE, champ: "non"}).get_data(as_text=True)
            self.assertIn("Demande non recevable", page)
            self.assertEqual(self.admin.get("/evaluation/new").status_code, 302)
        page = self.poster(self.admin, "/", {"possede_compte": "oui"}).get_data(as_text=True)
        self.assertIn("répondre à toutes les questions", page)
        self.poster(self.admin, "/predict", CAS_PRATIQUE)
        self.assertEqual(Evaluation.query.count(), 0)
        page = self.poster(self.admin, "/", RECEVABLE).get_data(as_text=True)
        self.assertIn("Nouvelle évaluation de crédit", page)

    def test_evaluation_et_enregistrement(self):
        page = self.evaluer(self.admin, CAS_PRATIQUE)
        self.assertIn("Résultat de l&#39;évaluation" if "&#39;" in page else "Résultat de l'évaluation", page)
        self.assertIn("Crédit recommandé", page)
        self.assertIn("10.42 %", page)
        evaluation = Evaluation.query.one()
        self.assertEqual(evaluation.credit_score, round((1 - evaluation.probabilite_defaut) * 1000))
        self.assertEqual((evaluation.grade_pret, evaluation.type_piece_identite), ("B", "Carte d'électeur"))
        # Renvoyer le formulaire sans nouveau contrôle ne crée pas de doublon.
        self.poster(self.admin, "/predict", CAS_PRATIQUE)
        self.assertEqual(Evaluation.query.count(), 1)

        self.assertIn("Crédit risqué", self.evaluer(self.admin, CAS_RISQUE))

    def test_saisie_invalide(self):
        for champ, valeur in (("age_client", "12"), ("revenu_annuel", "0"), ("montant_pret", "abc"),
                              ("taux_interet", "nan"), ("nom_client", " "), ("objectif_pret", "XX")):
            page = self.evaluer(self.admin, {**CAS_PRATIQUE, champ: valeur})
            self.assertIn("alert-danger", page, champ)
            self.assertIn("Nouvelle évaluation de crédit", page)
        self.assertEqual(Evaluation.query.count(), 0)

    def test_seuil_du_memoire(self):
        self.assertEqual(application.modele_scoring.seuil, 0.40)

    def test_regles_metier(self):
        bornes = [(800, "Excellente"), (799, "Bonne"), (700, "Bonne"), (600, "Moyenne"),
                  (500, "Faible"), (499, "Très faible")]
        for score, niveau in bornes:
            self.assertEqual(scoring.calculer_solvabilite(score), niveau)

    def test_cloisonnement_entre_agents(self):
        agent1, agent2 = self.creer_agent("agent1"), self.creer_agent("agent2")
        self.evaluer(agent1, CAS_PRATIQUE)
        numero = Evaluation.query.one().id
        self.assertEqual(agent1.get(f"/report/{numero}").status_code, 200)
        self.assertEqual(agent2.get(f"/report/{numero}").status_code, 403)
        self.assertEqual(agent2.get(f"/download_report/{numero}").status_code, 403)
        self.assertEqual(self.admin.get(f"/report/{numero}").status_code, 200)
        self.assertIn("Aucune évaluation trouvée", agent2.get("/history").get_data(as_text=True))
        self.assertEqual(agent1.get("/users").status_code, 403)
        self.poster(agent1, "/history/reset")
        self.assertEqual(Evaluation.query.count(), 1)
        self.assertIn("Mon tableau de bord", agent1.get("/dashboard").get_data(as_text=True))

    def test_historique_filtres(self):
        self.evaluer(self.admin, CAS_PRATIQUE)
        self.evaluer(self.admin, CAS_RISQUE)
        for requete, attendu in (("search=David", 1), ("search=EV-", 2), ("decision=Crédit risqué", 1),
                                 ("solvabilite=Excellente", 1), ("search=zzz", 0)):
            page = self.admin.get("/history?" + requete).get_data(as_text=True)
            self.assertIn(f"{attendu} résultat(s)", page, requete)

    def test_rapport_pdf(self):
        self.evaluer(self.admin, {**CAS_PRATIQUE, "nom_client": "A & B <test>"})
        reponse = self.admin.get(f"/download_report/{Evaluation.query.one().id}")
        self.assertEqual(reponse.mimetype, "application/pdf")
        self.assertTrue(reponse.data.startswith(b"%PDF"))

    def test_gestion_des_agents(self):
        agent = self.creer_agent("agent1")
        numero = User.query.filter_by(username="agent1").one().id
        page = self.poster(self.admin, "/users", {"nom_complet": "D", "username": "AGENT1", "password": "12345678"})
        self.assertIn("existe déjà", page.get_data(as_text=True))
        page = self.poster(self.admin, "/users", {"nom_complet": "D", "username": "court", "password": "123"})
        self.assertIn("au moins 8", page.get_data(as_text=True))
        self.poster(self.admin, f"/users/{numero}/edit",
                    {"nom_complet": "Nouveau Nom", "username": "agent1", "password": ""})
        db.session.expire_all()
        self.assertEqual(db.session.get(User, numero).nom_complet, "Nouveau Nom")
        self.connecter("agent1", "Agent-1234")
        self.assertIn("Mon tableau de bord", self.derniere)
        self.poster(self.admin, f"/users/{numero}/toggle")
        self.assertEqual(agent.get("/dashboard").status_code, 302)
        self.connecter("agent1", "Agent-1234")
        self.assertIn("compte désactivé", self.derniere)

    def test_tableau_de_bord_vide(self):
        self.assertIn("Aucune statistique", self.admin.get("/dashboard").get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()

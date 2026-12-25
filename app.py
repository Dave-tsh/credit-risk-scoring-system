"""DIO BANK - Système intelligent de scoring de crédit (application Flask)."""

import csv
import json
import os
import secrets
from datetime import datetime
from functools import wraps
from urllib.parse import urljoin, urlparse

from flask import (
    Flask,
    abort,
    flash,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)
from flask_login import (
    LoginManager,
    current_user,
    login_required,
    login_user,
    logout_user,
)
from sqlalchemy import func, inspect, or_, text
from werkzeug.security import check_password_hash, generate_password_hash

import scoring
from models import Evaluation, User, db
from rapport_pdf import construire_pdf


BASE_DIR = os.path.abspath(os.path.dirname(__file__))
MODEL_PATH = os.path.join(BASE_DIR, "models", "modele_final_comparaison.pkl")
EVALUATIONS_FILE = os.path.join(BASE_DIR, "data", "evaluations.csv")
DATABASE_PATH = os.environ.get("DATABASE_PATH", os.path.join(BASE_DIR, "database.db"))
LONGUEUR_MOT_DE_PASSE = 8

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY", "dio-bank-credit-scoring"),
    SQLALCHEMY_DATABASE_URI=f"sqlite:///{DATABASE_PATH.replace(os.sep, '/')}",
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    SESSION_COOKIE_SAMESITE="Lax",
)
db.init_app(app)

login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message = "Veuillez vous connecter pour accéder à cette page."
login_manager.login_message_category = "info"


# ---------------------------------------------------------------------------
# Chargement du modèle Random Forest au démarrage
# ---------------------------------------------------------------------------
modele_scoring = None
model_error = None
try:
    modele_scoring = scoring.ModeleScoring(MODEL_PATH)
except FileNotFoundError:
    model_error = (
        "Le modèle n'est pas encore entraîné : exécutez d'abord le notebook entrainement.ipynb, "
        "puis relancez l'application."
    )
except Exception as exc:
    model_error = f"Impossible de charger le modèle ML : {exc}"


# ---------------------------------------------------------------------------
# Sécurité
# ---------------------------------------------------------------------------
@login_manager.user_loader
def load_user(user_id):
    try:
        return db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not current_user.is_admin:
            abort(403)
        return view(*args, **kwargs)

    return wrapped


@app.context_processor
def injecter_jeton_csrf():
    def csrf_token():
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_hex(32)
        return session["csrf_token"]

    return {"csrf_token": csrf_token}


@app.before_request
def verifier_jeton_csrf():
    if request.method != "POST":
        return None
    attendu = session.get("csrf_token", "")
    if attendu and secrets.compare_digest(attendu, request.form.get("csrf_token", "")):
        return None
    flash("Votre session a expiré. Veuillez recommencer.", "danger")
    return redirect(url_for("dashboard" if current_user.is_authenticated else "login"))


def url_interne_cible(target):
    if not target:
        return False
    base = urlparse(request.host_url)
    candidate = urlparse(urljoin(request.host_url, target))
    return candidate.scheme in ("http", "https") and base.netloc == candidate.netloc


# ---------------------------------------------------------------------------
# Initialisation de la base de données
# ---------------------------------------------------------------------------
def creer_admin_initial():
    admin = User.query.filter_by(role="admin").first()
    if admin is None:
        admin = User(
            nom_complet=os.environ.get("INITIAL_ADMIN_NAME", "Administrateur principal"),
            username=os.environ.get("INITIAL_ADMIN_USERNAME", "admin"),
            password_hash=generate_password_hash(
                os.environ.get("INITIAL_ADMIN_PASSWORD", "Admin@123")
            ),
            role="admin",
            actif=True,
        )
        db.session.add(admin)
        db.session.commit()
    return admin


def ajouter_colonnes_manquantes():
    """Complète une base créée par une version antérieure, sans toucher aux données."""
    existantes = {colonne["name"] for colonne in inspect(db.engine).get_columns("evaluations")}
    for colonne in Evaluation.__table__.columns:
        if colonne.name not in existantes:
            type_sql = colonne.type.compile(db.engine.dialect)
            db.session.execute(text(f"ALTER TABLE evaluations ADD COLUMN {colonne.name} {type_sql}"))
    db.session.commit()


def convertir_float(value, default=0.0):
    try:
        return float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return default


def reparer_texte(value):
    if not isinstance(value, str):
        return value
    try:
        return value.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return value


def parse_date_csv(value):
    for fmt in ("%d/%m/%Y %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(str(value), fmt)
        except ValueError:
            continue
    return datetime.now()


def migrer_csv_vers_sqlite(admin):
    """Importe les évaluations de la toute première version (CSV) dans une base vide."""
    if Evaluation.query.first() is not None or not os.path.exists(EVALUATIONS_FILE):
        return
    with open(EVALUATIONS_FILE, newline="", encoding="utf-8-sig") as file:
        for row in csv.DictReader(file):
            if not row.get("nom_client"):
                continue
            probabilite = convertir_float(row.get("probabilite_defaut"))
            score = round(
                convertir_float(row.get("credit_score"), scoring.calculer_credit_score(probabilite))
            )
            evaluation = Evaluation(
                date_evaluation=parse_date_csv(row.get("date")),
                agent_id=admin.id,
                nom_client=reparer_texte(row["nom_client"]).strip(),
                age_client=int(convertir_float(row.get("age_client"))),
                revenu_annuel=convertir_float(row.get("revenu_annuel")),
                type_logement=reparer_texte(row.get("type_logement")),
                anciennete_emploi=convertir_float(row.get("anciennete_emploi")),
                objectif_pret=reparer_texte(row.get("objectif_pret")),
                montant_pret=convertir_float(row.get("montant_pret")),
                taux_interet=convertir_float(row.get("taux_interet")),
                ratio_pret_revenu=convertir_float(row.get("ratio_pret_revenu")),
                defaut_historique=row.get("defaut_historique"),
                anciennete_historique_credit=convertir_float(row.get("anciennete_historique_credit")),
                probabilite_defaut=probabilite,
                credit_score=score,
                solvabilite=reparer_texte(row.get("solvabilite")) or scoring.calculer_solvabilite(score),
                decision=reparer_texte(row.get("decision")),
            )
            db.session.add(evaluation)
            db.session.flush()
            evaluation.rapport_pdf = f"rapport_{evaluation.evaluation_id}.pdf"
    db.session.commit()


def initialiser_base():
    db.create_all()
    ajouter_colonnes_manquantes()
    migrer_csv_vers_sqlite(creer_admin_initial())


# ---------------------------------------------------------------------------
# Authentification
# ---------------------------------------------------------------------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = User.query.filter(func.lower(User.username) == username.lower()).first()
        if user and user.actif and check_password_hash(user.password_hash, password):
            login_user(user)
            target = request.args.get("next")
            return redirect(target if url_interne_cible(target) else url_for("dashboard"))
        flash("Nom d'utilisateur ou mot de passe incorrect, ou compte désactivé.", "danger")
    return render_template("login.html")


@app.route("/logout")
@login_required
def logout():
    logout_user()
    session.pop("recevabilite", None)
    flash("Vous avez été déconnecté.", "info")
    return redirect(url_for("login"))


# ---------------------------------------------------------------------------
# Nouvelle évaluation : recevabilité -> saisie -> résultat
# ---------------------------------------------------------------------------
@app.route("/", methods=["GET", "POST"])
@login_required
def index():
    """Contrôle de recevabilité administrative, préalable à toute évaluation."""
    controle, motifs = {}, []
    if request.method == "POST":
        session.pop("recevabilite", None)
        controle, erreurs, motifs = scoring.verifier_recevabilite(request.form)
        if not erreurs and not motifs:
            session["recevabilite"] = controle
            return redirect(url_for("nouvelle_evaluation"))
        for erreur in erreurs:
            flash(erreur, "danger")
    return render_template(
        "recevabilite.html", controle=controle, motifs=motifs, types_piece=scoring.TYPES_PIECE
    )


def afficher_formulaire(saisie):
    return render_template(
        "evaluation.html",
        saisie=saisie,
        model_error=model_error,
        types_logement=scoring.TYPES_LOGEMENT,
        objectifs_pret=scoring.OBJECTIFS_PRET,
        defauts_historique=scoring.DEFAUTS_HISTORIQUE,
    )


@app.route("/evaluation/new")
@login_required
def nouvelle_evaluation():
    if "recevabilite" not in session:
        flash("Veuillez d'abord effectuer le contrôle de recevabilité du dossier.", "info")
        return redirect(url_for("index"))
    return afficher_formulaire({})


@app.route("/predict", methods=["GET", "POST"])
@login_required
def predict():
    if request.method == "GET":
        return redirect(url_for("index"))

    controle = session.get("recevabilite")
    if controle is None:
        # Couvre aussi l'actualisation de la page de résultat : pas de doublon enregistré.
        flash("Veuillez d'abord effectuer le contrôle de recevabilité du dossier.", "info")
        return redirect(url_for("index"))
    if modele_scoring is None:
        return afficher_formulaire(request.form)

    donnees, erreurs = scoring.valider_demande(request.form)
    if erreurs:
        for erreur in erreurs:
            flash(erreur, "danger")
        return afficher_formulaire(request.form)

    probabilite = modele_scoring.probabilite_defaut(donnees)
    credit_score = scoring.calculer_credit_score(probabilite)
    risque = probabilite >= modele_scoring.seuil

    evaluation = Evaluation(
        date_evaluation=datetime.now(),
        agent_id=current_user.id,
        possede_compte=controle["possede_compte"] == "oui",
        type_piece_identite=controle["type_piece_identite"],
        piece_valide=controle["piece_valide"] == "oui",
        dossier_complet=controle["dossier_complet"] == "oui",
        nom_client=donnees["nom_client"],
        age_client=donnees["age_client"],
        revenu_annuel=round(donnees["revenu_annuel"], 2),
        type_logement=donnees["type_logement"],
        anciennete_emploi=donnees["anciennete_emploi"],
        objectif_pret=donnees["objectif_pret"],
        montant_pret=round(donnees["montant_pret"], 2),
        taux_interet=round(donnees["taux_interet"], 2),
        ratio_pret_revenu=round(donnees["ratio_pret_revenu"], 4),
        grade_pret=donnees["grade_pret"],
        defaut_historique=donnees["defaut_historique"],
        anciennete_historique_credit=donnees["anciennete_historique_credit"],
        probabilite_defaut=round(probabilite, 4),
        credit_score=credit_score,
        solvabilite=scoring.calculer_solvabilite(credit_score),
        decision=scoring.DECISION_RISQUEE if risque else scoring.DECISION_FAVORABLE,
    )
    db.session.add(evaluation)
    db.session.flush()
    evaluation.rapport_pdf = f"rapport_{evaluation.evaluation_id}.pdf"
    db.session.commit()
    session.pop("recevabilite", None)
    return render_template("result.html", evaluation=evaluation)


# ---------------------------------------------------------------------------
# Historique et rapports
# ---------------------------------------------------------------------------
def requete_evaluations_autorisee():
    query = Evaluation.query
    if not current_user.is_admin:
        query = query.filter(Evaluation.agent_id == current_user.id)
    return query


def evaluation_autorisee(evaluation_id):
    evaluation = db.session.get(Evaluation, evaluation_id)
    if evaluation is None:
        abort(404)
    if not current_user.is_admin and evaluation.agent_id != current_user.id:
        abort(403)
    return evaluation


@app.route("/history")
@login_required
def history():
    search = request.args.get("search", "").strip()
    decision_filter = request.args.get("decision", "")
    solvabilite_filter = request.args.get("solvabilite", "")
    agent_filter = request.args.get("agent", type=int)

    query = requete_evaluations_autorisee()
    if search:
        term = f"%{search}%"
        query = query.filter(
            or_(
                Evaluation.nom_client.ilike(term),
                func.printf("EV-%04d", Evaluation.id).ilike(term),
            )
        )
    if decision_filter:
        query = query.filter(Evaluation.decision == decision_filter)
    if solvabilite_filter:
        query = query.filter(Evaluation.solvabilite == solvabilite_filter)
    if current_user.is_admin and agent_filter:
        query = query.filter(Evaluation.agent_id == agent_filter)

    return render_template(
        "history.html",
        evaluations=query.order_by(Evaluation.date_evaluation.desc()).all(),
        agents=User.query.order_by(User.nom_complet).all() if current_user.is_admin else [],
        decisions=[scoring.DECISION_FAVORABLE, scoring.DECISION_RISQUEE],
        niveaux=scoring.NIVEAUX_SOLVABILITE,
        search=search,
        decision_filter=decision_filter,
        solvabilite_filter=solvabilite_filter,
        agent_filter=agent_filter,
    )


@app.route("/history/reset", methods=["POST"])
@admin_required
def reset_history():
    Evaluation.query.delete()
    db.session.commit()
    flash("L'historique des évaluations a été réinitialisé.", "info")
    return redirect(url_for("history"))


@app.route("/report/<int:evaluation_id>")
@login_required
def report(evaluation_id):
    return render_template("report.html", evaluation=evaluation_autorisee(evaluation_id))


@app.route("/download_report/<int:evaluation_id>")
@login_required
def download_report(evaluation_id):
    evaluation = evaluation_autorisee(evaluation_id)
    return send_file(
        construire_pdf(evaluation),
        as_attachment=True,
        download_name=evaluation.rapport_pdf or f"rapport_{evaluation.evaluation_id}.pdf",
        mimetype="application/pdf",
    )


# ---------------------------------------------------------------------------
# Tableau de bord
# ---------------------------------------------------------------------------
@app.route("/dashboard")
@login_required
def dashboard():
    evaluations = requete_evaluations_autorisee().order_by(Evaluation.date_evaluation.desc()).all()
    total = len(evaluations)
    recommandes = sum(1 for item in evaluations if item.decision == scoring.DECISION_FAVORABLE)
    risques = total - recommandes
    score_moyen = round(sum(item.credit_score or 0 for item in evaluations) / total, 2) if total else 0
    probabilite_moyenne = (
        round(sum(item.probabilite_defaut or 0 for item in evaluations) * 100 / total, 2) if total else 0
    )

    niveaux = dict.fromkeys(scoring.NIVEAUX_SOLVABILITE, 0)
    for item in evaluations:
        niveaux[item.solvabilite if item.solvabilite in niveaux else "Moyenne"] += 1

    evaluations_par_agent = []
    if current_user.is_admin:
        evaluations_par_agent = (
            db.session.query(User.nom_complet, func.count(Evaluation.id))
            .outerjoin(Evaluation, Evaluation.agent_id == User.id)
            .filter(User.role == "agent")
            .group_by(User.id)
            .order_by(User.nom_complet)
            .all()
        )

    chart_data = {
        "decisionData": [recommandes, risques],
        "riskLabels": list(niveaux.keys()),
        "riskData": list(niveaux.values()),
        "agentLabels": [nom for nom, _ in evaluations_par_agent],
        "agentData": [nombre for _, nombre in evaluations_par_agent],
    }
    return render_template(
        "dashboard.html",
        total=total,
        nombre_agents=User.query.filter_by(role="agent", actif=True).count(),
        recommandes=recommandes,
        risques=risques,
        score_moyen=score_moyen,
        probabilite_moyenne=probabilite_moyenne,
        dernieres=evaluations[:5],
        chart_data_json=json.dumps(chart_data),
    )


# ---------------------------------------------------------------------------
# Gestion des agents (administrateur)
# ---------------------------------------------------------------------------
def erreur_compte(nom_complet, username, password, user_id=None):
    """Retourne le message d'erreur d'un compte agent, ou None s'il est valide."""
    if not nom_complet or not username:
        return "Le nom et le nom d'utilisateur sont obligatoires."
    if (password or user_id is None) and len(password) < LONGUEUR_MOT_DE_PASSE:
        return f"Le mot de passe doit contenir au moins {LONGUEUR_MOT_DE_PASSE} caractères."
    doublon = User.query.filter(func.lower(User.username) == username.lower(), User.id != (user_id or 0))
    if doublon.first():
        return "Ce nom d'utilisateur existe déjà."
    return None


def lire_formulaire_compte():
    return (
        request.form.get("nom_complet", "").strip(),
        request.form.get("username", "").strip(),
        request.form.get("password", ""),
    )


def agent_ou_404(user_id):
    user = db.session.get(User, user_id)
    if user is None or user.role != "agent":
        abort(404)
    return user


@app.route("/users", methods=["GET", "POST"])
@admin_required
def users():
    if request.method == "POST":
        nom_complet, username, password = lire_formulaire_compte()
        erreur = erreur_compte(nom_complet, username, password)
        if erreur:
            flash(erreur, "danger")
        else:
            db.session.add(User(
                nom_complet=nom_complet,
                username=username,
                password_hash=generate_password_hash(password),
                role="agent",
                actif=True,
            ))
            db.session.commit()
            flash("Agent créé avec succès.", "success")
            return redirect(url_for("users"))
    agents = User.query.filter_by(role="agent").order_by(User.nom_complet).all()
    return render_template("users.html", agents=agents, longueur=LONGUEUR_MOT_DE_PASSE)


@app.route("/users/<int:user_id>/edit", methods=["POST"])
@admin_required
def edit_user(user_id):
    user = agent_ou_404(user_id)
    nom_complet, username, password = lire_formulaire_compte()
    erreur = erreur_compte(nom_complet, username, password, user.id)
    if erreur:
        flash(erreur, "danger")
    else:
        user.nom_complet = nom_complet
        user.username = username
        if password:
            user.password_hash = generate_password_hash(password)
        db.session.commit()
        flash("Agent modifié avec succès.", "success")
    return redirect(url_for("users"))


@app.route("/users/<int:user_id>/toggle", methods=["POST"])
@admin_required
def toggle_user(user_id):
    user = agent_ou_404(user_id)
    user.actif = not user.actif
    db.session.commit()
    flash("Statut de l'agent mis à jour.", "success")
    return redirect(url_for("users"))


# ---------------------------------------------------------------------------
# Pages d'erreur
# ---------------------------------------------------------------------------
@app.errorhandler(403)
def forbidden(_error):
    return render_template(
        "erreur.html", titre="Accès refusé",
        message="Vous n'êtes pas autorisé à consulter cette ressource.",
    ), 403


@app.errorhandler(404)
def not_found(_error):
    return render_template(
        "erreur.html", titre="Page introuvable",
        message="La page ou le dossier demandé n'existe pas.",
    ), 404


with app.app_context():
    initialiser_base()


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")

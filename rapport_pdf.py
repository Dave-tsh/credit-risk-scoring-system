"""Génération du rapport d'évaluation au format PDF."""

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


BLEU_NUIT = colors.HexColor("#0B1F3A")
BLEU = colors.HexColor("#123C69")
GRIS_CLAIR = colors.HexColor("#F4F6F9")
BORDURE = colors.HexColor("#D9E2EF")


def creer_styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="ReportTitle", parent=styles["Title"], textColor=BLEU_NUIT,
        fontSize=15, leading=18, alignment=TA_CENTER, spaceAfter=5,
    ))
    styles.add(ParagraphStyle(
        name="SectionTitle", parent=styles["Heading2"], textColor=BLEU,
        fontSize=11, leading=14, spaceBefore=10, spaceAfter=5,
    ))
    styles.add(ParagraphStyle(
        name="BodyAcademic", parent=styles["BodyText"], fontSize=8.5, leading=11,
    ))
    return styles


def creer_tableau(lignes, style_texte):
    contenu = [
        [
            libelle_gauche, Paragraph(escape(str(valeur_gauche)), style_texte),
            libelle_droite, Paragraph(escape(str(valeur_droite)), style_texte),
        ]
        for libelle_gauche, valeur_gauche, libelle_droite, valeur_droite in lignes
    ]
    tableau = Table(contenu, colWidths=[3.7 * cm, 5.6 * cm, 3.7 * cm, 5.6 * cm])
    tableau.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), BLEU_NUIT),
        ("BACKGROUND", (2, 0), (2, -1), BLEU_NUIT),
        ("TEXTCOLOR", (0, 0), (0, -1), colors.white),
        ("TEXTCOLOR", (2, 0), (2, -1), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, BORDURE),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]))
    return tableau


def construire_pdf(evaluation):
    tampon = BytesIO()
    document = SimpleDocTemplate(
        tampon, pagesize=A4,
        rightMargin=1.2 * cm, leftMargin=1.2 * cm, topMargin=1.0 * cm, bottomMargin=1.0 * cm,
        title=f"Rapport {evaluation.evaluation_id}", author="DIO BANK",
    )
    styles = creer_styles()
    texte = styles["BodyAcademic"]

    entete = Table([[
        Paragraph("<b>DIO BANK</b><br/>Système intelligent d'aide à la décision", texte),
        Paragraph("<b>Rapport généré automatiquement</b><br/>Confidentiel - Usage interne", texte),
    ]], colWidths=[9.3 * cm, 9.3 * cm])
    entete.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), GRIS_CLAIR),
        ("BOX", (0, 0), (-1, -1), 0.75, BLEU_NUIT),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))

    document.build([
        entete,
        Spacer(1, 0.3 * cm),
        Paragraph("Rapport d'évaluation du risque de crédit", styles["ReportTitle"]),
        Paragraph(
            f"Dossier {evaluation.evaluation_id} réalisé par {escape(evaluation.evalue_par)}.", texte
        ),
        Paragraph("1. Informations du client et du prêt", styles["SectionTitle"]),
        creer_tableau([
            ["ID évaluation", evaluation.evaluation_id, "Date", evaluation.date],
            ["Client", evaluation.nom_client, "Agent", evaluation.evalue_par],
            ["Recevabilité", evaluation.recevabilite_libelle,
             "Pièce d'identité", evaluation.type_piece_identite or "Non renseignée"],
            ["Âge", f"{evaluation.age_client} ans", "Revenu annuel", f"{evaluation.revenu_annuel} USD"],
            ["Logement", evaluation.logement_libelle,
             "Ancienneté emploi", f"{evaluation.anciennete_emploi} ans"],
            ["Objectif du prêt", evaluation.objectif_libelle,
             "Montant demandé", f"{evaluation.montant_pret} USD"],
            ["Taux d'intérêt", f"{evaluation.taux_interet} %",
             "Ratio prêt / revenu", f"{evaluation.ratio_pret_revenu * 100:.2f} %"],
        ], texte),
        Paragraph("2. Résultat de l'évaluation", styles["SectionTitle"]),
        creer_tableau([
            ["Probabilité de défaut", f"{evaluation.risk_probability:.2f} %",
             "Credit Score", f"{evaluation.credit_score} / 1000"],
            ["Solvabilité", evaluation.solvabilite, "Décision", evaluation.decision],
        ], texte),
        Paragraph("3. Recommandation bancaire", styles["SectionTitle"]),
        Paragraph(f"<b>{evaluation.recommandation}</b>", texte),
        Paragraph("4. Interprétation", styles["SectionTitle"]),
        Paragraph(evaluation.interpretation, texte),
        Spacer(1, 0.4 * cm),
        Paragraph(
            "Ce rapport complète l'analyse humaine et la vérification documentaire exigée par la banque.",
            styles["Italic"],
        ),
    ])
    tampon.seek(0)
    return tampon

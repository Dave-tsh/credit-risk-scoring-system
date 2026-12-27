# credit-risk-scoring-system
Credit risk scoring app with Random Forest (ROC-AUC ~93%), built with Python and Flask

## Overview
A credit scoring web app for bank agents: it estimates a client's
probability of default, converts it into a credit score (0-1000),
recommends a decision, and generates a PDF report. Built with
Python, Flask and scikit-learn.

## Model
Four models were compared on the same train/test split:
Logistic Regression, Decision Tree, Random Forest and XGBoost.
The Random Forest was selected.

| Metric | Random Forest |
|---|---|
| Accuracy | 92.67 % |
| Precision | 91.04 % |
| Recall | 73.77 % (decision threshold 40 %) |
| F1-score | 81.50 % |
| ROC-AUC | ~93.1 % |

## Limitations
- Trained on a public Kaggle dataset, not on real bank data.
- Recall (73.77 %) means about a quarter of defaulters are missed
  at this threshold; a lower threshold would trade precision
  for recall.
- Decision support only: final decisions require human review.

## Screenshots
The interface is in French. All clients shown are fictitious.

**Login**
![Login](screenshots/login.jpg)

**Dashboard**
![Dashboard](screenshots/dashboard.jpg)

**1. Eligibility check**
![Eligibility check](screenshots/eligibility.jpg)

**2. Credit evaluation form**
![Evaluation form](screenshots/evaluation.jpg)

**3. Result and recommendation**
![Result](screenshots/result.jpg)

**Evaluation history**
![History](screenshots/history.jpg)

## Data
This project uses the public "credit_risk_dataset" from Kaggle
(author: omarc4gk): https://www.kaggle.com/datasets/omarc4gk/credit-risk-dataset

The raw data and the trained model are not included in this repository.
**You must train the model before using the app:**
1. Download the CSV from the Kaggle page above (check the license there).
2. Place it in the `Datasets/` folder as `Datasets/credit_risk_dataset.csv`.
3. Run `entrainement.ipynb`. It compares the models and saves the final one to
   `models/modele_final_comparaison.pkl`, which the app needs.

## Installation
```
pip install -r requirements.txt
pip install notebook xgboost matplotlib seaborn
```
The second line is needed to run the training notebook.

## Run the app
Train the model first (see Data), then:
```
python app.py
```
Open http://127.0.0.1:5000. The database is created on first launch with a demo
administrator account, whose default credentials are defined in `app.py`.
For anything other than a local demo, set the `SECRET_KEY` and
`INITIAL_ADMIN_PASSWORD` environment variables before the first launch.

## Tests
With the trained model in place:
```
python -m unittest discover tests
```

## License
Released under the MIT License (see `LICENSE`). The Kaggle dataset is not covered
and keeps its own license.

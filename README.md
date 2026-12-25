# credit-risk-scoring-system
Credit risk scoring app with Random Forest (ROC-AUC ~93%), built with Python and Flask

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

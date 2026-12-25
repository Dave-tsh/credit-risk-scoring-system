# credit-risk-scoring-system
Credit risk scoring app with Random Forest (ROC-AUC ~93%), built with Python and Flask

## Data
This project uses the public "credit_risk_dataset" from Kaggle
(author: omarc4gk): https://www.kaggle.com/datasets/omarc4gk/credit-risk-dataset

The raw data and the trained model are not included in this repository. To reproduce the results:
1. Download the CSV from the Kaggle page above (check the license there).
2. Place it in the `Datasets/` folder as `Datasets/credit_risk_dataset.csv`.
3. Run `entrainement.ipynb`. It compares the models and saves the final one to
   `models/modele_final_comparaison.pkl`, which the app needs.

## Installation
```
pip install -r requirements.txt
pip install notebook xgboost matplotlib seaborn
```
The second line is only needed to run the notebook.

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

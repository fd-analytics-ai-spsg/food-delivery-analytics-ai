"""Score every review with our NLP model (pipeline step 4).


Usage: python src/ai/score_reviews.py
Safe to run again: the predictions table is replaced each time.
"""
import joblib
from google.cloud import bigquery, storage


PROJECT = "fd-analytics-ai-spsg26"
LOCATION = "asia-south1"
BUCKET = "fd-analytics-ai-spsg-data"                          # our bucket name
MODEL_FILE = "models/nlp_model.joblib"     # saved by the notebook (4.4)
MODEL_NAME = "tfidf_logreg_v1"             # same name as in the notebook
TABLE = f"{PROJECT}.fd_ai.nlp_predictions"




def main():
    # 1) Download the trained model from the bucket
    blob = storage.Client(project=PROJECT).bucket(BUCKET).blob(MODEL_FILE)
    blob.download_to_filename("/tmp/nlp_model.joblib")
    model = joblib.load("/tmp/nlp_model.joblib")


    # 2) Read the reviews
    bq = bigquery.Client(project=PROJECT, location=LOCATION)
    df = bq.query(f"""
        SELECT review_id, review_text
        FROM `{PROJECT}.fd_staging.stg_reviews`
        WHERE review_text IS NOT NULL
    """).to_dataframe()


    # 3) Predict once per distinct text, then copy the label to every review
    texts = df.review_text.unique()
    label_for = dict(zip(texts, model.predict(texts)))
    out = df[["review_id"]].assign(
        predicted_label=df.review_text.map(label_for),
        model_name=MODEL_NAME,
    )


    # 4) Replace the predictions table
    bq.load_table_from_dataframe(
        out, TABLE,
        job_config=bigquery.LoadJobConfig(write_disposition="WRITE_TRUNCATE"),
    ).result()
    print(f"saved {len(out):,} predictions ({len(texts)} distinct texts)")




if __name__ == "__main__":
    main()

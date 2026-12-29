"""Compare our NLP model with Gemini on the 294 hand-labelled review texts.

Implementation Plan step 4.5. Repeats the notebook's 4-fold cross-validation
(same model, same folds), then scores both models against fd_ai.hand_labels.
Usage: python src/ai/compare_models.py  (needs BigQuery access; scikit-learn 1.6.1)
"""
from google.cloud import bigquery
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.metrics import accuracy_score, f1_score, confusion_matrix

PROJECT = "fd-analytics-ai-spsg26"
LABELS = ["negative", "neutral", "positive"]


def main():
    bq = bigquery.Client(project=PROJECT, location="asia-south1")

    # The 294 distinct sentences, in the same order as the notebook (sorted by text)
    texts = bq.query(f"""
        SELECT review_text, ANY_VALUE(rating_label) AS rating_label
        FROM `{PROJECT}.fd_staging.stg_reviews`
        WHERE review_text IS NOT NULL
        GROUP BY review_text
    """).to_dataframe().sort_values("review_text").reset_index(drop=True)
    print(len(texts), "distinct sentences")

    # Same model and the same 4 cross-validation rounds as the notebook
    folds = StratifiedKFold(n_splits=4, shuffle=True, random_state=42)
    model = make_pipeline(TfidfVectorizer(ngram_range=(1, 2), min_df=2),
                          LogisticRegression(max_iter=1000, class_weight="balanced"))
    texts["cv_pred"] = cross_val_predict(model, texts.review_text, texts.rating_label, cv=folds)
    print("Check against the notebook (rating labels): accuracy",
          round(accuracy_score(texts.rating_label, texts.cv_pred), 3), "macro-F1",
          round(f1_score(texts.rating_label, texts.cv_pred, average="macro"), 3))

    # Both models against the 294 hand labels
    hand = bq.query(f"""
        SELECT TRIM(comment) AS review_text, LOWER(TRIM(sentiment)) AS truth
        FROM `{PROJECT}.fd_ai.hand_labels` WHERE sentiment IS NOT NULL
    """).to_dataframe()
    gemini = bq.query(f"""
        SELECT review_text, LOWER(sentiment) AS gemini FROM `{PROJECT}.fd_ai.review_text_tags`
    """).to_dataframe()
    eval_df = hand.merge(gemini, on="review_text", how="left")
    eval_df["ours"] = eval_df.review_text.map(dict(zip(texts.review_text, texts.cv_pred)))
    print(len(eval_df), "hand-labelled texts;", eval_df.gemini.notna().sum(), "matched Gemini;",
          eval_df.ours.notna().sum(), "matched our model")

    for name in ["gemini", "ours"]:
        ok = eval_df[name].notna()
        print(f"\n{name}: accuracy {accuracy_score(eval_df.truth[ok], eval_df[name][ok]):.3f}, "
              f"macro-F1 {f1_score(eval_df.truth[ok], eval_df[name][ok], average='macro'):.3f}")
        print("confusion matrix (rows = hand label, columns = prediction):", LABELS)
        print(confusion_matrix(eval_df.truth[ok], eval_df[name][ok], labels=LABELS))


if __name__ == "__main__":
    main()

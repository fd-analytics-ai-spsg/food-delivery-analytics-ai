# Our NLP model vs. Gemini on the 294 hand labels

Implementation Plan step 4.5. The NLP notebook (`notebooks/TalentSprint_Capstone_NLP_Model.ipynb`) scores our model with 4-fold cross-validation against the star-rating labels. `src/ai/compare_models.py` repeats exactly the same cross-validation (same model, same folds), then scores both models against our 294 hand labels (`fd_ai.hand_labels`), using Gemini's tags from `fd_ai.review_text_tags`.

**To rerun:** `python src/ai/compare_models.py` (needs BigQuery access and scikit-learn 1.6.1, the version the notebook used). The first check line must match the notebook: accuracy 0.993, macro-F1 0.887.

## Results

| Measure | Gemini (gemini-3.8-flash) | TF-IDF + logistic regression |
|---|---|---|
| Accuracy on the 294 hand labels | 99.7% (293 of 294) | 99.0% (291 of 294) |
| Macro-F1 on the 294 hand labels | 99.8% | 88.4% |
| Neutral texts right (of 4) | 4 | 2 |

The difference is the 4 neutral texts: Gemini got all 4, our model 2. Each model also called one text positive that our labellers marked negative.

## Output of the run (Dec 29, 2026)

```text
294 distinct sentences
Check against the notebook (rating labels): accuracy 0.993 macro-F1 0.887
294 hand-labelled texts; 294 matched Gemini; 294 matched our model

gemini: accuracy 0.997, macro-F1 0.998
confusion matrix (rows = hand label, columns = prediction): ['negative', 'neutral', 'positive']
[[145   0   1]
 [  0   4   0]
 [  0   0 144]]

ours: accuracy 0.990, macro-F1 0.884
confusion matrix (rows = hand label, columns = prediction): ['negative', 'neutral', 'positive']
[[145   0   1]
 [  1   2   1]
 [  0   0 144]]
```

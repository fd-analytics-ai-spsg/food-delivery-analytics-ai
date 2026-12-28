# Review classification: baseline evaluation results

## Method

The original team Gemini prompt was applied to 294 distinct cleaned review texts, in 12 batches of up to 25. Predictions were joined back to the 300,000 original review IDs. The evaluation compared one prediction per unique text against the manually labelled workbook using an exact text join. Each unique text was weighted equally. The model was gemini-3.8-flash.

## Baseline results

| Task | Evaluated unique texts | Correct | Accuracy | Macro precision | Macro recall | Macro F1 |
|---|---:|---:|---:|---:|---:|---:|
| Sentiment | 294 | 293 | 99.66% | 99.77% | 99.77% | 99.77% |
| Topic | 294 | 128 | 43.54% | 42.33% | 40.86% | 40.75% |

Macro F1 averages the F1 scores of the three sentiment classes or six topic classes, without weighting by class frequency.

## Topic error analysis and limitations

There were 166 topic disagreements. Topic accuracy for 30 single-sentence texts was 83.33% (25 correct), compared with 39.02% (103 correct of 264) for two-sentence texts. The 264 two-sentence texts form 132 pairs with the same sentences in reverse order; 75 pairs have different manual topic labels. This shows a need for a clearer primary-topic selection rule when several topics are present, and a review of potentially ambiguous annotations. It does not imply all disagreements are model failures or all manual labels are wrong.

The existing original classification prompt was the baseline. A revised prompt with detailed definitions, courier/service boundaries, and a tie-break for equally emphasized topics was explored following error analysis. The contributor reported that accuracy did not improve; exact revised metrics are not recorded here. The baseline was retained as the intended final version. The revised prompt is a development experiment, not an independent test of unseen reviews.

Topic scores should not be presented as reliable individual predictions without qualification. A future evaluation should use standardized annotation guidance, independently reviewed labels, or a multi-label topic taxonomy, plus an unseen test set when available. No ground-truth labels were adjusted to match model output.

The project does not commit the raw reviews, hand-labelled workbook, individual misclassification records or credentials. Those are retained locally or in the authorized BigQuery project.

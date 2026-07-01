# Patient Analysis Engine: Modified Prediction Methodology

This report describes the methodology used for patient-specific explanation and modified prediction in the PREPARE Patient Analysis Engine. It focuses on the analytical process rather than software integration details.

## Objective

The Patient Analysis Engine supports patient-level what-if analysis for trained Patient-Level Prediction (PLP) models. For a selected patient, it identifies the covariates that contribute most to that patient's prediction and estimates how the prediction changes when selected covariate values are hypothetically modified.

The method is designed for individual patient analysis. It does not produce global feature importance and it does not compare covariates across the full training population. A covariate can be ranked only when it is present for the selected patient and has a non-zero coefficient in the trained model.

## Required Analytical Inputs

The methodology uses the following inputs:

- A trained PLP model, including its coefficient table and preprocessing metadata.
- The patient-specific PLP feature data, including the patient's population row and covariate values.
- The number of top covariates to include in the patient-level explanation.
- Optional hypothetical replacement values for selected patient covariates.

The trained model remains fixed throughout the process. No model refitting or recalibration is performed during patient analysis.

## Core Definitions

| Term | Meaning |
|------|---------|
| Prediction score | The model's predicted probability or likelihood for the selected patient. |
| Covariate | A model input feature, such as a diagnosis, measurement, treatment, or derived clinical variable. |
| Original covariate value | The value observed for the selected patient in the extracted PLP feature data. |
| Model coefficient | The coefficient assigned to the covariate by the trained PLP model. |
| Model-scale covariate value | The patient covariate value after applying the same normalization scale used by the PLP model during scoring. |
| Contribution | The patient-specific linear contribution of a covariate before the final probability transformation. |
| Modified prediction | The prediction obtained after replacing selected patient covariate values and re-running the fixed model. |
| Score delta | The modified prediction score minus the original prediction score. |

## Baseline Prediction

The first step is to establish the patient's unmodified prediction. The trained PLP model is applied to the patient's original PLP feature data and population row. This produces the baseline prediction score for the patient.

This baseline is the reference point for both the contribution analysis and the later what-if comparison.

## Patient-Specific Contribution Analysis

The contribution analysis estimates which observed covariates matter most for this patient's prediction.

The method is:

1. Load the patient's covariate values from the patient-specific PLP feature data.
2. Load the trained model coefficients from the PLP model output.
3. Exclude coefficients equal to zero, because they cannot affect the model score.
4. Keep only covariates that are both present for the patient and used by the model.
5. Apply the PLP normalization factor for each covariate when available.
6. Calculate each covariate's patient-specific contribution.
7. Rank covariates by the absolute size of their contribution.

PLP may normalize numeric covariates before applying the model coefficient. In practice, this means that a raw patient value can be divided by a stored maximum value from the model preprocessing step. This puts the value on the same scale that the model used during training and scoring.

This normalization affects the contribution calculation directly: the coefficient is multiplied by the normalized model-scale value, not always by the raw patient value. For example, a raw value of `180` with a `max_value` of `200` becomes a model-scale value of `0.9`; the contribution is then calculated using `0.9`.

For each covariate `i`, the model-scale value is calculated as:

```text
model_value_i = original_value_i / max_value_i
```

If no valid `max_value_i` exists, the raw original value is used:

```text
model_value_i = original_value_i
```

The signed contribution is:

```text
signed_contribution_i = model_value_i * coefficient_i
```

The ranking value is:

```text
absolute_contribution_i = abs(signed_contribution_i)
```

Ranking by `absolute_contribution_i` is important because coefficient size alone is not sufficient. A large coefficient may have little effect for a patient when that patient's covariate value is zero or very small. Conversely, a moderate coefficient can be influential when the patient value is large on the model scale.

The signed contribution can indicate direction on the model's linear predictor:

- A positive contribution pushes the prediction upward.
- A negative contribution pushes the prediction downward.

The absolute contribution is used only for ranking magnitude.

## Modified Prediction Analysis

The modified prediction analysis estimates the effect of hypothetical changes to selected patient covariates.

The method is:

1. Compute the original prediction using the unmodified patient feature data.
2. Replace the selected covariate values for the same patient with the hypothetical values.
3. Keep all other patient covariates unchanged.
4. Re-run the same trained PLP model on the modified patient feature data.
5. Compare the modified prediction score with the original prediction score.

The score change is calculated as:

```text
score_delta = modified_score - original_score
```

Interpretation:

- `score_delta > 0`: the hypothetical changes increased the predicted probability or likelihood.
- `score_delta < 0`: the hypothetical changes decreased the predicted probability or likelihood.
- `score_delta = 0`: the hypothetical changes did not change the model prediction.

Only existing patient covariate rows are modified. The method does not create new covariates for the patient, because inserting a missing covariate may require additional feature engineering, temporal logic, or clinical assumptions that are outside the observed PLP feature extract.

## Threshold-Based Interpretation

The new prediction score is then normalized and translated into one of the 5 distinct risk/likelihood classes created for PREPARE platform purposes.

Small delta changes may not lead to a change in the risk/likelihood class, because each class covers a specific range of prediction scores.

## Methodological Boundaries

This analysis should be interpreted as model sensitivity for one patient, not as a causal estimate. A change in prediction after modifying covariates means that the trained model responds to those changed values; it does not prove that changing the underlying clinical factor would cause the outcome risk to change in the same way.

Important boundaries:

- The trained model is not refitted.
- The analysis is performed for one patient at a time.
- The contribution ranking is patient-specific, not global.
- Covariates with zero model coefficients are excluded.
- Covariates absent from the patient feature data are not inserted.
- Hypothetical values should be clinically plausible and consistent with the way the PLP features were originally constructed.
- The reported change depends on the model specification, preprocessing, and available patient features.
- Some highly ranked covariates may not be clinically adjustable, such as age group or sex.

## Translation to UI

This methodology will be exposed to clinicians through the PREPARE Platform UI. After reviewing prediction scores in patient stratification, the user can select one model and proceed to the Patient Analysis Engine.

As illustrated in the mockup below, the UI should present the selected model context, including TAR, target cohort, and outcome cohort, together with the top-k patient-specific covariates. For each covariate, the table should show its name, identifier, original value, and the original prediction score from patient stratification.

After understanding what each covariate represents and which feature it refers to, clinicians can enter new numerical values for selected covariates when the change is clinically meaningful and plausible. They can then click "Generate Modified Prediction Score" to compute the modified score and compare it with the original prediction.


![alt text](image.png)

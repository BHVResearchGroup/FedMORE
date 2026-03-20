# ================================
# WHAT-IF ANALYSIS FOR OHDSI PLP (Single Patient)
# Goal: compare original prediction vs prediction after zeroing selected
# high-impact covariates for one patient.
# ================================

library(PatientLevelPrediction)
library(FeatureExtraction)
library(dplyr)

# -------------------------------
# CONFIGURATION: INPUT PATHS
# Set model and data locations produced by your PLP pipeline.
# -------------------------------
model_path      <- "Model/my_results/Analysis_1/plpResult/model"
features_path   <- "features/plpData"  # parent folder of plpData
population_path <- "features/patient.rds"

# -------------------------------
# 1) LOAD TRAINED PLP MODEL
# Load the saved PLP model used for scoring.
# -------------------------------
model <- loadPlpModel(model_path)
model$settings$modelSettings$param$priorParams$variance

# -------------------------------
# 2) LOAD BASE DATA OBJECTS
# Load baseline plpData and prediction population.
# -------------------------------
plpData_original <- loadPlpData(features_path)

population <- readRDS(population_path)

# -------------------------------
# 3) DEFINE TARGET PATIENT + BASELINE PREDICTION
# Pick one patient and compute the unmodified prediction first.
# -------------------------------
patient_id <- population$rowId[1]

# Score baseline BEFORE any covariate edits
pred_original <- predictPlp(
  plpModel = model,
  plpData = plpData_original,
  population = population
)

# IMPORTANT: load a second independent plpData object.
# Andromeda-backed objects are not safely duplicated with simple assignment.
plpData_modified <- loadPlpData(features_path)
covariates <- plpData_modified$covariateData$covariates

patient_covs <- covariates %>%
  filter(rowId == patient_id)

# -------------------------------
# 4) IDENTIFY MOST INFLUENTIAL COVARIATES FOR THIS PATIENT
# Keep only patient covariates with non-zero model weights and rank by
# absolute contribution: |covariateValue * weight|.
# -------------------------------
patient_covs_df <- patient_covs %>% collect()

# Extract model coefficients in a robust way (works for common PLP object shapes)
coef_source <- model$coefficients
if (is.null(coef_source) && !is.null(model$model$coefficients)) {
  coef_source <- model$model$coefficients
}

coef_df <- as.data.frame(coef_source)
if (ncol(coef_df) == 1) {
  names(coef_df) <- "weight"
  coef_df$covariateId <- rownames(coef_df)
} else if (ncol(coef_df) >= 2) {
  names(coef_df)[1:2] <- c("covariateId", "weight")
} else {
  stop("Could not parse model coefficients from plpModel object.")
}

coef_df <- coef_df %>%
  mutate(
    covariateId = as.numeric(as.character(covariateId)),
    weight = as.numeric(weight)
  ) %>%
  filter(!is.na(covariateId), !is.na(weight), covariateId != 0, weight != 0)

cat("Non-zero model coefficients:", nrow(coef_df), "\n")

# Keep only patient covariates that the model actually uses.
patient_weighted_covs <- patient_covs_df %>%
  inner_join(coef_df, by = "covariateId") %>%
  mutate(absContribution = abs(covariateValue * weight))

cat("Patient covariates with non-zero model weights:", nrow(patient_weighted_covs), "\n")

if (nrow(patient_weighted_covs) == 0) {
  stop("No overlap between patient covariates and non-zero model coefficients. Prediction cannot change.")
}

# Select top covariates by absolute contribution to linear predictor.
top_covs <- patient_weighted_covs %>%
  arrange(desc(absContribution)) %>%
  slice_head(n = 10) %>%
  pull(covariateId)

cat("Top covariates for patient:\n")
print(top_covs)

# Look up human-readable names/metadata for selected covariates.
covariate_ref_df <- plpData_modified$covariateData$covariateRef %>%
  filter(covariateId %in% top_covs) %>%
  collect()

top_covs_named <- patient_weighted_covs %>%
  filter(covariateId %in% top_covs) %>%
  left_join(covariate_ref_df, by = "covariateId") %>%
  arrange(desc(absContribution))

cat("Top covariates with names/metadata:\n")
print_cols <- intersect(
  c("covariateId", "covariateName", "analysisId", "conceptId", "covariateValue", "weight", "absContribution"),
  names(top_covs_named)
)
# These are the covariates that will be modified in the what-if scenario
print(top_covs_named[, print_cols, drop = FALSE])

# lp_removed <- patient_weighted_covs %>%
#   filter(covariateId %in% top_covs) %>%
#   summarise(lpShift = sum(covariateValue * weight)) %>%
#   pull(lpShift)

# cat("Estimated linear predictor shift from zeroing top covariates:", lp_removed, "\n")


# -------------------------------
# 5) APPLY WHAT-IF EDIT TO COVARIATES
# Simulate intervention by setting selected covariate values to zero.
# -------------------------------
covariates_modified <- covariates %>%
  mutate(
    covariateValue = ifelse(
      rowId == patient_id & covariateId %in% top_covs,
      covariateValue * 0,  # simulate turning off these features
      covariateValue
    )
  )

# Inject back
plpData_modified$covariateData$covariates <- covariates_modified

# # Quick sanity check that we really changed rows for this patient
# n_changed <- covariates_modified %>%
#   filter(rowId == patient_id & covariateId %in% top_covs & covariateValue == 0) %>%
#   tally() %>%
#   collect() %>%
#   pull(n)

# cat("Changed covariate rows for selected patient:", n_changed, "\n")

# -------------------------------
# 6) SCORE MODIFIED DATA
# Recompute predictions after covariate edits.
# -------------------------------
pred_modified <- predictPlp(
  plpModel = model,
  plpData = plpData_modified,
  population = population
)

# -------------------------------
# 7) COMPARE ORIGINAL VS MODIFIED SCORES
# Positive delta means risk increased after zeroing selected covariates.
# -------------------------------
comparison <- pred_original %>%
  inner_join(pred_modified, by = "rowId", suffix = c("_orig", "_mod")) %>%
  mutate(delta = value_mod - value_orig)

# -------------------------------
# 8) SAVE + PRINT SUMMARY OUTPUT
# Export full comparison table and show top absolute changes.
# -------------------------------
write.csv(comparison, "prediction_comparison.csv", row.names = FALSE)

cat("Saved: prediction_comparison.csv\n")

# Explicit check for selected patient
cat("Patient-level comparison for rowId", patient_id, ":\n")
print(comparison %>% filter(rowId == patient_id))
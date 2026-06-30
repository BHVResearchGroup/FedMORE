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
model_path      <- "~/AUTH_submission158/my_results/Analysis_1/plpResult/model"
features_path   <- "~/features/plpData"  # folder containing metaData.rds, covariates, etc.
population_path <- "~/features/patient.rds"

# -------------------------------
# 1) LOAD TRAINED PLP MODEL
# Load the saved PLP model used for scoring.
# -------------------------------
model <- loadPlpModel(model_path)
model$modelDesign$modelSettings$param$priorParams$variance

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
patient_id <- population$rowId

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
  filter(rowId %in% patient_id)

# -------------------------------
# 4) IDENTIFY MOST INFLUENTIAL COVARIATES FOR THIS PATIENT
# Keep only patient covariates with non-zero model weights and rank by
# absolute contribution on the scale used by the model.
# -------------------------------
patient_covs_df <- patient_covs %>% collect()
cat("Patient covariates found:", nrow(patient_covs_df), "\n")

read_model_coefficients <- function(plpModelPath) {
  importance_file <- file.path(path.expand(plpModelPath), "covariateImportance.csv")
  
  if (!file.exists(importance_file)) {
    stop("Could not find covariateImportance.csv at: ", importance_file)
  }
  
  cat("Reading model coefficients from:", normalizePath(importance_file), "\n")
  coef_df <- read.csv(importance_file, stringsAsFactors = FALSE)
  if (!all(c("covariateId", "covariateValue") %in% names(coef_df))) {
    stop("covariateImportance.csv does not contain covariateId and covariateValue columns.")
  }
  
  raw_non_zero <- sum(!is.na(coef_df$covariateValue) & as.numeric(coef_df$covariateValue) != 0)
  cat("Non-zero rows in covariateImportance.csv:", raw_non_zero, "\n")
  
  coef_df %>%
    transmute(
      covariateId = suppressWarnings(as.numeric(as.character(covariateId))),
      weight = suppressWarnings(as.numeric(as.character(covariateValue)))
    ) %>%
    filter(!is.na(covariateId), !is.na(weight), covariateId != 0, weight != 0)
}

get_norm_factors <- function(plpModel) {
  norm_factors <- plpModel$preprocessing$tidyCovariates$normFactors
  
  if (is.null(norm_factors)) {
    stop("Could not find plpModel$preprocessing$tidyCovariates$normFactors.")
  }
  
  norm_factors <- as.data.frame(norm_factors, stringsAsFactors = FALSE)
  if (!all(c("covariateId", "maxValue") %in% names(norm_factors))) {
    stop("normFactors does not contain covariateId and maxValue columns.")
  }
  
  norm_factors %>%
    transmute(
      covariateId = as.numeric(as.character(covariateId)),
      maxValue = as.numeric(as.character(maxValue))
    ) %>%
    filter(!is.na(covariateId), !is.na(maxValue))
}

coef_df <- read_model_coefficients(model_path)
cat("Non-zero model coefficients:", nrow(coef_df), "\n")

norm_factors <- get_norm_factors(model)
cat("Normalization factors found:", nrow(norm_factors), "\n")

# Keep only patient covariates that the model actually uses, then estimate each
# covariate's patient-specific contribution on the same normalized scale used
# during model training. Binary covariates usually have maxValue = 1, while
# numeric covariates are divided by their saved maxValue before multiplying by
# the model coefficient.
patient_weighted_covs <- patient_covs_df %>%
  inner_join(coef_df, by = "covariateId") %>%
  left_join(norm_factors, by = "covariateId") %>%
  mutate(
    modelCovariateValue = ifelse(
      !is.na(maxValue) & maxValue > 0,
      covariateValue / maxValue,
      covariateValue
    ),
    absContribution = abs(modelCovariateValue * weight)
  )

cat("Patient covariates with non-zero model weights:", nrow(patient_weighted_covs), "\n")

if (nrow(patient_weighted_covs) == 0) {
  cat("First patient covariate IDs:\n")
  print(head(patient_covs_df$covariateId, 20))
  cat("First non-zero model covariate IDs:\n")
  print(head(coef_df$covariateId, 20))
  stop("No overlap between patient covariates and non-zero model coefficients. Prediction cannot change.")
}

# Select top covariates by absolute contribution to linear predictor.
top_covs <- patient_weighted_covs %>%
  arrange(desc(absContribution)) %>%
  slice_head(n = 20) %>%
  pull(covariateId)

cat("Top covariates for patient:\n")
print(top_covs)


# Get the covariate values for the top covariates
top_cov_values <- patient_covs_df %>%
  filter(covariateId %in% top_covs) %>%
  select(rowId, covariateId, covariateValue)

cat("Covariate values for top covariates:\n")
print(top_cov_values)
# 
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
  c(
    "covariateId", "covariateName", "analysisId", "conceptId",
    "covariateValue", "maxValue", "modelCovariateValue", "weight",
    "absContribution"
  ),
  names(top_covs_named)
)
# These are the covariates that will be modified in the what-if scenario
print(top_covs_named[, print_cols, drop = FALSE])


# -------------------------------
# 5) APPLY WHAT-IF EDIT TO COVARIATES
# Simulate intervention by setting selected covariate values to zero.
# -------------------------------
covariates_modified <- covariates %>%
  mutate(
    covariateValue = ifelse(
      rowId %in% patient_id & covariateId %in% top_covs,
      covariateValue * 0,  # simulate turning off these features
      covariateValue
    )
  )

# Inject back
plpData_modified$covariateData$covariates <- covariates_modified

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
print(comparison %>% filter(rowId %in% patient_id))

suppressPackageStartupMessages({
  library(PatientLevelPrediction)
  library(FeatureExtraction)
  library(dplyr)
  library(jsonlite)
})

args <- commandArgs(trailingOnly = TRUE)
if (length(args) < 3) {
  stop("Usage: get_top_covariates.R <working_dir> <model_path> <top_k>")
}

working_dir <- args[[1]]
model_path <- args[[2]]
top_k <- suppressWarnings(as.integer(args[[3]]))
if (is.na(top_k) || top_k < 1) {
  top_k <- 10
}

setwd(working_dir)
features_path <- "features/plpData"
population_path <- "features/patient.rds"
result_json_path <- "top_covariates.json"

write_error <- function(message) {
  jsonlite::write_json(
    list(error = message),
    result_json_path,
    pretty = TRUE,
    auto_unbox = TRUE,
    na = "null"
  )
}

read_model_coefficients <- function(plpModelPath) {
  importance_file <- file.path(plpModelPath, "covariateImportance.csv")
  if (!file.exists(importance_file)) {
    stop("Could not find covariateImportance.csv at: ", importance_file)
  }

  coef_df <- read.csv(importance_file, stringsAsFactors = FALSE)
  if (!all(c("covariateId", "covariateValue") %in% names(coef_df))) {
    stop("covariateImportance.csv does not contain covariateId and covariateValue columns.")
  }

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

format_covariate_id <- function(covariate_id) {
  format(covariate_id, scientific = FALSE, trim = TRUE)
}

tryCatch({
  model <- loadPlpModel(model_path)
  plpData <- loadPlpData(features_path)
  population <- readRDS(population_path)

  if (nrow(population) == 0) {
    jsonlite::write_json(
      list(
        covariates = list(),
        message = "Patient is not in the target cohort"
      ),
      result_json_path,
      pretty = TRUE,
      auto_unbox = TRUE,
      na = "null"
    )
    quit(status = 0)
  }

  patient_id <- population$rowId
  patient_covs_df <- plpData$covariateData$covariates %>%
    filter(rowId %in% patient_id) %>%
    collect()

  coef_df <- read_model_coefficients(model_path)
  norm_factors <- get_norm_factors(model)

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

  if (nrow(patient_weighted_covs) == 0) {
    jsonlite::write_json(
      list(
        subjectId = population$subjectId[[1]],
        rowId = population$rowId[[1]],
        requestedK = top_k,
        returnedK = 0,
        covariates = list(),
        message = "No overlap between patient covariates and non-zero model coefficients"
      ),
      result_json_path,
      pretty = TRUE,
      auto_unbox = TRUE,
      na = "null"
    )
    quit(status = 0)
  }

  top_covs <- patient_weighted_covs %>%
    arrange(desc(absContribution)) %>%
    slice_head(n = top_k) %>%
    pull(covariateId)

  covariate_ref_df <- plpData$covariateData$covariateRef %>%
    filter(covariateId %in% top_covs) %>%
    collect()

  top_covs_named <- patient_weighted_covs %>%
    filter(covariateId %in% top_covs) %>%
    left_join(covariate_ref_df, by = "covariateId") %>%
    arrange(desc(absContribution)) %>%
    transmute(
      covariateId = format_covariate_id(covariateId),
      covariateName = covariateName,
      originalCovariateValue = covariateValue,
      modelCoefficient = weight,
      maxValue = maxValue,
      modelCovariateValue = modelCovariateValue,
      absContribution = absContribution,
      analysisId = analysisId,
      conceptId = conceptId
    )

  jsonlite::write_json(
    list(
      subjectId = population$subjectId[[1]],
      rowId = population$rowId[[1]],
      requestedK = top_k,
      returnedK = nrow(top_covs_named),
      covariates = top_covs_named
    ),
    result_json_path,
    pretty = TRUE,
    auto_unbox = TRUE,
    na = "null"
  )
}, error = function(e) {
  write_error(conditionMessage(e))
})

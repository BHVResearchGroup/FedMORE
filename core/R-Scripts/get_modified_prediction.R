suppressPackageStartupMessages({
  library(PatientLevelPrediction)
  library(FeatureExtraction)
  library(dplyr)
  library(jsonlite)
})

args <- commandArgs(trailingOnly = TRUE)
if (length(args) < 2) {
  stop("Usage: get_modified_prediction.R <working_dir> <model_path>")
}

working_dir <- args[[1]]
model_path <- args[[2]]

setwd(working_dir)
features_path <- "features/plpData"
population_path <- "features/patient.rds"
modified_values_path <- "modified_covariates.json"
result_json_path <- "modified_prediction.json"

write_error <- function(message) {
  jsonlite::write_json(
    list(error = message),
    result_json_path,
    pretty = TRUE,
    auto_unbox = TRUE,
    na = "null"
  )
}

format_covariate_id <- function(covariate_id) {
  format(covariate_id, scientific = FALSE, trim = TRUE)
}

parse_modified_values <- function(path) {
  if (!file.exists(path)) {
    stop("modified_covariates.json was not found.")
  }

  modified_values <- jsonlite::fromJSON(path, simplifyVector = TRUE)
  if (is.null(modified_values) || length(modified_values) == 0) {
    stop("No modified covariate values were provided.")
  }

  if (is.data.frame(modified_values)) {
    id_column <- intersect(c("covariateId", "covariate_id"), names(modified_values))[1]
    value_column <- intersect(c("newValue", "new_value", "covariateValue", "covariate_value"), names(modified_values))[1]
    if (is.na(id_column) || is.na(value_column)) {
      stop("Modified covariate rows must contain covariateId and newValue columns.")
    }

    modified_df <- data.frame(
      covariateIdText = as.character(modified_values[[id_column]]),
      newValue = as.numeric(modified_values[[value_column]]),
      stringsAsFactors = FALSE
    )
  } else {
    flattened_values <- unlist(modified_values, recursive = FALSE, use.names = TRUE)
    modified_df <- data.frame(
      covariateIdText = names(flattened_values),
      newValue = as.numeric(flattened_values),
      stringsAsFactors = FALSE
    )
  }

  modified_df %>%
    mutate(covariateId = suppressWarnings(as.numeric(covariateIdText))) %>%
    filter(!is.na(covariateId), !is.na(newValue)) %>%
    distinct(covariateId, .keep_all = TRUE)
}

read_optimal_threshold <- function(plpModelPath) {
  run_plp_path <- file.path(dirname(plpModelPath), "runPlp.rds")
  if (!file.exists(run_plp_path)) {
    stop("Could not find runPlp.rds at: ", run_plp_path)
  }

  runPLP <- readRDS(run_plp_path)
  thresholdSummary <- runPLP$performanceEvaluation$thresholdSummary
  testSummary <- subset(thresholdSummary, evaluation == "Test")
  if (nrow(testSummary) == 0) {
    stop("Could not find Test rows in thresholdSummary.")
  }

  bestRow <- testSummary[which.max(testSummary$f1Score), ]
  as.numeric(as.character(bestRow$predictionThreshold[[1]]))
}

tryCatch({
  model <- loadPlpModel(model_path)
  optimal_threshold <- read_optimal_threshold(model_path)
  population <- readRDS(population_path)

  if (nrow(population) == 0) {
    jsonlite::write_json(
      list(error = "Patient is not in the target cohort"),
      result_json_path,
      pretty = TRUE,
      auto_unbox = TRUE,
      na = "null"
    )
    quit(status = 0)
  }

  modified_df <- parse_modified_values(modified_values_path)
  if (nrow(modified_df) == 0) {
    stop("No valid modified covariate values were provided.")
  }

  patient_id <- population$rowId

  plpData_original <- loadPlpData(features_path)
  pred_original <- predictPlp(
    plpModel = model,
    plpData = plpData_original,
    population = population
  )

  plpData_modified <- loadPlpData(features_path)
  covariates <- plpData_modified$covariateData$covariates

  patient_covs_before <- covariates %>%
    filter(rowId %in% patient_id, covariateId %in% modified_df$covariateId) %>%
    collect()

  existing_ids <- unique(patient_covs_before$covariateId)
  missing_ids <- modified_df %>%
    filter(!(covariateId %in% existing_ids)) %>%
    pull(covariateIdText)

  covariates_modified <- covariates
  for (i in seq_len(nrow(modified_df))) {
    current_id <- modified_df$covariateId[[i]]
    current_value <- modified_df$newValue[[i]]
    covariates_modified <- covariates_modified %>%
      mutate(
        covariateValue = ifelse(
          rowId %in% patient_id & covariateId == current_id,
          current_value,
          covariateValue
        )
      )
  }

  plpData_modified$covariateData$covariates <- covariates_modified

  pred_modified <- predictPlp(
    plpModel = model,
    plpData = plpData_modified,
    population = population
  )

  comparison <- pred_original %>%
    inner_join(pred_modified, by = "rowId", suffix = c("_original", "_modified")) %>%
    mutate(delta = value_modified - value_original) %>%
    as.data.frame()

  covariate_ref_df <- plpData_modified$covariateData$covariateRef %>%
    filter(covariateId %in% modified_df$covariateId) %>%
    collect()

  modified_summary <- patient_covs_before %>%
    left_join(modified_df, by = "covariateId") %>%
    left_join(covariate_ref_df, by = "covariateId") %>%
    transmute(
      covariateId = format_covariate_id(covariateId),
      covariateName = covariateName,
      originalCovariateValue = covariateValue,
      newCovariateValue = newValue,
      analysisId = analysisId,
      conceptId = conceptId
    )

  jsonlite::write_json(
    list(
      subjectId = population$subjectId[[1]],
      rowId = population$rowId[[1]],
      originalScore = comparison$value_original[[1]],
      modifiedScore = comparison$value_modified[[1]],
      delta = comparison$delta[[1]],
      optimal_threshold = optimal_threshold,
      modifiedCovariates = modified_summary,
      missingCovariateIds = as.list(missing_ids)
    ),
    result_json_path,
    pretty = TRUE,
    auto_unbox = TRUE,
    na = "null"
  )
}, error = function(e) {
  write_error(conditionMessage(e))
})

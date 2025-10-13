#!/usr/bin/env Rscript

# --- Load required libraries ---
library(jsonlite)
library(dplyr)
library(Andromeda)
library(FeatureExtraction)
library(tools)

# --- CONFIGURATION ---
input_zip  <- ""              
output_zip <- ""
json_text  <- ""

# --- SETUP LOGGING ---
# Determine log file path based on input_zip
plpData_dir <- dirname(dirname(input_zip))  # goes from .../covariates -> .../plpData
log_file <- file.path(plpData_dir, "custom_covariates.log")

# Open a connection to log file
log_con <- file(log_file, open = "wt")

# Redirect all output and messages to this log file
sink(log_con, append = TRUE, split = TRUE)
sink(log_con, append = TRUE, type = "message")

log_msg <- function(msg) {
  cat(sprintf("[%s] %s\n", format(Sys.time(), "%Y-%m-%d %H:%M:%S"), msg))
  flush.console()
}

# --- BEGIN SCRIPT EXECUTION ---

log_msg("---- Starting custom_covariates.R ----")

log_msg("Loading original covariateData object...")
ss <- loadAndromeda(input_zip)

# --- STEP 1: Parse JSON data ---
log_msg("Parsing JSON input...")
coefficients <- fromJSON(json_text)

# --- STEP 2: Convert JSON to covariates-compatible structure ---
log_msg("Preparing covariates table...")
covariates_new <- coefficients %>%
  transmute(
    rowId = as.integer(patient_id),
    covariateId = as.numeric(covariateId),
    covariateValue = as.numeric(covariateValue)
  )

# --- STEP 3: Rebuild covariateRef table (optional but recommended) ---
log_msg("Building covariateRef table...")
covariateRef_new <- coefficients %>%
  distinct(covariateId, covariateName) %>%
  mutate(
    analysisId = NA_integer_,
    conceptId = NA_integer_
  )

# --- STEP 4: Replace existing tables ---
log_msg("Replacing tables in Andromeda object...")
ss$covariates   <- covariates_new
ss$covariateRef <- covariateRef_new

# --- STEP 5: Save updated covariateData object ---
log_msg("Saving updated covariateData zip...")
saveAndromeda(ss, output_zip, overwrite = TRUE, maintainConnection = FALSE)

log_msg("---- Script completed successfully ----")

# --- CLEANUP ---
sink() # stop redirecting output
sink(type = "message")
close(log_con)

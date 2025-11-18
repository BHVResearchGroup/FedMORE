library(dplyr)  # for mutate
library(purrr)  # for map

working_dir <- '/home/ohdsi/media/model_evaluation/{task.id}/'
setwd(working_dir)
runPlp <- readRDS("runPlp.rds")
 
performance_evaluation_dataframes <- runPlp$performanceEvaluation

# Create results folder if it doesn't exist
results_dir <- "results"
if (!dir.exists(results_dir)) {
  dir.create(results_dir, recursive = TRUE)
}

# List of all tables to export
tables <- c(
  "evaluationStatistics",
  "thresholdSummary",
  "demographicSummary",
  "calibrationSummary",
  "predictionDistribution"
)

for (tbl_name in tables) {
  tbl <- performance_evaluation_dataframes[[tbl_name]]
  
  # Convert to data frame
  df <- as.data.frame(tbl)
  
  # Ensure all columns are atomic (unlist any list columns)
  df[] <- lapply(df, function(x) if (is.list(x)) unlist(x) else x)
  
  # Write CSV
  write.csv(df, file.path(results_dir, paste0(tbl_name, ".csv")), row.names = FALSE)
}
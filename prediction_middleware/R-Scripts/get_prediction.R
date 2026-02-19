library(PatientLevelPrediction)
working_dir <- '/home/ohdsi/media/plpData/{task.id}/'
setwd(working_dir)
plpModel <- loadPlpModel('{analysis_id}/plpResult/model')
###############################
runPLP <- readRDS("{analysis_id}}/plpResult/runPlp.rds")
thresholdSummary <- runPLP$performanceEvaluation$thresholdSummary
# keep only Test rows (important!)
testSummary <- subset(thresholdSummary, evaluation == "Test")

# find row with maximum F1
bestRow <- testSummary[which.max(testSummary$f1Score), ]

optimal_threshold <- bestRow$predictionThreshold
optimal_f1 <- bestRow$f1Score
###############################
plpData <- loadPlpData('features/plpData')
patient <- readRDS("features/patient.rds")
result_json_path <- "results.json"
if (nrow(patient) == 0) {
  
  error_json <- list(
    list(
    subjectId = "ERROR",
    score = "Score could not be generated: Patient is not in the target_cohort"
  )
  )
  
  jsonlite::write_json(error_json, result_json_path, pretty = TRUE, auto_unbox = TRUE)

} else {

  prediction <- predictPlp(
    plpModel = plpModel,
    plpData = plpData,
    population = patient
  )

  score <- prediction$value
  patient$optimal_threshold <- optimal_threshold
  
  if (!is.numeric(score)) {
    score <- "Error"
  }

  patient$score <- score
  df <- as.data.frame(patient)

  json_data <- df[, c("subjectId", "score", "optimal_threshold")]

  jsonlite::write_json(json_data, result_json_path, pretty = TRUE, auto_unbox = TRUE)
}
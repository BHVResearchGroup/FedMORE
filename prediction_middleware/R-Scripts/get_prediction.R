library(PatientLevelPrediction)
working_dir <- '/home/ohdsi/media/plpData/{task.id}/'
setwd(working_dir)
plpModel <- loadPlpModel('{analysis_id}/plpResult/model')
plpData <- loadPlpData('features/plpData')
patient <- readRDS("features/patient.rds")
result_json_path <- "results.json"
prediction <- predictPlp(plpModel = plpModel,
          plpData = plpData,
          population = patient
)

score <- prediction$value
if (!is.numeric(score)) {
  score <- "Error"
}
patient$score <- score
df <- as.data.frame(patient)
json_data <- df[, c("subjectId", "score")]

jsonlite::write_json(json_data, result_json_path, pretty = TRUE)

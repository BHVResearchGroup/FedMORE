library(PatientLevelPrediction)
plpModel <- loadPlpModel('~/testing_feature_extraction_plp_rest_api/chunk_model/Analysis_1/plpResult/model')
#plpData <- loadPlpData('~/testing_feature_extraction_plp_rest_api/chunk_model/T_12_L_1')
patient <- readRDS("~/testing_feature_extraction_plp_rest_api/patient.rds")
prediction <- predictPlp(plpModel = plpModel,
          plpData = plpData,
          population = patient
)
score <- prediction$value
score
setwd('full path of media/model_evaluation/task_id')
runPlp <- readRDS("runPlp.rds")
 
performance_evaluation_dataframes <- runPlp$performanceEvaluation
 
write_csv(performance_evaluation_dataframes$evaluationStatistics, 'evaluationStatistics.csv')
write_csv(performance_evaluation_dataframes$thresholdSummary, 'thresholdSummary.csv')
write_csv(performance_evaluation_dataframes$demographicSummary, 'demographicSummary.csv')
write_csv(performance_evaluation_dataframes$calibrationSummary, 'calibrationSummary.csv')
write_csv(performance_evaluation_dataframes$predictionDistribution, 'predictionDistribution.csv')
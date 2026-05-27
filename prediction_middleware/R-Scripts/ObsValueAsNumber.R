library(FeatureExtraction)

# 1. Updated Settings Creator
createObservationValueSettings <- function(useObservationValues = TRUE, 
                                           windowStart = -365, 
                                           windowEnd = 0, 
                                           analysisId = 901) {
  covariateSettings <- list(
    useObservationValues = useObservationValues,
    windowStart = windowStart,
    windowEnd = windowEnd,
    analysisId = analysisId
  )
  attr(covariateSettings, "fun") <- "getObservationValueCovariates"
  class(covariateSettings) <- "covariateSettings"
  return(covariateSettings)
}

# 2. Updated Fetcher Function
getObservationValueCovariates <- function(connection,
                                          cdmDatabaseSchema,
                                          cohortTable = "#cohort_person",
                                          cohortId = -1,
                                          rowIdField = "subject_id",
                                          covariateSettings,
                                          ...) {
  
  # Extract window parameters from settings
  startDay <- covariateSettings$windowStart
  endDay <- covariateSettings$windowEnd
  analysisId <- covariateSettings$analysisId
  
  # SQL with relative date logic
  sql <- "SELECT DISTINCT cohort.@row_id_field AS row_id, 
                 obs.observation_concept_id AS concept_id, 
                 CAST(obs.value_as_number AS FLOAT) AS covariate_value
          FROM @cdm_database_schema.observation obs
          INNER JOIN @cohort_table cohort ON cohort.subject_id = obs.person_id
          WHERE obs.value_as_number IS NOT NULL
          AND obs.observation_date <= DATEADD(day, @window_end, cohort.cohort_start_date)
          AND obs.observation_date >= DATEADD(day, @window_start, cohort.cohort_start_date)
          {@cohort_id != -1} ? {AND cohort.cohort_definition_id = @cohort_id};"
  
  sql <- SqlRender::render(sql, 
                           row_id_field = rowIdField, 
                           cohort_table = cohortTable, 
                           cohort_id = cohortId, 
                           cdm_database_schema = cdmDatabaseSchema,
                           window_start = startDay,
                           window_end = endDay)
  
  sql <- SqlRender::translate(sql, targetDialect = connection@dbms)
  covariates <- DatabaseConnector::querySql(connection, sql, snakeCaseToCamelCase = TRUE)
  
  data <- Andromeda::andromeda()
  
  if (is.null(covariates) || nrow(covariates) == 0) {
    data$covariates <- data.frame(rowId = numeric(), covariateId = numeric(), covariateValue = numeric())
    data$covariateRef <- data.frame(covariateId = numeric(), covariateName = character(), 
                                    analysisId = numeric(), conceptId = numeric())
    data$analysisRef <- data.frame(analysisId = analysisId, 
                                   analysisName = paste0("Obs numeric values (", startDay, " to ", endDay, ")"),
                                   domainId = "Observation", isBinary = "N", missingMeansZero = "N")
  } else {
    # Generate unique IDs to avoid collisions between windows
    # We use (ConceptID * 1000) + AnalysisID. Ensure AnalysisIDs are unique!
    covariates$covariateId <- as.numeric((covariates$conceptId * 1000) + analysisId)
    
    data$covariates <- covariates[, c("rowId", "covariateId", "covariateValue")]
    
    uniqueConcepts <- unique(covariates$conceptId)
    data$covariateRef <- data.frame(
      covariateId = as.numeric((uniqueConcepts * 1000) + analysisId),
      covariateName = paste0("Obs value (", startDay, " to ", endDay, "): ", uniqueConcepts),
      analysisId = analysisId,
      conceptId = uniqueConcepts,
      stringsAsFactors = FALSE
    )
    
    data$analysisRef <- data.frame(
      analysisId = analysisId,
      analysisName = paste0("Observation numeric values (", startDay, " to ", endDay, ")"),
      domainId = "Observation",
      isBinary = "N",
      missingMeansZero = "N",
      stringsAsFactors = FALSE
    )
  }
  
  attr(data, "metaData") <- list(sql = sql, covariateSettings = covariateSettings)
  class(data) <- "CovariateData"
  return(data)
}
library(readr)
library(SqlRender)
library(PatientLevelPrediction)
library(FeatureExtraction)
library(CohortGenerator)
source('CreateCustomCohorts.R')
source('ObsValueAsNumber.R')
plpData <- loadPlpData('plpData')
metaData <- plpData$metaData
patient_id <- c(6149)
cohortId <- 65
outcomeIds <- 72
# THE FOLLOWING SHOULD NOT BE TRANSFERED BUT KEPT ON THE OPW!!!!

connectionDetails <- DatabaseConnector::createConnectionDetails(dbms = dbms,
                                                                server = server,
                                                                user = user,
                                                                password = pwd,
                                                                port = port)

databaseDetails<-plpData$metaData$databaseDetails
databaseDetails$connectionDetails <- connectionDetails
# DOWN TO HERE
cohort_table <- metaData$databaseDetails$cohortTable
cdmDatabaseSchema <- cdm_schema
cohortDatabaseSchema <- cdm_schema
cohorts_df <- data.frame(read_csv(file.path("Cohorts.csv")))

atlas_df <- cohorts_df %>%
  filter(
    isCustom == 0,
    cohortId %in% c(.env$cohortId, .env$outcomeIds)
  )
custom_df <- cohorts_df %>%
  filter(
  isCustom == 1,
  cohortId %in% c(.env$cohortId, .env$outcomeIds)
  )
if (nrow(atlas_df) == 0) {
  target_ids <- unique(
    cohorts_df %>% 
      filter(cohortType == "target") %>% 
      .$cohortId
  )
  
  outcome_ids <- unique(
    cohorts_df %>% 
      filter(cohortType == "outcome") %>% 
      .$cohortId
  )
  cohort_ids <- c(target_ids, outcome_ids)

  # create cohorts in the database 
  createCustomCohorts(cohort_ids = cohort_ids,
                      connectionDetails = connectionDetails, 
                      cohort_schema = cohortDatabaseSchema,
                      cdm_schema = cdmDatabaseSchema,
                      cohort_table = cohort_table
                      )
} else {
  cohortDefinitionSet <- getCohortDefinitionSet(
                          settingsFileName = "Cohorts.csv",
                          sqlFolder = "sql_server",
                          cohortFileNameValue = c("cohortId"),
                          verbose = FALSE
                        )
  cohortTableNames <- getCohortTableNames(
    cohortTable = cohort_table,
    cohortInclusionTable = paste0(cohort_table, "_inclusion"),
    cohortInclusionResultTable = paste0(cohort_table, "_inclusion_result"),
    cohortInclusionStatsTable = paste0(cohort_table, "_inclusion_stats"),
    cohortSummaryStatsTable = paste0(cohort_table, "_summary_stats"),
    cohortCensorStatsTable = paste0(cohort_table, "_censor_stats")
  )

  
  cohortsGenerated <- generateCohortSet(
                          connectionDetails = connectionDetails,
                          cdmDatabaseSchema = cdmDatabaseSchema,
                          cohortDatabaseSchema = cohortDatabaseSchema,
                          cohortTableNames = cohortTableNames,
                          cohortDefinitionSet = cohortDefinitionSet
                        )

  }





updated_plpData <- PatientLevelPrediction::getPlpData(databaseDetails = databaseDetails,metaData$covariateSettings, metaData$restrictPlpDataSettings )
study_population<- createStudyPopulation(updated_plpData,
                                         outcomeIds,
                                         
                                         createStudyPopulationSettings(
                                           binary = T,
                                           includeAllOutcomes = T,
                                           firstExposureOnly = T,
                                           washoutPeriod = 0,
                                           removeSubjectsWithPriorOutcome = F,
                                           priorOutcomeLookback = 9999,
                                           requireTimeAtRisk = T,
                                           minTimeAtRisk = 0,
                                           riskWindowStart = 1,
                                           startAnchor = "cohort start",
                                           riskWindowEnd = 200,
                                           endAnchor = "cohort start",
                                           restrictTarToCohortEnd = F
                                         )
                                         ,
                                         population = NULL
)
dir.create('features')
patient_row<- study_population[study_population$subjectId %in% patient_id, ]
saveRDS(patient_row, file = "features/patient.rds")
savePlpData(updated_plpData,'features/plpData')
# Name of the zip file to create
zipfile <- "features.zip"

# Folder you want to zip
folder <- "features"

# Get full paths of all files in the folder recursively
files <- list.files(folder, recursive = TRUE, full.names = TRUE)

# Add the folder prefix to preserve directory structure in the zip
zip(zipfile, files = files)

# patient.rds should be returned to cellock, who will upload to our service 

# On our service

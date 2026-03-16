library(readr)
library(SqlRender)
library(PatientLevelPrediction)
library(FeatureExtraction)
library(CohortGenerator)
source('CreateCustomCohorts.R')
plpData <- loadPlpData('plpData')
metaData <- plpData$metaData
patient_id <- c(4872) # patient with high risk 
cohortId <- 10001
outcomeIds <- 10002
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
 
createCustomCohorts(cohort_ids = c(cohortId,outcomeIds),
                    connectionDetails = connectionDetails, 
                    cohort_schema = cohortDatabaseSchema,
                    cdm_schema = cdmDatabaseSchema,
                    cohort_table = cohort_table
)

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

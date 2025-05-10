library(PatientLevelPrediction)
plpData <- loadPlpData('plpData')
metaData <- plpData$metaData
patient_id <- c(18)
cohortId <- 1123
outcomeIds <- 12
# THE FOLLOWING SHOULD NOT BE TRANSFERED BUT KEPT ON THE OPW!!!!
dbms <- "postgresql"
server <- "broadsea-atlasdb/postgres" #change accordingly if you are using IP:PORT 
user <- "postgres"
pwd <- "mypass"
cohortTable <- "gibleed_cohort"
cdmDatabaseName <- "postgres"
cdmDatabaseSchema <- "demo_cdm"
resultsDatabaseSchema <- "demo_cdm_results"
cohortDatabaseSchema <- "demo_cdm"
connectionDetails <- DatabaseConnector::createConnectionDetails(dbms = dbms,
                                                                server = server,
                                                                user = user,
                                                                password = pwd,
                                                                port = 5432)

databaseDetails <- PatientLevelPrediction::createDatabaseDetails(
  connectionDetails = connectionDetails,
  cdmDatabaseSchema = cdmDatabaseSchema,
  cdmDatabaseName = cdmDatabaseName,
  tempEmulationSchema = NULL,
  cohortDatabaseSchema = cohortDatabaseSchema,
  cohortTable = cohortTable,
  outcomeDatabaseSchema = cohortDatabaseSchema,
  outcomeTable = cohortTable,
  cdmVersion = 5,
  cohortId = cohortId,
  outcomeIds = outcomeIds
)
# DOWN TO HERE

CohortGenerator::createCohortTables(connectionDetails = connectionDetails,
                                    cohortDatabaseSchema = databaseDetails$cohortDatabaseSchema,
                                    cohortTableNames = CohortGenerator::getCohortTableNames(
                                      cohortTable = databaseDetails$cohortTable
                                    ))
cohortDefinitionSet <- CohortGenerator::getCohortDefinitionSet(
                                                               settingsFileName = "Cohorts.csv",
                                                               jsonFolder = "cohorts", #this is a folder inside the plp package
                                                               sqlFolder = "sql_server", #this is a folder inside the plp package
                                                               cohortFileNameValue = "cohortId")
CohortGenerator::generateCohortSet(connectionDetails = connectionDetails,
                                   cohortDatabaseSchema = databaseDetails$cohortDatabaseSchema,
                                   #cohortTableNames = databaseDetails$cohortTable,
                                   cohortTableNames = CohortGenerator::getCohortTableNames(
                                     cohortTable = databaseDetails$cohortTable
                                   ),
                                   cdmDatabaseSchema = databaseDetails$cdmDatabaseSchema,
                                   tempEmulationSchema = databaseDetails$tempEmulationSchema,
                                   cohortDefinitionSet = cohortDefinitionSet)

plpData <- PatientLevelPrediction::getPlpData(databaseDetails = databaseDetails,metaData$covariateSettings, metaData$restrictPlpDataSettings )
study_population<- createStudyPopulation(plpData,
                                         databaseDetails$outcomeIds,
                                         createStudyPopulationSettings(),
                                         population = NULL
)

patient_row<- study_population[study_population$subjectId %in% patient_id, ]
saveRDS(patient_row, file = "patient.rds")
# patient.rds should be returned to cellock, who will upload to our service 

# On our service





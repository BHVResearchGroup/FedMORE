library(PatientLevelPrediction)
plpData <- loadPlpData('plpData')
metaData <- plpData$metaData
patient_id <- c(18)
cohortId <- 1123
outcomeIds <- 12
# THE FOLLOWING SHOULD NOT BE TRANSFERED BUT KEPT ON THE OPW!!!!

connectionDetails <- DatabaseConnector::createConnectionDetails(dbms = dbms,
                                                                server = server,
                                                                user = user,
                                                                password = pwd,
                                                                port = port)

databaseDetails<-plpData$metaData$databaseDetails
databaseDetails$connectionDetails <- connectionDetails
# DOWN TO HERE
library(PatientLevelPrediction)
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
dir.create('features')
patient_row<- study_population[study_population$subjectId %in% patient_id, ]
saveRDS(patient_row, file = "features/patient.rds")
savePlpData(plpData,'features/plpData')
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





library(PatientLevelPrediction)
results <- readRDS("~/auth_prediction/hypertension/my_results/Analysis_88/plpResult/runPlp.rds")
viewPlps <- function(result, 
                     validation=NULL, 
                     useDatabase = NULL, 
                     usePlpObject = NULL,
                     useFileSystem = NULL){
  ensure_installed("shiny")
  ensure_installed("shinydashboard")
  ensure_installed("shinycssloaders")
  ensure_installed("DT")
  ensure_installed("htmlwidgets")
  ensure_installed("shinyWidgets")
  ensure_installed("plotly")
 
  appDir <- system.file("shiny", "PLPViewer", package = "PatientLevelPrediction")
  shinySettings <- list(result = result, 
                        validation = validation, 
                        useDatabase = useDatabase,
                        usePlpObject = usePlpObject,
                        useFileSystem = useFileSystem)
  .GlobalEnv$shinySettings <- shinySettings
  on.exit(rm(shinySettings, envir = .GlobalEnv))
  shiny::runApp(appDir) 
}
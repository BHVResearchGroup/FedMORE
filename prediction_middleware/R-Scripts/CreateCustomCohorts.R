createCustomCohorts <- function(cohort_ids, connectionDetails, cohort_schema, cdm_schema, cohort_table){
  conn <- connect(connectionDetails)
  
  createCohortTables(
    connectionDetails = connectionDetails,
    connection = conn,
    cohortDatabaseSchema= cohort_schema,
    cohortTableNames = getCohortTableNames(cohort_table),
    incremental = FALSE
  )
  
  
  
  for (cohort_id in cohort_ids) {
    cohort_sql_path = file.path("sql_server", 
                                paste0(cohort_id, ".sql"))
    query <- read_file(cohort_sql_path)
    final_query <- render(
      query,
      results_schema = cohort_schema,
      cdm_schema     = cdm_schema,
      cohort_id      = cohort_id,
      cohort_table = cohort_table
    )
    executeSql(conn,final_query,
               progressBar=TRUE,
               reportOverallTime=TRUE,
               errorReportFile=paste0("errorReportSql_", cohort_id,".txt")
    )
  }
}
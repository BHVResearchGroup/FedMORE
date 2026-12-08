from django.urls import path
from .api import *

app_name = 'prediction_middleware' 
urlpatterns = [
    ### Internal Arachne API endpoints ###
    path('organizations/', get_organizations, name='get-organizations'),
    path('studies/', get_studies, name='get-studies'),
    path('studies/<study_id>/analyses/<analysis_id>/submissions', get_analysis_submissions, name='get-analysis-submissions'),
    path('<datasource>/submissions/<submission_id>/<result_id>/import', import_submission_result, name='import-submission-result'),
    path('<datasource>/submissions/<submission_id>/<result_id>', review_submission_result, name='review-submission-result'),
    path('<datasource>/submissions/<submission_id>/<result_id>/import-scenario', import_submission_scenario, name='import-submission-scenario'),
    ### Internal UI endpoints (browser session only) ###
    path('use-cases/create/', create_use_case, name='create-use-case'),
    ### Internal ATLAS API endpoints ###
    path('webapi/cohort_definition/<cohort_id>', retrieve_cohort_definition, name='webapi-cohort-definition'),
    ### External Postgres API endpoints ###
    path('use-cases/', UseCaseViewset.as_view({'get': 'list_use_cases'}), name='list-all-use-cases'),
    path('use-cases/<use_case_name>/', UseCaseViewset.as_view({'get': 'retrieve_use_case'}), name='retrieve-use-case'),
    path('models/', PLPModelViewSet.as_view({'get': 'list_models'}), name='list-all-imported-models'),
    path('models/<int:pk>/', PLPModelViewSet.as_view({'get': 'retrieve_model'}), name='retrieve-model'),
    path('models/<int:pk>/update/', PLPModelViewSet.as_view({'patch': 'update_model'}), name="update-model"),
    path('models/delete/', PLPModelViewSet.as_view({'post': 'delete_models'}), name="delete-models"),
    path('models/<int:pk>/submission_zip/download/', PLPModelViewSet.as_view({'get': 'download_submission_zip'}), name='download-submission-zip'),
    path('models/<int:pk>/plpData/download/', PLPModelViewSet.as_view({'get': 'download_plp_data'}), name='download-plp-data'), # creates plp data.zip for a patient_id
    path('models/<int:model_pk>/inference/predict/', PLPModelViewSet.as_view({'post': 'get_prediction_score'}), name='extract-prediction-score'), # get a zip file, extracted features from plp data.zip
    path('models/<int:model_pk>/inference/top-covariates/', PLPModelViewSet.as_view({'post': 'get_top_covariates'}), name='get-top-covariates'),
    path('models/<int:model_pk>/inference/modified-predict/', PLPModelViewSet.as_view({'post': 'get_modified_prediction_score'}), name='get-modified-prediction-score'),
    path('scenarios/create/', ScenarioViewset.as_view({'post': 'create_scenario'}), name='create-scenario'),
    path('scenarios/<str:pk>/update/', ScenarioViewset.as_view({'patch': 'update_scenario'}), name='update-scenario'),
    path('scenarios/delete/', ScenarioViewset.as_view({'post': 'delete_scenarios'}), name='delete-scenarios'),
    path('tasks/<str:task_id>/status/', get_task_status, name='get-task-status'),
    path('tasks/<str:task_id>/remove/', remove_task, name='remove-task'),
]

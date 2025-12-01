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
    path('webapi/cohort_definition/<cohort_id>', retrieve_cohort_definition, name='webapi-cohort-definition'),
    ### External Postgres API endpoints ###
    path('use-cases/', UseCaseViewset.as_view({'get': 'list_use_cases'}), name='list-all-imported-models'),
    path('use-cases/<use_case_name>', UseCaseViewset.as_view({'get': 'retrieve_use_case'}), name='list-all-imported-models'),
    path('models/', PLPModelViewSet.as_view({'get': 'list_models'}), name='list-all-imported-models'),
    path('models/<int:pk>/', PLPModelViewSet.as_view({'get': 'retrieve_model'}), name='retrieve-model'),
    path('models/<int:pk>/submission_zip/download/', PLPModelViewSet.as_view({'get': 'download_submission_zip'}), name='download-submission-zip'),
    path('models/<int:pk>/plpData/download/', PLPModelViewSet.as_view({'get': 'download_plp_data'}), name='download-plp-data'), # creates plp data.zip for a patient_id
    path('models/<int:model_pk>/inference/predict/', PLPModelViewSet.as_view({'post': 'get_prediction_score'}), name='extract-prediction-score'), # get a zip file, extracted features from plp data.zip
    path('tasks/<str:task_id>/status/', PLPModelViewSet.as_view({'get': 'get_task_status'}), name='get-task-status'),
    path('tasks/<str:task_id>/remove/', PLPModelViewSet.as_view({'post': 'remove_task'}), name='remove-task'),
    # path('models/<int:pk>/inference/info', PLPModelViewSet.as_view({'get': 'download_analysis_zip',  }), name='retrieve-model'),
    # path('models/<int:pk>/review', PLPModelViewSet.as_view({'get': 'run_shiny_app',  }), name='run_shiny_app'),
]

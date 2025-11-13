from django.urls import path
from .api import *

app_name = 'prediction_middleware' 
urlpatterns = [
    ### Internal Arachne API endpoints ###
    path('organizations/', get_organizations, name='get-organizations'),
    path('studies/', get_studies, name='get-studies'),
    path('studies/<study_id>/analyses/<analysis_id>/submissions', get_analysis_submissions, name='get-analysis-submissions'),
    path('<datasource>/submissions/<submission_id>/<result_id>/import', import_submission_result, name='import-submission-result'),
    # path('submissions/preview/<datasource>/<submission_id>/<analysis_id>', review_analysis, name='review-analysis'),
    
    ### External Postgres API endpoints ###
    path('models', PLPModelViewSet.as_view({'get': 'list',  }), name='list-all-imported-models'),
    path('models/<int:pk>', PLPModelViewSet.as_view({'get': 'retrieve',  }), name='retrieve-model'),
    path('models/<int:pk>/download_full_zip', PLPModelViewSet.as_view({'get': 'download_analysis_zip',  }), name='retrieve-model'), # full submission zip
    path('models/<int:pk>/plpData/download', PLPModelViewSet.as_view({'get': 'download_plp_data',  }), name='retrieve-plp-data'), # plp data for specific patient
    path('models/<int:model_pk>/inference/predict', PLPModelViewSet.as_view({'post': 'get_prediction_score',  }), name='retrieve-model'), # get a zip file, extracted features from plp data.zip
    path('tasks/<str:task_id>', PLPModelViewSet.as_view({'get': 'get_task_status',  }), name='retrieve-model'),

    # path('models/<int:pk>/inference/info', PLPModelViewSet.as_view({'get': 'download_analysis_zip',  }), name='retrieve-model'),
    # path('models/<int:pk>/review', PLPModelViewSet.as_view({'get': 'run_shiny_app',  }), name='run_shiny_app'),
]

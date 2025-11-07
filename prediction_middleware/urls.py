from django.urls import path
from .api import *

# TODO add app_name = 'prediction_middleware' 
urlpatterns = [
    path('organizations/', get_organizations, name='get-organizations'),
    path('studies/', get_studies, name='get-studies'),
    path('analysis/<analysis_id>/submissions', get_analysis_submissions, name='get-analysis-submissions'),
    path('submissions/preview/<datasource>/<submission_id>', preview_analysis_results, name='preview-analysis-results'),
    path('submissions/preview/<datasource>/<submission_id>/<analysis_id>', review_analysis, name='review-analysis'),
    path('submissions/preview/<submission_id>/<submission_analysis_id>/<datasource>/import', import_analysis, name='import-analysis'),
    
    path('models', PLPModelViewSet.as_view({'get': 'list',  }), name='list-all-imported-models'),
    path('models/<int:pk>', PLPModelViewSet.as_view({'get': 'retrieve',  }), name='retrieve-model'),
    #path('models/<int:pk>/review', PLPModelViewSet.as_view({'get': 'run_shiny_app',  }), name='run_shiny_app'),
    path('models/<int:pk>/download_full_zip', PLPModelViewSet.as_view({'get': 'download_analysis_zip',  }), name='retrieve-model'),
    path('models/<int:pk>/plpData/download', PLPModelViewSet.as_view({'get': 'download_plp_data',  }), name='retrieve-plp-data'),
    path('models/<int:pk>/inference/info', PLPModelViewSet.as_view({'get': 'download_analysis_zip',  }), name='retrieve-model'),
    path('models/<int:model_pk>/inference/predict', PLPModelViewSet.as_view({'post': 'get_prediction_score',  }), name='retrieve-model'),
    path('tasks/<str:task_id>', PLPModelViewSet.as_view({'get': 'get_task_status',  }), name='retrieve-model'),
]

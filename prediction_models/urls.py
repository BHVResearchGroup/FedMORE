from django.urls import path
from .api import *

urlpatterns = [
    path('organizations/', get_organizations, name='get-organizations'),
    path('studies/', get_studies, name='get-studies'),
    path('analysis/<analysis_id>/submissions', get_analysis_submissions, name='get-analysis-submissions'),
    path('submissions/preview/<submission_id>', preview_analysis_results, name='preview-submissions'),
]

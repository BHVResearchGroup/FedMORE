from django.urls import path
from demoUI import views


app_name = 'demoUI'
urlpatterns = [
    path('patient-stratification', views.patient_stratification, name='patient-stratification'),
    path('patient-analysis-engine', views.patient_analysis_engine, name='patient-analysis-engine'),
    # path('patient-analysis-engine/predictions', views.patient_analysis_engine_predictions, name='patient-analysis-engine-predictions'),
]
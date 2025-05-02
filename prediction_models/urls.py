from django.urls import path
from .api import *

urlpatterns = [
    path('organizations/', get_organizations, name='get-organizations'),
    path('studies/', get_studies, name='get-studies'),
]

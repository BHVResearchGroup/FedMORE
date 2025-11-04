"""
URL configuration for PREPARE_predictions project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/4.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.urls import path,include
from django.contrib import admin
from django.views.generic import TemplateView
from django.conf.urls.static import static
from PREPARE_predictions import settings
from prediction_middleware import views

urlpatterns = [
    path('middleware/admin/', admin.site.urls),
    path('middleware/', TemplateView.as_view(template_name='base.html'), name='home'),
    path('middleware/import', TemplateView.as_view(template_name='import.html'), name='import'),
    path('middleware/models', TemplateView.as_view(template_name='imported_models.html'), name='imported-models'),
    path('middleware/preview_results/<datasource>/<submission_id>', views.preview_analysis), # TODO move to urls.py of prediction_middleware
    path('middleware/api/', include('prediction_middleware.urls'), name='get_arachne__organizations'),

    path('middleware/demo/', include('demoUI.urls'), name='demo'),

]+ static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)

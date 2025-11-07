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

url_prefix = 'middleware/'
urlpatterns = [
    path(url_prefix + 'admin/', admin.site.urls),
    path(url_prefix + '', TemplateView.as_view(template_name='base.html'), name='home'),
    path(url_prefix + 'import', TemplateView.as_view(template_name='import.html'), name='import'),
    path(url_prefix + 'preview_results/<datasource>/<submission_id>', views.preview_results, name="preview-results"),
    path(url_prefix + 'models', TemplateView.as_view(template_name='imported_models.html'), name='imported-models'),
    
    path(url_prefix + 'api/', include('prediction_middleware.urls'), name='middleware-api'),
    path(url_prefix + 'demo/', include('demoUI.urls'), name='demo'),

]+ static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)

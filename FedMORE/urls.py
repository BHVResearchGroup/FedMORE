from django.urls import path, include
from django.contrib.auth.views import LogoutView, LoginView
from django.contrib import admin
from django.views.generic import TemplateView
from django.conf.urls.static import static
from FedMORE import settings
from prediction_middleware import views

admin.site.site_header = "FedMORE Administration"
admin.site.site_title = "FedMORE Admin"
admin.site.index_title = "Site administration"

url_prefix = 'middleware/'
urlpatterns = [
    path(url_prefix + 'admin/', admin.site.urls),
    path(url_prefix + 'login/', LoginView.as_view(next_page='studies', template_name='studies.html'), name='login'),
    path(url_prefix + 'logout/', LogoutView.as_view(next_page='studies'), name='logout'),

    path(url_prefix + '', TemplateView.as_view(template_name='home.html'), name='home'),
    path(url_prefix + 'studies', TemplateView.as_view(template_name='studies.html'), name='studies'),
    path(url_prefix + 'analyses/<analysis_id>/<datasource>/submissions/<submission_id>/preview_results', views.preview_submission_results, name="preview-submission-results"),
    path(url_prefix + 'submissions/<submission_id>/analysis/<analysis_id>', views.review_analysis, name="review-analysis"), # revuiew a single analysis page
    path(url_prefix + 'models', views.imported_models, name='imported-models'),
    path(url_prefix + 'models/<str:use_case_owner>/', views.use_case_models, name='use-case-models'),
    path(url_prefix + 'models/<str:use_case_owner>/review/<int:model_pk>/', views.saved_models_review_analysis, name='saved-models-review-analysis'),

    path(url_prefix + 'api/', include('prediction_middleware.urls'), name='middleware-api'),
    path(url_prefix + 'demo/', include('demoUI.urls'), name='demo'),

] + static(settings.STATIC_URL, document_root=settings.STATIC_ROOT) \
  + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

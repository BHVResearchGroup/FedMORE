from django.conf import settings
from django.contrib import admin
from .models import PLPModel, Organization, Datanode, Datasource, Study, UseCase, Scenario


admin.site.register(PLPModel)
admin.site.register(Organization)
admin.site.register(Datanode)
admin.site.register(Datasource)
admin.site.register(Study)
admin.site.register(UseCase)
admin.site.register(Scenario)
admin.site.site_url = f"{settings.URL_PREFIX}/"

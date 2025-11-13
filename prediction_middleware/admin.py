from django.contrib import admin
from .models import PLPModel, Organization, Datanode, Datasource, Study
admin.site.register(PLPModel)
admin.site.register(Organization)
admin.site.register(Datanode)
admin.site.register(Datasource)
admin.site.register(Study)
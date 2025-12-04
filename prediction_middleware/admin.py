from django.contrib import admin
from .models import PLPModel, Organization, Datanode, Datasource, Study,UseCase,Scenario
from django.core.exceptions import ValidationError
from .admin_forms import ScenarioAdminForm
admin.site.register(PLPModel)
admin.site.register(Organization)
admin.site.register(Datanode)
admin.site.register(Datasource)
admin.site.register(Study)
admin.site.register(UseCase)

class ScenarioAdmin(admin.ModelAdmin):
    form = ScenarioAdminForm
    list_display = ('name', 'target_cohort', 'outcome_cohort')
    filter_horizontal = ('sub_scenario','use_case')

admin.site.register(Scenario, ScenarioAdmin)



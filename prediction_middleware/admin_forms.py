from django import forms
from django.core.exceptions import ValidationError
from .models import Scenario

class ScenarioAdminForm(forms.ModelForm):
    class Meta:
        model = Scenario
        fields = '__all__'

    def clean_sub_scenario(self):
        sub_scenarios = self.cleaned_data.get('sub_scenario', [])
        parent_outcome = self.cleaned_data.get('outcome_cohort')
        parent_tar_start = self.cleaned_data.get('tar_start')
        parent_tar_end = self.cleaned_data.get('tar_end')

        for sub in sub_scenarios:
            if sub.outcome_cohort != parent_outcome:
                raise ValidationError(
                    f"Sub-scenario '{sub}' must have the same outcome_cohort as the parent scenario."
                )
            elif sub.tar_start != parent_tar_start or sub.tar_end != parent_tar_end:
                raise ValidationError(
                    f"Sub-scenario '{sub}' must have the Time At Risk start (tar_start) and end (tar_end)  outcome_cohort as the parent scenario."
                )
            elif  self.instance in sub_scenarios:
                raise forms.ValidationError("A scenario cannot be a sub-scenario of itself.")
        return sub_scenarios
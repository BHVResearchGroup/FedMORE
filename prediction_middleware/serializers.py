from rest_framework import serializers
from django.urls import reverse
import os
from .models import PLPModel, UseCase, Scenario, use_case_code_validator


class PLPModelSerializer(serializers.ModelSerializer):
    plp_data = serializers.SerializerMethodField()
    retrieve_plp_data_url = serializers.SerializerMethodField()
    prediction_score_url = serializers.SerializerMethodField()
    top_covariates_url = serializers.SerializerMethodField()
    modified_prediction_score_url = serializers.SerializerMethodField()

    class Meta:
        model = PLPModel
        fields = [
            'pk',
            'name',
            'description',
            'base_estimator',
            'analysis_folder_name',
            'target_cohort',
            'target_id',
            'outcome_cohort',
            'outcome_id',
            'datasource',
            'tar',
            'uploaded_at',
            'federated_model',
            'plp_data',
            'retrieve_plp_data_url',
            'prediction_score_url',
            'top_covariates_url',
            'modified_prediction_score_url',
        ]

    def __init__(self, *args, **kwargs):
        # Pop 'fields' from kwargs if provided
        fields = kwargs.pop('fields', None)
        super().__init__(*args, **kwargs)

        if fields is not None:
            # Drop any fields not specified
            allowed = set(fields)
            existing = set(self.fields)
            for field_name in existing - allowed:
                self.fields.pop(field_name)

    def get_plp_data(self, obj):
        if not obj.plp_data_path:
            return None
        return os.path.basename(obj.plp_data_path)

    def get_retrieve_plp_data_url(self, obj):
        url = reverse(
            'prediction_middleware:download-plp-data',
            kwargs={'pk': obj.pk}
        )
        return f"{url}?patient_id={{patient_id}}"

    def get_prediction_score_url(self, obj):
        return reverse(
            'prediction_middleware:extract-prediction-score',
            kwargs={'model_pk': obj.pk}
        )

    def get_top_covariates_url(self, obj):
        return reverse(
            'prediction_middleware:get-top-covariates',
            kwargs={'model_pk': obj.pk}
        )

    def get_modified_prediction_score_url(self, obj):
        return reverse(
            'prediction_middleware:get-modified-prediction-score',
            kwargs={'model_pk': obj.pk}
        )

  
class UseCaseSerializer(serializers.ModelSerializer):
    available_models_count = serializers.SerializerMethodField()
    defined_scenarios = serializers.SerializerMethodField()

    class Meta:
        model = UseCase
        fields = [
            'use_case_owner',
            'description',
            'label',
            'pdf_report',
            'defined_scenarios',
            'available_models_count'
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Remove pdf_report field if not explicitly requested in context
        if not self.context.get('pdf_report', False):
            self.fields.pop('pdf_report', None)

    def get_available_models_count(self, obj):
        return obj.scenarios.filter(plp_model__isnull=False).count()

    def get_defined_scenarios(self, obj):
        return obj.scenarios.count()
    

class UseCaseCreateSerializer(serializers.ModelSerializer):
    """New use case from the Model Registry: code, name (label) and description."""
    use_case_owner = serializers.CharField(max_length=50, trim_whitespace=True)
    label = serializers.CharField(max_length=128, trim_whitespace=True)
    description = serializers.CharField(max_length=512, required=False, allow_blank=True, trim_whitespace=True)

    class Meta:
        model = UseCase
        fields = ["id", "use_case_owner", "label", "description"]
        read_only_fields = ["id"]

    def validate_use_case_owner(self, value):
        code = value.upper()
        use_case_code_validator(code)
        if UseCase.objects.filter(use_case_owner__iexact=code).exists():
            raise serializers.ValidationError(f"A use case with the code {code} already exists.")
        return code

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["url"] = reverse("use-case-models", args=[instance.use_case_owner])
        return data


class ScenarioTreeSerializer(serializers.ModelSerializer):
    sub_scenarios = serializers.SerializerMethodField()

    class Meta:
        model = Scenario
        fields = ["target_cohort", "description", "outcome_cohort", "sub_scenarios"]

    def get_sub_scenarios(self, obj):
        subs = obj.sub_scenarios.all()
        serialized = [ScenarioTreeSerializer(sub, context=self.context).data for sub in subs]

        # Remove outcome_cohort from sub-scenarios
        for sub in serialized:
            sub.pop("outcome_cohort", None)
        return serialized or None

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if not data.get("sub_scenarios"):
            data.pop("sub_scenarios", None)
        return data


class UseCaseDetailSerializer(serializers.ModelSerializer):
    time_at_risks = serializers.SerializerMethodField()
    available_models = serializers.SerializerMethodField()

    class Meta:
        model = UseCase
        fields = ["use_case_owner", "time_at_risks", "available_models"]

    # ------------------------
    # TIME-AT-RISKS
    # ------------------------
    def get_time_at_risks(self, obj):
        scenarios = obj.scenarios.all().prefetch_related("sub_scenarios", "plp_model")

        # Collect IDs of all sub-scenarios
        sub_ids = {sub.pk for s in scenarios for sub in s.sub_scenarios.all()}
        
        seen_combos = set()  # Track unique (tar, target, outcome) combinations
        grouped = {}

        for scenario in scenarios:
            if scenario.pk in sub_ids:
                continue  # skip sub-scenarios at top level

            key = (scenario.tar_end, scenario.target_cohort, scenario.outcome_cohort)
            if key in seen_combos:
                continue
            seen_combos.add(key)
            
            tar = scenario.tar_end
            # if scenario is in AUTH use case then 
            # set tar as short term if tar >1825 
            # set tart as long term if tar <= 1825
            if obj.use_case_owner== "AUTH":
                tar = "long term (≥ 10 years)" if int(tar) > 1825 else "short term (< 5 years)"
            
            grouped.setdefault(tar, []).append(
                ScenarioTreeSerializer(scenario, context=self.context).data
            )

        return [{"tar_end": tar, "scenarios": data} for tar, data in grouped.items()]

    # ------------------------
    # AVAILABLE MODELS
    # ------------------------
    def get_available_models(self, obj):
        full_plp = self.context.get("full_plp", False)
        # Get all scenarios with a PLPModel
        scenarios_with_model = obj.scenarios.filter(plp_model__isnull=False).select_related("plp_model").order_by('plp_model__analysis_folder_name')

        models = [s.plp_model for s in scenarios_with_model]

        if full_plp:
            return PLPModelSerializer(
                models,
                many=True,
                context=self.context
            ).data
        
        return PLPModelSerializer(
            models,
            many=True,
            context=self.context,
            fields=["pk", "target_cohort", "outcome_cohort"]
        ).data

from rest_framework import serializers
from django.urls import reverse
import os
import re 
from .models import PLPModel, UseCase, Scenario


class RecursiveField(serializers.Serializer):

    def to_representation(self, value):
        # Prevent cycles using context
        visited = self.context.setdefault("visited_scenarios", set())

        if value.pk in visited:
            return None  # or return just the ID to show reference

        visited.add(value.pk)

        parent_serializer_class = self.parent.parent.__class__
        serializer = parent_serializer_class(
            value, context=self.context
        )
        return serializer.data


class PLPModelSerializer(serializers.ModelSerializer):
    plp_data = serializers.SerializerMethodField()
    retrieve_plp_data_url = serializers.SerializerMethodField()
    prediction_score_url = serializers.SerializerMethodField()

    class Meta:
        model = PLPModel
        fields = [
            'pk',
            'name',
            'description',
            'base_estimator',
            'analysis_folder_name',
            'target_cohort',
            'outcome_cohort',
            'datasource',
            'uploaded_at',
            'federated_model',
            'plp_data',
            'retrieve_plp_data_url',
            'prediction_score_url',
        ]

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
        try:
            return reverse(
                'prediction_middleware:download-extracted-features',
                kwargs={'model_pk': obj.pk}
            )
        except:
            return None
        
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



class ScenarioDetailSerializer(serializers.ModelSerializer):
    sub_scenarios = RecursiveField(many=True, source="sub_scenario", read_only=True)

    class Meta:
        model = Scenario
        fields = [
            'id',
            'name',
            'description',
            'target_cohort',
            'outcome_cohort',
            'tar_start',
            'tar_end',
            'sub_scenarios'
        ]


    
class UseCaseSerializer(serializers.ModelSerializer):
    available_models_count = serializers.SerializerMethodField()
    defined_scenarios = serializers.SerializerMethodField()
    class Meta:
        model = UseCase
        fields = [
            'use_case_owner',
            'defined_scenarios',
            'available_models_count'
        ]

    def get_available_models_count(self, obj):
        return obj.scenarios.filter(plp_model__isnull=False).count()

    def get_defined_scenarios(self, obj):
        return obj.scenarios.count()
    
class RecursiveField(serializers.Serializer):
    def to_representation(self, value):
        visited = self.context.setdefault("visited_scenarios", set())
        if value.pk in visited:
            return None  # prevent infinite loop
        visited.add(value.pk)
        parent_serializer_class = self.parent.parent.__class__
        serializer = parent_serializer_class(value, context=self.context)
        return serializer.data


class ScenarioDetailSerializer(serializers.ModelSerializer):
    sub_scenarios = RecursiveField(
        many=True, source="sub_scenario", read_only=True
    )

    class Meta:
        model = Scenario
        fields = [
            "target_cohort",
            "description",
            "outcome_cohort",
            "sub_scenarios",
        ]

    def collect_all_target_cohorts(self, scenario, visited=None):
        if visited is None:
            visited = set()
        if scenario.pk in visited:
            return []
        visited.add(scenario.pk)

        results = [{"name": scenario.target_cohort, "description": scenario.description}]
        for sub in scenario.sub_scenario.all():
            results.extend(self.collect_all_target_cohorts(sub, visited))
        return results

    def get_target_cohorts(self, obj):
        all_targets = self.collect_all_target_cohorts(obj)
        seen = set()
        unique = []
        for item in all_targets:
            if item["name"] not in seen:
                seen.add(item["name"])
                unique.append(item)
        parent = unique[0]
        sub = unique[1:]
        if sub:
            parent["subcategories"] = sub
        return parent
    
    
    def to_representation(self, instance):
            data = super().to_representation(instance)

            def clean_children(children):
                cleaned = []
                for child in children:
                    if child is None:
                        continue

                    child.pop("outcome_cohort", None)

                    sub_children = child.get("sub_scenarios", [])
                    cleaned_subs = clean_children(sub_children)

                    if cleaned_subs:
                        child["sub_scenarios"] = cleaned_subs
                    else:
                        child.pop("sub_scenarios", None)

                    cleaned.append(child)

                return cleaned

            subs = data.get("sub_scenarios", [])
            cleaned_subs = clean_children(subs)

            if cleaned_subs:
                data["sub_scenarios"] = cleaned_subs
            else:
                data.pop("sub_scenarios", None) 

            return data



class UseCaseModelsSerializer(serializers.ModelSerializer):
    time_at_risks = serializers.SerializerMethodField()
    available_models = serializers.SerializerMethodField()

    class Meta:
        model = UseCase
        fields = ["use_case_owner", "time_at_risks", "available_models"]

    def collect_name_set(self, scenario_data):
        names = {scenario_data["target_cohort"]}
        subs = scenario_data.get("sub_scenarios", [])
        for sub in subs:
            if sub:
                names |= self.collect_name_set(sub)
        return names

    def get_time_at_risks(self, obj):
        scenarios = obj.scenarios.all().prefetch_related("sub_scenario", "plp_model")

        grouped = {}
        seen_top = {}        
        seen_nested = {}     
        outcome_cohorts = {}  

        def collect_nested_targets(data):
            """Collect all nested target_cohort names from sub_scenarios recursively."""
            names = set()
            for sub in data.get("sub_scenarios", []):
                if not sub:
                    continue
                names.add(sub["target_cohort"])
                names |= collect_nested_targets(sub)
            return names

        for scenario in scenarios:
            tar = scenario.tar_end

            if tar not in grouped:
                grouped[tar] = []
                seen_top[tar] = set()
                seen_nested[tar] = set()
                outcome_cohorts[tar] = set()

            nested = ScenarioDetailSerializer(scenario, context=self.context).data

            parent_target = nested["target_cohort"]

            nested_targets = collect_nested_targets(nested)

            if parent_target in seen_nested[tar]:
                continue

            if parent_target in seen_top[tar]:
                continue

            grouped[tar].append(nested)
            seen_top[tar].add(parent_target)
            seen_nested[tar] |= nested_targets
            outcome_cohorts[tar].add(nested["outcome_cohort"])

        return [
            {
                "tar_end": tar,
                "scenarios": data,
            }
            for tar, data in grouped.items()
        ]



    def get_available_models(self, obj):
        model_dict = {}
        scenarios = obj.scenarios.all().prefetch_related("sub_scenario", "plp_model")
        visited_scenarios = set()

        def add_model(scenario):
            if scenario.pk in visited_scenarios:
                return
            visited_scenarios.add(scenario.pk)
            if scenario.plp_model:
                model_dict[scenario.plp_model.pk] = scenario.plp_model
            for sub in scenario.sub_scenario.all():
                add_model(sub)

        for scenario in scenarios:
            add_model(scenario)

        unique_models = list(model_dict.values())
        return PLPModelSerializer(
            unique_models,
            many=True,
            context=self.context,
            fields=["pk", "target_cohort", "outcome_cohort"]
        ).data
from rest_framework import serializers
from django.urls import reverse
import os
from .models import PLPModel, UseCase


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


class UseCaseModelsSerializer(serializers.ModelSerializer):
    available_time_at_risks = serializers.SerializerMethodField()

    class Meta:
        model = UseCase
        fields = [
            'use_case_owner',
            'available_time_at_risks',
        ]

    def get_available_time_at_risks(self, obj):
        """
        Pull unique TAR + target + outcome combinations and
        include nested subcategories under each PLPModel.
        """
        records = obj.plp_models.all()

        grouped = {}
        for model in records:
            tar = model.tar
            if tar not in grouped:
                grouped[tar] = []

            # Add subcategories for this model
            subcategories = [
                {
                    "id": sub.id,
                    "tar": sub.tar,
                    "target_cohort": sub.target_cohort,
                    "outcome_cohort": sub.outcome_cohort,
                    "name": sub.name
                }
                for sub in model.subcategory_model.all()
            ]

            grouped[tar].append({
                "model_id": model.id,
                "target_cohort": model.target_cohort,
                "outcome_cohort": model.outcome_cohort,
                "subcategories": subcategories
            })

        # Final response structure
        return [
            {"tar": tar, "models": models_list}
            for tar, models_list in grouped.items()
        ]


class UseCaseSerializer(serializers.ModelSerializer):
    available_models_count = serializers.SerializerMethodField()
    class Meta:
        model = UseCase
        fields = [
            'use_case_owner',
            'available_models_count'
        ]

    def get_available_models_count(self, obj):
        return obj.plp_models.count()
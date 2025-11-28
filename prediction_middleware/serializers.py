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


class UseCaseSerializer(serializers.ModelSerializer):
    available_time_at_risks = serializers.SerializerMethodField()

    class Meta:
        model = UseCase
        fields = [
            'use_case_owner',
            'available_time_at_risks'
        ]

    def get_available_time_at_risks(self, obj):
        # We pull unique TAR + target + outcome combinations
        records = (
            obj.plp_models
            .values('id', 'tar', 'target_cohort', 'outcome_cohort')
            .distinct()
        )

        grouped = {}

        for rec in records:
            tar = rec['tar']
            if tar not in grouped:
                grouped[tar] = []

            grouped[tar].append({
                "model_id": rec["id"],
                "target_cohort": rec['target_cohort'],
                "outcome_cohort": rec['outcome_cohort']
            })

        # Final response structure
        return [
            {
                "tar": tar,
                "models": cohort_list
            }
            for tar, cohort_list in grouped.items()
        ]


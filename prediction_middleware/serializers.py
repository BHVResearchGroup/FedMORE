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
    target_cohorts = serializers.SerializerMethodField()
    outcome_cohorts = serializers.SerializerMethodField()
    # for each group of target_outcome_cohort we should have a model Identifier
    class Meta:
        model = UseCase
        fields = [
            'use_case_owner',
            'target_cohorts',
            'outcome_cohorts',
        ]

    def get_target_cohorts(self, obj):
        plp_models = obj.plp_models
        target_cohorts = plp_models.all().values_list('target_cohort',flat=True).distinct()
        # description can be retrieved with WebAPI Client
        # for subcategories we need to establish naming conventions 
        return target_cohorts

    def get_outcome_cohorts(self, obj):
        plp_models = obj.plp_models
        target_cohorts = plp_models.all().values_list('outcome_cohort',flat=True).distinct()
        # description can be retrieved with WebAPI Client
        
        return target_cohorts


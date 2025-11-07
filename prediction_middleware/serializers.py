from rest_framework import serializers
import os 

class PLPModelSerializer(serializers.Serializer):
    pk = serializers.IntegerField()
    name = serializers.CharField(max_length=200)
    description = serializers.CharField(max_length=200)
    base_estimator = serializers.CharField(max_length=200)
    analysis_folder_name = serializers.CharField(max_length=200)
    target_cohort = serializers.CharField(max_length=200)
    outcome_cohort = serializers.CharField(max_length=200)
    datasource = serializers.CharField(max_length=200)
    uploaded_at = serializers.DateTimeField()
    federated_model = serializers.BooleanField()
    plp_data = serializers.SerializerMethodField()
    retrieve_plp_data_url = serializers.SerializerMethodField()
    prediction_score_url = serializers.SerializerMethodField()
    
    def get_plp_data(self,object):
        return os.path.basename(object.plp_data_path)
    
    def get_retrieve_plp_data_url(self, object):
        return f"/middleware/api/models/{object.pk}/plpData/download?patient_id=<int: patient_id>"
    
    def get_prediction_score_url(self, object):
        return f"/middleware/api/models/{object.pk}/inference/predict"
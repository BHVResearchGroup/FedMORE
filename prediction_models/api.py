from rest_framework.decorators import api_view,permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from .import_client import Importer
from .models import PLPModel
from rest_framework import status, viewsets
from rest_framework.decorators import action
from .serializers import *
from .helpers import prepare_plp_data_export
import os
from django.http import FileResponse
from PREPARE_predictions.settings import MEDIA_ROOT

client = Importer()

@api_view(['GET'])
@permission_classes([AllowAny])
def get_organizations(request):
    external_response = client.get_organization_list()
    return Response(external_response.json())


@api_view(['GET'])
@permission_classes([AllowAny])
def get_studies(request):
    external_response = client.get_studies()
    return Response(external_response)


@api_view(['GET'])
@permission_classes([AllowAny])
def get_analysis_submissions(request, analysis_id):
    external_response = client.get_analysis_submission(analysis_id)
    return Response(external_response)

@api_view(['GET'])
@permission_classes({AllowAny})
def preview_analysis_results(request, datasource,submission_id):
    external_response = client.preview_temp_submission(datasource,submission_id)
    return Response(external_response)


@api_view(['GET'])
@permission_classes({AllowAny})
def import_analysis(request, submission_id,submission_analysis_id,datasource):
    external_response = client.save_plp_model_from_tmp(submission_id,submission_analysis_id,datasource)
    return Response(external_response)

@permission_classes({AllowAny})
class PLPModelViewSet(viewsets.ViewSet):
    """
    Example empty viewset demonstrating the standard
    actions that will be handled by a router class.

    If you're using format suffixes, make sure to also include
    the `format=None` keyword argument for each action.
    """

    def list(self, request):
        plp_models = PLPModel.objects.all()
        serialized_plp_models = PLPModelSerializer(plp_models, many=True)
        return Response(serialized_plp_models.data)
        

    def retrieve(self, request, pk=None):
        plp_model = PLPModel.objects.get(pk=pk)
        if plp_model:        
            serialized_plp_models = PLPModelSerializer(plp_model)
            return Response(serialized_plp_models.data)
        else:
            return Response({"error":f"PLP Model with id: {pk} not found"},status=400)
    
    def feature(self, request, pk=None):
        plp_model = PLPModel.objects.get(pk=pk)
        if plp_model:        
            serialized_plp_models = PLPModelSerializer(plp_model)
            return Response(serialized_plp_models.data)
        else:
            return Response({"error":f"PLP Model with id: {pk} not found"},status=400)
    
    
    def download_analysis_zip(self, request, pk):
        try:
            plp_model = PLPModel.objects.get(pk=pk)
            plp_model_zip_path = plp_model.file
            file_path = os.path.join(MEDIA_ROOT, str(plp_model_zip_path))
            response = FileResponse(open(file_path, 'rb'), as_attachment=True, filename=file_path)
            return response
            
        except PLPModel.DoesNotExist:
            return Response({'error': 'File not found'}, status=400)
    
        
    def download_plp_data(self, request, pk):
        patient_id = request.GET.get('patient_id')
        plp_model = PLPModel.objects.get(pk=pk)
        plp_data_zip = prepare_plp_data_export(plp_model, patient_id)
        response = FileResponse(open(plp_data_zip, 'rb'), as_attachment=True, filename=plp_data_zip)
        return response
            


    def get_prediction_score(self, request,pk):
        try:
            plp_model = PLPModel.objects.get(pk=pk)
            plp_model_zip_path = plp_model.file
            file_path = os.path.join(MEDIA_ROOT, str(plp_model_zip_path))
            response = FileResponse(open(file_path, 'rb'), as_attachment=True, filename=file_path)
            return response
            
        except PLPModel.DoesNotExist:
            return Response({'error': 'File not found'}, status=400)
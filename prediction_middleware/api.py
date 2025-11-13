from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status, viewsets
from .models import PLPModel
from .serializers import *
from .helpers import prepare_plp_data_export, save_plp_zip, get_user_arachne_client
import os
from django.http import FileResponse
from PREPARE_predictions.settings import MEDIA_ROOT
from .tasks import get_prediction
from celery.result import AsyncResult


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_organizations(request):
    client = get_user_arachne_client(request)
    external_response = client.get_organization_list()
    return Response(external_response.json())


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_studies(request):
    client = get_user_arachne_client(request)
    external_response = client.get_studies()
    return Response(external_response)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_analysis_submissions(request, study_id, analysis_id):
    client = get_user_arachne_client(request)
    external_response = client.get_analysis_submissions(analysis_id)
    return Response(external_response)


@api_view(['GET'])
@permission_classes({IsAuthenticated})
def import_submission_result(request, submission_id, result_id, datasource):
    client = get_user_arachne_client(request)
    external_response = client.save_plp_model_from_tmp(submission_id, result_id, datasource)
    return Response(external_response)


@api_view(['GET'])
@permission_classes({IsAuthenticated})
def preview_submission_results(request, datasource, submission_id):
    client = get_user_arachne_client(request)
    external_response = client.preview_temp_submission(datasource, submission_id)
    return Response(external_response)

# @api_view(['GET'])
# @permission_classes({IsAuthenticated})
# def review_analysis(request, datasource,submission_id,analysis_id):
#     external_response = client.review_temp_submission_analysis(datasource,submission_id,analysis_id)
#     return Response(external_response)


@permission_classes({IsAuthenticated})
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
            

    def get_prediction_score(self, request, model_pk):
        zip_file = request.FILES.get('file')  
        if not zip_file:
            return Response({'error': 'No file provided'}, status=status.HTTP_400_BAD_REQUEST)

        results = save_plp_zip(zip_file,model_pk) # save to /tmp
        if "message" in results.keys():
            print(results)
            task = get_prediction.apply_async(args=[results['file_path'],model_pk])

            # Return task ID in response
            return Response({
                'message': 'PLP is running use the status link to check the progress',
                'status_link': f'api/tasks/{task.id}'
            })

        elif "error" in results.keys():
            return Response(results, status=status.HTTP_400_BAD_REQUEST)


    def run_shiny_app(self,pk):
        model = PLPModel.objects.get(pk=pk)
        model_file = model.file
        pass
        



    def get_task_status(self, request,task_id):
        task = AsyncResult(task_id)
        if task.state == 'PENDING':
            return Response({'status': 'pending'})
        elif task.state == 'STARTED':
            return Response({'status': 'processing'})
        elif task.state == 'SUCCESS':
            return Response({'status': 'complete', 'result': task.result})
        else:
            return Response({'status': 'failed'})
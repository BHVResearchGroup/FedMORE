from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status, viewsets
from .models import PLPModel,UseCase
from .serializers import *
from .helpers import prepare_plp_data_export, save_features_zip, remove_task_folder
from django.core.cache import cache
from django.http import FileResponse
from .tasks import get_prediction
from django.shortcuts import get_object_or_404
from .clients import ArachneClient, WebApiClient
from celery.result import AsyncResult
import os

# helper function to get or create ArachneClient per user session
def get_user_arachne_client(request):
    session_id = request.session.session_key
    if not session_id:
        request.session.save()
        session_id = request.session.session_key

    cache_key = f'arachne_client_{session_id}'
    client = cache.get(cache_key)

    if not client:
        # create a new client for this session
        client = ArachneClient(
            session_id=session_id
        )
        # store it in cache, e.g., 1 hour expiration
        cache.set(cache_key, client, timeout=3600)

    return client

def get_user_webapi_client(request):
    session_id = request.session.session_key
    if not session_id:
        request.session.save()
        session_id = request.session.session_key

    cache_key = f'webapi_client_{session_id}'
    client = cache.get(cache_key)

    if not client:
        # create a new client for this session
        client = WebApiClient()
        # store it in cache, e.g., 1 hour expiration
        cache.set(cache_key, client, timeout=3600)

    return client



### Internal API views ###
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
def import_submission_result(request, datasource, submission_id, result_id):
    client = get_user_arachne_client(request)
    external_response = client.save_plp_model_from_tmp(datasource, submission_id, result_id)
    return Response(external_response)


@api_view(['GET'])
@permission_classes({IsAuthenticated})
def review_submission_result(request, datasource, submission_id, result_id):
    client = get_user_arachne_client(request)
    external_response = client.review_submission_analysis(datasource, submission_id, result_id)

    status_link = request.build_absolute_uri(f"/middleware/api/tasks/{external_response['task_id']}/status/?type=model_evaluation")

    # Return task ID in response
    return Response({
        'message': 'PLP results evaluation is running, use the status link to check progress',
        'status_link': status_link
    })

@api_view(['GET'])
@permission_classes({IsAuthenticated})
def retrieve_cohort_definition(request, cohort_id):
    client = get_user_webapi_client(request)
    external_response = client.retrieve_cohort_description_html(cohort_id)

    return Response({
        'cohort_definition': external_response,
    })

### External API Views ###
@permission_classes({IsAuthenticated})
class PLPModelViewSet(viewsets.ViewSet):
    def list_models(self, request):
        plp_models = PLPModel.objects.all()
        serialized_plp_models = PLPModelSerializer(plp_models, many=True)
        return Response(serialized_plp_models.data)
        
    def retrieve_model(self, request, pk=None):
        try:
            plp_model = PLPModel.objects.get(pk=pk)
            serializer = PLPModelSerializer(plp_model)
            return Response(serializer.data)
        except PLPModel.DoesNotExist:
            return Response(
                {"error": f"PLP Model with id {pk} not found"},
                status=status.HTTP_404_NOT_FOUND
            )
    
    def download_submission_zip(self, request, pk):
        try:
            plp_model = PLPModel.objects.get(pk=pk)
            file_path = plp_model.file.path  # safer: FileField stores path

            if not os.path.exists(file_path):
                return Response({'error': 'File not found on disk'}, status=status.HTTP_404_NOT_FOUND)

            return FileResponse(
                open(file_path, 'rb'),
                as_attachment=True,
                filename=os.path.basename(file_path)
            )
        except PLPModel.DoesNotExist:
            return Response({'error': 'PLP Model not found'}, status=status.HTTP_404_NOT_FOUND)
        
    def download_plp_data(self, request, pk):
        patient_id = request.GET.get('patient_id')
        if not patient_id:
            return Response(
                {'error': 'patient_id query parameter is required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        try:
            plp_model = PLPModel.objects.get(pk=pk)
        except PLPModel.DoesNotExist:
            return Response(
                {'error': f'PLP Model with id {pk} not found'},
                status=status.HTTP_404_NOT_FOUND
            )

        # Call existing export function
        plp_data_zip_path = prepare_plp_data_export(plp_model, patient_id)

        if not plp_data_zip_path or not os.path.exists(plp_data_zip_path):
            return Response(
                {'error': 'PLP data file could not be generated or is missing'},
                status=status.HTTP_404_NOT_FOUND
            )

        # Safe download
        return FileResponse(
            open(plp_data_zip_path, 'rb'),
            as_attachment=True,
            filename=os.path.basename(plp_data_zip_path)
        )# TODO need to somehow remove the created plp data zip from tmp directory
            
    def get_prediction_score(self, request, model_pk):
        zip_file = request.FILES.get('file') # NEEDS always to be name 'features -> .zip'
        if not zip_file:
            return Response({'error': 'No file provided'}, status=status.HTTP_400_BAD_REQUEST)
        # validate file type
        if not zip_file.name.endswith('.zip'):
            return Response({'error': 'Only .zip files are allowed'}, status=status.HTTP_400_BAD_REQUEST)

        results = save_features_zip(zip_file, model_pk)

        if "message" in results.keys():
            task = get_prediction.apply_async(args=[results['file_path'], model_pk])
            status_link = request.build_absolute_uri(f'/middleware/api/tasks/{task.id}/status/?type=plpData')
            # Return task ID in response
            return Response({
                'message': 'PLP is running, use the status link to check progress',
                'status_link': status_link
            })
        elif "error" in results.keys():
            return Response({'error': results['error']}, status=status.HTTP_400_BAD_REQUEST)
        
    def get_task_status(self, request, task_id):
        task = AsyncResult(task_id)
        if task.state == 'PENDING':
            return Response({'status': 'pending'})
        elif task.state == 'STARTED':
            return Response({'status': 'processing'})
        elif task.state == 'SUCCESS':
            task_type = request.GET.get('type')
            remove_task_link = request.build_absolute_uri(f'/middleware/api/tasks/{task_id}/remove/?type={task_type}')
            return Response({'status': 'complete', 'result': task.result, 'remove_task_link': remove_task_link})
        elif task.state == 'FAILURE':
            return Response({'status': 'failed', 'error': str(task.result)})
    
    def remove_task(self, request, task_id):
        task = AsyncResult(task_id)
        task.forget()
        task_type = request.GET.get('type')
        try:
            remove_task_folder(task_type, task_id)
        except Exception as e:
            return Response({
                'message': f'Task {task_id} removed from Celery, but failed to delete folder.',
                'error': str(e)
            })

        return Response({'message': f'Task {task_id} has been removed from the queue and folder deleted.'})

@permission_classes({IsAuthenticated})
class UseCaseViewset(viewsets.ViewSet):
    def list_use_cases(self, request):
        use_cases = UseCase.objects.all()
        serialized_use_cases = UseCaseSerializer(use_cases, many=True)
        return Response(serialized_use_cases.data)

    
    def retrieve_use_case(self, request, use_case_name):
        use_case = get_object_or_404(UseCase, use_case_owner=use_case_name)
        if use_case.plp_models.count() == 0:
            return Response({"Error": "No models available for this usecase"})
        else:
            serialized_plp_models = UseCaseModelsSerializer(use_case)
            return Response(serialized_plp_models.data)

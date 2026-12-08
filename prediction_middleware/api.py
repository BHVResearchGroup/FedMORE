from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status, viewsets
from .models import PLPModel, UseCase, Scenario
from .serializers import *
from .helpers import prepare_plp_data_export, save_features_zip, remove_task_folder, \
    extract_tar_start_date, extract_tar_end_date, get_use_case_name_from_study_title
from django.core.cache import cache
from django.http import FileResponse
from django.urls import reverse
from django.core.exceptions import ValidationError as DjangoValidationError
from .tasks import get_prediction, get_top_covariates, get_modified_prediction
from .clients import ArachneClient, WebAPIclient_instance
from celery.result import AsyncResult
import os, json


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


def resolve_import_use_case(request):
    """
    Use case to file an imported model or scenario under, as (use_case, error_response).
    The import dialog sends use_case_id; without it, fall back to the use case whose code
    starts the study title (e.g. "RAD-v2" -> RAD), or None when nothing matches.
    """
    use_case_id = request.GET.get('use_case_id')
    if use_case_id:
        try:
            return UseCase.objects.get(pk=use_case_id), None
        except (UseCase.DoesNotExist, DjangoValidationError, ValueError):
            return None, Response({'status': 'error', 'message': 'The selected use case was not found.'},
                                  status=status.HTTP_400_BAD_REQUEST)
    use_case_name = get_use_case_name_from_study_title(request.GET.get('study_title'))
    use_case = UseCase.objects.filter(use_case_owner=use_case_name).first() if use_case_name else None
    return use_case, None


def use_case_summary(use_case):
    if not use_case:
        return None
    return {
        'id': str(use_case.id),
        'use_case_owner': use_case.use_case_owner,
        'url': reverse('use-case-models', args=[use_case.use_case_owner]),
    }


### Internal API views ###
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_organizations(request):
    client = get_user_arachne_client(request)
    external_response = client.get_organization_list()
    return Response(external_response)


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
@permission_classes([IsAuthenticated])
def import_submission_result(request, datasource, submission_id, result_id):
    study_title = request.GET.get('study_title')
    use_case, error = resolve_import_use_case(request)
    if error:
        return error
    client = get_user_arachne_client(request)
    external_response = client.save_plp_model_from_tmp(datasource, submission_id, result_id, study_title, use_case)
    if external_response and external_response.get('status') == 'ok':
        external_response['use_case'] = use_case_summary(use_case)
    return Response(external_response)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def review_submission_result(request, datasource, submission_id, result_id):
    client = get_user_arachne_client(request)
    external_response = client.review_submission_analysis(datasource, submission_id, result_id)

    status_link = reverse('prediction_middleware:get-task-status', args=[external_response['task_id']])

    # Return task ID in response
    return Response({
        'message': 'PLP results evaluation is running, use the status link to check progress',
        'status_link': status_link
    })

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def import_submission_scenario(request, datasource, submission_id, result_id):
    study_title = request.GET.get('study_title')
    target_cohort_name = request.GET.get('target_cohort_name')
    outcome_cohort_name = request.GET.get('outcome_cohort_name')
    tar = request.GET.get('tar')
    start_tar = extract_tar_start_date(tar)
    end_tar = extract_tar_end_date(tar)
    use_case, error = resolve_import_use_case(request)
    if error:
        return error

    # Try to create new scenario, if exists get it
    scenario, created = Scenario.objects.get_or_create(
        target_cohort=target_cohort_name,
        outcome_cohort=outcome_cohort_name,
        tar_start=start_tar,
        tar_end=end_tar,
    )

    if created:
        scenario.name=f"none | {target_cohort_name} and {outcome_cohort_name} for TAR {tar}"
        message = f"Scenario created with null plp_model value, target {target_cohort_name}, outcome {outcome_cohort_name}, TAR {tar}."
    else:
        message = f"Scenario already exists with target {target_cohort_name}, outcome {outcome_cohort_name}, TAR {tar}."

    if use_case:
        scenario.use_case.add(use_case)

    scenario.save()

    external_response = {
        "status": "created" if created else "exists",
        "message": message,
        "use_case": use_case_summary(use_case),
    }
    return Response(external_response)


@api_view(['POST'])
@authentication_classes([SessionAuthentication])
@permission_classes([IsAuthenticated])
def create_use_case(request):
    """
    Internal: create a use case from the Model Registry or the import dialog.
    Accepts only a logged-in browser session (with CSRF), not Basic auth, so external
    API clients cannot create use cases.
    """
    serializer = UseCaseCreateSerializer(data=request.data)
    if not serializer.is_valid():
        return Response({'errors': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)
    use_case = serializer.save()
    return Response(UseCaseCreateSerializer(use_case).data, status=status.HTTP_201_CREATED)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def retrieve_cohort_definition(request, cohort_id):
    client = WebAPIclient_instance
    external_response = client.retrieve_cohort_description_html(cohort_id)
    return Response(external_response)
    

### TASK STATUS VIEWS ###
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_task_status(request, task_id):
    task = AsyncResult(task_id)
    if task.state == 'PENDING':
        return Response({'status': 'pending'})
    elif task.state == 'STARTED':
        return Response({'status': 'processing'})
    elif task.state == 'SUCCESS':
        return Response({'status': 'complete', 'result': task.result})
    elif task.state == 'FAILURE':
        return Response({'status': 'failed', 'error': str(task.result)})


# NOT USED NOW
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def remove_task(request, task_id):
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


### External API Views ###
@permission_classes([IsAuthenticated])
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
        
    def update_model(self, request, pk=None):
        try:
            plp_model = PLPModel.objects.get(pk=pk)
        except PLPModel.DoesNotExist:
            return Response({'error': 'Model not found'}, status=404)

        target = request.data.get("target")
        outcome = request.data.get("outcome")

        if target is not None:
            plp_model.target_cohort = target

        if outcome is not None:
            plp_model.outcome_cohort = outcome

        plp_model.save()

        return Response({"status": "updated"})

    def delete_models(self, request):
        ids = request.data.get("ids", [])

        PLPModel.objects.filter(pk__in=ids).delete()

        return Response({"status": "deleted"})
    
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
            
    def get_top_covariates(self, request, model_pk):
        zip_file = request.FILES.get('file')
        if not zip_file:
            return Response({'error': 'No file provided'}, status=status.HTTP_400_BAD_REQUEST)
        if not zip_file.name.endswith('.zip'):
            return Response({'error': 'Only .zip files are allowed'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            top_k = int(request.data.get('k', 10))
            if top_k < 1:
                top_k = 10
        except (TypeError, ValueError):
            return Response({'error': 'k must be a positive integer'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            PLPModel.objects.get(pk=model_pk)
        except PLPModel.DoesNotExist:
            return Response(
                {'error': f'PLP Model with id {model_pk} not found'},
                status=status.HTTP_404_NOT_FOUND
            )

        results = save_features_zip(zip_file, model_pk)
        if "message" in results.keys():
            task = get_top_covariates.apply_async(args=[results['file_path'], model_pk, top_k])
            status_link = reverse('prediction_middleware:get-task-status', args=[task.id])
            return Response({
                'message': 'Top covariates extraction is running, use the status link to check progress',
                'status_link': status_link
            })
        elif "error" in results.keys():
            return Response({'error': results['error']}, status=status.HTTP_400_BAD_REQUEST)

    def get_modified_prediction_score(self, request, model_pk):
        zip_file = request.FILES.get('file')
        if not zip_file:
            return Response({'error': 'No file provided'}, status=status.HTTP_400_BAD_REQUEST)
        if not zip_file.name.endswith('.zip'):
            return Response({'error': 'Only .zip files are allowed'}, status=status.HTTP_400_BAD_REQUEST)

        modified_values = request.data.get('modified_covariate_values')
        if modified_values is None:
            modified_values = request.data.get('modified_values')

        if isinstance(modified_values, str):
            try:
                modified_values = json.loads(modified_values)
            except json.JSONDecodeError:
                return Response(
                    {'error': 'modified_covariate_values must be a JSON object'},
                    status=status.HTTP_400_BAD_REQUEST
                )

        if not isinstance(modified_values, dict) or not modified_values:
            return Response(
                {'error': 'modified_covariate_values must be a non-empty object like {"covariateId": newValue}'},
                status=status.HTTP_400_BAD_REQUEST
            )

        cleaned_modified_values = {}
        for covariate_id, new_value in modified_values.items():
            try:
                cleaned_modified_values[str(covariate_id)] = float(new_value)
            except (TypeError, ValueError):
                return Response(
                    {'error': f'Modified value for covariate {covariate_id} must be numeric'},
                    status=status.HTTP_400_BAD_REQUEST
                )

        try:
            plp_model = PLPModel.objects.get(pk=model_pk)
        except PLPModel.DoesNotExist:
            return Response(
                {'error': f'PLP Model with id {model_pk} not found'},
                status=status.HTTP_404_NOT_FOUND
            )
        use_case_owner = plp_model.scenario.use_case.values_list('use_case_owner', flat=True).first() if hasattr(plp_model, 'scenario') else None

        results = save_features_zip(zip_file, model_pk)
        if "message" in results.keys():
            task = get_modified_prediction.apply_async(args=[results['file_path'], model_pk, cleaned_modified_values, use_case_owner])
            status_link = reverse('prediction_middleware:get-task-status', args=[task.id])
            return Response({
                'message': 'Modified prediction is running, use the status link to check progress',
                'status_link': status_link
            })
        elif "error" in results.keys():
            return Response({'error': results['error']}, status=status.HTTP_400_BAD_REQUEST)

    def get_prediction_score(self, request, model_pk):
        zip_file = request.FILES.get('file') # NEEDS always to be name 'features -> .zip'
        if not zip_file:
            return Response({'error': 'No file provided'}, status=status.HTTP_400_BAD_REQUEST)
        # validate file type
        if not zip_file.name.endswith('.zip'):
            return Response({'error': 'Only .zip files are allowed'}, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            plp_model = PLPModel.objects.get(pk=model_pk)
        except PLPModel.DoesNotExist:
            return Response(
                {'error': f'PLP Model with id {model_pk} not found'},
                status=status.HTTP_404_NOT_FOUND
            )
        use_case_owner = plp_model.scenario.use_case.values_list('use_case_owner', flat=True).first() if hasattr(plp_model, 'scenario') else None
        results = save_features_zip(zip_file, model_pk)

        if "message" in results.keys():
            task = get_prediction.apply_async(args=[results['file_path'], model_pk, use_case_owner])
            status_link = reverse('prediction_middleware:get-task-status', args=[task.id])
            # Return task ID in response
            return Response({
                'message': 'PLP is running, use the status link to check progress',
                'status_link': status_link
            })
        elif "error" in results.keys():
            return Response({'error': results['error']}, status=status.HTTP_400_BAD_REQUEST)


@permission_classes([IsAuthenticated])
class UseCaseViewset(viewsets.ViewSet):
    def list_use_cases(self, request):
        use_cases = UseCase.objects.all()
        serialized_use_cases = UseCaseSerializer(use_cases, many=True)
        return Response(serialized_use_cases.data)

    def retrieve_use_case(self, request, use_case_name):
        try:
            use_case = UseCase.objects.get(use_case_owner=use_case_name)
            serialized_use_case = UseCaseDetailSerializer(use_case,  context={"full_plp": True})
            return Response(serialized_use_case.data)
        except UseCase.DoesNotExist:
            return Response(
                {"error": f"Use Case with name {use_case_name} not found"},
                status=status.HTTP_404_NOT_FOUND
            )


@permission_classes([IsAuthenticated])
class ScenarioViewset(viewsets.ViewSet):
    def update_scenario(self, request, pk=None):
        try:
            scenario = Scenario.objects.get(pk=pk)
        except Scenario.DoesNotExist:
            return Response({'error': 'Scenario not found'}, status=status.HTTP_404_NOT_FOUND)

        # Check if scenario has a model
        has_model = scenario.plp_model is not None

        # Get fields from request
        description = request.data.get("description")
        target_cohort = request.data.get("target_cohort")
        outcome_cohort = request.data.get("outcome_cohort")
        tar_start = request.data.get("tar_start")
        tar_end = request.data.get("tar_end")
        parent_scenario_id = request.data.get("parent_scenario")

        if not has_model:
            scenario.target_cohort = target_cohort if target_cohort else scenario.target_cohort
            scenario.outcome_cohort = outcome_cohort if outcome_cohort else scenario.outcome_cohort
            scenario.tar_start = int(tar_start) if tar_start else scenario.tar_start
            scenario.tar_end = int(tar_end) if tar_end else scenario.tar_end

        # If scenario has a model, only allow updating description and parent_scenario
        scenario.description = description if description is not None else scenario.description # allow empty description but not null

        if parent_scenario_id == 'null':
            scenario.parent_scenario = scenario.parent_scenario
        elif parent_scenario_id is None: scenario.parent_scenario = None
        else:
            try:
                parent_scenario = Scenario.objects.get(pk=parent_scenario_id)
                scenario.parent_scenario = parent_scenario
            except Scenario.DoesNotExist:
                return Response({'error': 'Parent scenario not found'}, status=status.HTTP_404_NOT_FOUND)

        scenario.save()
        return Response({"status": "updated"})

    def delete_scenarios(self, request):
        ids = request.data.get("ids", [])
        Scenario.objects.filter(pk__in=ids).delete()
        return Response({"status": "deleted"})

    def create_scenario(self, request):
        # Get fields from request
        # Note: base_estimator is NOT settable here - it comes from plp_model.base_estimator
        description = request.data.get("description", "")
        target_cohort = request.data.get("target_cohort")
        outcome_cohort = request.data.get("outcome_cohort")
        tar_start = request.data.get("tar_start")
        tar_end = request.data.get("tar_end")
        parent_scenario_id = request.data.get("parent_scenario")
        use_case_id = request.data.get("use_case_id")

        # Validate required fields
        if not all([target_cohort, outcome_cohort, tar_start, tar_end, use_case_id]):
            return Response(
                {'error': 'Missing required fields: target_cohort, outcome_cohort, tar_start, tar_end, use_case_id'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            tar_start = int(tar_start)
            tar_end = int(tar_end)
        except (ValueError, TypeError):
            return Response(
                {'error': 'tar_start and tar_end must be integers'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            use_case = UseCase.objects.get(pk=use_case_id)
        except UseCase.DoesNotExist:
            return Response({'error': 'Use case not found'}, status=status.HTTP_404_NOT_FOUND)

        # Create the new scenario (name will be auto-generated on save)
        scenario = Scenario(
            name=None,  # Will be set by Scenario.save() based on plp_model
            description=description,
            target_cohort=target_cohort,
            outcome_cohort=outcome_cohort,
            tar_start=tar_start,
            tar_end=tar_end
        )

        # Handle parent scenario if provided
        if parent_scenario_id and parent_scenario_id != 'null':
            try:
                parent_scenario = Scenario.objects.get(pk=parent_scenario_id)
                scenario.parent_scenario = parent_scenario
            except Scenario.DoesNotExist:
                return Response({'error': 'Parent scenario not found'}, status=status.HTTP_404_NOT_FOUND)

        try:
            scenario.full_clean()
            scenario.save()
            scenario.use_case.add(use_case)
            return Response(
                {"status": "created", "scenario_id": str(scenario.pk)},
                status=status.HTTP_201_CREATED
            )
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

from rest_framework.decorators import api_view,permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from .import_client import Importer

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
def preview_analysis_results(request, submission_id):
    external_response = client.preview_temp_submission(submission_id)
    print(f"this is an external_response: {external_response}")
    return Response(external_response)

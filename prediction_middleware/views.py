from django.shortcuts import render
from django.views.decorators.http import require_http_methods
from django.http import HttpResponse
from rest_framework.response import Response
from .api import client
from rest_framework.views import APIView
from .models import PLPModel
# Create your views here.
@require_http_methods(["GET"])
def preview_analysis(request, datasource,submission_id):
    analysis_list = client.preview_temp_submission(datasource=datasource,submission_id=submission_id)

    return render(request, "submission_preview.html", {"analyses": analysis_list, "submission_id":submission_id,"datasource":datasource})

class ListUsers(APIView):
    """
    View to list all users in the system.

    * Requires token authentication.
    * Only admin users are able to access this view.
    """

    def get(self, request, format=None):
        """
        Return a list of all users.
        """
        names = [model.name for model in PLPModel.objects.all()]
        return Response(names)

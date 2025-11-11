from django.shortcuts import render
from .api import client


def preview_submission_results(request, analysis_id, datasource, submission_id):
    analysis_title = request.GET.get('analysis_title')
    analysis_list = client.preview_temp_submission(datasource=datasource, submission_id=submission_id)

    context = {
        "analyses": analysis_list,
        "submission_id": submission_id,
        "datasource": datasource,
        "analysis_title": analysis_title
    }
    return render(request, "preview_submission_results.html", context)

# class ListUsers(APIView):
#     """
#     View to list all users in the system.

#     * Requires token authentication.
#     * Only admin users are able to access this view.
#     """

#     def get(self, request, format=None):
#         """
#         Return a list of all users.
#         """
#         names = [model.name for model in PLPModel.objects.all()]
#         return Response(names)

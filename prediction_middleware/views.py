from django.shortcuts import render
from .api import get_user_arachne_client


def preview_submission_results(request, analysis_id, datasource, submission_id):
    analysis_title = request.GET.get('analysis_title')
    client = get_user_arachne_client(request)
    analysis_list = client.preview_temp_submission(datasource=datasource, submission_id=submission_id)

    context = {
        "analyses": analysis_list,
        "submission_id": submission_id,
        "datasource": datasource,
        "analysis_title": analysis_title
    }
    return render(request, "preview_submission_results.html", context)

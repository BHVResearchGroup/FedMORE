from django.shortcuts import render
from .api import get_user_arachne_client
from .helpers import read_model_evaluation_csv_file, restructure_evaluation_statistics
import json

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


def review_analysis(request, submission_id, analysis_id):
    task_id = request.GET.get('task_id')
    filenames = [
        "evaluationStatistics",
        "thresholdSummary",
        "demographicSummary",
        "calibrationSummary",
        "predictionDistribution",
        "covariateImportance"
    ]
    csv_data = {}
    for filename in filenames:
        csv_content = read_model_evaluation_csv_file(task_id, filename+".csv")
        csv_data[filename] = csv_content

    if "evaluationStatistics" in csv_data:
        csv_data["evaluationStatistics"] = restructure_evaluation_statistics(csv_data["evaluationStatistics"])

    context = {
        "submission_id": submission_id,
        "analysis_id": analysis_id,
        "task_id": task_id,
        "csv_data": csv_data,
    }
    return render(request, "review_analysis.html", context)

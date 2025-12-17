from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from .api import get_user_arachne_client
from .helpers import read_model_evaluation_csv_file, restructure_evaluation_statistics, prepare_threshold_summary_charts
from .models import UseCase
from .serializers import UseCaseSerializer, UseCaseDetailSerializer


@login_required
def preview_submission_results(request, analysis_id, datasource, submission_id):
    study_title = request.GET.get('study_title')
    analysis_title = request.GET.get('analysis_title')
    client = get_user_arachne_client(request)
    analysis_list = client.preview_temp_submission(datasource=datasource, submission_id=submission_id)

    context = {
        "analyses": analysis_list,
        "submission_id": submission_id,
        "datasource": datasource,
        "study_title": study_title,
        "analysis_title": analysis_title
    }
    return render(request, "preview_submission_results.html", context)


@login_required
def review_analysis(request, submission_id, analysis_id):
    task_id = request.GET.get('task_id')
    study_title = request.GET.get('study_title')
    analysis_title = request.GET.get('analysis_title')
    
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

    evaluation_statistics = {}
    if "evaluationStatistics" in csv_data:
        evaluation_statistics = restructure_evaluation_statistics(csv_data["evaluationStatistics"])
    
    threshold_charts = {}
    if "thresholdSummary" in csv_data:
        threshold_charts = prepare_threshold_summary_charts(csv_data["thresholdSummary"])
    
    context = {
        "submission_id": submission_id,
        "analysis_id": analysis_id,
        "task_id": task_id,
        "evaluation_statistics": evaluation_statistics,
        "threshold_charts": threshold_charts,
        "study_title": study_title,
        "analysis_title": analysis_title
    }
    return render(request, "review_analysis.html", context)


def imported_models(request):
    use_cases = UseCase.objects.all()
    serialized_use_cases = UseCaseSerializer(use_cases, many=True)

    context = {
        "use_cases": serialized_use_cases.data
    }
    return render(request, "imported_models.html", context)


def use_case_models(request, use_case_owner):
    try:
        use_case = UseCase.objects.get(use_case_owner=use_case_owner)
    except UseCase.DoesNotExist:
        use_case = None

    if use_case:
        use_case_detail = UseCaseDetailSerializer(use_case, context={"full_plp": True}).data

        context = {
            "models": use_case_detail["available_models"],
            "time_at_risks": use_case_detail["time_at_risks"],
            "datasource": use_case_detail["available_models"][0]["datasource"] if use_case_detail["available_models"] else None,
            "use_case_owner": use_case_owner
        }
    else:
        context = {
            "models": None,
            "time_at_risks": None,
            "datasource": None,
            "use_case_owner": use_case_owner
        }

    return render(request, "use_case_models.html", context)
from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.db.models import Case, When, IntegerField, F
from .api import get_user_arachne_client
from .helpers import get_use_case_name_from_study_title, read_model_evaluation_csv_file, restructure_evaluation_statistics, prepare_performance_charts, prepare_key_predictors
from .models import PLPModel, UseCase
from .default_use_cases import DEFAULT_USE_CASES
from .serializers import UseCaseSerializer, UseCaseDetailSerializer
# Bias & Fairness assessment is disconnected for now; uncomment to re-enable.
# from .clients import bias_client_instance
from FedMORE.settings import CERTH_API_USER, CERTH_API_PASS

def ordered_use_cases():
    """Built-in use cases in their defined order, then the ones created in the UI by code."""
    use_case_order = list(DEFAULT_USE_CASES)
    when_clauses = [When(use_case_owner=owner, then=pos) for pos, owner in enumerate(use_case_order)]
    return UseCase.objects.annotate(
        order=Case(*when_clauses, output_field=IntegerField())
    ).order_by(F('order').asc(nulls_last=True), 'use_case_owner')


@login_required
def preview_submission_results(request, analysis_id, datasource, submission_id):
    study_title = request.GET.get('study_title')
    analysis_title = request.GET.get('analysis_title')
    client = get_user_arachne_client(request)
    analysis_list = client.preview_temp_submission(datasource=datasource, submission_id=submission_id)

    # Use cases to import into: the one whose code starts the study title goes first, preselected
    use_cases = list(ordered_use_cases())
    suggested_code = get_use_case_name_from_study_title(study_title)
    suggested = next((uc for uc in use_cases if uc.use_case_owner == suggested_code), None)
    if suggested:
        use_cases.remove(suggested)
        use_cases.insert(0, suggested)

    context = {
        "analyses": analysis_list,
        "submission_id": submission_id,
        "datasource": datasource,
        "study_title": study_title,
        "analysis_title": analysis_title,
        "use_cases": use_cases,
        "suggested_use_case_id": str(suggested.id) if suggested else "",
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
    if csv_data.get("evaluationStatistics"):
        evaluation_statistics = restructure_evaluation_statistics(csv_data["evaluationStatistics"])
    
    performance_charts = prepare_performance_charts(csv_data, evaluation_statistics)

    key_predictors = prepare_key_predictors(csv_data.get("covariateImportance"))

    context = {
        "is_saved_model": False,
        "submission_id": submission_id,
        "analysis_id": analysis_id,
        "task_id": task_id,
        "evaluation_statistics": evaluation_statistics,
        "performance_charts": performance_charts,
        "key_predictors": key_predictors,
        "study_title": study_title,
        "analysis_title": analysis_title
    }
    return render(request, "review_analysis.html", context)


def imported_models(request):
    use_cases = ordered_use_cases()
    serialized_use_cases = UseCaseSerializer(use_cases, many=True, context={"pdf_report": True})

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

        scenarios = use_case.scenarios.all().select_related('plp_model').prefetch_related('use_case').order_by('plp_model__analysis_folder_name')
        
        context = {
            "models": use_case_detail["available_models"],
            "scenarios": scenarios.order_by('plp_model__analysis_folder_name'),
            "time_at_risks": use_case_detail["time_at_risks"],
            "datasource": use_case_detail["available_models"][0]["datasource"] if use_case_detail["available_models"] else None,
            "use_case_owner": use_case_owner,
            "use_case_id": str(use_case.id),
            "CERTH_API_USER": CERTH_API_USER,
            "CERTH_API_PASS": CERTH_API_PASS
        }
    else:
        context = {
            "models": None,
            "scenarios": None,
            "time_at_risks": None,
            "datasource": None,
            "use_case_owner": use_case_owner,
            "use_case_id": None,
            "CERTH_API_USER": CERTH_API_USER,
            "CERTH_API_PASS": CERTH_API_PASS
        }

    return render(request, "use_case_models.html", context)


def saved_models_review_analysis(request, use_case_owner, model_pk):
    filenames = [
        "evaluationStatistics",
        "thresholdSummary",
        "demographicSummary",
        "calibrationSummary",
        "predictionDistribution",
        "covariateImportance"
    ]
    model = PLPModel.objects.get(pk=model_pk)
    analysis_id = model.analysis_folder_name
    csv_data = {}
    for filename in filenames:
        csv_content = read_model_evaluation_csv_file(f"model_{model_pk}", filename+".csv", subfolder_name='saved_model_evaluation', results_folder='')
        csv_data[filename] = csv_content

    evaluation_statistics = {}
    if csv_data.get("evaluationStatistics"):
        evaluation_statistics = restructure_evaluation_statistics(csv_data["evaluationStatistics"])
    
    performance_charts = prepare_performance_charts(csv_data, evaluation_statistics)

    key_predictors = prepare_key_predictors(csv_data.get("covariateImportance"), model.base_estimator)

    # Bias & Fairness assessment is disconnected for now; uncomment to re-enable.
    # raw_plots = bias_client_instance.get_bias_assessment_plots(model_pk)
    # bias_assessment_plots = {k.replace('_', ' ').title(): v for k, v in raw_plots.items()}

    context = {
        "is_saved_model": True,
        "use_case_owner": use_case_owner,
        "analysis_id": analysis_id,
        "evaluation_statistics": evaluation_statistics,
        "performance_charts": performance_charts,
        "key_predictors": key_predictors,
        # "bias_assessment_plots": bias_assessment_plots
    }
    return render(request, "review_analysis.html", context)
from django.shortcuts import render
# Map slugified keys from frontend to original names
from django.template.defaultfilters import slugify


def patient_stratification(request):
    outcomes = [
        'Outcome 1',
        'Outcome 2',
        'Outcome 3',
    ]
    target_cohorts = {
        'Target Cohort 1': {'description': 'Description 1', 'subcategories': [{'Subcategory 1': 'Description 1.1'}, {'Subcategory 2': 'Description 1.2'}]},
        'Target Cohort 2': {'description': 'Description 2', 'subcategories': []},
        'Target Cohort 3': {'description': 'Description 3', 'subcategories': []},
        'Target Cohort 4': {'description': 'Description 4', 'subcategories': []},
        'Target Cohort 5': {'description': 'Description 5', 'subcategories': []},
    }

    context = {
        'view_name': 'stratification',
        'outcomes': outcomes,
        'target_cohorts': target_cohorts
    }
    return render(request, 'demoUI/patient_stratification.html', context=context)


# def patient_analysis_engine(request):
#     adjustable_params = {
#         'systolic blood pressure': {'description': 'greater than X mmHg', 'value': 'yes'},
#         'LDL Cholesterol': {'description': 'less than Y', 'value': 'no'},
#         'Smoking status': {'description': 'smoker', 'value': 'yes'},
#         'BMI': {'description': 'less than Y', 'value': 'yes'},
#         'age': {'description': 'greater than X years', 'value': 'no'},
#     }
#     context = {
#         'view_name': 'analysis_engine',
#         'adjustable_params': adjustable_params
#     }
#     return render(request, 'demoUI/patient_analysis_engine.html', context=context)


def patient_analysis_engine(request):
    base_params = {
        'covariate_1': {
            'name': 'Covariate name 1',
            'covariate_id': 'Cov ID 1',
            'baseline_value': 'Original cov value 1',
        },
        'covariate_2': {
            'name': 'Covariate name 2',
            'covariate_id': 'Cov ID 2',
            'baseline_value': 'Original cov value 2',
        },
        'covariate_3': {
            'name': 'Covariate name 3',
            'covariate_id': 'Cov ID 3',
            'baseline_value': 'Original cov value 3',
        },
        'covariate_4': {
            'name': 'Covariate name 4',
            'covariate_id': 'Cov ID 4',
            'baseline_value': 'Original cov value 4',
        },
    }

    selected_values = request.GET.dict()
    adjustable_params = {}

    for key, info in base_params.items():
        input_name = f"modified-{slugify(key)}"
        selected_value = selected_values.get(input_name, '')
        adjustable_params[key] = {
            'name': info['name'],
            'covariate_id': info['covariate_id'],
            'input_name': input_name,
            'modified_value': selected_value,
            'baseline_value': info['baseline_value']
        }

    treatment_options = [
        {
            'target_cohort': 'Target cohort',
            'target_cohort_description': 'target cohort description.',
            'outcome_cohort': 'Outcome cohort',
            'outcome_cohort_description': 'outcome cohort description.',
            'base_params': base_params,
            'modified_params': adjustable_params,
            'baseline_prediction': 'original prediction',
            'modified_prediction': 'modified prediction',
        }
    ]

    context = {
        'view_name': 'analysis_engine_predictions',
        'time_at_risk': 'Time at risk',
        'treatment_options': treatment_options
    }
    return render(request, 'demoUI/patient_stratification.html', context=context)

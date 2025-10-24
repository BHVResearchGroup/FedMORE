from django.shortcuts import render
# Map slugified keys from frontend to original names
from django.template.defaultfilters import slugify


def patient_stratification(request):
    outcomes = [
        'Risk of stroke (ischemic or hemorrhagic)',
        'Risk of ischemic stroke',
        'Risk of hemorrhagic stroke',
        'Risk of death by stroke or CVD'
    ]
    target_cohorts = {
        'No treatment': {'description': 'The model considers people that have not taken any of the medication included in the four categories', 'subcategories': []},
        'Antihypertensive agents and combinations': {'description': 'Indicative subcategories: Angiotensin II receptor blockers (ARBs), plain (21601823), ACE- inhibitors (21601783)', 'subcategories': ['ARBs', '21601823', '21601783']},
        'Hypolipidemic agents and combinations': {'description': 'Indicative subcategories: Statins (21601855), Fibrates (21601864)', 'subcategories': ['21601855', '21601664']},
        'Anti diabetic agents and combinations': {'description': 'Indicative subcategories: Biguanides (21600745), GLP-1 (1123618)', 'subcategories': ['21600745', '1123618']},
        'Antithrombotic agents': {'description': 'Direct thrombin inhibitors (21601019), Antiplatelet (21600985)', 'subcategories': ['21601019', '21600985']},
        'All drugs': {'description': 'Categories 1,2, 3 and 4', 'subcategories': []}
    }

    context = {
        'view_name': 'stratification',
        'outcomes': outcomes,
        'target_cohorts': target_cohorts
    }
    return render(request, 'demoUI/patient_stratification.html', context=context)


def patient_analysis_engine(request):
    adjustable_params = {
        'systolic blood pressure': {'description': 'greater than X mmHg', 'value': 'yes'},
        'LDL Cholesterol': {'description': 'less than Y', 'value': 'no'},
        'Smoking status': {'description': 'smoker', 'value': 'yes'},
        'BMI': {'description': 'less than Y', 'value': 'yes'},
        'age': {'description': 'greater than X years', 'value': 'no'},
    }
    context = {
        'view_name': 'analysis_engine',
        'adjustable_params': adjustable_params
    }
    return render(request, 'demoUI/patient_analysis_engine.html', context=context)


def patient_analysis_engine_predictions(request):
    base_params = {
        'systolic blood pressure': {'description': 'greater than X mmHg', 'value': 'yes'},
        'LDL Cholesterol': {'description': 'less than Y', 'value': 'no'},
        'Smoking status': {'description': 'smoker', 'value': 'yes'},
        'BMI': {'description': 'less than Y', 'value': 'yes'},
        'age': {'description': 'greater than X years', 'value': 'no'},
    }

    selected_values = request.GET.dict()
    adjustable_params = {}

    for key, info in base_params.items():
        slug = slugify(key)
        selected_value = selected_values.get(slug, 'no')  # default if missing
        adjustable_params[key] = {
            'description': info['description'],
            'value': selected_value
        }

    treatment_options = [
        {
            'treatment': 'Antihypertensive agents and combinations',
            'description': 'Indicative subcategories: Angiotensin II receptor blockers (ARBs), plain (21601823), ACE- inhibitors (21601783)',
            'adjustable_params': base_params,
            'prediction': 'XX%',
            'baseline': True
        },
        {
            'treatment': 'Antihypertensive agents and combinations',
            'description': 'Indicative subcategories: Angiotensin II receptor blockers (ARBs), plain (21601823), ACE- inhibitors (21601783)',
            'adjustable_params': adjustable_params,
            'prediction': 'YY%',
            'baseline': False
        }
    ]

    context = {
        'view_name': 'analysis_engine_predictions',
        'time_at_risk': 'Long Term (10 years)',
        'treatment_options': treatment_options
    }
    return render(request, 'demoUI/patient_stratification.html', context=context)


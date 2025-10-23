from django.shortcuts import render
# Map slugified keys from frontend to original names
from django.template.defaultfilters import slugify


def patient_stratification(request):
    context = {
        'view_name': 'stratification'
    }
    return render(request, 'demoUI/patient_stratification.html', context=context)

def patient_analysis_engine(request):
    adjustable_params = {
        'systolic blood pressure': {'description': 'greater than X mmHg, less than Y mmHg', 'value': 'yes'},
        'LDL Cholesterol': {'description': 'greater than X, less than Y', 'value': 'no'},
        'Smoking status': {'description': 'smoker/non-smoker', 'value': 'yes'},
        'BMI': {'description': 'greater than X, less than Y', 'value': 'yes'},
        'age': {'description': 'greater than X years, less than Y years', 'value': 'no'},
    }
    context = {
        'view_name': 'analysis_engine',
        'adjustable_params': adjustable_params
    }
    return render(request, 'demoUI/patient_analysis_engine.html', context=context)


def patient_analysis_engine_predictions(request):
    base_params = {
        'systolic blood pressure': {'description': 'greater than X mmHg, less than Y mmHg', 'value': 'yes'},
        'LDL Cholesterol': {'description': 'greater than X, less than Y', 'value': 'no'},
        'Smoking status': {'description': 'smoker/non-smoker', 'value': 'yes'},
        'BMI': {'description': 'greater than X, less than Y', 'value': 'yes'},
        'age': {'description': 'greater than X years, less than Y years', 'value': 'no'},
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


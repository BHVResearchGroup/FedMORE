from django.shortcuts import render

# Create your views here.
def patient_stratification(request):
    return render(request, 'demoUI/patient_stratification.html')

def patient_analysis_engine(request):
    return render(request, 'demoUI/patient_analysis_engine.html')

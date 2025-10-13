from celery import shared_task
from django.core.files.storage import default_storage
import os
import time 
import zipfile
from .helpers import extract_analysis_folder, prepare_plp_prediction_script,prepare_plp_viewer_script
from .models import PLPModel
from PREPARE_predictions.settings import MEDIA_ROOT, R_SCRIPT_DIR
from prediction_middleware.helpers import *
import shutil
import docker
import json

socket_path = 'unix:///var/run/docker.sock'

# Create the Docker client with the custom socket path
client = docker.DockerClient(base_url=socket_path)

# Replace with your container name or ID
container = client.containers.get("middleware-hades")


@shared_task(bind=True)
def get_prediction(self, zip_file, model_pk):
    

    dest_path = os.path.join(MEDIA_ROOT,'plpData',self.request.id)
    with zipfile.ZipFile(zip_file, 'r') as zip_ref:
        zip_ref.extractall(dest_path)

    
    # copy the predict.R 
    prediction_script = os.path.join(R_SCRIPT_DIR,'get_prediction.R')
    shutil.copy(prediction_script,os.path.join(dest_path,'features') )
    print('going to extract analysis_fodler ')
    extract_analysis_folder(model_pk, os.path.join(dest_path,'features'))
    prepare_plp_prediction_script(self.request.id, model_pk)
    
    docker_command = f'Rscript /home/ohdsi/media/plpData/{self.request.id}/features/get_prediction.R'
    exec_log = container.exec_run(docker_command, stdout=True, stderr=True)

    while not os.path.exists(os.path.join(dest_path,'features','results.json')):
        print("File not found, waiting...")
        print(exec_log)
        time.sleep(2)  # Check every second
    
    with open(os.path.join(dest_path,'features','results.json'), 'r') as file:
        data = json.load(file)  # Parses the JSON file into a Python dictionary or list
    patient_id = data[0]['subjectId']
    score = data[0]['score']    

    return {"patient_id":patient_id, "score":score}


@shared_task(bind=True)
def get_custom_prediction(self ,model_pk, coefficients_json):
    plp_model = PLPModel.objects.get(pk=model_pk)
    zip_file = os.path.join(MEDIA_ROOT,'models',plp_model.file.name.split('/')[1])

    dest_path = os.path.join(MEDIA_ROOT,'plpData',self.request.id)
    
    extract_analysis_folder(model_pk, os.path.join(dest_path,'features'))
    extract_plpData_folder(model_pk, os.path.join(dest_path,'features'))

    shutil.copy(os.path.join(MEDIA_ROOT,'custom_plpData','custom_patient.rds'),
                os.path.join(os.path.join(dest_path,'features'),'patient.rds'))
    shutil.copy(os.path.join(MEDIA_ROOT,'custom_plpData','custom_patient.rds'),
            os.path.join(dest_path,'patient.rds'))

    prediction_script = os.path.join(R_SCRIPT_DIR,'get_prediction.R')
    shutil.copy(prediction_script,os.path.join(dest_path,'features') )
    print('going to extract analysis_fodler ')
    prepare_plp_prediction_script(self.request.id, model_pk)
    covariate_adapter = CovariateAdapter(plp_model = plp_model, task_id=self.request.id)
    covariate_adapter.prepare_covariates(coefficients_json)
    docker_command = f'Rscript --vanilla /home/ohdsi/media/plpData/{self.request.id}/features/custom_covariates.R'
    time.sleep(3)
    exec_log = container.exec_run(docker_command, stdout=True, stderr=True)
    docker_command = f'Rscript /home/ohdsi/media/plpData/{self.request.id}/features/get_prediction.R'
    exec_log = container.exec_run(docker_command, stdout=True, stderr=True)

    while not os.path.exists(os.path.join(dest_path,'features','results.json')):
        print("File not found, waiting...")
        print(exec_log)
        time.sleep(2)  # Check every second
    
    with open(os.path.join(dest_path,'features','results.json'), 'r') as file:
        data = json.load(file)  # Parses the JSON file into a Python dictionary or list
    patient_id = data[0]['subjectId']
    score = data[0]['score']    

    return {"patient_id":patient_id, "score":score}



@shared_task(bind=True)
def run_shiny_app(self, analysis_name):
    dest_path = os.path.join(MEDIA_ROOT,'plpData',self.request.id)
    if zipfile.is_zipfile(file_path):
        with zipfile.ZipFile(file_path, 'r') as zip_ref:
            zip_ref.extractall(dest_path)

    # copy plp_viewer.r 
    prediction_script = os.path.join(R_SCRIPT_DIR,'plp_viewer.R')
    shutil.copy(prediction_script,dest_path)
    # prepare_plp_viewer.r 
    prepare_plp_viewer_script(os.path.join(dest_path,'plp_viewer.R'),model_name)
    # exec_run with docker client
#    docker_command = f'Rscript /home/ohdsi/media/plpData/{self.request.id}/{model_name}/plp_viewer.R'
#    exec_log = container.exec_run(docker_command, stdout=True, stderr=True)
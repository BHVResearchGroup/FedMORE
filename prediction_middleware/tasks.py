from celery import shared_task
from django.core.files.storage import default_storage
import os
import time 
import zipfile
from .helpers import extract_analysis_folder, prepare_plp_prediction_script
from PREPARE_predictions.settings import MEDIA_ROOT, R_SCRIPT_DIR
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
    
    extract_analysis_folder(model_pk, os.path.join(dest_path,'features'))
    prepare_plp_prediction_script(self.request.id, model_pk)
    
    docker_command = f'Rscript /home/ohdsi/media/plpData/{self.request.id}/features/get_prediction.R'
    exec_log = container.exec_run(docker_command, stdout=True, stderr=True)

    while not os.path.exists(os.path.join(dest_path,'features','results.json')):
        print("File not found, waiting...")
        time.sleep(1)  # Check every second
    
    with open(os.path.join(dest_path,'features','results.json'), 'r') as file:
        data = json.load(file)  # Parses the JSON file into a Python dictionary or list
    patient_id = data[0]['subjectId']
    score = data[0]['score']    

    return {"patient_id":patient_id, "score":score}
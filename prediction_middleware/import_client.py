import requests
import time
import os
import re
from django.core.cache import cache
from PREPARE_predictions.settings import ARACHNE_USERNAME, ARACHNE_PASSWORD, ARACHNE_URL, MEDIA_ROOT
import logging
logger = logging.getLogger(__name__)
import jwt
import tempfile
import shutil
import json
import zipfile
import pandas as pd
from django.core.files import File
from django.db import IntegrityError
from .models import PLPModel
import datetime
from .models import PLPModel
from django.core.files.storage import default_storage
class Importer:
    def __init__(self):
        self.base_url = ARACHNE_URL
        self.login_url = "/api/v1/auth/login"
        self.logout_url = "/api/v1/auth/logout"
        self.session = requests.Session()
        self.decoding_algorithm ='HS512'
        self.login_payload = {
            "username": ARACHNE_USERNAME,
            "password": ARACHNE_PASSWORD
        }
        self.token = None
        self.token_expiry_time = None
        self.authenticate()
        self.temp_dir = tempfile.mkdtemp(prefix='prepare_tmp_', dir='/tmp')


    def logout(self):
        try:
            logout_response = self.session.post(f"{self.base_url}{self.logout_url}",verify=False, headers={"Content-Type": "application/json"})
            logger.debug(f"Logout Response: {logout_response.json()}")
        except Exception as e:
            logger.info('Something went wrong')
            logger.debug(e)

    def token_is_valid(self):
        try:
            if time.time()<self.token_expiry_time:
                print('need to re-authenticate')
                self.authenticate()
                return True
        except:
            return False

    def authenticate(self):
        try:
            response = self.session.post(f'{self.base_url}{self.login_url}', json=self.login_payload,verify=False)
            if response.status_code == 200:
                data = response.json()
                self.token = data['result']['token']
                decoded_jwt_token = jwt.decode(self.token, options={"verify_signature": False})
                expires_in = decoded_jwt_token['exp']
                self.token_expiry_time =  decoded_jwt_token['exp']

                cache.set(self.token, self.token, timeout=expires_in)
                cache.set(self.token_expiry_time, self.token_expiry_time, timeout=expires_in)

            else:
                logger.debug(f"Something went wrong with the authentication: status code: {response.status_code}")
                logger.debug(f"{response.json}")
        except Exception as e:
            print(f'something went wrong: {e}')
            logger.debug(f"{e}")

    def get_token(self):
        token = cache.get(self.token)
        expiry_time = cache.get(self.token_expiry_time, 0)

        if not token or time.time() >= expiry_time:
            self.authenticate()
            token = cache.get(self.token)
        return token

    def get_headers(self, type):
        if type=='zip':
            return {
                "Arachne-Auth-Token": f'{self.get_token()}',
                'Content-Type': 'application/zip, application/octet-stream',  # Typically for JSON payloads
                'Accept': 'application/zip',
            }
        else:
            return {
                "Arachne-Auth-Token": f'{self.get_token()}',
                'Accept': '*/*',
            }

    def get_organization_list(self):
        endpoint = "/api/v1/user-management/organizations"
        return self.session.get(f'{self.base_url}{endpoint}', headers=self.get_headers('json'),verify=False,)


    def get_studies(self):
        while self.token_is_valid():
            endpoint = "/api/v1/study-management/studies"
            results = self.session.get(f'{self.base_url}{endpoint}', headers=self.get_headers('json'),verify=False,)
            studies=results.json()['result']['content']
            for study in studies:
                study_datasources, analyses = self.get_study_information(str(study['id']))
                study['datasources'] = study_datasources
                study["analyses"] = analyses
                study["arachne_url"] = f"{ARACHNE_URL}/study-manager/studies/{study['id']}"
            return studies
        print('not valid')


    def get_study_information(self, study_id):
        while self.token_is_valid():
            endpoint = f"/api/v1/study-management/studies/{study_id}"
            results = self.session.get(f'{self.base_url}{endpoint}', headers=self.get_headers('json'),verify=False,)
            information = results.json()
            datasources = information['dataSources']
            for datasource in datasources:
                datasource["arachne_url"]= f"{ARACHNE_URL}/data-catalog/data-sources/{datasource['id']}/profile"
            analyses = information["analyses"]
            for analysis in analyses:
                analysis["arachne_url"] = f"{ARACHNE_URL}/analysis-execution/analyses/{analysis['id']}"
                analysis['valid_submissions'] = self.get_analysis_submission(analysis_id=analysis['id'])
                analysis['submission_url'] = f"/api/analysis/{analysis['id']}/submissions"
            return datasources, analyses

    def get_analysis_submission(self, analysis_id):
        while self.token_is_valid():
            endpoint = f"/api/v1/analysis-management/analyses/{analysis_id}/submission-groups"
            results = self.session.get(f'{self.base_url}{endpoint}', headers=self.get_headers('json'),verify=False,)
            contents = results.json()['content']
            valid_submissions = []
            for content in contents:
                for submission in content['submissions']:
                    valid_submission = {}
                    if submission['status']['value'] == 'IN_PROGRESS' or submission['status']['value'] == 'EXECUTED_PUBLISHED':
                        valid_submission['id'] = submission["id"]
                        valid_submission['datasource'] = f"{submission['dataSource']['dataNode']['name']}.{submission['dataSource']['name']}"
                    if "resultFilesCount" in submission.keys() and submission["resultFilesCount"]:
                        valid_submissions.append(valid_submission)

            return valid_submissions

    def download_temp_submission(self, submission_id):
        cache_key = f"submission_tmp_path_{submission_id}"
        extracted_dir = cache.get(cache_key)

        if extracted_dir and os.path.exists(extracted_dir):
            # Already extracted and still exists
            extracted_files = []
            for root, _, files in os.walk(extracted_dir):
                for file in files:
                    extracted_files.append(os.path.relpath(os.path.join(root, file), extracted_dir))
            return extracted_dir, extracted_files

        try:
            while self.token_is_valid():  
                print('downloading')# Download and extract
                endpoint = f"/api/v1/analysis-management/submissions/{submission_id}/results/all"
                results = self.session.get(
                    f'{self.base_url}{endpoint}',
                    headers=self.get_headers('zip'),
                    verify=False,
                )
                zip_path = os.path.join(self.temp_dir, f"{submission_id}.zip")

                # Save the downloaded ZIP to file
                with open(zip_path, "wb") as f:
                    print('saving the zip file locally')
                    f.write(results.content)

                # Extract ZIP
                extract_path = os.path.join(self.temp_dir, f"{submission_id}_extracted")
                os.makedirs(extract_path, exist_ok=True)
                with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                    zip_ref.extractall(extract_path)
                    extracted_files = zip_ref.namelist()
                print('extracting zip')
                # Cache the path
                
                cache.set(cache_key, extract_path, timeout=60 * 60)
                print(f'setting cache to {cache_key} | {extract_path}')
                return extract_path, extracted_files

        except Exception as e:
            print(f"Error: {e}")
            return None, []


    def preview_temp_submission(self, datasource,submission_id):
        """
            this endpoint will be used to retrieve information about the submissions
            of a study. Information that should be desplayd is the following:
            - datasource that was used for training.
            - population settings
                - TargeCohort (preferable name)
                - OutcomeCohort (preferable name)
                - TAR
            - Base Estimator
                - Name
                - Settings

            once imported the user will be able to revicew
            multiple metrics concenting the performacnce of the trained model
        """

        temp_submission_zip_dir, zip_contents = self.download_temp_submission(submission_id)
        analysis_list = self.extract_unique_analysis_tags(temp_submission_zip_dir)
        for analysis in analysis_list:
            analysis_id = analysis['analysisId']
            analysis['base_estimator_name'] = self.extract_base_estimator_name(temp_submission_zip_dir,analysis['analysisId'])
            analysis['tar'] = self.extract_tar(temp_submission_zip_dir,analysis['analysisId'])  
            analysis['datasource'] = datasource
            analysis['review_link'] = f'/api/submissions/preview/{datasource}/{submission_id}/{analysis_id}'
        return analysis_list
    
    def review_temp_submission_analysis(self, datasource, submission_id, analysis_name):
        temp_submission_zip_dir, zip_contents = self.download_temp_submission(submission_id)
        analysis_list = self.extract_unique_analysis_tags(temp_submission_zip_dir)
        # check if analysis_name exists
        for zip_content in zip_contents:
            if analysis_name in zip_content:   
                print(f'Exists going to spin a celery task')
            else:
                print(f'{analysis_name} is not in zip_contenst')
                print(zip_contents)


    def extract_unique_analysis_tags(self, submission_dir):
        submission_results_settings_csv_dir = os.path.join(submission_dir, 'my_results','settings.csv')
        df = pd.read_csv(submission_results_settings_csv_dir)
        result = json.loads(df[['analysisId','targetName','outcomeName']].to_json(orient='records'))
        return result # optional: sort results


    def extract_base_estimator_name(self, submision_zip_dir, submission_analysis_id):
        submission_trained_model_dir = os.path.join(submision_zip_dir,"my_results",submission_analysis_id,"plpResult/model/settings.json")
        with open(submission_trained_model_dir, "r") as f:
            data = json.load(f)
            base_estimator_name = data["value"][7]["value"][1]["attributes"]["settings"]["value"][7]["value"][0]
        return base_estimator_name

    def extract_tar(self, submision_zip_dir, submission_analysis_id):
        submission_trained_model_dir = os.path.join(submision_zip_dir,"my_results",submission_analysis_id,"plpResult/model/settings.json")
        with open(submission_trained_model_dir, "r") as f:
            data = json.load(f)
            tar = data["value"][6]["value"][7]["value"][0]
        return tar+1

    def extract_plp_data_location(self, submission_dir, analysis_id):
        submission_results_settings_csv_dir = os.path.join(submission_dir, 'my_results','settings.csv')
        df = pd.read_csv(submission_results_settings_csv_dir)
        df = df.loc[df['analysisId']==analysis_id]
        
        result = os.path.join('my_results',f"{json.loads(df[['dataLocation']].to_json(orient='records'))[0]['dataLocation']}")
        return result # optional: sort results
        
        
    def extract_plp_base_model_name(self, submission_dir):
        """
            Each PLP package exported through Atlas, is exported with a name (e.g: fl, gibleed).
            When we train the model, the Main.R file is executed which install the package on hades. 
            
            This function parses the Main.R file to find the name of the package, this information is crucial
            the model inference since we need some files to get the patient's features.
        """
        main_r_file_path = os.path.join(submission_dir, 'Main.R')
            
        pattern = re.compile(r'remotes::install_local\(\s*["\'](?:\./)?([^"\']+)["\']')
        packages = []

        with open(main_r_file_path, 'r', encoding='utf-8') as file:
            for line in file:
                match = pattern.search(line)
                if match:
                    packages.append(match.group(1))

        return packages[0]
        
    def save_plp_model_from_tmp(self, submission_id, submission_analysis_id, datasource):
        try:
            cache_key = f"submission_tmp_path_{submission_id}"
            temp_submission_zip_path = cache.get(cache_key)
            if not temp_submission_zip_path:
                raise ValueError("Temp path not found in cache.")
        except Exception as e:
            print(f"Error retrieving temp path: {e}")
            return None

        base_estimator = self.extract_base_estimator_name(
            submision_zip_dir=temp_submission_zip_path,
            submission_analysis_id=submission_analysis_id
        )
        federated_model = False
        target_cohort = outcome_cohort = None

        analysis_tags = self.extract_unique_analysis_tags(submission_dir=temp_submission_zip_path)
        for analysis in analysis_tags:
            if analysis['analysisId'] == submission_analysis_id:
                target_cohort = analysis['targetName']
                outcome_cohort = analysis['outcomeName']
                break

        if not all([base_estimator, target_cohort, outcome_cohort]):
            raise ValueError("Missing required model metadata.")

        zip_file_path = os.path.join(os.path.dirname(temp_submission_zip_path), f"{submission_id}.zip")

        # Check for duplicate before saving
        relative_name = f"models/submission_{submission_id}.zip"

        # Step 1: Create and save the model without a file
        model = PLPModel(
            federated_model=federated_model,
            base_estimator=base_estimator,
            target_cohort=target_cohort,
            analysis_folder_name=submission_analysis_id,
            outcome_cohort=outcome_cohort,
            plp_package_name = self.extract_plp_base_model_name(temp_submission_zip_path),
            plp_data_path= self.extract_plp_data_location(temp_submission_zip_path, submission_analysis_id),
            datasource=datasource,
            uploaded_at=datetime.datetime.now()
        )
        model.save()

        # Step 2: Open and let Django handle file saving
        if not default_storage.exists(relative_name):
            print(f"{relative_name} does not exist, saving new file...")
            with open(zip_file_path, 'rb') as f:
                django_file = File(f)
                model.file.save(relative_name, django_file, save=True)
        else:
            print(f"{relative_name} already exists, attaching existing file to model...")
            # Only associate the file path with the model (without saving a new one)
            model.file.name = relative_name
            model.save(update_fields=['file'])
        return "OK"


    def post(self, endpoint, data):
        return self.session.post(f'{self.base_url}{endpoint}', json=data, headers=self.get_headers())


    
    
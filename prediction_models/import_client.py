import requests
import time
import os   
from PREPARE_predictions.settings import ARACHNE_USERNAME, ARACHNE_PASSWORD, ARACHNE_URL
import logging
logger = logging.getLogger(__name__)
import jwt
import tempfile
import zipfile
import re
from django.core.cache import cache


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
        self.temp_dir = tempfile.mkdtemp(prefix='prepare_tmp_', dir=os.getcwd())

        
    def logout(self):
        try:
            logout_response = self.session.post(f"{self.base_url}{self.logout_url}",verify=False, headers={"Content-Type": "application/json"})
            logger.debug(f"Logout Response: {logout_response.json()}")
        except Exception as e:
            logger.info('Something went wrong')
            logger.debug(e)


    def authenticate(self):
        print(f"authenticating")
        try:
            response = self.session.post(f'{self.base_url}{self.login_url}', json=self.login_payload,verify=False)
            if response.status_code == 200:
                data = response.json()
                self.token = data['result']['token']
                decoded_jwt_token = jwt.decode(self.token, options={"verify_signature": False})
                expires_in = decoded_jwt_token['exp']
                expiry_time = time.time() + expires_in
                
                cache.set(self.token, self.token, timeout=expires_in)
                cache.set(self.token_expiry_time, expiry_time, timeout=expires_in)

            else:
                print(f'authentication status : {response.status_code}')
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
        endpoint = "/api/v1/study-management/studies"
        results = self.session.get(f'{self.base_url}{endpoint}', headers=self.get_headers('json'),verify=False,)
        print(results)
        studies=results.json()['result']['content']
        for study in studies:
            study_datasources, analyses = self.get_study_information(str(study['id']))
            study['datasources'] = study_datasources
            study["analyses"] = analyses
            study["arachne_url"] = f"{ARACHNE_URL}/study-manager/studies/{study['id']}"
        return studies


    def get_study_information(self, study_id):
        endpoint = f"/api/v1/study-management/studies/{study_id}"
        results = self.session.get(f'{self.base_url}{endpoint}', headers=self.get_headers('json'),verify=False,)
        information = results.json()
        print(information)
        datasources = information['dataSources']
        for datasource in datasources:
            datasource["arachne_url"]= f"{ARACHNE_URL}/data-catalog/data-sources/{datasource['id']}/profile"
        analyses = information["analyses"]
        for analysis in analyses:
            analysis["arachne_url"] = f"{ARACHNE_URL}/analysis-execution/analyses/{analysis['id']}"
            analysis['valis_submissions'] = self.get_analysis_submission(analysis_id=analysis['id'])
        print(f"study: {study_id} has {len(datasources)}")
        
        return datasources, analyses
        
    def get_analysis_submission(self, analysis_id):
        endpoint = f"/api/v1/analysis-management/analyses/{analysis_id}/submission-groups"
        results = self.session.get(f'{self.base_url}{endpoint}', headers=self.get_headers('json'),verify=False,)
        contents = results.json()['content']
        valid_submissions = []
        for content in contents:
            for submission in content['submissions']:
                valid_submission = {}
                if submission['status']['value'] == 'IN_PROGRESS' or submission['status']['value'] == 'COMPLETED':
                    valid_submission['id'] = submission["id"]
                    valid_submission['datasource'] = f"{submission['dataSource']['dataNode']['name']}.{submission['dataSource']['name']}"
                if "resultFilesCount" in submission.keys() and submission["resultFilesCount"]:
                    valid_submissions.append(valid_submission)
        print(f"these are the valid submissions: {valid_submissions}") 
        
        return valid_submissions

    def download_temp_submission(self, submission_id):
        endpoint = f"/api/v1/analysis-management/submissions/{submission_id}/results/all"
        results = self.session.get(f'{self.base_url}{endpoint}', headers=self.get_headers('zip'),verify=False,)

        try:
            zip_path = os.path.join(self.temp_dir, f"{submission_id}.zip")

            # Save the downloaded ZIP to a temporary file
            with open(zip_path, "wb") as f:
                f.write(results.content)

            # Extract contents
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                zip_ref.extractall(self.temp_dir)
                extracted_paths = zip_ref.namelist()
                print(extracted_paths)

            return zip_path, extracted_paths    
        except Exception as e: 
            print(e)
    
    
    def preview_temp_submission(self, submission_id):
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
        analysis_list = self.extract_unique_analysis_tags(zip_contents)
        return analysis_list

    def extract_unique_analysis_tags(self, string_list):
        pattern = re.compile(r'\bAnalysis_(\d+)\b')
        matches = set()

        for s in string_list:
            found = pattern.findall(s)
            for num in found:
                matches.add(f"Analysis_{num}")

        return sorted(matches)  # optional: sort results


    def extract_base_estimator(self, submision_zip_dir, submission_analysis_id):
        

    def import_submission(self, submission_id):

        """
            This is an ednpoint that is used to import a specific submission, into the platofrm
            as a model object. Most of the information from the review phase should be passed as meta information 
            to the model. 

            After downloading the zip file from arachne, we should save it under the following path convention 

            arachne_submissions/<submission_id>/<extracted_files>

            after extracting the files we should parse them
        """



    def post(self, endpoint, data):
        return self.session.post(f'{self.base_url}{endpoint}', json=data, headers=self.get_headers())

import requests, time, datetime, os, re, jwt, tempfile, json, zipfile, logging
import pandas as pd
from django.core.cache import cache
from django.core.files import File
from django.core.files.storage import default_storage
from PREPARE_predictions.settings import ARACHNE_USERNAME, ARACHNE_PASSWORD, ARACHNE_URL
from prediction_middleware.models import PLPModel

# To be removed after setting all verify=True in requests
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

logger = logging.getLogger(__name__)

class ArachneClient:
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
        self.temp_dir = tempfile.mkdtemp(prefix='prepare_tmp_', dir='/tmp')
        self.authenticate()

    def authenticate(self):
        try:
            response = self.session.post(f"{self.base_url}{self.login_url}", json=self.login_payload, verify=False)
            response.raise_for_status()
            data = response.json()
            self.token = data['result']['token']
            decoded = jwt.decode(self.token, options={"verify_signature": False})
            self.token_expiry_time = decoded['exp']
            # cache.set("arachne_token", self.token, timeout=self.token_expiry_time - time.time())
            # cache.set("arachne_token_expiry", self.token_expiry_time, timeout=self.token_expiry_time - time.time())
            logger.info("Authenticated successfully.")
        except Exception as e:
            logger.exception(f"Authentication error: {e}")
            raise

    def token_is_valid(self):
        """Check if token is still valid; reauthenticate if expired."""
        if not self.token or not self.token_expiry_time or time.time() >= self.token_expiry_time:
            logger.info("Token expired or missing — reauthenticating.")
            self.authenticate()
        return True

    def get_headers(self, type):
        self.token_is_valid()  # ensure token is fresh or re-authenticated
        auth_header = f"{self.token}"
        if type=='zip':
            return {
                "Arachne-Auth-Token": auth_header,
                'Content-Type': 'application/zip, application/octet-stream',  # Typically for JSON payloads
                'Accept': 'application/zip',
            }
        else:
            return {
                "Arachne-Auth-Token": auth_header,
                'Accept': '*/*',
            }
        
    def logout(self):
        try:
            self.session.post(f"{self.base_url}{self.logout_url}", verify=False, headers={"Content-Type": "application/json"})
            logger.info("Logged out successfully.")
        except Exception as e:
            logger.exception(f"Logout failed: {e}")

    def get_organization_list(self):
        endpoint = "/api/v1/user-management/organizations"
        return self.session.get(f'{self.base_url}{endpoint}', headers=self.get_headers('json'), verify=False)

    def get_studies(self):
        self.token_is_valid()  # ensure token is fresh or re-authenticated

        endpoint = "/api/v1/study-management/studies"
        try:
            results = self.session.get(
                f"{self.base_url}{endpoint}",
                headers=self.get_headers('json'),
                verify=False
            )
            results.raise_for_status()  # raise HTTPError for non-200
            studies = results.json()['result']['content']
        except Exception as e:
            logger.exception(f"Failed to fetch studies: {e}")
            return []

        for study in studies:
            ds, analyses = self.get_study_information(str(study['id']))
            study['datasources'] = ds
            study['analyses'] = analyses
            study["arachne_url"] = f"{ARACHNE_URL}/study-manager/studies/{study['id']}"
        return studies

    def get_study_information(self, study_id):
        """
        Fetch study information, including its data sources and analyses.
        """
        self.token_is_valid()  # ensure token is fresh or re-authenticated

        endpoint = f"/api/v1/study-management/studies/{study_id}"
        url = f"{self.base_url}{endpoint}"

        response = self.session.get(url, headers=self.get_headers('json'), verify=False)
        response.raise_for_status()
        information = response.json()

        # Parse data sources
        datasources = information.get('dataSources', [])
        for ds in datasources:
            ds_id = ds.get('id')
            ds['arachne_url'] = f"{ARACHNE_URL}/data-catalog/data-sources/{ds_id}/profile"

        # Parse analyses
        analyses = information.get('analyses', [])
        for analysis in analyses:
            analysis_id = analysis.get('id')
            analysis['arachne_url'] = f"{ARACHNE_URL}/analysis-execution/analyses/{analysis_id}"
            analysis['valid_submissions'] = self.get_analysis_submissions(analysis_id)
            analysis['submission_url'] = f"/api/analysis/{analysis_id}/submissions"

        return datasources, analyses

    def get_analysis_submissions(self, analysis_id):
        """
        Retrieve valid submissions for a specific analysis.
        """
        self.token_is_valid()  # ensure token is fresh or re-authenticated

        endpoint = f"/api/v1/analysis-management/analyses/{analysis_id}/submission-groups"
        url = f"{self.base_url}{endpoint}"

        response = self.session.get(url, headers=self.get_headers('json'), verify=False)
        response.raise_for_status()

        contents = response.json().get('content', [])
        valid_submissions = []

        for content in contents:
            for submission in content.get('submissions', []):
                status = submission.get('status', {}).get('value')
                if status in ['IN_PROGRESS', 'EXECUTED_PUBLISHED']:
                    if submission.get("resultFilesCount"):
                        valid_submissions.append({
                            'id': submission.get('id'),
                            'datasource': f"{submission['dataSource']['dataNode']['name']}.{submission['dataSource']['name']}"
                        })

        return valid_submissions
    
    def preview_temp_submission(self, datasource, submission_id):
        """
            this endpoint will be used to retrieve information about the submissions
            of a study. Information that should be displayed is the following:
            - datasource that was used for training.
            - population settings
                - TargeCohort (preferable name)
                - OutcomeCohort (preferable name)
                - TAR
            - Base Estimator
                - Name
                - Settings

            once imported the user will be able to review
            multiple metrics concenting the performacnce of the trained model
        """
        temp_submission_zip_dir, extracted_files = self.download_temp_submission(submission_id)
        if not temp_submission_zip_dir:
            # Already logged in download_temp_submission
            return []

        analysis_list = self.extract_unique_analysis_tags(temp_submission_zip_dir)
        for analysis in analysis_list:
            analysis_id = analysis.get('analysisId')
            base_estimator_name, tar = self.extract_base_estimator_name_and_tar(temp_submission_zip_dir, analysis_id)
            # Skip if extraction failed
            if base_estimator_name is None or tar is None:
                logger.warning(f"Skipping analysis {analysis_id} due to extraction failure")
                continue
            analysis['base_estimator_name'] = base_estimator_name
            analysis['tar'] = tar
            analysis['datasource'] = datasource

        return analysis_list
    
    def download_temp_submission(self, submission_id):
        """
        Downloads a submission ZIP from Arachne, extracts it to a temp directory,
        and returns the extracted directory and file list.
        """
        try:
            self.token_is_valid()
            logger.info(f"Downloading temp submission {submission_id}...")
            
            endpoint = f"/api/v1/analysis-management/submissions/{submission_id}/results/all"
            response = self.session.get(
                f"{self.base_url}{endpoint}",
                headers=self.get_headers('zip'),
                verify=False
            )
            response.raise_for_status()

            # Save ZIP locally
            zip_path = os.path.join(self.temp_dir, f"{submission_id}.zip")
            with open(zip_path, "wb") as f:
                f.write(response.content)
            logger.info(f"Saved ZIP to {zip_path}")

            # Extract ZIP
            extract_path = os.path.join(self.temp_dir, f"{submission_id}_extracted")
            os.makedirs(extract_path, exist_ok=True)
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                zip_ref.extractall(extract_path)
                extracted_files = zip_ref.namelist()
            logger.info(f"Extracted ZIP to {extract_path}")

            return extract_path, extracted_files

        except Exception as e:
            logger.error(f"Error downloading/extracting submission {submission_id}: {e}", exc_info=True)
            return None, []


    def extract_unique_analysis_tags(self, submission_dir):
        try:
            csv_path = os.path.join(submission_dir, 'my_results', 'settings.csv')
            df = pd.read_csv(csv_path, usecols=['analysisId', 'targetName', 'outcomeName'])
            return df.to_dict(orient='records')
        except FileNotFoundError:
            logger.error(f"Settings CSV not found in {submission_dir}")
            return []
        except Exception as e:
            logger.error(f"Error reading settings CSV: {e}", exc_info=True)
            return []

    def extract_base_estimator_name_and_tar(self, submission_zip_dir, submission_analysis_id):
        """
        Extracts the base estimator name from a PLP submission's settings.json.
        """
        try:
            settings_path = os.path.join(
                submission_zip_dir,
                "my_results",
                submission_analysis_id,
                "plpResult",
                "model",
                "settings.json"
            )
            with open(settings_path, "r") as f:
                data = json.load(f)
                # Navigate safely to the value
                base_estimator_name = data["value"][7]["value"][1]["attributes"]["settings"]["value"][7]["value"][0]
                tar = data["value"][6]["value"][7]["value"][0]
            return base_estimator_name, tar + 1
        except Exception as e:
            logger.error(f"Failed to extract base estimator or TAR for analysis {submission_analysis_id}: {e}", exc_info=True)
            return None, None
        
    # TODO: continue here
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
        federated_model = False # This is redundant for now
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
    
    # def post(self, endpoint, data):
    #     return self.session.post(f'{self.base_url}{endpoint}', json=data, headers=self.get_headers())
   
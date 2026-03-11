import requests, time, os, re, jwt, json, zipfile, logging, base64, ast
import pandas as pd
from django.utils import timezone
from django.core.files import File
from django.core.files.storage import default_storage
from PREPARE_predictions.settings import MEDIA_ROOT, ARACHNE_USERNAME, ARACHNE_PASSWORD, ARACHNE_URL, WEBAPI_LDAP_PASSWORD, WEBAPI_LDAP_USERNAME, WEBAPI_HOST, TRI_API_HOST, TRI_API_USERNAME, TRI_API_PASSWORD
from prediction_middleware.models import PLPModel, Scenario, UseCase
from .tasks import save_model_results_evaluation
from .helpers import copy_tmp_file_to_media, get_use_case_name_from_study_title, extract_prediction_dataset
import plotly.express as px
from plotly.offline import plot
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import numpy as np

# To be removed after setting all verify=True in requests
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

logger = logging.getLogger(__name__)

class ArachneClient:
    def __init__(self, session_id):
        self.base_url = ARACHNE_URL
        self.login_endpoint = "/api/v1/auth/login"
        self.logout_endpoint = "/api/v1/auth/logout"
        self.session = requests.Session()
        self.decoding_algorithm ='HS512'
        self.login_payload = {
            "username": ARACHNE_USERNAME,
            "password": ARACHNE_PASSWORD
        }
        self.token = None
        self.token_expiry_time = None
        self.temp_dir = self.get_temp_dir(session_id)
        self.authenticate()

    def get_temp_dir(self, session_id):
        safe_session_id = ''.join(c for c in session_id if c.isalnum() or c in ('-', '_'))
        path = os.path.join('/tmp', f"prepare_tmp_{safe_session_id}")
        os.makedirs(path, exist_ok=True)
        return path

    def authenticate(self):
        try:
            response = self.session.post(f"{self.base_url}{self.login_endpoint}", json=self.login_payload, verify=False)
            response.raise_for_status()
            data = response.json()
            self.token = data['result']['token']
            decoded = jwt.decode(self.token, options={"verify_signature": False})
            self.token_expiry_time = decoded['exp']
            logger.info("ArachneClient authenticated successfully.")
        except Exception as e:
            logger.exception(f"Authentication error: {e}")
            raise

    def token_is_valid(self):
        """Check if token is still valid; reauthenticate if expired."""
        if not self.token or not self.token_expiry_time or time.time() >= self.token_expiry_time:
            logger.info("Arachne Client Token expired or missing — reauthenticating.")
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
            self.session.post(f"{self.base_url}{self.logout_endpoint}", verify=False, headers={"Content-Type": "application/json"})
            logger.info("Logged out successfully.")
        except Exception as e:
            logger.exception(f"Logout failed: {e}")

    def get_organization_list(self):
        self.token_is_valid()  # ensure token is fresh or re-authenticated
        endpoint = "/api/v1/user-management/organizations"
        organizations = []
        try:
            results = self.session.get(f'{self.base_url}{endpoint}', headers={"Content-Type": "application/json"}, verify=False)
            results.raise_for_status()
            organizations = results.json()
        except Exception as e:
            logger.exception(f"Failed to fetch organizations: {e}")
            raise
        return organizations

    def get_studies(self):
        self.token_is_valid()  # ensure token is fresh or re-authenticated
        endpoint = "/api/v1/study-management/studies"
        studies = []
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
            raise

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
        temp_submission_extracted_dir, extracted_files = self.download_temp_submission(submission_id)
        if not temp_submission_extracted_dir:
            # Already logged in download_temp_submission
            return []

        full_analysis_list = self.extract_unique_analysis_tags(temp_submission_extracted_dir)
        remove_analysis_due_to_error = []
        for analysis in full_analysis_list:
            analysis_id = analysis.get('analysisId')
            base_estimator_name, tar = self.extract_base_estimator_name_and_tar(temp_submission_extracted_dir, analysis_id)
            # Skip if extraction failed
            if base_estimator_name is None or tar is None:
                logger.warning(f"Skipping analysis {analysis_id} due to extraction failure")
                remove_analysis_due_to_error.append(analysis.get('analysisId'))
                continue
            else:
                analysis['base_estimator_name'] = base_estimator_name
                analysis['tar'] = tar
                analysis['datasource'] = datasource
        analysis_list = [item for item in full_analysis_list if item.get('analysisId') not in remove_analysis_due_to_error]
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

    def extract_unique_analysis_tags(self, temp_submission_extracted_dir):
        try:
            csv_path = os.path.join(temp_submission_extracted_dir, 'my_results', 'settings.csv')
            df = pd.read_csv(csv_path, usecols=['analysisId','targetId', 'targetName', 'outcomeName','outcomeId'])
            return df.to_dict(orient='records')
        except FileNotFoundError:
            logger.error(f"Settings CSV not found in {temp_submission_extracted_dir}")
            return []
        except Exception as e:
            logger.error(f"Error reading settings CSV: {e}", exc_info=True)
            return []

    def extract_base_estimator_name_and_tar(self, temp_submission_extracted_dir, submission_analysis_id):
        """
        Extracts the base estimator name from a PLP submission's settings.json.
        """
        try:
            settings_path = os.path.join(
                temp_submission_extracted_dir,
                "my_results",
                submission_analysis_id,
                "plpResult",
                "model",
                "settings.json"
            )
            
            # logger.debug(f'Extractig tar and base estimator for {submission_analysis_id}')
            with open(settings_path, "r") as f:                
                data = json.load(f)
                # Random forest case or not executed
                if 'type' in data.keys() and data['type']=='NULL':
                    return None, None

                # Navigate safely to the value
                try: #look for Lasso Logistic regression
                    base_estimator_name = data["value"][7]["value"][1]["attributes"]["settings"]["value"][7]["value"][0]
                    tar_start = data["value"][6]["value"][8]["value"][0]
                    tar_end = data["value"][6]["value"][10]["value"][0]
                    # logger.debug("Extracted using Lasso pattern")
                except:
                    base_estimator_name = data["value"][6]["value"][1]["attributes"]["settings"]["value"][0]['value'][0]
                    tar_start = data["value"][5]["value"][8]["value"][0]
                    tar_end = data["value"][5]["value"][10]["value"][0]
                    # logger.debug("Extracted using KNN pattern")
                
            return base_estimator_name, f"index date + {tar_start} | index date + {tar_end}"
        except Exception as e:
            logger.error(f"Failed to extract base estimator or TAR for analysis {submission_analysis_id}: {e}", exc_info=True)
            return None, None
            
    def review_submission_analysis(self, datasource, submission_id, submission_analysis_id, model_pk=None):
        # 1. Locate extracted folder (created in download_temp_submission)
        extracted_dir = os.path.join(self.temp_dir, f"{submission_id}_extracted")
        run_plp_path = os.path.join(
            extracted_dir,
            "my_results",
            submission_analysis_id,
            "plpResult",
            "runPlp.rds"
        )
        covariate_importance_path = os.path.join(
            extracted_dir,
            "my_results",
            submission_analysis_id,
            "plpResult",
            "model",
            "covariateImportance.csv"
        )
        
        media_run_plp_path = copy_tmp_file_to_media(run_plp_path, submission_id, submission_analysis_id, file_type='rds')
        media_covariate_importance_path = copy_tmp_file_to_media(covariate_importance_path, submission_id, submission_analysis_id, file_type='csv')
        task = save_model_results_evaluation.apply_async(args=[media_run_plp_path, media_covariate_importance_path, model_pk])

        return {"task_id": task.id}

    def save_plp_model_from_tmp(self, datasource, submission_id, submission_analysis_id, study_title):
        try:
            # 1. Locate extracted folder & zip file (both created in download_temp_submission)
            extracted_dir = os.path.join(self.temp_dir, f"{submission_id}_extracted")
            zip_path = os.path.join(self.temp_dir, f"{submission_id}.zip")

            if not os.path.exists(extracted_dir) or not os.path.exists(zip_path):
                raise FileNotFoundError("Temporary submission files not found.")

            # 2. Extract metadata
            analysis_tags = self.extract_unique_analysis_tags(extracted_dir)
            meta = next((a for a in analysis_tags if str(a["analysisId"]) == str(submission_analysis_id)), None)
            if not meta:
                raise ValueError(f"Analysis ID {submission_analysis_id} not found in extracted data.")

            base_estimator_name, tar = self.extract_base_estimator_name_and_tar(extracted_dir, str(submission_analysis_id))
            if not base_estimator_name or not tar:
                logger.warning(f"Skipping saving PLP model: failed to extract metadata for analysis {submission_analysis_id}")
                return None
            
            # 3. Extract PLP package name & data path (optional but helpful)
            plp_package_name = self.extract_plp_package_name(extracted_dir)
            plp_data_path = self.extract_plp_data_location(extracted_dir, str(submission_analysis_id))

            # 4. Prepare DB record
            model, created = PLPModel.objects.update_or_create(
                analysis_folder_name=str(submission_analysis_id),
                submission_id=submission_id,
                defaults={
                    'federated_model': False,
                    'datasource': datasource,
                    'tar':tar,
                    'base_estimator': base_estimator_name,
                    'target_cohort': meta.get("targetName"),
                    'target_id': meta.get("targetId"),
                    'outcome_id': meta.get("outcomeId"),
                    'outcome_cohort': meta.get("outcomeName"),
                    'plp_package_name': plp_package_name,
                    'plp_data_path': plp_data_path,
                    'uploaded_at': timezone.now(),
                }
            )
            use_case_name = get_use_case_name_from_study_title(study_title)
            # Attach the scenario of the model to a UseCase only if recognized
            if use_case_name:
                try:
                    use_case = UseCase.objects.get(use_case_owner=use_case_name)
                    # Get the scenario automatically created by the post_save signal
                    scenario = Scenario.objects.get(plp_model=model)
                    scenario.use_case.add(use_case)
                except UseCase.DoesNotExist:
                    logger.warning(f"UseCase '{use_case_name}' not found for study title '{study_title}'")
                except Scenario.DoesNotExist:
                    logger.warning(f"Scenario for PLPModel '{model}' not found. Signal may not have created it yet.")

            # 5. Save ZIP file to Django storage
            relative_name = f"models/submission_{submission_id}.zip"
            if not default_storage.exists(relative_name):
                with open(zip_path, "rb") as f:
                    django_file = File(f)
                    model.file.save(relative_name, django_file, save=True)
            else:
                model.file.name = relative_name
                model.save(update_fields=["file"])

            # 6. Get and store evaluation files for saved model
            self.review_submission_analysis(datasource, submission_id, submission_analysis_id, model_pk=model.pk)

            # 7. Get and store Bias Assessment results zip for saved model
            saved_model_dir = os.path.join(MEDIA_ROOT, 'saved_model_evaluation', f"model_{model.pk}")
            extract_prediction_dataset(saved_model_dir)
            bias_client_instance.get_fairness_assessment(saved_model_dir)

            logger.info(f"Saved PLP model for analysis {submission_analysis_id} (submission {submission_id}) to DB.")
            return {"status": "ok", "message": f"Model saved successfully for analysis {submission_analysis_id}"}
        except Exception as e:
            logger.error(f"Failed to save PLP model for analysis {submission_analysis_id}: {e}", exc_info=True)
            return {"status": "error", "message": str(e)}
        
    def extract_plp_package_name(self, temp_submission_extracted_dir):
        """
            Each PLP package exported through Atlas, is exported with a name (e.g: fl, gibleed).
            When we train the model, the Main.R file is executed which install the package on hades. 
            
            This function parses the Main.R file to find the name of the package, this information is crucial
            the model inference since we need some files to get the patient's features.
        """
        main_r_file_path = os.path.join(temp_submission_extracted_dir, 'Main.R')

        if not os.path.exists(main_r_file_path):
            logger.error(f"Main.R not found in {temp_submission_extracted_dir}")
            return None

        pattern = re.compile(r'remotes::install_local\(\s*["\'](?:\./)?([^"\']+)["\']')
        try:
            with open(main_r_file_path, 'r', encoding='utf-8') as file:
                for line in file:
                    match = pattern.search(line)
                    if match:
                        return match.group(1)  # return first match immediately
        except Exception as e:
            logger.error(f"Error reading Main.R in {temp_submission_extracted_dir}: {e}", exc_info=True)

        logger.warning(f"No PLP package found in Main.R at {temp_submission_extracted_dir}")
        return "custom_cohort_plp" # default name if not found, to avoid issues in inference when package name is needed
    
    def extract_plp_data_location(self, temp_submission_extracted_dir, analysis_id):
        try:
            # 1. Read the CSV
            csv_path = os.path.join(temp_submission_extracted_dir, 'my_results', 'settings.csv')
            df = pd.read_csv(csv_path)

            # 2. Filter the row for the given analysis_id
            row = df.loc[df['analysisId'] == analysis_id]
            if row.empty:
                raise ValueError(f"No entry found for analysisId {analysis_id}")

            # 3. Extract dataLocation safely
            data_location = row.iloc[0]['dataLocation']
            # 4. Build the path (relative to submission_dir)
            result_path = os.path.join('my_results', str(data_location))

            return result_path
        except FileNotFoundError:
            logger.error(f"settings.csv not found in {temp_submission_extracted_dir}", exc_info=True)
            return None
        except Exception as e:
            logger.error(f"Failed to extract dataLocation for analysis {analysis_id}: {e}", exc_info=True)
            return None


class WebApiClient:
    def __init__(self):
        self.webapi_host = WEBAPI_HOST
        self.username = WEBAPI_LDAP_USERNAME
        self.password = WEBAPI_LDAP_PASSWORD
        self.session = requests.Session()
        # default headers
        self.session.headers.update({
            "X-Requested-With": "XMLHttpRequest",
        })
        self.token = None
        self.token_expiry_time = None
        self.login()
        
    def login(self):
        url = f"{self.webapi_host}/user/login/ldap"
        try:
            response = self.session.post(url, data={
                "login": self.username,
                "password": self.password
            })
            response.raise_for_status()
            logger.info("WebAPI Client authenticated successfully.")
        except Exception as e:
            logger.error(f"WebAPI login error: {e}", exc_info=True)
            raise

        token = response.headers.get("Bearer")
        if token:
            self.token = token
            self.session.headers.update({"Authorization": f"Bearer {token}"})
            decoded = jwt.decode(self.token, options={"verify_signature": False})
            self.token_expiry_time = decoded['exp']
        else:
            logger.error("Missing bearer token from WebAPI login response", exc_info=True)
            raise Exception("Missing bearer token from WebAPI login response")
        
    def token_is_valid(self):
        """Check if token is still valid; reauthenticate if expired."""
        if not self.token or not self.token_expiry_time or time.time() >= self.token_expiry_time:
            logger.info("WebAPI token expired or missing — reauthenticating.")
            self.login()
        return True

    def retrieve_cohort_description_html(self, cohort_id):
        self.token_is_valid()
        cohort_definition = self._get_cohort_definition(cohort_id)
        cohort_expression = json.loads(cohort_definition['expression'])
        html_definition = self._get_cohort_description_html(cohort_expression)
        result = {
            "name": cohort_definition['name'],
            "description": cohort_definition['description'],
            "cohort_definition": html_definition
        }
        return result

    def _get_cohort_definition(self, cohort_id):
        url = f"{self.webapi_host}/cohortdefinition/{cohort_id}"
        try:
            r = self.session.get(url)
            if r.status_code == 401:
                logger.info("WebAPI token invalid — reauthenticating.")
                self.login()
                time.sleep(0.2)
                r = self.session.get(url)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            logger.error(f"Failed to retrieve cohort definition {cohort_id}: {e}", exc_info=True)
            raise
    
    def _get_cohort_description_html(self, cohort_expression):
        url = f"{self.webapi_host}/cohortdefinition/printfriendly/cohort?format=html"
        try:
            r = self.session.post(url, json=cohort_expression, headers={"Content-Type": "application/json"})
            if r.status_code == 401:
                logger.info("WebAPI token invalid — reauthenticating.")
                self.login()
                time.sleep(0.2)
                r = self.session.post(url, json=cohort_expression, headers={"Content-Type": "application/json"})
            r.raise_for_status()
            return r.text
        except Exception as e:
            logger.error(f"Failed to retrieve cohort description HTML: {e}", exc_info=True)
            raise

WebAPIclient_instance  = WebApiClient()


class BiasAssessmentClient:
    """
    Client for interacting with the Bias/Fairness Assessment API and visualising returned metrics.
    """
    BLUE = "#427FB6"
    GREEN = "#23DB94"

    def __init__(self):
        self.base_url = TRI_API_HOST
        self.username = TRI_API_USERNAME
        self.password = TRI_API_PASSWORD
        self.session = requests.Session()
        self.access_token = None
        self.token_type = None
        self.token_expiry_time = None
        self.login()

    def login(self):
        """Authenticate and store access token."""
        try:
            response = self.session.post(
                url=f"{self.base_url}/api/login",
                json={"username": self.username, "password": self.password},
            )
            response.raise_for_status()
            data = response.json()
            logger.info("BiasAssessmentClient authenticated successfully.")
        except Exception as e:
            logger.exception(f"Authentication error: {e}")
            raise

        if data["access_token"]:
            self.access_token = data["access_token"]
            self.token_type = data["token_type"]
            decoded = jwt.decode(self.access_token, options={"verify_signature": False})
            self.token_expiry_time = decoded['exp']
        else:
            logger.error("Missing bearer token from BiasAssessmentClient login response", exc_info=True)
            raise Exception("Missing bearer token from BiasAssessmentClient login response")

    def token_is_valid(self):
        """Check if token is still valid; reauthenticate if expired."""
        if not self.access_token or not self.token_expiry_time or time.time() >= self.token_expiry_time:
            logger.info("BiasAssessmentAPI token expired or missing — reauthenticating.")
            self.login()
        return True

    def get_fairness_assessment(self, saved_model_dir):
        """Upload dataset and save returned results ZIP."""
        self.token_is_valid()

        file_path = os.path.join(saved_model_dir, 'bias_assessment', 'predictions.csv')
        bias_zip = os.path.join(saved_model_dir, 'bias_assessment', 'bias.zip')

        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Predictions file not found: {file_path}")
        
        try: 
            with open(file_path, "rb") as f:
                response = self.session.post(
                    url=f"{self.base_url}/api/fairness",
                    files={"file": f},
                    headers={
                        "Authorization": f"{self.token_type} {self.access_token}"
                    },
                )
                response.raise_for_status()
            zip_data = base64.b64decode(response.text)
            with open(bias_zip, "wb") as f:
                f.write(zip_data)

            # extract the zip file
            with zipfile.ZipFile(bias_zip, "r") as z:
                z.extractall(os.path.dirname(bias_zip))
            # remove the zip after extraction
            os.remove(bias_zip)  
        except Exception as e:
            logger.error(f"Failed to get fairness assessment: {e}", exc_info=True)
            raise
    
    def _safe_parse(self, val):
        """
        Safely parse a string that might represent a tuple, number, or other literal.
        Leaves it as string if parsing fails.
        """
        if pd.isna(val):
            return np.nan
        if isinstance(val, str):
            try:
                # Replace 'nan' string with actual np.nan
                val_clean = val.replace('nan', 'None')
                parsed = ast.literal_eval(val_clean)
                # Convert None back to np.nan
                if parsed is None:
                    return np.nan
                return parsed
            except (ValueError, SyntaxError):
                return val  # leave as string if parsing fails
        return val  # leave non-strings as-is
    
    def _gender_mapping(self, val):
        mapping = {
            8532.0: "Female",
            8507.0: "Male",
        }

        if isinstance(val, tuple):
            # Replace each element in the tuple if it exists in mapping, else keep as-is
            return tuple(mapping.get(v, v) for v in val)
        
        # If single value, map if possible
        return mapping.get(val, val)
    
    def _ignore_empty_df(self, df):
        first_col = df.columns[0]
        if df.empty:
            return True
        # Check if first column contains any tuple with None
        if df[first_col].apply(lambda x: isinstance(x, tuple) and any(v is None for v in x)).any():
            return True
        return False

    def _load_csv_from_extracted_zip(self, model_pk, filename):
        """Load a CSV file from the results ZIP."""
        bias_extracted_zip = os.path.join(MEDIA_ROOT, 'saved_model_evaluation', f'model_{model_pk}', 'bias_assessment')
        csv_path = os.path.join(bias_extracted_zip, filename)

        df = pd.read_csv(csv_path)
        df = df.rename(columns={"0.0": "0", "1.0": "1", "GENDER_SOURCE_VALUE": "GENDER", "RACE_SOURCE_VALUE": "RACE", "ETHNICITY_SOURCE_VALUE": "ETHNICITY"})
        # first column 
        first_col = df.columns[0]
        df[first_col] = df[first_col].apply(self._safe_parse)
        df[first_col] = df[first_col].apply(self._gender_mapping)

        return df
            
    def _generic_bar_plot(self, model_pk, csv_name, category_col="Attribute", title="", xaxis_title="", log_x=True):
        # Load CSV
        df = self._load_csv_from_extracted_zip(model_pk, csv_name)
        df[category_col] = df[category_col].apply(
            lambda x: x.replace('SOURCE VALUE', '') if isinstance(x, str) else x
        )
        if self._ignore_empty_df(df):
            logger.warning(f"No data found in {csv_name} for model {model_pk}")
            return ""

        # Create horizontal bar plot
        fig = px.bar(
            df,
            x="EO_Difference",
            y=category_col,
            text="EO_Difference",
            orientation="h",
            color_discrete_sequence=[self.BLUE],  # same color
        )

        # Layout styling (dashboard-friendly)
        fig.update_layout(
            title=dict(
                text=title,
                x=0.02,
                xanchor="left",
            ),
            xaxis_title=xaxis_title,
            yaxis_title="",
            bargap=0.35,
            bargroupgap=0.2,
            template="plotly_white",
            height=450,
            margin=dict(l=70, r=70, t=60, b=40),
            autosize=True
        )

        # X-axis range (same behavior as before)
        fig.update_xaxes(range=[0, 100])

        # Text at end of bars
        fig.update_traces(
            texttemplate="%{text:.2f}",
            textposition="outside",
            cliponaxis=False,
        )

        return plot(fig, output_type="div", include_plotlyjs=False)

    def _class_balance_plot(self, model_pk, csv_name, category_col, title, xaxis_title, log_y=False):
        """Generic stacked class balance plot."""
        df = self._load_csv_from_extracted_zip(model_pk, csv_name)
        if self._ignore_empty_df(df):
            logger.warning(f"No data found in {csv_name} for model {model_pk}")
            return ""

        # Long format for stacked bars
        df_long = df.melt(
            id_vars=category_col,
            value_vars=["0", "1"],
            var_name="Outcome",
            value_name="Count",
        )

        # Stacked bar plot
        fig = px.bar(
            df_long,
            x=category_col,
            y="Count",
            color="Outcome",
            color_discrete_map={
                "0": self.BLUE,
                "1": self.GREEN,
            },
        )

        # Layout (dashboard-friendly)
        fig.update_layout(
            title=dict(
                text=title,
                x=0.02,
                xanchor="left",
            ),
            xaxis_title=xaxis_title,
            yaxis_title="Outcome Count",
            legend_title_text="Outcome Class",
            bargap=0.35,
            bargroupgap=0.2,
            template="plotly_white",
            height=450,
            margin=dict(l=60, r=40, t=80, b=60),
            autosize=True,
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=1.01,
                xanchor="center",
                x=0.5
            )
        )

        # Clean hover & text
        for trace in fig.data:
            # For each value, show text only if y != 0
            trace.text = [y if y != 0 else "" for y in trace.y]
            trace.texttemplate = "%{text}"  # now uses the custom text
            trace.textposition = "outside"
            trace.cliponaxis = False
        
        return plot(fig, output_type="div", include_plotlyjs=False)
    
    def _eo_heatmap_plot(self, model_pk, csv_name, group_columns, index_col, column_col, title, yaxis_title):
        df = self._load_csv_from_extracted_zip(model_pk, csv_name)
        if self._ignore_empty_df(df):
            logger.warning(f"No data found in {csv_name} for model {model_pk}")
            return ""

        df[group_columns] = pd.DataFrame(df["Group"].tolist(), index=df.index)

        fpr_matrix = df.pivot(index=index_col, columns=column_col, values="FPR")
        fnr_matrix = df.pivot(index=index_col, columns=column_col, values="FNR")

        # Subplots with two heatmaps
        fig = make_subplots(
            rows=1,
            cols=2,
            subplot_titles=("FPR (%)", "FNR (%)"),
            shared_yaxes=True,
            horizontal_spacing=0.15,
        )

        # FPR heatmap
        fig.add_trace(
            go.Heatmap(
                z=fpr_matrix.values,
                x=fpr_matrix.columns,
                y=fpr_matrix.index,
                colorscale=[[0, "#FFFFFF"], [1, self.BLUE]],
                text=fpr_matrix.values,
                texttemplate="%{text:.1f}%",
                zmin=0,
                zmax=100,
                colorbar=dict(title="FPR", x=0.46),
            ),
            row=1,
            col=1,
        )

        # FNR heatmap
        fig.add_trace(
            go.Heatmap(
                z=fnr_matrix.values,
                x=fnr_matrix.columns,
                y=fnr_matrix.index,
                colorscale=[[0, "#FFFFFF"], [1, self.GREEN]],
                text=fnr_matrix.values,
                texttemplate="%{text:.1f}%",
                zmin=0,
                zmax=100,
                colorbar=dict(title="FNR", x=1.02),
            ),
            row=1,
            col=2,
        )

        fig.update_layout(
            title=title,
            height=500,
            yaxis=dict(title=yaxis_title),
            template="plotly_white",
            autosize=True
        )

        return plot(fig, output_type="div", include_plotlyjs=False)

    def generate_age_group_class_balance_plot(self, model_pk):
        return self._class_balance_plot(
            model_pk,
            "age_group_class_balance.csv",
            "age_group",
            "Class by Age Group",
            "Age Group",
        )

    def generate_gender_class_balance_plot(self, model_pk):
        return self._class_balance_plot(
            model_pk,
            "GENDER_SOURCE_VALUE_class_balance.csv",
            "GENDER",
            "Class by Gender",
            "Gender",
        )

    def generate_race_class_balance_plot(self, model_pk):
        return self._class_balance_plot(
            model_pk,
            "RACE_SOURCE_VALUE_class_balance.csv",
            "RACE",
            "Class by Race",
            "Race",
        )

    def generate_ethnicity_class_balance_plot(self, model_pk):
        return self._class_balance_plot(
            model_pk,
            "ETHNICITY_SOURCE_VALUE_class_balance.csv",
            "ETHNICITY",
            "Class by Ethnicity",
            "Ethnicity",
        )

    def generate_age_group_race_eo_difference_plot(self, model_pk):
        return self._eo_heatmap_plot(
            model_pk,
            "('age_group', 'RACE_SOURCE_VALUE')_subgroup_EO_metrics.csv",
            ["age_group", "race"],
            index_col="race",
            column_col="age_group",
            title="FPR and FNR by Age Group and Race",
            yaxis_title="Race",
        )

    def generate_age_group_gender_eo_difference_plot(self, model_pk):
        return self._eo_heatmap_plot(
            model_pk,
            "('age_group', 'GENDER_SOURCE_VALUE')_subgroup_EO_metrics.csv",
            ["age_group", "gender"],
            index_col="gender",
            column_col="age_group",
            title="FPR and FNR by Age Group and Gender",
            yaxis_title="Gender",
        )

    def generate_age_group_ethnicity_eo_difference_plot(self, model_pk):
        return self._eo_heatmap_plot(
            model_pk,
            "('age_group', 'ETHNICITY_SOURCE_VALUE')_subgroup_EO_metrics.csv",
            ["age_group", "ethnicity"],
            index_col="ethnicity",
            column_col="age_group",
            title="FPR and FNR by Age Group and Ethnicity",
            yaxis_title="Ethnicity",
        )

    def generate_gender_race_eo_difference_plot(self, model_pk):
        return self._eo_heatmap_plot(
            model_pk,
            "('GENDER_SOURCE_VALUE', 'RACE_SOURCE_VALUE')_subgroup_EO_metrics.csv",
            ["gender", "race"],
            index_col="race",
            column_col="gender",
            title="FPR and FNR by Gender and Race",
            yaxis_title="Race",
        )

    def generate_gender_ethnicity_eo_difference_plot(self, model_pk):
        return self._eo_heatmap_plot(
            model_pk,
            "('GENDER_SOURCE_VALUE', 'ETHNICITY_SOURCE_VALUE')_subgroup_EO_metrics.csv",
            ["gender", "ethnicity"],
            index_col="ethnicity",
            column_col="gender",
            title="FPR and FNR by Gender and Ethnicity",
            yaxis_title="Ethnicity",
        )

    def generate_race_ethnicity_eo_difference_plot(self, model_pk):
        return self._eo_heatmap_plot(
            model_pk,
            "('RACE_SOURCE_VALUE', 'ETHNICITY_SOURCE_VALUE')_subgroup_EO_metrics.csv",
            ["race", "ethnicity"],
            index_col="ethnicity",
            column_col="race",
            title="FPR and FNR by Race and Ethnicity",
            yaxis_title="Ethnicity",
        )
        
    def generate_max_eo_diff_plot(self, model_pk):
        return self._generic_bar_plot(
            model_pk,
            "max_EO_difference.csv",
            "Attribute",
            "EO Difference per group",
            "EO diff",
        )

    def get_bias_assessment_plots(self, model_pk):
        return {
            "age_ group_class_balance": self.generate_age_group_class_balance_plot(model_pk),
            "gender_class_balance": self.generate_gender_class_balance_plot(model_pk),
            "race_class_balance": self.generate_race_class_balance_plot(model_pk),
            "ethnicity_class_balance": self.generate_ethnicity_class_balance_plot(model_pk),

            "age_group_race_eo_difference": self.generate_age_group_race_eo_difference_plot(model_pk),
            "age_group_gender_eo_difference": self.generate_age_group_gender_eo_difference_plot(model_pk),
            "age_group_ethnicity_eo_difference": self.generate_age_group_ethnicity_eo_difference_plot(model_pk),
            "gender_race_eo_difference": self.generate_gender_race_eo_difference_plot(model_pk),
            "gender_ethnicity_eo_difference": self.generate_gender_ethnicity_eo_difference_plot(model_pk),
            "race_ethnicity_eo_difference": self.generate_race_ethnicity_eo_difference_plot(model_pk),

            "max_eo_diff": self.generate_max_eo_diff_plot(model_pk),
        }

    
bias_client_instance = BiasAssessmentClient()
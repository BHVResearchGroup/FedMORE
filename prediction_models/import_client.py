import requests
import time
from PREPARE_predictions.settings import ARACHNE_USERNAME, ARACHNE_PASSWORD, ARACHNE_URL
import logging
logger = logging.getLogger(__name__)
import jwt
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
        print(f"study: {study_id} has {len(datasources)}")
        
        return datasources, analyses
        


    def get_study_analysis_list(self, study_id):
        pass

    
    def post(self, endpoint, data):
        return self.session.post(f'{self.base_url}{endpoint}', json=data, headers=self.get_headers())

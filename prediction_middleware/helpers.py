import tempfile
import zipfile
import os
import re
import shutil
from PREPARE_predictions.settings import MEDIA_ROOT, R_SCRIPT_DIR
from .models import PLPModel
import pandas as pd 
import json
import sqlite3 as sql


def prepare_plp_data_export(plp_model,patient_id):
    
    tmp_export_dir = tempfile.TemporaryDirectory(prefix="plpData",)
    source_script_path = os.path.join(R_SCRIPT_DIR,'extract_features.R')
    dest_path  = os.path.join(tmp_export_dir.name,'extract_features.R')
    # make a copy of extract_feature.R
    shutil.copyfile(source_script_path,dest_path)
    
    # update patient_id
    update_patient_id(dest_path, patient_id)
    plp_model_zip_path = plp_model.file
    plpData = plp_model.plp_data_path
    plp_package_name = plp_model.plp_package_name
    
    file_path = os.path.join(MEDIA_ROOT, str(plp_model_zip_path))

    # Extract PLPData
    unzip_path_as(file_path,plpData,'plpData',tmp_export_dir.name)


    # extract Cohort.csv
    
    cohort_csv_path = os.path.join(plp_package_name,'inst','Cohorts.csv')
    unzip_path_as(file_path,cohort_csv_path,'Cohorts.csv',tmp_export_dir.name)

    # update R script to include the target and outcome cohort ids
    print(f'this is the file_path:{file_path}')
    update_cohort_ids_in_file(dest_path, os.path.join(tmp_export_dir.name,'Cohorts.csv'), plp_model) 
    

    #extract sqlFolder 
    sql_folder_path= os.path.join(plp_package_name,'inst','sql','sql_server')
    unzip_path_as(file_path,sql_folder_path,'sql_server',tmp_export_dir.name)
    
    #extract jsonFolder 
    json_folder_path= os.path.join(plp_package_name,'inst','cohorts')
    unzip_path_as(file_path,json_folder_path,'cohorts',tmp_export_dir.name)
    zip_output_path = tmp_export_dir.name + ".zip"

    with zipfile.ZipFile(zip_output_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for root, _, files in os.walk(tmp_export_dir.name):
            for file in files:
                abs_path = os.path.join(root, file)
                rel_path = os.path.relpath(abs_path, tmp_export_dir.name)
                zipf.write(abs_path, rel_path)


    return zip_output_path

    
def unzip_path_as(zip_path, path_in_zip, new_name, output_dir):

    with zipfile.ZipFile(zip_path, 'r') as zip_ref:
        all_paths = zip_ref.namelist()

        # If it's a directory (explicit or implied by path structure)
        is_dir = any(p.startswith(path_in_zip.rstrip('/') + '/') for p in all_paths)
        dest_path = os.path.join(output_dir, new_name)
        if is_dir:
            os.makedirs(dest_path, exist_ok=True)
            for member in all_paths:
                if member.startswith(path_in_zip.rstrip('/') + '/'):
                    rel_path = os.path.relpath(member, path_in_zip)
                    if member.endswith('/'):
                        continue  # Skip folder entries
                    target_file_path = os.path.join(dest_path, rel_path)
                    os.makedirs(os.path.dirname(target_file_path), exist_ok=True)
                    with zip_ref.open(member) as src, open(target_file_path, 'wb') as out:
                        shutil.copyfileobj(src, out)
        elif path_in_zip in all_paths:
            os.makedirs(output_dir, exist_ok=True)
            with zip_ref.open(path_in_zip) as src, open(dest_path, 'wb') as out:
                shutil.copyfileobj(src, out)
        else:
            raise FileNotFoundError(
                f"❌ '{path_in_zip}' not found in the ZIP archive.\n"
            )

    return dest_path



def update_patient_id(file_path, new_id):
    """
    Updates the number in 'patient_id <- c(...)' to new_id.

    Args:
        file_path (str): Path to the R script file.
        new_id (int): The new patient ID value to set.
    """
    pattern = re.compile(r'^\s*patient_id\s*<-\s*c\(\s*\d+\s*\)\s*$')

    with open(file_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    updated_lines = [
        re.sub(r'\d+', str(new_id), line) if pattern.match(line) else line
        for line in lines
    ]

    with open(file_path, 'w', encoding='utf-8') as f:
        f.writelines(updated_lines)
        
def update_cohort_ids_in_file(file_path, cohort_csv_path, plp_model):
    """
    Updates the R script file with cohortId and outcomeIds values based on cohort names.

    Args:
        file_path (str): Path to the R script file to update.
        cohort_csv_path (str): Path to the CSV file with cohort mappings.
        plp_model: Object with 'target_cohort' and 'outcome_cohort' as cohort names.
    """
    # Load the CSV
    df = pd.read_csv(cohort_csv_path)

    # Find matching rows for cohort names
    try:
        target_row = df[df['cohortName'] == plp_model.target_cohort].iloc[0]
        outcome_row = df[df['cohortName'] == plp_model.outcome_cohort].iloc[0]
    except IndexError:
        raise ValueError("Could not find matching cohort names in the CSV")
    print(target_row['cohortId'])
    target_id = int(target_row['cohortId'])
    outcome_id = int(outcome_row['cohortId'])
    print(f"Target Cohort: {target_id}")
    print(f"Outcome Cohort: {outcome_id}")
    # Patterns to match the lines in the R script
    cohort_pattern = re.compile(r'^\s*cohortId\s*<-\s*\d+\s*$')
    outcome_pattern = re.compile(r'^\s*outcomeIds\s*<-\s*\d+\s*$')

    # Read and update the R script file
    with open(file_path, 'r', encoding='utf-8',errors='ignore') as f:
        lines = f.readlines()

    updated_lines = []
    for line in lines:
        if cohort_pattern.match(line):
            updated_lines.append(f'cohortId <- {target_id}\n')
        elif outcome_pattern.match(line):
            updated_lines.append(f'outcomeIds <- {outcome_id}\n')
        else:
            updated_lines.append(line)

    with open(file_path, 'w', encoding='utf-8') as f:
        f.writelines(updated_lines)



def save_plp_zip(zip_file,model_pk):

    upload_directory = os.path.join(MEDIA_ROOT, 'plpData') 
    if not os.path.exists(upload_directory):
        os.makedirs(upload_directory)

    file_path = os.path.join(upload_directory, f'{model_pk}_18.zip')

    if os.path.exists(file_path):
        os.remove(file_path)

    with open(file_path, 'wb') as destination:
        for chunk in zip_file.chunks():
            destination.write(chunk)

    return {'message': 'File saved successfully', 'file_path': file_path}



def extract_analysis_folder(pk, destination_dir):
    try:
        plp_model = PLPModel.objects.only('file', 'analysis_folder_name').get(pk=pk)
        zip_path = plp_model.file.path
        target_folder = plp_model.analysis_folder_name.rstrip('/')

        if not os.path.exists(zip_path):
            return {'error': f'ZIP file not found at path: {zip_path}'}

        os.makedirs(destination_dir, exist_ok=True)

        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            prefix = f"my_results/{target_folder}/"
            members = [f for f in zip_ref.namelist() if f.startswith(prefix)]

            if not members:
                return {'error': f'Folder "{target_folder}" not found in ZIP'}

            for member in members:
                # Strip 'my_results/' prefix
                relative_path = member[len("my_results/"):]
                destination_path = os.path.join(destination_dir, relative_path)

                # Create any required directories
                if member.endswith('/'):
                    os.makedirs(destination_path, exist_ok=True)
                else:
                    os.makedirs(os.path.dirname(destination_path), exist_ok=True)
                    with zip_ref.open(member) as source_file, open(destination_path, 'wb') as target_file:
                        target_file.write(source_file.read())

        return {'success': True, 'extracted_to': os.path.abspath(os.path.join(destination_dir, target_folder))}

    except PLPModel.DoesNotExist:
        return {'error': f'PLPModel with id {pk} not found'}
    except zipfile.BadZipFile:
        return {'error': 'Invalid ZIP file format'}
    except Exception as e:
        return {'error': str(e)}


def extract_plpData_folder(pk, destination_dir):
    try:
        plp_model = PLPModel.objects.only('file', 'plp_data_path').get(pk=pk)
        zip_path = plp_model.file.path
        target_folder = plp_model.plp_data_path.rstrip('/')

        if not os.path.exists(zip_path):
            return {'error': f'ZIP file not found at path: {zip_path}'}

        os.makedirs(destination_dir, exist_ok=True)

        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            prefix = f"{target_folder}/"
            members = [f for f in zip_ref.namelist() if f.startswith(prefix)]
            if not members:
                return {'error': f'Folder "{target_folder}" not found in ZIP'}

            for member in members:
                # Strip 'my_results/' prefix
                relative_path = os.path.relpath(member, start=target_folder)
                destination_path = os.path.join(destination_dir, "plpData", relative_path)


                # Create any required directories
                if member.endswith('/'):
                    os.makedirs(destination_path, exist_ok=True)
                else:
                    os.makedirs(os.path.dirname(destination_path), exist_ok=True)
                    with zip_ref.open(member) as source_file, open(destination_path, 'wb') as target_file:
                        target_file.write(source_file.read())

        return {'success': True, 'extracted_to': os.path.abspath(os.path.join(destination_dir, target_folder))}

    except PLPModel.DoesNotExist:
        return {'error': f'PLPModel with id {pk} not found'}
    except zipfile.BadZipFile:
        return {'error': 'Invalid ZIP file format'}
    except Exception as e:
        return {'error': str(e)}


def prepare_plp_prediction_script(task_id, model_pk):
    model = PLPModel.objects.get(pk=model_pk)
    
    script_path = os.path.join(MEDIA_ROOT,'plpData',task_id,'features','get_prediction.R')
    with open(script_path, 'r') as file:
        r_script = file.read()

    # Modify `working_dir` line
    r_script = re.sub(
        r"working_dir\s*<-\s*['\"].*?['\"]",
        f"working_dir <- '/home/ohdsi/media/plpData/{task_id}/features'",
        r_script
    )

    # Modify `plpModel` line
    r_script = re.sub(
        r"plpModel\s*<-\s*loadPlpModel\(['\"].*?['\"]\)",
        f"plpModel <- loadPlpModel('{model.analysis_folder_name}/plpResult/model')",
        r_script
    )

    # Save the modified script
    with open(script_path, 'w') as file:
        file.write(r_script)


def prepare_plp_viewer_script(file_path, model_analysis_id):
    
    script_path = os.path.join(file_path)
    with open(script_path, 'r') as file:
        r_script = file.read()
    rds_path = os.path.join(file_path, model_analysis_id)
    # Modify `results` line
    r_script = re.sub(
        r"results\s*<-\s*['\"].*?['\"]",
        f'results <- readRDS("{rds_path}")',
        r_script
    )


    # Save the modified script
    with open(script_path, 'w') as file:
        file.write(r_script)
        
        
def retrieve_model_coefficients(plp_model_id):
    plp_model = PLPModel.objects.get(pk=plp_model_id)
    file_path = os.path.join(MEDIA_ROOT, str(plp_model.file))
    results_folder_path = os.path.join('my_results',
                                       plp_model.analysis_folder_name,
                                       'plpResult',
                                       'model',
                                       )
    tmp_export_dir = tempfile.TemporaryDirectory(prefix="covariateImportance",)
    covariates = unzip_path_as(file_path,results_folder_path,'covariates',tmp_export_dir.name)
    df = pd.read_csv(os.path.join(covariates,'covariateImportance.csv'))
    df = df.loc[df['covariateValue']>0]
   # df['covariateName'] = df.apply(lambda x : x['covariateName'].str.split(':')[-1], axis=1)
    df = df[['covariateId','covariateName','covariateValue','valueAsConceptId']]
    return df.to_dict(orient='records')





class CovariateAdapter:
    def __init__(self, plp_model, task_id):
        self.plp_model = plp_model
        self.file_path = os.path.join(MEDIA_ROOT, str(self.plp_model.file))
        self.sqlite_file_path = os.path.join(self.plp_model.plp_data_path,'')
        self.con = None
        self.cur = None
        self.task_id = task_id


    def prepare_covariates(self,coefficients_json):
        covariates_path = os.path.join('/home/ohdsi/media/plpData/', self.task_id,
                                       'features','plpData','covariates') 
        custom_covariate_script_path = self.copy_custom_covariate_script()
        print(custom_covariate_script_path)
        self.update_r_script_config(custom_covariate_script_path,
                               covariates_path,
                               covariates_path,
                               json.dumps(coefficients_json).replace('"', '\\"')
       )


    def copy_custom_covariate_script(self):
        source_script_path = os.path.join(R_SCRIPT_DIR,'custom_covariates.R')
        dest_path  = os.path.join(MEDIA_ROOT, 'plpData', self.task_id,
                                       'features','custom_covariates.R') 
        shutil.copyfile(source_script_path,dest_path)
        return dest_path    

    def update_r_script_config(self, script_path, input_zip, output_zip, json_text):
        """
        Updates configuration values in an R script.
        
        Args:
            script_path (str): Path to the R script.
            input_zip (str): New value for input_zip.
            output_zip (str): New value for output_zip.
            json_text (str): New value for json_text.
        """
        # Read the R script
        with open(script_path, 'r') as file:
            r_script = file.read()
        
        # Update input_zip
        r_script = re.sub(
            r'input_zip\s*<-\s*["\'].*?["\']',
            f'input_zip <- "{input_zip}"',
            r_script
        )

        # Update output_zip
        r_script = re.sub(
            r'output_zip\s*<-\s*["\'].*?["\']',
            f'output_zip <- "{output_zip}"',
            r_script
        )

        # Update json_text
        r_script = re.sub(
            r'json_text\s*<-\s*["\'].*?["\']',
            f'json_text <- "{json_text}"',
            r_script
        )

        # Write the updated script back
        with open(script_path, 'w') as file:
            file.write(r_script)

        print("R script configuration updated successfully.")

        # prepare custom_covariates.R script
        # execute the custom_covariates.R script
        #    this will generate the covariate zip


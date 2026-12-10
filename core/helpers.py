import time
import tempfile, zipfile, os, re, shutil, logging, json, math
from FedMORE.settings import MEDIA_ROOT, R_SCRIPT_DIR
from .models import PLPModel, UseCase
import numpy as np
import pandas as pd
from collections import OrderedDict
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from plotly.offline import plot 
from rds2py import read_rds

logger = logging.getLogger(__name__)

### Use in download_plp_data from api.py ###
def prepare_plp_data_export(plp_model, patient_id):
    if plp_model.plp_package_name == "custom_cohort_plp":
        create_cohorts_script = os.path.join(R_SCRIPT_DIR, 'CreateCustomCohorts.R')
        source_script_path = os.path.join(R_SCRIPT_DIR, 'extract_features_custom_cohort.R')
        create_custom_features = os.path.join(R_SCRIPT_DIR, 'ObsValueAsNumber.R')
    else:
        create_cohorts_script = None
        source_script_path = os.path.join(R_SCRIPT_DIR, 'extract_features.R')
        create_custom_features = None
        
    with tempfile.TemporaryDirectory(prefix="plpData_") as tmp_export_dir:
        if create_cohorts_script:
            shutil.copyfile(create_cohorts_script, os.path.join(tmp_export_dir, 'CreateCustomCohorts.R'))
            shutil.copyfile(create_custom_features, os.path.join(tmp_export_dir, 'ObsValueAsNumber.R'))

        # Copy and update R script
        dest_path = os.path.join(tmp_export_dir, 'extract_features.R')
        shutil.copyfile(source_script_path, dest_path)
        update_patient_id(dest_path, patient_id)
        
        # Model paths
        submission_zip_path_relative = plp_model.file
        submission_zip_path = os.path.join(MEDIA_ROOT, str(submission_zip_path_relative))
        plpData_path = plp_model.plp_data_path
        plp_package_name = plp_model.plp_package_name

        # Extract PLPData into temp folder
        unzip_path_as(submission_zip_path, plpData_path, 'plpData', tmp_export_dir)

        # Extract Cohort.csv into temp folder
        if plp_package_name == "custom_cohort_plp":
            cohort_csv_path = "cohorts.csv"
            sql_folder_path = "sql"
        else: 
            cohort_csv_path = os.path.join(plp_package_name, 'inst', 'Cohorts.csv')
            sql_folder_path = os.path.join(plp_package_name, 'inst', 'sql', 'sql_server')
            # Extract cohorts/jsonFolder into temp folder
            json_folder_path = os.path.join(plp_package_name, 'inst', 'cohorts')
            unzip_path_as(submission_zip_path, json_folder_path, 'cohorts', tmp_export_dir)

        unzip_path_as(submission_zip_path, cohort_csv_path, 'Cohorts.csv', tmp_export_dir)

        # update R script to include the target and outcome cohort ids
        update_cohort_ids_in_file(dest_path, os.path.join(tmp_export_dir, 'Cohorts.csv'), plp_model) 
        
        # update population settings based on the analysis folder 
        update_population_settings_in_file(dest_path, plp_model.file, plp_model.analysis_folder_name)
        
        
        # Extract sqlFolder into temp folder 
        unzip_path_as(submission_zip_path, sql_folder_path, 'sql_server', tmp_export_dir)
        
        # Create final ZIP
        zip_output_path = tmp_export_dir + ".zip"
        with zipfile.ZipFile(zip_output_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for root, _, files in os.walk(tmp_export_dir):
                for file in files:
                    abs_path = os.path.join(root, file)
                    rel_path = os.path.relpath(abs_path, tmp_export_dir)
                    zipf.write(abs_path, rel_path)

    logger.info(f"Prepared PLP data ZIP at: {zip_output_path}")
    return zip_output_path


def update_patient_id(file_path, new_id):
    """
    Updates the number in 'patient_id <- c(...)' to new_id.

    Args:
        file_path (str): Path to the R script file.
        new_id (int): The new patient ID value to set.
    """
    pattern = re.compile(r'^\s*patient_id\s*<-\s*c\(\s*\d+\s*\)\s*$')
    
    with open(file_path, 'r+', encoding='utf-8') as f:
        lines = []
        for line in f:
            if pattern.match(line):
                line = re.sub(r'\d+', str(new_id), line)
            lines.append(line)
        f.seek(0)
        f.writelines(lines)
        f.truncate()


def unzip_path_as(zip_path, path_in_zip, new_name, output_dir):
    """
    Extracts a file or directory from a ZIP archive to a specified output folder.

    Args:
        zip_path (str): Path to the ZIP file.
        path_in_zip (str): File or folder path inside the ZIP to extract.
        new_name (str): New name for the extracted file/folder.
        output_dir (str): Path to the output directory.

    Returns:
        str: Path to the extracted file or folder.
    """
    with zipfile.ZipFile(zip_path, 'r') as zip_ref:
        all_paths = zip_ref.namelist()

        # Determine if the path is a directory
        is_dir = any(p.startswith(path_in_zip.rstrip('/') + '/') for p in all_paths)
        dest_path = os.path.join(output_dir, new_name)

        if is_dir:
            os.makedirs(dest_path, exist_ok=True)
            for member in all_paths:
                if member.startswith(path_in_zip.rstrip('/') + '/'):
                    if member.endswith('/'):
                        continue  # skip folder entries
                    rel_path = os.path.relpath(member, path_in_zip)
                    target_file_path = os.path.join(dest_path, rel_path)
                    os.makedirs(os.path.dirname(target_file_path), exist_ok=True)
                    with zip_ref.open(member) as src, open(target_file_path, 'wb') as out:
                        shutil.copyfileobj(src, out)
        elif path_in_zip in all_paths:
            os.makedirs(output_dir, exist_ok=True)
            with zip_ref.open(path_in_zip) as src, open(dest_path, 'wb') as out:
                shutil.copyfileobj(src, out)
        else:
            raise FileNotFoundError(f"'{path_in_zip}' not found in '{zip_path}'")

    return dest_path

        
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
    for col in ['cohortName', 'cohortId']:
        if col not in df.columns:
            raise ValueError(f"Column '{col}' not found in {cohort_csv_path}")

    # Find matching rows
    target_row = df.loc[df['cohortId'] == int(plp_model.target_id)]
    outcome_row = df.loc[df['cohortId'] == int(plp_model.outcome_id)]

    if target_row.empty or outcome_row.empty:
        raise ValueError(f"Could not find matching cohort ids: "
                         f"{plp_model.target_id}, {plp_model.outcome_id}")

    target_id = int(target_row.iloc[0]['cohortId'])
    outcome_id = int(outcome_row.iloc[0]['cohortId'])

    logger.info(f"Updating R script with targetId={target_id}, outcomeId={outcome_id}")

    # Patterns to match the lines in the R script
    cohort_pattern = re.compile(r'^\s*cohortId\s*<-\s*\d+\s*$')
    outcome_pattern = re.compile(r'^\s*outcomeIds\s*<-\s*\d+\s*$')

    # Read and update the R script file
    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
        lines = f.readlines()

    updated_lines = []
    cohort_found = outcome_found = False
    for line in lines:
        if cohort_pattern.match(line):
            updated_lines.append(f'cohortId <- {target_id}\n')
            cohort_found = True
        elif outcome_pattern.match(line):
            updated_lines.append(f'outcomeIds <- {outcome_id}\n')
            outcome_found = True
        else:
            updated_lines.append(line)

    if not cohort_found:
        logger.warning(f"'cohortId' line not found in {file_path}")
    if not outcome_found:
        logger.warning(f"'outcomeIds' line not found in {file_path}")

    with open(file_path, 'w', encoding='utf-8') as f:
        f.writelines(updated_lines)


def extract_population_settings(submission_file, analysis_id):
    model_path = os.path.join(MEDIA_ROOT,str(submission_file))
    with zipfile.ZipFile(model_path, 'r') as zip_ref: 
        all_paths = zip_ref.namelist() 
        for path in all_paths:
            if f'{analysis_id}/plpResult/model/modelDesign.json' in path:
                with zip_ref.open(path) as f:
                    analysis_json = json.load(f)
    params_lines=[]
    for key, value in list(analysis_json['populationSettings'].items())[:-1]:
        if isinstance(value, str):
            value = f"'{value}'"
        elif isinstance(value, bool):
            value = 'T' if value else 'F'
        else:
            value = str(value)
        params_lines.append(f"  {key} = {value}")
    params_str = ",\n".join(params_lines)
    population_settings_str = f"""
    createStudyPopulationSettings(
        {params_str}
    )
    """
    return population_settings_str

def update_population_settings_in_file(file_path, submission_file, analysis_id):
    """
    Replaces the full createStudyPopulationSettings(...) call
    based on the settings.json file that is located in the model dir of the analysis
    e.g.: Analysis_1/model/settings.json
    """
    population_settings_str = extract_population_settings(submission_file, analysis_id)
    pattern = re.compile(
            r"createStudyPopulationSettings\s*\((?:[^()]*|\([^()]*\))*\)",
            re.DOTALL
        )

    with open(file_path, "r+", encoding="utf-8") as f:
        content = f.read()

        if not pattern.search(content):
            raise ValueError("createStudyPopulationSettings() not found")

        content = pattern.sub(population_settings_str, content, count=1)

        f.seek(0)
        f.write(content)
        f.truncate()


### Use in get_prediction_score from api.py ###
def save_features_zip(zip_file, model_pk):
    """
    Saves the uploaded zip file to the server.
    """
    upload_directory = os.path.join(MEDIA_ROOT, 'plpData')
    os.makedirs(upload_directory, exist_ok=True)

    zip_path = os.path.join(upload_directory, f'{model_pk}_plpdata.zip')
    
    # Overwrite if exists
    if os.path.exists(zip_path):
        os.remove(zip_path)

    try:
        with open(zip_path, 'wb') as destination:
            for chunk in zip_file.chunks():
                destination.write(chunk)
    except Exception as e:
        return {'error': f'Failed to save zip file: {str(e)}'}
    
    logger.info(f"Saved PLP zip: {zip_path}")
    return {'message': 'Zip file saved successfully', 'file_path': zip_path}


### Use in get_prediction from tasks.py ###
def extract_analysis_folder(model_pk, destination_dir):
    try:
        # 1. Load PLP model (ZIP path + folder name)
        plp_model = PLPModel.objects.only('file', 'analysis_folder_name').get(pk=model_pk)
        submission_zip_path = plp_model.file.path
        target_folder = plp_model.analysis_folder_name.strip('/')

        if not os.path.exists(submission_zip_path):
            return {'error': f'Submission ZIP file not found at path: {submission_zip_path}'}

        os.makedirs(destination_dir, exist_ok=True)

        with zipfile.ZipFile(submission_zip_path, 'r') as zip_ref:
            prefix = f"my_results/{target_folder}/"
            # Get only the relevant files
            members = [m for m in zip_ref.namelist() if m.startswith(prefix)]
            if not members:
                return {'error': f'Folder "{target_folder}" not found in ZIP'}

            for member in members:
                # Strip 'my_results/' prefix
                relative_path = member[len("my_results/"):]
                extract_path = os.path.join(destination_dir, relative_path)

                # Create any required directories
                if member.endswith('/'):
                    os.makedirs(extract_path, exist_ok=True)
                else:
                    os.makedirs(os.path.dirname(extract_path), exist_ok=True)
                    with zip_ref.open(member) as source_file, open(extract_path, 'wb') as target_file:
                        target_file.write(source_file.read())

        final_path = os.path.join(destination_dir, target_folder)
        return {'success': True, 'extracted_to': os.path.abspath(final_path)}
    except PLPModel.DoesNotExist:
        return {'error': f'PLPModel with id {model_pk} not found'}
    except zipfile.BadZipFile:
        return {'error': 'Invalid ZIP file format'}
    except Exception as e:
        return {'error': str(e)}


### Use in get_prediction from tasks.py ###
def prepare_plp_prediction_script(task_id, model_pk):
    try:
        # 1. Load model
        model = PLPModel.objects.only('analysis_folder_name').get(pk=model_pk)

        # 2. Get path to the R script
        script_path = os.path.join(MEDIA_ROOT, 'plpData', task_id, 'get_prediction.R')
        if not os.path.exists(script_path):
            return {"error": f"R script not found at path: {script_path}"}
        # 3. Read script
        with open(script_path, 'r', encoding='utf-8') as f:
            r_script = f.read()

        # 4. Update working directory
        r_script = re.sub(
            r"working_dir\s*<-\s*['\"].*?['\"]",
            f"working_dir <- '/home/ohdsi/media/plpData/{task_id}'",
            r_script
        )

        # 5. Update PLP model path
        model_path = os.path.join(model.analysis_folder_name, 'plpResult', 'model')
        r_script = re.sub(
            r"plpModel\s*<-\s*loadPlpModel\(['\"].*?['\"]\)",
            f"plpModel <- loadPlpModel('{model_path}')",
            r_script
        )
        # 6. Update PLP model path
        run_plp_path = os.path.join(model.analysis_folder_name, 'plpResult', 'runPlp.rds')
        r_script = re.sub(
            r"runPLP\s*<-\s*readRDS\(['\"].*?['\"]\)",
            f"runPLP <- readRDS('{run_plp_path}')",
            r_script
        )
        # 7. Save modified script
        with open(script_path, 'w', encoding='utf-8') as f:
            f.write(r_script)

        return {"success": True, "script_path": script_path}
    except PLPModel.DoesNotExist:
        return {"error": f"PLPModel with id {model_pk} not found"}
    except Exception as e:
        return {"error": f"Unexpected error: {str(e)}"}

def _to_probability(value):
    probability = float(value)
    return min(max(probability, 0.0), 1.0)

def _normalized_risk_position(score, optimal_threshold):
    score_value = _to_probability(score)
    threshold_value = _to_probability(optimal_threshold)

    if score_value >= threshold_value:
        scale = max(1.0 - threshold_value, 1e-12)
        return (score_value - threshold_value) / scale # 0 → +1

    scale = max(threshold_value, 1e-12)
    return (score_value - threshold_value) / scale # -1 → 0

def get_color_codes_per_use_case_owner(use_case_owner, risk_class):
    # Risk colour codes per use case (others fall back to the default blue)
    color_mapping = {
        "AUTH": {
            "very low risk": "#10b981",
            "low risk": "#14b8a6",
            "moderate risk": "#9ca3af",
            "high risk": "#f59e0b",
            "very high risk": "#f97316"
        },
        "ISICO": {
            "very low likelihood": "#1565c0",
            "low likelihood": "#1565c0",
            "moderate likelihood": "#1565c0",
            "high likelihood": "#1565c0",
            "very high likelihood": "#1565c0"
        },
        "EMC": {
            "very low likelihood": "#1565c0",
            "low likelihood": "#1565c0",
            "moderate likelihood": "#1565c0",
            "high likelihood": "#1565c0",
            "very high likelihood": "#1565c0"
        },
        "RAD": {
            "very low likelihood": "#f97316",
            "low likelihood": "#f59e0b",
            "moderate likelihood": "#9ca3af",
            "high likelihood": "#14b8a6",
            "very high likelihood": "#10b981"
        }
    }
    return color_mapping.get(use_case_owner, {}).get(risk_class, "#1565c0") # default to blue if not found

def _risk_class_from_score(score, optimal_threshold, use_case_owner):
    relative_position = _normalized_risk_position(score, optimal_threshold)

    filler_word = "risk" if use_case_owner == "AUTH" else "likelihood"

    if relative_position <= -0.75:
        label = f"very low {filler_word}"
        return label, round(relative_position, 4), get_color_codes_per_use_case_owner(use_case_owner, label)
    if relative_position <= -0.25:
        label = f"low {filler_word}"
        return label, round(relative_position, 4), get_color_codes_per_use_case_owner(use_case_owner, label)
    if relative_position < 0.25:
        label = f"moderate {filler_word}"
        return label, round(relative_position, 4), get_color_codes_per_use_case_owner(use_case_owner, label)
    if relative_position < 0.75:
        label = f"high {filler_word}"
        return label, round(relative_position, 4), get_color_codes_per_use_case_owner(use_case_owner, label)
    label = f"very high {filler_word}"
    return label, round(relative_position, 4), get_color_codes_per_use_case_owner(use_case_owner, label)


### Use in review_submission_analysis from arachne_client.py ###
def copy_tmp_file_to_media(file_path, submission_id, submission_analysis_id, file_type):
    upload_directory = os.path.join(MEDIA_ROOT, 'model_evaluation')
    os.makedirs(upload_directory, exist_ok=True)
    
    if file_type == 'rds':
        prefix = "runPlp"
    elif file_type == 'csv':
        prefix = "covariateImportance"
        
    media_file_path = os.path.join(upload_directory, f"{prefix}_subm_{submission_id}_{submission_analysis_id}.{file_type}")
    shutil.copy(file_path, media_file_path)
    return media_file_path


### Use in save_plp_model_from_tmp from clients.py ###
def get_use_case_name_from_study_title(study_title):
    """
    Code of the use case whose code starts the study title, or None.
    AUTH-V1, AUTH V1, AUTH_V1 and AUTH2 all match AUTH; AUTHV1 does not.
    Checks every use case in the database, including ones created in the Model Registry.
    """
    if not study_title:
        return None
    clean = study_title.strip().upper()
    codes = UseCase.objects.values_list("use_case_owner", flat=True)
    # Longest first, so a code that extends another one wins
    for code in sorted(codes, key=len, reverse=True):
        code_upper = code.upper()
        if clean.startswith(code_upper):
            rest = clean[len(code_upper):]
            if not rest or not rest[0].isalpha():
                return code
    return None


### Use in save_model_results_evaluation from tasks.py ###
def prepare_plp_results_evaluation_script(task_id):
    script_path = os.path.join(MEDIA_ROOT, 'model_evaluation', task_id, 'plp_results_evaluation.R')

    try:
        with open(script_path, "r") as f:
            content = f.read()

        # Replace setwd("...")
        content = re.sub(
            r"working_dir\s*<-\s*['\"].*?['\"]",
            f"working_dir <- '/home/ohdsi/media/model_evaluation/{task_id}/'",
            content
        )
        # Save modified script
        with open(script_path, "w") as f:
            f.write(content)

        return {"success": True}

    except Exception as e:
        return {"error": f"Failed to patch R script: {str(e)}"}


### Use in remove_task from api.py ###
def remove_task_folder(subfolder_name, task_id):
    task_folder = os.path.join(MEDIA_ROOT, subfolder_name, task_id)
    if os.path.exists(task_folder):
        shutil.rmtree(task_folder)


### Use in review_analysis from views.py ###
def read_model_evaluation_csv_file(task_id, csv_filename, subfolder_name='model_evaluation', results_folder='results'):
    if csv_filename != 'covariateImportance.csv':
        csv_path = os.path.join(MEDIA_ROOT, subfolder_name, task_id, results_folder, csv_filename)
    else:
        csv_path = os.path.join(MEDIA_ROOT, subfolder_name, task_id, csv_filename)

    if not os.path.exists(csv_path):
        return None

    try:
        df = pd.read_csv(csv_path)
        return df.to_dict(orient='records')
    except Exception as e:
        logger.error(f"Failed to read CSV {csv_path}: {str(e)}")
        return None


### Use in review_analysis and saved_models_review_analysis from views.py ###
# Models whose covariateImportance values are signed weights (direction = raises / lowers risk).
# Tree and other non-linear models report an unsigned importance instead.
_SIGNED_WEIGHT_ESTIMATORS = ('lasso', 'logistic', 'cox', 'linear')

# "<domain> any time prior through 0 days relative to index: <concept>"
# "<domain> during day -365 through 0 days relative to index: <concept>"
_FE_WINDOW_RE = re.compile(
    r'^(?P<domain>.+?) (?:(?P<anytime>any time prior)|during day (?P<start>-?\d+)) '
    r'through (?P<end>-?\d+) days relative to index: (?P<concept>.+)$',
    re.IGNORECASE,
)
# "<domain> (-30 to 0): <concept>"
_SHORT_WINDOW_RE = re.compile(r'^(?P<domain>.+?) \((?P<start>-?\d+) to (?P<end>-?\d+)\): (?P<concept>.+)$')


def _describe_window(start, end, anytime=False):
    if anytime:
        return 'Any time prior'
    start, end = int(start), int(end)
    if end == 0 and start < 0:
        return f'Last {abs(start)} days'
    return f'Day {start} to {end}'


def _split_covariate_name(name):
    """Split a FeatureExtraction covariate name into (concept, domain, time window)."""
    name = (name or '').strip()
    for pattern in (_FE_WINDOW_RE, _SHORT_WINDOW_RE):
        match = pattern.match(name)
        if match:
            parts = match.groupdict()
            window = _describe_window(parts.get('start'), parts.get('end'), bool(parts.get('anytime')))
            return parts['concept'].strip(), parts['domain'].strip().capitalize(), window
    # Demographics and other covariates without a time window, e.g. "age group: 60 - 64"
    return name[:1].upper() + name[1:], None, None


def _format_weight(value):
    magnitude = abs(value)
    text = f'{magnitude:.3f}' if magnitude >= 0.001 else f'{magnitude:.1e}'
    if value < 0:
        return '−' + text
    return ('+' if value > 0 else '') + text


def prepare_key_predictors(rows, base_estimator=None):
    """
    Rank the covariates of a PLP model by the size of their weight in covariateImportance.csv.
    Returns None when the file is missing or no covariate has a non-zero value.
    """
    if not rows:
        return None

    covariates = []
    for row in rows:
        try:
            value = float(row.get('covariateValue'))
        except (TypeError, ValueError):
            continue
        if value != value or value == 0:  # NaN or unused by the model
            continue
        covariates.append((row, value))
    if not covariates:
        return None

    estimator = (base_estimator or '').lower()
    signed = any(value < 0 for _, value in covariates) or any(key in estimator for key in _SIGNED_WEIGHT_ESTIMATORS)

    covariates.sort(key=lambda item: abs(item[1]), reverse=True)
    max_abs = abs(covariates[0][1])

    items = []
    for rank, (row, value) in enumerate(covariates, start=1):
        full_name = str(row.get('covariateName') or row.get('covariateId') or '')
        concept, domain, window = _split_covariate_name(full_name)
        direction = ('up' if value > 0 else 'down') if signed else None
        items.append({
            'rank': rank,
            'concept': concept,
            'domain': domain,
            'window': window,
            'full_name': full_name,
            'value': value,
            'value_display': _format_weight(value) if signed else _format_weight(abs(value)).lstrip('+'),
            'share': round(abs(value) / max_abs * 100, 2),
            'direction': direction,
        })

    return {
        'signed': signed,
        'total': len(rows),
        'used': len(items),
        'raises': sum(1 for item in items if item['direction'] == 'up'),
        'lowers': sum(1 for item in items if item['direction'] == 'down'),
        'items': items,
    }


def restructure_evaluation_statistics(rows):
    """
    Converts long-format evaluationStatistics into:
    { "Train": {...}, "Test": {...}, "CV": {...} }
    """
    structured = {}

    for row in rows:
        eval_type = row["evaluation"]
        metric = row["metric"]
        clean_key = metric.replace(" ", "_").replace("%", "pct").replace("-", "_")

        if eval_type not in structured:
            structured[eval_type] = {}

        value = row["value"]
        # Convert populationSize and outcomeCount to int if possible
        if clean_key in ("populationSize", "outcomeCount") and value is not None:
            value = int(value)
        structured[eval_type][clean_key] = value

    # Compute prevalence for each evaluation type
    for eval_type, metrics in structured.items():
        population = metrics.get("populationSize")
        outcome = metrics.get("outcomeCount")
        if population and outcome:
            metrics["prevalence"] = outcome / population
        else:
            metrics["prevalence"] = None

    # Enforce order: Train, Test, CV
    ordered_structured = OrderedDict()
    for key in ["Train", "Test", "CV"]:
        if key in structured:
            ordered_structured[key] = structured[key]

    return ordered_structured

### Performance charts (review page) ###
# Colours come from the FedMORE palette. The purple / sky-deep pair passes the dataviz
# palette checks on white (CVD separation and contrast); guides and text use neutral greys.
FEDMORE_METRIC_COLORS = {
    "f1Score": "#6a3f8a",      # brand purple
    "accuracy": "#2496c8",     # deep sky
    "sensitivity": "#d07820",  # amber
    "specificity": "#c2457e",  # rose
}
FEDMORE_REFERENCE_LINE_COLOR = "#1f2559"  # brand navy
_FM_PURPLE = "#6a3f8a"
_FM_SKY_DEEP = "#2496c8"
_FM_NAVY = "#1f2559"
_FM_TEXT = "#3d4166"
_FM_MUTED = "#676b8a"
_FM_GUIDE = "#a9abc2"
_FM_GRID = "#eef0f5"
_FM_BORDER = "#e4e6ef"
_FM_FONT = "Inter, sans-serif"

EVALUATION_SET_LABELS = {"Train": "Train Set", "Test": "Test Set", "CV": "Cross Validation"}
# Demographic groups smaller than this are left out: their observed rate is mostly noise.
MIN_DEMOGRAPHIC_GROUP_SIZE = 10
CALIBRATION_GROUPS = 10

# "About this chart" help for each chart header: what it shows, then how to read it
# as (lead, text) pairs.
CHART_HELP = {
    "roc": {
        "what": "Each point on the curve is one possible risk threshold. It plots the share of people with "
                "the outcome that the model flags (sensitivity) against the share of people without the "
                "outcome that it flags by mistake (false positive rate).",
        "read": [
            ("Shape:", "the more the curve bows towards the top-left corner, the better the model separates "
                       "people with and without the outcome."),
            ("Dashed diagonal:", "a model that guesses at random (AUROC 0.5)."),
            ("AUROC:", "the chance that a random person with the outcome gets a higher predicted risk than a "
                       "random person without it."),
            ("Keep in mind:", "AUROC ignores how common the outcome is, so read it together with the "
                              "precision–recall curve."),
        ],
    },
    "precision-recall": {
        "what": "For every threshold, recall is the share of people with the outcome that the model flags, "
                "and precision is the share of flagged people who really have it.",
        "read": [
            ("Higher is better:", "a useful model keeps precision well above the dashed line as recall grows."),
            ("Dashed line:", "the outcome rate, which is the precision you would get by flagging people at random."),
            ("AUPRC:", "the area under the curve. Compare it with the outcome rate rather than with 1: for rare "
                       "outcomes even a useful model has a low AUPRC."),
            ("Jagged start:", "on the far left only a handful of people are flagged, so precision jumps around."),
        ],
    },
    "risk-distribution": {
        "what": "How predicted risk is spread among people who did, and did not, go on to have the outcome.",
        "read": [
            ("Boxes:", "the middle 50% of people. The solid line is the median, the dashed line the mean, and "
                       "the whiskers reach the 5th and 95th percentiles."),
            ("Overlap:", "the less the two boxes overlap, the better the model tells the groups apart. Heavy "
                         "overlap goes with a low AUROC."),
            ("Dotted line:", "the threshold with the highest F1 score; people to its right would be flagged "
                             "as high risk."),
        ],
    },
    "calibration": {
        "what": "Whether predicted risks match what actually happened. People are sorted by predicted risk and "
                "split into equal-sized groups; each dot compares a group's mean predicted risk with the share "
                "who had the outcome.",
        "read": [
            ("On the diagonal:", "predictions are right on average for that group."),
            ("Above or below:", "dots above the line mean the model underestimates risk; dots below mean it "
                                "overestimates it."),
            ("Bars:", "95% confidence intervals. If a bar crosses the diagonal, the gap may be due to chance."),
            ("Calibration slope:", "ideally 1. Below 1, predictions are too extreme (often a sign of "
                                   "overfitting); above 1, they are too cautious."),
        ],
    },
    "threshold": {
        "what": "How the model would perform if everyone above a given predicted risk were flagged as high risk.",
        "read": [
            ("Sensitivity and specificity:", "the share of people with the outcome who are flagged, and of "
                                             "people without it who are not. Raising the threshold trades "
                                             "one for the other."),
            ("F1 score:", "balances precision and recall; the dotted line marks the threshold where it peaks."),
            ("Accuracy:", "can mislead for rare outcomes: flagging nobody already scores 1 minus the outcome rate."),
            ("Choosing a threshold:", "depends on how the model is used. Weigh the cost of a missed case "
                                      "against the cost of a false alarm."),
        ],
    },
    "demographics": {
        "what": "Calibration within each age group, shown separately by sex. The line is the model's mean "
                "predicted risk; the dots are the share of people who had the outcome.",
        "read": [
            ("Dots on the line:", "the predicted risk is right for that group."),
            ("Consistent gaps:", "dots steadily above the line show groups whose risk is underestimated; "
                                 "below it, overestimated."),
            ("Bars:", "95% confidence intervals. Long bars mean few people, so read those groups with caution."),
            ("Small groups:", f"age groups with fewer than {MIN_DEMOGRAPHIC_GROUP_SIZE} people are left out."),
        ],
    },
}

_AXIS_STYLE = dict(
    showgrid=True,
    gridcolor=_FM_GRID,
    zeroline=False,
    showline=True,
    linecolor=_FM_BORDER,
    ticks="outside",
    tickcolor=_FM_BORDER,
    ticklen=4,
    tickfont=dict(size=11, color=_FM_MUTED),
    title_font=dict(size=12, color=_FM_MUTED),
    automargin=True,
)


def _num(value):
    """Float for a CSV value, or None for blanks, NA and non-numbers."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _numeric_frame(df, columns):
    """Copy of df with the given columns coerced to numbers (missing columns become NaN)."""
    out = df.copy()
    for column in columns:
        out[column] = pd.to_numeric(out[column], errors="coerce") if column in out else float("nan")
    return out


def _wilson_interval(events, n, z=1.96):
    """95% Wilson score interval for an observed proportion."""
    if not n:
        return 0.0, 0.0
    p = events / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def _new_figure():
    # Every colour, grid and font is set below, so skip Plotly's own theme template:
    # copying it for each figure was most of the page's render time.
    return go.Figure(layout=dict(template="none"))


def _style_figure(fig, height=360, legend=False, top=16):
    fig.update_layout(
        height=height,
        autosize=True,
        font=dict(family=_FM_FONT, size=12, color=_FM_TEXT),
        margin=dict(l=56, r=20, t=top, b=48),
        paper_bgcolor="#fff",
        plot_bgcolor="#fff",
        showlegend=legend,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0,
                    font=dict(size=12, color=_FM_TEXT), itemclick=False, itemdoubleclick=False),
        hoverlabel=dict(bgcolor="#fff", bordercolor=_FM_BORDER,
                        font=dict(family=_FM_FONT, size=12, color=_FM_NAVY), align="left"),
    )
    fig.update_xaxes(**_AXIS_STYLE)
    fig.update_yaxes(**_AXIS_STYLE)


def _render_figure(fig):
    # Only a "download as PNG" button: drag to zoom and double-click to reset still work
    return plot(fig, output_type="div", include_plotlyjs=False,
                config={"responsive": True, "displaylogo": False, "modeBarButtons": [["toImage"]],
                        "toImageButtonOptions": {"format": "png", "scale": 2}})


def _guide_annotation(fig, text, x, y, **kwargs):
    fig.add_annotation(text=text, x=x, y=y, showarrow=False,
                       font=dict(size=11, color=_FM_MUTED), **kwargs)


def _threshold_label(fig, text, threshold, low, high):
    """Label above a vertical threshold line, on whichever side of it has more room."""
    span = (high - low) or 1
    on_right = (threshold - low) / span <= 0.5
    _guide_annotation(fig, text, x=threshold, y=1, yref="paper", yanchor="bottom",
                      xanchor="left" if on_right else "right", xshift=4 if on_right else -4)


def _max_f1_threshold(df):
    """(threshold, f1) at the highest F1 score, or (None, None)."""
    d = _numeric_frame(df, ["predictionThreshold", "f1Score"]).dropna(subset=["predictionThreshold", "f1Score"])
    if d.empty:
        return None, None
    best = d.loc[d["f1Score"].idxmax()]
    return float(best["predictionThreshold"]), float(best["f1Score"])


def _line_mode(points):
    # Markers only when there are too few points to draw a line
    return "lines" if points > 2 else "lines+markers"


def _roc_chart(df, stats):
    d = _numeric_frame(df, ["falsePositiveRate", "sensitivity", "predictionThreshold"])
    d = d.dropna(subset=["falsePositiveRate", "sensitivity"]).sort_values(["falsePositiveRate", "sensitivity"])
    if d.empty:
        return None

    x = [0.0] + d["falsePositiveRate"].tolist() + [1.0]
    y = [0.0] + d["sensitivity"].tolist() + [1.0]
    hover = ["Flag no one<br>False positive rate 0.000<br>Sensitivity 0.000"]
    for fpr, tpr, threshold in zip(d["falsePositiveRate"], d["sensitivity"], d["predictionThreshold"]):
        prefix = f"Threshold {threshold:.3f}<br>" if pd.notna(threshold) else ""
        hover.append(f"{prefix}False positive rate {fpr:.3f}<br>Sensitivity {tpr:.3f}")
    hover.append("Flag everyone<br>False positive rate 1.000<br>Sensitivity 1.000")

    fig = _new_figure()
    fig.add_trace(go.Scatter(x=[0, 1], y=[0, 1], mode="lines", hoverinfo="skip",
                             line=dict(color=_FM_GUIDE, width=1.5, dash="dash")))
    fig.add_trace(go.Scatter(x=x, y=y, mode=_line_mode(len(x)), name="ROC",
                             line=dict(color=_FM_PURPLE, width=2), marker=dict(size=8),
                             fill="tozeroy", fillcolor="rgba(106, 63, 138, 0.08)",
                             text=hover, hovertemplate="%{text}<extra></extra>"))
    _guide_annotation(fig, "No skill", x=0.78, y=0.7, xanchor="left")
    _style_figure(fig)
    fig.update_xaxes(title_text="False positive rate (1 − specificity)", range=[-0.01, 1.01])
    fig.update_yaxes(title_text="Sensitivity", range=[-0.01, 1.03])

    auroc = _num(stats.get("AUROC"))
    lower, upper = _num(stats.get("95pct_lower_AUROC")), _num(stats.get("95pct_upper_AUROC"))
    stat = None
    if auroc is not None:
        stat = f"AUROC {auroc:.3f}"
        if lower is not None and upper is not None:
            stat += f" · 95% CI {lower:.3f}–{upper:.3f}"
    return {
        "key": "roc", "title": "ROC Curve", "icon": "bi-graph-up",
        "note": "Sensitivity against false positive rate across all thresholds.",
        "stat": stat, "html": _render_figure(fig),
    }


def _precision_recall_chart(df, stats):
    d = _numeric_frame(df, ["sensitivity", "positivePredictiveValue", "predictionThreshold"])
    d = d.dropna(subset=["sensitivity", "positivePredictiveValue"])
    d = d.sort_values(["predictionThreshold", "sensitivity"], ascending=[False, True])
    if d.empty:
        return None

    hover = []
    for recall, precision, threshold in zip(d["sensitivity"], d["positivePredictiveValue"], d["predictionThreshold"]):
        prefix = f"Threshold {threshold:.3f}<br>" if pd.notna(threshold) else ""
        hover.append(f"{prefix}Recall {recall:.3f}<br>Precision {precision:.3f}")

    fig = _new_figure()
    prevalence = _num(stats.get("prevalence"))
    if prevalence is not None:
        fig.add_trace(go.Scatter(x=[0, 1], y=[prevalence, prevalence], mode="lines", hoverinfo="skip",
                                 line=dict(color=_FM_GUIDE, width=1.5, dash="dash")))
        _guide_annotation(fig, f"Outcome rate {prevalence:.3f}", x=1, y=prevalence,
                          xanchor="right", yanchor="top", yshift=-3)
    fig.add_trace(go.Scatter(x=d["sensitivity"], y=d["positivePredictiveValue"], mode=_line_mode(len(d)),
                             name="Precision-recall", line=dict(color=_FM_PURPLE, width=2), marker=dict(size=8),
                             text=hover, hovertemplate="%{text}<extra></extra>"))
    _style_figure(fig)
    fig.update_xaxes(title_text="Recall (sensitivity)", range=[-0.01, 1.01])
    fig.update_yaxes(title_text="Precision (positive predictive value)", range=[-0.01, 1.03])

    auprc = _num(stats.get("AUPRC"))
    return {
        "key": "precision-recall", "title": "Precision–Recall Curve", "icon": "bi-funnel",
        "note": "How many flagged people truly have the outcome, at each level of recall.",
        "stat": f"AUPRC {auprc:.3f}" if auprc is not None else None,
        "html": _render_figure(fig),
    }


def _risk_distribution_chart(rows, threshold):
    if rows is None or rows.empty:
        return None
    columns = ["class", "PersonCount", "averagePredictedProbability", "P05PredictedProbability",
               "P25PredictedProbability", "MedianPredictedProbability", "P75PredictedProbability",
               "P95PredictedProbability"]
    d = _numeric_frame(rows, columns).dropna(subset=columns[3:])
    groups = [
        (0, "Without outcome", _FM_SKY_DEEP, "rgba(36, 150, 200, 0.16)"),
        (1, "With outcome", _FM_PURPLE, "rgba(106, 63, 138, 0.16)"),
    ]
    fig = _new_figure()
    labels, ticks, upper = [], [], 0.0
    for cls, label, color, fill in groups:
        match = d[d["class"] == cls]
        if match.empty:
            continue
        r = match.iloc[0]
        count = int(r["PersonCount"]) if pd.notna(r["PersonCount"]) else None
        mean = r["averagePredictedProbability"] if pd.notna(r["averagePredictedProbability"]) else None
        fig.add_trace(go.Box(
            y=[label], q1=[r["P25PredictedProbability"]], median=[r["MedianPredictedProbability"]],
            q3=[r["P75PredictedProbability"]], lowerfence=[r["P05PredictedProbability"]],
            upperfence=[r["P95PredictedProbability"]], mean=[mean] if mean is not None else None,
            orientation="h", name=label, boxpoints=False, boxmean=mean is not None, width=0.42, hoverinfo="skip",
            line=dict(color=color, width=1.5), fillcolor=fill,
        ))
        # Invisible markers on each percentile give a readable hover for every part of the box
        points = [("5th percentile", r["P05PredictedProbability"]), ("25th percentile", r["P25PredictedProbability"]),
                  ("Median", r["MedianPredictedProbability"]), ("75th percentile", r["P75PredictedProbability"]),
                  ("95th percentile", r["P95PredictedProbability"])]
        if mean is not None:
            points.append(("Mean", mean))
        people = f"<br>{count:,} people" if count is not None else ""
        fig.add_trace(go.Scatter(
            x=[value for _, value in points], y=[label] * len(points), mode="markers",
            marker=dict(size=16, color=color, opacity=0),
            text=[f"<b>{label}</b>{people}<br>{name} {value:.3f}" for name, value in points],
            hovertemplate="%{text}<extra></extra>",
        ))
        labels.append(label)
        ticks.append(f"{label}<br><span style='font-size:11px;color:{_FM_MUTED}'>{count:,} people</span>"
                     if count is not None else label)
        upper = max(upper, r["P95PredictedProbability"])
    if not labels:
        return None

    if threshold is not None:
        upper = max(upper, threshold)
        fig.add_vline(x=threshold, line=dict(color=_FM_NAVY, width=1.5, dash="dot"))
        _threshold_label(fig, f"Max-F1 threshold {threshold:.3f}", threshold, 0, upper * 1.08)
    _style_figure(fig, top=28)
    fig.update_xaxes(title_text="Predicted risk", range=[0, upper * 1.08 or 1], rangemode="tozero")
    fig.update_yaxes(categoryorder="array", categoryarray=labels, tickvals=labels, ticktext=ticks,
                     showgrid=False, title_text=None)
    fig.update_layout(hovermode="closest")
    return {
        "key": "risk-distribution", "title": "Predicted Risk by Outcome", "icon": "bi-distribute-horizontal",
        "note": "Boxes cover the middle 50% of people, whiskers the 5th–95th percentiles; the dashed line is the mean.",
        "stat": None, "html": _render_figure(fig),
    }


def _calibration_chart(rows, stats):
    if rows is None or rows.empty:
        return None
    d = _numeric_frame(rows, ["PersonCountAtRisk", "PersonCountWithOutcome", "averagePredictedProbability"])
    d = d.dropna(subset=["PersonCountAtRisk", "PersonCountWithOutcome", "averagePredictedProbability"])
    d = d[d["PersonCountAtRisk"] > 0].sort_values("averagePredictedProbability")
    if d.empty:
        return None

    # Merge the fine risk bins into (up to) ten equal-sized risk groups
    splits = np.array_split(np.arange(len(d)), min(CALIBRATION_GROUPS, len(d)))
    xs, ys, lows, highs, hover = [], [], [], [], []
    for number, index in enumerate(splits, start=1):
        group = d.iloc[index]
        n = group["PersonCountAtRisk"].sum()
        events = group["PersonCountWithOutcome"].sum()
        predicted = (group["averagePredictedProbability"] * group["PersonCountAtRisk"]).sum() / n
        observed = events / n
        low, high = _wilson_interval(events, n)
        xs.append(predicted)
        ys.append(observed)
        lows.append(observed - low)
        highs.append(high - observed)
        hover.append(
            f"<b>Risk group {number} of {len(splits)}</b><br>Mean predicted {predicted:.3f}"
            f"<br>Observed {observed:.3f} (95% CI {low:.3f}–{high:.3f})"
            f"<br>{int(n):,} people, {int(events):,} with outcome"
        )

    top = max(max(xs), max(y + h for y, h in zip(ys, highs))) * 1.08
    top = min(1.0, max(top, 0.01))
    fig = _new_figure()
    fig.add_trace(go.Scatter(x=[0, top], y=[0, top], mode="lines", hoverinfo="skip", name="Perfect calibration",
                             line=dict(color=_FM_GUIDE, width=1.5, dash="dash")))
    fig.add_trace(go.Scatter(
        x=xs, y=ys, mode="markers", name="Risk groups (95% CI)",
        marker=dict(size=10, color=_FM_PURPLE, line=dict(color="#fff", width=1.5)),
        error_y=dict(type="data", symmetric=False, array=highs, arrayminus=lows,
                     color="rgba(106, 63, 138, 0.45)", thickness=1.5, width=0),
        text=hover, hovertemplate="%{text}<extra></extra>",
    ))
    _style_figure(fig, legend=True, top=40)
    fig.update_xaxes(title_text="Mean predicted risk", range=[0, top])
    fig.update_yaxes(title_text="Observed outcome rate", range=[0, top])

    slope = _num(stats.get("weak_calibration_gradient"))
    return {
        "key": "calibration", "title": "Calibration", "icon": "bi-intersect",
        "note": f"Observed outcome rate against predicted risk, in {len(splits)} equal-sized risk groups with 95% CIs.",
        "stat": f"Calibration slope {slope:.2f}" if slope is not None else None,
        "html": _render_figure(fig),
    }


def _age_sort_key(label):
    match = re.search(r"\d+", label)
    return (int(match.group(0)) if match else float("inf"), label)


def _demographic_chart(rows):
    if rows is None or rows.empty:
        return None
    d = _numeric_frame(rows, ["PersonCountAtRisk", "PersonCountWithOutcome", "averagePredictedProbability"])
    d = d.dropna(subset=["PersonCountAtRisk", "PersonCountWithOutcome", "averagePredictedProbability"])
    if "ageGroup" not in d or "genGroup" not in d:
        return None
    d["age"] = d["ageGroup"].astype(str).str.replace(r"^\s*Age group:\s*", "", regex=True, flags=re.IGNORECASE)
    d["sex"] = d["genGroup"].astype(str).str.strip().str.capitalize()
    hidden = int((d["PersonCountAtRisk"] < MIN_DEMOGRAPHIC_GROUP_SIZE).sum())
    d = d[d["PersonCountAtRisk"] >= MIN_DEMOGRAPHIC_GROUP_SIZE]
    if d.empty:
        return None

    sexes = sorted(d["sex"].unique())
    ages = sorted(d["age"].unique(), key=_age_sort_key)
    fig = make_subplots(rows=1, cols=len(sexes), shared_yaxes=True, horizontal_spacing=0.05,
                        figure=_new_figure())
    top = 0.0
    for col, sex in enumerate(sexes, start=1):
        part = d[d["sex"] == sex].copy()
        part["order"] = part["age"].map(ages.index)
        part = part.sort_values("order")
        observed, lows, highs, observed_hover, predicted_hover = [], [], [], [], []
        for _, r in part.iterrows():
            n, events = r["PersonCountAtRisk"], r["PersonCountWithOutcome"]
            rate = events / n
            low, high = _wilson_interval(events, n)
            observed.append(rate)
            lows.append(rate - low)
            highs.append(high - rate)
            people = f"{int(n):,} people, {int(events):,} with outcome"
            observed_hover.append(f"<b>{sex}, {r['age']}</b><br>Observed {rate:.3f} "
                                  f"(95% CI {low:.3f}–{high:.3f})<br>{people}")
            predicted_hover.append(f"<b>{sex}, {r['age']}</b><br>Mean predicted "
                                   f"{r['averagePredictedProbability']:.3f}<br>{people}")
            top = max(top, high, r["averagePredictedProbability"])
        fig.add_trace(go.Scatter(
            x=part["age"], y=part["averagePredictedProbability"], mode="lines+markers",
            name="Mean predicted risk", legendgroup="predicted", showlegend=col == 1,
            line=dict(color=_FM_PURPLE, width=2), marker=dict(size=8, color=_FM_PURPLE, line=dict(color="#fff", width=1.5)),
            text=predicted_hover, hovertemplate="%{text}<extra></extra>",
        ), row=1, col=col)
        fig.add_trace(go.Scatter(
            x=part["age"], y=observed, mode="markers",
            name="Observed outcome rate", legendgroup="observed", showlegend=col == 1,
            marker=dict(size=9, color=_FM_SKY_DEEP, line=dict(color="#fff", width=1.5)),
            error_y=dict(type="data", symmetric=False, array=highs, arrayminus=lows,
                         color="rgba(36, 150, 200, 0.45)", thickness=1.5, width=0),
            text=observed_hover, hovertemplate="%{text}<extra></extra>",
        ), row=1, col=col)

    _style_figure(fig, height=380, legend=True, top=72)
    fig.update_layout(legend=dict(y=1.14))
    fig.update_xaxes(categoryorder="array", categoryarray=ages, title_text="Age group", tickangle=-45)
    fig.update_yaxes(range=[0, min(1.0, top * 1.08) or 1])
    fig.update_yaxes(title_text="Outcome rate", row=1, col=1)
    # Facet labels, top left of each panel
    for col, sex in enumerate(sexes, start=1):
        domain = fig.layout["xaxis" if col == 1 else f"xaxis{col}"].domain
        fig.add_annotation(text=f"<b>{sex}</b>", x=domain[0], y=1.0, xref="paper", yref="paper",
                           xanchor="left", yanchor="bottom", yshift=4, showarrow=False,
                           font=dict(size=12, color=_FM_NAVY))

    footnote = None
    if hidden:
        footnote = (f"{hidden} age group{'s' if hidden != 1 else ''} with fewer than "
                    f"{MIN_DEMOGRAPHIC_GROUP_SIZE} people {'are' if hidden != 1 else 'is'} not shown.")
    return {
        "key": "demographics", "title": "Calibration by Age & Sex", "icon": "bi-people",
        "note": "Mean predicted risk and observed outcome rate in each age group, with 95% CIs.",
        "stat": None, "html": _render_figure(fig), "wide": True, "footnote": footnote,
    }


def _threshold_chart(df, threshold, best_f1):
    d = _numeric_frame(df, ["predictionThreshold"] + list(FEDMORE_METRIC_COLORS))
    d = d.dropna(subset=["predictionThreshold"]).sort_values("predictionThreshold")
    if d.empty:
        return None
    names = {"f1Score": "F1 score", "accuracy": "Accuracy", "sensitivity": "Sensitivity", "specificity": "Specificity"}
    fig = _new_figure()
    for metric, color in FEDMORE_METRIC_COLORS.items():
        fig.add_trace(go.Scatter(
            x=d["predictionThreshold"], y=d[metric], mode=_line_mode(len(d)), name=names[metric],
            line=dict(color=color, width=2), marker=dict(size=8),
            hovertemplate="%{y:.3f}",
        ))
    if threshold is not None:
        fig.add_vline(x=threshold, line=dict(color=_FM_NAVY, width=1.5, dash="dot"))
        _threshold_label(fig, f"Max F1 at {threshold:.3f}", threshold,
                         d["predictionThreshold"].min(), d["predictionThreshold"].max())
    _style_figure(fig, height=420, legend=True, top=56)
    fig.update_layout(hovermode="x unified", legend=dict(y=1.08))
    fig.update_xaxes(title_text="Prediction threshold (predicted risk)", hoverformat=".3f",
                     showspikes=True, spikemode="across", spikethickness=1, spikecolor=_FM_GUIDE, spikedash="solid")
    fig.update_yaxes(title_text="Metric value", range=[-0.01, 1.03])
    return {
        "key": "threshold", "title": "Metrics by Threshold", "icon": "bi-sliders",
        "note": "F1, accuracy, sensitivity and specificity if people above each predicted risk are flagged.",
        "stat": f"Max F1 {best_f1:.3f} at threshold {threshold:.3f}" if threshold is not None else None,
        "html": _render_figure(fig), "wide": True,
    }


def _frame_for_set(records, dataset):
    if not records:
        return None
    df = pd.DataFrame(records)
    if "evaluation" not in df:
        return None
    return df[df["evaluation"] == dataset]


def prepare_performance_charts(csv_data, evaluation_statistics=None):
    """
    Build the review page charts per evaluation set from the PLP result CSVs.
    Returns {"Train": {"label": ..., "charts": [chart, ...]}, ...}; each chart is a dict with
    key, title, icon, note, stat, html and optional wide / footnote. Missing files skip their charts.
    """
    evaluation_statistics = evaluation_statistics or {}
    performance = OrderedDict()
    for dataset in ["Train", "Test", "CV"]:
        stats = evaluation_statistics.get(dataset, {})
        threshold_df = _frame_for_set(csv_data.get("thresholdSummary"), dataset)
        has_thresholds = threshold_df is not None and not threshold_df.empty
        threshold, best_f1 = _max_f1_threshold(threshold_df) if has_thresholds else (None, None)

        builders = [
            lambda: _roc_chart(threshold_df, stats) if has_thresholds else None,
            lambda: _precision_recall_chart(threshold_df, stats) if has_thresholds else None,
            lambda: _threshold_chart(threshold_df, threshold, best_f1) if has_thresholds else None,
            lambda: _risk_distribution_chart(_frame_for_set(csv_data.get("predictionDistribution"), dataset), threshold),
            lambda: _calibration_chart(_frame_for_set(csv_data.get("calibrationSummary"), dataset), stats),
            lambda: _demographic_chart(_frame_for_set(csv_data.get("demographicSummary"), dataset)),
        ]
        charts = []
        for build in builders:
            try:
                chart = build()
            except Exception:
                logger.exception("Failed to build a %s performance chart", dataset)
                chart = None
            if chart:
                chart.setdefault("wide", False)
                chart.setdefault("footnote", None)
                chart["help"] = CHART_HELP.get(chart["key"])
                charts.append(chart)
        if charts:
            performance[dataset] = {"label": EVALUATION_SET_LABELS.get(dataset, dataset), "charts": charts}
    return performance


### Use in signals.py ###
def extract_tar_start_date(tar):
    return re.search(r"\d+", tar).group(0)

def extract_tar_end_date(tar):
    return re.search(r"(\d+)(?!.*\d)", tar).group(1)


### Use in BiasAssessmentClient in clients.py ###
"""
Your `predictions.csv` must include these columns:
- `ageYear` - Person's age in years EXISTS
- `GENDER_SOURCE_VALUE` - Gender attribute Needs to be mapped on gender column
- `RACE_SOURCE_VALUE` - Needs to be retrieved from the main db
- `ETHNICITY_SOURCE_VALUE` - Needs to be retrieved from the main db
- `outcomeCount` - Exists
- `threshold_applied` - Exists
- `evaluationType` - Exists


ageYear              
GENDER_SOURCE_VALUE - gender             float64
RACE_SOURCE_VALUE - need to extract from database
ETHNICITY_SOURCE_VALUE - need to extract from database
outcomeCount         float64
threshold_applied      int64
evaluationType        object
"""

def _apply_optimal_threshold(model_dir):
    df = pd.read_csv(os.path.join(model_dir, 'thresholdSummary.csv'))
    optimal_threshold = df['f1Score'].max()
    return optimal_threshold


def extract_prediction_dataset(model_dir, max_wait=15, check_interval=1):
    """
        Model dir should be the model_dir where the runPlp.rds is stored 
    """
    runPlp_path = os.path.join(model_dir, 'runPlp.rds')
    start_time = time.time()
    # Wait loop until the file exists
    while not os.path.exists(runPlp_path):
        elapsed = time.time() - start_time
        if elapsed >= max_wait:
            raise FileNotFoundError(f"{runPlp_path} not found after {max_wait} seconds.")
        time.sleep(check_interval)
    
    r_obj = None
    try:
        r_obj = read_rds(runPlp_path)
    except Exception as e:
        raise RuntimeError(f"Failed to read RDS file: {str(e)}")
    
    # Extract columns and data
    columns = r_obj['data'][1]['attributes']['names']['data']
    data = [d['data'] for d in  r_obj['data'][1]['data']]
    df = pd.DataFrame(data, columns).T
    df = df[df["evaluationType"] != "CV"]
    # Apply optimal threshold
    optimal_threshold = _apply_optimal_threshold(model_dir)
    df['threshold_applied'] = df.apply(lambda x: 1 if x['value']>=optimal_threshold else 0,axis=1)
    # Rename / add demographic columns
    df = df.rename(columns={'gender': 'GENDER_SOURCE_VALUE'})
    df['RACE_SOURCE_VALUE'] = None
    df['ETHNICITY_SOURCE_VALUE'] = None
    # df= _extract_demographics(df)
    # Save CSV
    bias_assessment_path = os.path.join(model_dir, 'bias_assessment')
    os.makedirs(bias_assessment_path, exist_ok=True)
    df.to_csv(os.path.join(bias_assessment_path, 'predictions.csv'), index=False)

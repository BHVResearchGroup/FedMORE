import time
import tempfile, zipfile, os, re, shutil, logging, json
from FedMORE.settings import MEDIA_ROOT, R_SCRIPT_DIR
from .models import PLPModel, UseCase
import pandas as pd
from collections import OrderedDict
import plotly.graph_objects as go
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
    # Define color codes for each UseCaseOwner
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
    if not study_title:
        return None

    # Normalize: remove leading/trailing spaces, uppercase everything
    clean = study_title.strip().upper()

    # Extract only the first alphanumeric word prefix
    # AUTH-V1 → AUTH
    # AUTH V1 → AUTH
    # AUTH_V1 → AUTH
    # EUROSPINE-TEST → EUROSPINE
    match = re.match(r"([A-Z]+)", clean)
    if not match:
        return None

    prefix = match.group(1)

    # Validate against available UseCaseOwner choices
    valid_owners = {choice: choice for choice, _ in UseCase.UseCaseOwner.choices}

    return valid_owners.get(prefix, None)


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

def prepare_threshold_summary_charts(csv_data_threshold_summary):
    df = pd.DataFrame(csv_data_threshold_summary)
    threshold_charts = {}
    for dataset in ["Train", "Test", "CV"]:
        df_subset = df[df["evaluation"] == dataset]
        if df_subset.empty:
            continue

        # Prediction threshold plots
        pred_div = create_threshold_plot(df_subset, threshold_column="predictionThreshold")
        # Preference threshold plots
        pref_div = create_threshold_plot(df_subset, threshold_column="preferenceThreshold")

        threshold_charts[dataset] = {
            "prediction": pred_div,
            "preference": pref_div
        }
    return threshold_charts

def camel_to_title(text):
    # Insert a space before each capital letter (except the first)
    spaced = ''.join([' ' + c if c.isupper() else c for c in text]).strip()
    # Capitalize the first character
    return spaced[0].upper() + spaced[1:]

# FedMORE chart colors: fixed per metric (validated for colorblind separation and
# >= 3:1 contrast on white). F1 carries the brand purple as the headline metric.
FEDMORE_METRIC_COLORS = {
    "f1Score": "#6a3f8a",      # brand purple
    "accuracy": "#2496c8",     # deep sky
    "sensitivity": "#d07820",  # amber
    "specificity": "#c2457e",  # rose
}
FEDMORE_REFERENCE_LINE_COLOR = "#1f2559"  # brand navy

def create_threshold_plot(df, threshold_column="predictionThreshold"):
    fig = go.Figure()

    # Plot F1 and Accuracy
    fig.add_trace(go.Scatter(x=df[threshold_column], y=df["f1Score"],
                             mode='lines+markers', name='F1 Score',
                             line=dict(color=FEDMORE_METRIC_COLORS["f1Score"])))
    fig.add_trace(go.Scatter(x=df[threshold_column], y=df["accuracy"],
                             mode='lines+markers', name='Accuracy',
                             line=dict(color=FEDMORE_METRIC_COLORS["accuracy"])))

    # Plot Sensitivity and Specificity
    fig.add_trace(go.Scatter(x=df[threshold_column], y=df["sensitivity"],
                             mode='lines+markers', name='Sensitivity',
                             line=dict(color=FEDMORE_METRIC_COLORS["sensitivity"])))
    fig.add_trace(go.Scatter(x=df[threshold_column], y=df["specificity"],
                             mode='lines+markers', name='Specificity',
                             line=dict(color=FEDMORE_METRIC_COLORS["specificity"])))

    # Find threshold that maximizes F1
    max_f1_idx = df["f1Score"].idxmax()
    max_f1 = df.loc[max_f1_idx, "f1Score"]
    optimal_threshold = df.loc[max_f1_idx, threshold_column]
    
    # Add vertical dotted line
    fig.add_vline(x=optimal_threshold, line=dict(color=FEDMORE_REFERENCE_LINE_COLOR, dash='dot'),
                  annotation_text=f"threshold: {optimal_threshold:.3f}",
                  annotation_position="top left")

    fig.update_layout(
        # title=f"Performance Metrics vs {camel_to_title(threshold_column)}",
        title=dict(
            text=(
                f"Performance Metrics vs {camel_to_title(threshold_column)}"
                f"<br><sup>Max F1 = {max_f1:.3f} at {camel_to_title(threshold_column)} = {optimal_threshold:.3f}</sup>"
            ),
            x=0.05,  # center the title
            y=0.92
        ),
        margin=dict(t=120),
        xaxis_title=camel_to_title(threshold_column),
        yaxis_title="Metric Value",
        template="plotly_white",
        font=dict(family="Inter, sans-serif"),
        height=500,
        autosize=True,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.01,
            xanchor="center",
            x=0.5
        )
    )

    return plot(fig, output_type='div', include_plotlyjs=False, config={"responsive": True})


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

from celery import shared_task
import os, time, zipfile, shutil, docker, json
from .helpers import extract_analysis_folder, prepare_plp_prediction_script, prepare_plp_results_evaluation_script, _risk_class_from_score
from FedMORE.settings import MEDIA_ROOT, R_SCRIPT_DIR

socket_path = 'unix:///var/run/docker.sock'

# Create the Docker client with the custom socket path
client = docker.DockerClient(base_url=socket_path)

# Replace with your container name or ID
container = client.containers.get(f"{os.getenv('APP_PREFIX', 'fedmore')}_hades")

@shared_task(bind=True)
def save_model_results_evaluation(self, run_plp_path, covariate_importance_path, model_pk=None):
    task_id = self.request.id
    dest_path = os.path.join(MEDIA_ROOT, 'model_evaluation', task_id)
    os.makedirs(dest_path, exist_ok=True)

    # 1. Copy required files
    try:
        shutil.copy(run_plp_path, os.path.join(dest_path, "runPlp.rds"))
        shutil.copy(covariate_importance_path, os.path.join(dest_path, "covariateImportance.csv"))
        shutil.copy(
            os.path.join(R_SCRIPT_DIR, "plp_results_evaluation.R"),
            os.path.join(dest_path, "plp_results_evaluation.R")
        )
        os.remove(run_plp_path)
        os.remove(covariate_importance_path)
    except Exception as e:
        return {"error": f"File copy failed: {str(e)}"}
    
    # 2. Patch working directory inside R script
    patch_result = prepare_plp_results_evaluation_script(task_id)
    if "error" in patch_result:
        return patch_result
    
    # 3. Build Docker execution command
    script_path = f"/home/ohdsi/media/model_evaluation/{task_id}/plp_results_evaluation.R"
    docker_command = f'Rscript {script_path}'
    try:
        exec_result = container.exec_run(
            docker_command,
            stdout=True,
            stderr=True
        )
        stdout = exec_result.output.decode("utf-8", errors="ignore")
    except Exception as e:
        return {"error": f"Docker execution failed: {str(e)}"}

    # 4. Wait for required CSVs
    required_files = [
        "evaluationStatistics.csv",
        "thresholdSummary.csv",
        "demographicSummary.csv",
        "calibrationSummary.csv",
        "predictionDistribution.csv",
    ]

    timeout = 60 # define timeout in seconds
    elapsed = 0
    while elapsed < timeout:
        if all(os.path.exists(os.path.join(dest_path, "results", f)) for f in required_files):
            break
        time.sleep(1)
        elapsed += 1

    if elapsed >= timeout:
        return {"error": "Timeout waiting for evaluation CSVs", "stdout": stdout}
    
    # 5. Move CSVs to media directory for permanent storage
    if model_pk:
        model_eval_path = os.path.join(MEDIA_ROOT, 'saved_model_evaluation', f"model_{model_pk}")
        os.makedirs(model_eval_path, exist_ok=True)
        try:
            for f in required_files:
                shutil.move(
                    os.path.join(dest_path, "results", f),
                    os.path.join(model_eval_path, f)
                )
            shutil.move(
                os.path.join(dest_path, "covariateImportance.csv"),
                os.path.join(model_eval_path, "covariateImportance.csv")
            )
            shutil.move(
                os.path.join(dest_path, "runPlp.rds"),
                os.path.join(model_eval_path, "runPlp.rds")
            )
            shutil.rmtree(dest_path)
        except Exception as e:
            return {"error": f"Failed to move evaluation CSVs: {str(e)}"}
    
    return {
        "status": "success",
        "task_id": task_id
    }


@shared_task(bind=True)
def get_prediction(self, zip_path, model_pk, use_case_owner=None):
    task_id = self.request.id
    dest_path = os.path.join(MEDIA_ROOT, 'plpData', task_id)
    os.makedirs(dest_path, exist_ok=True)
    # 1. Extract uploaded ZIP
    try:
        with zipfile.ZipFile(zip_path, "r") as zip_file:
            bad = zip_file.testzip()
            if bad:
                return {"error": f"Corrupted file inside ZIP: {bad}"}
            zip_file.extractall(dest_path)
            if os.path.exists(zip_path):
                os.remove(zip_path)
    except Exception as e:
        return {"error": f"Failed to extract ZIP: {str(e)}"}
    
    # 2. Copy base prediction script
    try:
        base_script = os.path.join(R_SCRIPT_DIR, "get_prediction.R")
        copied_script = os.path.join(dest_path, "get_prediction.R")
        shutil.copy(base_script, copied_script)
    except Exception as e:
        return {"error": f"Failed to copy prediction script: {str(e)}"}
    
    # 3. Prepare analysis folder & patch R scripts
    extract_result = extract_analysis_folder(model_pk, dest_path)
    if "error" in extract_result:
        return extract_result
    
    plp_prediction_result = prepare_plp_prediction_script(task_id, model_pk)
    if "error" in plp_prediction_result:
        return plp_prediction_result
    
    # 4. Build Docker execution command
    script_path = f"/home/ohdsi/media/plpData/{task_id}/get_prediction.R"
    docker_command = f'Rscript {script_path}'
    try:
        exec_result = container.exec_run(
            docker_command,
            stdout=True,
            stderr=True
        )
        stdout = exec_result.output.decode("utf-8", errors="ignore")
    except Exception as e:
        return {"error": f"Docker execution failed: {str(e)}"}

    # 5. Wait for results.json (max 60 seconds)
    result_json_path = os.path.join(dest_path, "results.json")
    timeout = 60 # define timeout in seconds
    elapsed = 0
    while not os.path.exists(result_json_path):
        time.sleep(1)
        elapsed += 1

        if elapsed >= timeout:
            return {
                "error": "Timeout: results.json not generated",
                "stdout": stdout,
            }
    
    # 6. Load results
    try:
        with open(result_json_path, "r") as file:
            data = json.load(file)
        patient_id = data[0]["subjectId"]
        score = data[0].get("score")
        optimal_threshold = data[0].get("optimal_threshold")
        risk_class = None
        relative_position = None
        color_code = None

        if score is not None and optimal_threshold is not None:
            risk_class, relative_position, color_code = _risk_class_from_score(score, optimal_threshold, use_case_owner)
    except Exception as e:
        return {"error": f"Failed to read results.json: {str(e)}"}   

    return {
        "patient_id": patient_id,
        "score": risk_class, # Return risk class instead of raw score
        "optimal_threshold": optimal_threshold,
        "model_output": score, # Include raw score for reference
        "relative_position": relative_position,
        "color_code": color_code,
    }


@shared_task(bind=True)
def get_top_covariates(self, zip_path, model_pk, top_k=10):
    task_id = self.request.id
    dest_path = os.path.join(MEDIA_ROOT, 'plpData', task_id)
    os.makedirs(dest_path, exist_ok=True)

    try:
        top_k = int(top_k)
        if top_k < 1:
            top_k = 10
    except (TypeError, ValueError):
        top_k = 10

    # 1. Extract uploaded ZIP
    try:
        with zipfile.ZipFile(zip_path, "r") as zip_file:
            bad = zip_file.testzip()
            if bad:
                return {"error": f"Corrupted file inside ZIP: {bad}"}
            zip_file.extractall(dest_path)
            if os.path.exists(zip_path):
                os.remove(zip_path)
    except Exception as e:
        return {"error": f"Failed to extract ZIP: {str(e)}"}

    # 2. Copy task R script
    try:
        base_script = os.path.join(R_SCRIPT_DIR, "get_top_covariates.R")
        copied_script = os.path.join(dest_path, "get_top_covariates.R")
        shutil.copy(base_script, copied_script)
    except Exception as e:
        return {"error": f"Failed to copy top covariates script: {str(e)}"}

    # 3. Extract the selected model analysis folder
    extract_result = extract_analysis_folder(model_pk, dest_path)
    if "error" in extract_result:
        return extract_result

    model_folder = os.path.basename(extract_result["extracted_to"])
    model_path = os.path.join(model_folder, 'plpResult', 'model')

    # 4. Run R script in HADES container
    script_path = f"/home/ohdsi/media/plpData/{task_id}/get_top_covariates.R"
    working_dir = f"/home/ohdsi/media/plpData/{task_id}"
    docker_command = f'Rscript {script_path} {working_dir} {model_path} {top_k}'
    try:
        exec_result = container.exec_run(
            docker_command,
            stdout=True,
            stderr=True
        )
        stdout = exec_result.output.decode("utf-8", errors="ignore")
    except Exception as e:
        return {"error": f"Docker execution failed: {str(e)}"}

    # 5. Wait for top_covariates.json
    result_json_path = os.path.join(dest_path, "top_covariates.json")
    timeout = 60
    elapsed = 0
    while not os.path.exists(result_json_path):
        time.sleep(1)
        elapsed += 1
        if elapsed >= timeout:
            return {
                "error": "Timeout: top_covariates.json not generated",
                "stdout": stdout,
            }

    # 6. Load results
    try:
        with open(result_json_path, "r") as file:
            data = json.load(file)
    except Exception as e:
        return {"error": f"Failed to read top_covariates.json: {str(e)}"}

    if isinstance(data, dict) and "error" in data:
        data["stdout"] = stdout
    return data


@shared_task(bind=True)
def get_modified_prediction(self, zip_path, model_pk, modified_covariate_values, use_case_owner=None):
    task_id = self.request.id
    dest_path = os.path.join(MEDIA_ROOT, 'plpData', task_id)
    os.makedirs(dest_path, exist_ok=True)

    # 1. Extract uploaded ZIP
    try:
        with zipfile.ZipFile(zip_path, "r") as zip_file:
            bad = zip_file.testzip()
            if bad:
                return {"error": f"Corrupted file inside ZIP: {bad}"}
            zip_file.extractall(dest_path)
            if os.path.exists(zip_path):
                os.remove(zip_path)
    except Exception as e:
        return {"error": f"Failed to extract ZIP: {str(e)}"}

    # 2. Store modified covariate values for the R script
    try:
        modified_values_path = os.path.join(dest_path, "modified_covariates.json")
        with open(modified_values_path, "w") as file:
            json.dump(modified_covariate_values, file)
    except Exception as e:
        return {"error": f"Failed to write modified covariate values: {str(e)}"}

    # 3. Copy task R script
    try:
        base_script = os.path.join(R_SCRIPT_DIR, "get_modified_prediction.R")
        copied_script = os.path.join(dest_path, "get_modified_prediction.R")
        shutil.copy(base_script, copied_script)
    except Exception as e:
        return {"error": f"Failed to copy modified prediction script: {str(e)}"}

    # 4. Extract the selected model analysis folder
    extract_result = extract_analysis_folder(model_pk, dest_path)
    if "error" in extract_result:
        return extract_result

    model_folder = os.path.basename(extract_result["extracted_to"])
    model_path = os.path.join(model_folder, 'plpResult', 'model')

    # 5. Run R script in HADES container
    script_path = f"/home/ohdsi/media/plpData/{task_id}/get_modified_prediction.R"
    working_dir = f"/home/ohdsi/media/plpData/{task_id}"
    docker_command = f'Rscript {script_path} {working_dir} {model_path}'
    try:
        exec_result = container.exec_run(
            docker_command,
            stdout=True,
            stderr=True
        )
        stdout = exec_result.output.decode("utf-8", errors="ignore")
    except Exception as e:
        return {"error": f"Docker execution failed: {str(e)}"}

    # 6. Wait for modified_prediction.json
    result_json_path = os.path.join(dest_path, "modified_prediction.json")
    timeout = 60
    elapsed = 0
    while not os.path.exists(result_json_path):
        time.sleep(1)
        elapsed += 1
        if elapsed >= timeout:
            return {
                "error": "Timeout: modified_prediction.json not generated",
                "stdout": stdout,
            }

    # 7. Load results
    try:
        with open(result_json_path, "r") as file:
            data = json.load(file)
    except Exception as e:
        return {"error": f"Failed to read modified_prediction.json: {str(e)}"}

    if isinstance(data, dict) and "error" in data:
        data["stdout"] = stdout
    elif isinstance(data, dict):
        patient_id = data.get("subjectId")
        score = data.get("modifiedScore")
        optimal_threshold = data.get("optimal_threshold")
        risk_class = None
        relative_position = None
        color_code = None

        if score is not None and optimal_threshold is not None:
            risk_class, relative_position, color_code = _risk_class_from_score(score, optimal_threshold, use_case_owner)

        data.update({
            "patient_id": patient_id,
            "score": risk_class,
            "optimal_threshold": optimal_threshold,
            "model_output": score,
            "relative_position": relative_position,
            "color_code": color_code,
        })
    return data


# # finish the task
# @shared_task(bind=True)
# def run_shiny_app(self, analysis_name):
#     dest_path = os.path.join(MEDIA_ROOT,'plpData',self.request.id)
#     if zipfile.is_zipfile(file_path):
#         with zipfile.ZipFile(file_path, 'r') as zip_ref:
#             zip_ref.extractall(dest_path)

#     # copy plp_viewer.r 
#     prediction_script = os.path.join(R_SCRIPT_DIR,'plp_viewer.R')
#     shutil.copy(prediction_script,dest_path)
#     # prepare_plp_viewer.r 
#     prepare_plp_viewer_script(os.path.join(dest_path,'plp_viewer.R'),model_name)
#     # exec_run with docker client
# #    docker_command = f'Rscript /home/ohdsi/media/plpData/{self.request.id}/{model_name}/plp_viewer.R'
# #    exec_log = container.exec_run(docker_command, stdout=True, stderr=True)

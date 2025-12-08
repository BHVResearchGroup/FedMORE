Version: 1.1 (12/2025)

This is a documentation for the REST API Endpoints of the PREPARE Middleware and their purpose of use. 

The REST API endpoint is hosted on CERTH’s server and is accessible via the prepare-rehab.iti.gr domain. All current API requests require basic authentication using a username and password.

Below is a short overview of the available endpoints and their use can be split for 2 purposes, with the first being the UI rendering of the stratification tool and the second one for inference. 

- /middleware/api/use-cases/
- /middleware/api/use-cases/<use_case_name>/
- /middleware/api/models/<int:pk>/plpData/download/
- /middleware/api/models/<int:model_pk>/inference/predict/
- /middleware/api/tasks/<str:task_id>/status/


# Rendering The Stratification Tool

### Retrieve available use cases 

- **API**: GET {{base_url}}/middleware/api/use-cases/
- **Purpose**: Retrieve a list of all the supported use cases and information regarding their available scenarios and trained models. 
```
[
    {
        "use_case_owner": "AUTH",
        "defined_scenarios": 3,
        "available_models_count": 3
    },
    {
        "use_case_owner": "ISICO",
        "defined_scenarios": 6,
        "available_models_count": 4
    },
]
```


## Retrieve the scenarios and available models ready for a Use-Case

If the stratification tool can be supported for a use-case e.g.: **AUTH** the following endpoint can be accessed to retrieve all the available scenarios and trained models to support it. 

- **API**: GET {{base_url}}/middleware/api/use-cases/<use_case_owner>
- **Purpose**: Retrieve a list of all the available scenarios and trained models to render the stratification tool. 

Time-at-risk elements indicate distinct time periods that should be displayed.

Each time-at-risk element contains multiple scenarios, each defined by a `target_cohort` and an `outcome_cohort`. A scenario may also include a `sub_scenarios` field, representing child scenarios that share the same outcome cohort as their parent.

The available models can be used to generate prediction scores for supported scenarios by linking the target and outcome cohorts. The `pk` field should be applied in endpoints related to the inference pipeline.

```
{
    "use_case_owner": "AUTH",
    "time_at_risks": [
        {
            "tar_end": 6530,
            "scenarios": [
                {
                    "target_cohort": "[1] Hypertensive disorder",
                    "description": null,
                    "outcome_cohort": "[9] Stroke"
                },
                {
                    "target_cohort": "[4] Any drug group",
                    "description": null,
                    "outcome_cohort": "[9] Stroke",
                    "sub_scenarios": [
                        {
                            "target_cohort": "[5] (a) Antihypertensive agents",
                            "description": ""
                        }
                    ]
                }
            ]
        }
    ],
    "available_models": [
        {
            "pk": 1,
            "target_cohort": "[1] Hypertensive disorder",
            "outcome_cohort": "[9] Stroke"
        },
        {
            "pk": 2,
            "target_cohort": "[4] Any drug group",
            "outcome_cohort": "[9] Stroke"
        },
        {
            "pk": 3,
            "target_cohort": "[5] (a) Antihypertensive agents",
            "outcome_cohort": "[9] Stroke"
        }
    ]
}
```

## Patient Prediction Workflow

This workflow includes three coordinated steps to generate a **prediction score** for a specific patient using a **machine learning model** hosted on the **PREPARE Middleware (PMW)** and **OPW** systems.

---

## **Step 1: Retrieve Model PLP Data from Middleware**

- **API:**  
    `GET {{base_url}}/middleware/api/models/{{model_pk}}/plpData/download?patient_id={{patient_id}}
- **Purpose:**  
    Downloads the `plpData.zip` file, which contains model-specific metadata and scripts required to extract patient covariates.

---

## **Step 2: Generate Patient-Specific Features via OPW**

- **APIs:**
    
    - `POST /api/retrieve_patient_covariate_values` — Upload `plpData.zip` and patient ID.
    - `GET /api/tasks/{task_id}` — Poll for task completion.
    - `GET /api/tasks/{task_id}/download-results` — Download `features.zip` once ready.
- **Purpose:**  
    Extracts patient-specific covariate values and returns a `features.zip` file needed for model inference.

---

## **Step 3: Get Patient Prediction Score via Middleware**

- **APIs:**
    - `POST {{base_url}}/middleware/api/models/{{model_pk}}/inference/predict/` — Upload `features.zip`.
    - `GET {{base_url}}/middleware/api/tasks/{{task_id}}/status/ — Poll until prediction result is available.
- **Purpose:**  
    Submits patient features to the selected model for inference and retrieves the prediction score.

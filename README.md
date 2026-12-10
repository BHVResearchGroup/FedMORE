<p align="center">
  <img src=".github/assets/fedmore-banner.png" alt="FedMORE: Model Orchestration, Review &amp; Execution in Federated Health Data Networks" width="720">
</p>

<p align="center">
  An MLOps framework that takes OHDSI patient-level prediction models from network study results<br>
  to reviewed, registered and executable models, with feature extraction running inside each participating site.
</p>

<p align="center">
  <img alt="Python 3.11" src="https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white">
  <img alt="Django 4.2" src="https://img.shields.io/badge/Django-4.2-092E20?logo=django&logoColor=white">
  <img alt="OHDSI HADES" src="https://img.shields.io/badge/OHDSI-HADES%20%C2%B7%20PLP-1f2559">
  <img alt="OMOP CDM" src="https://img.shields.io/badge/data-OMOP%20CDM-6a3f8a">
  <img alt="Docker Compose" src="https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white">
  <a href="LICENSE"><img alt="License: Apache 2.0" src="https://img.shields.io/badge/License-Apache%202.0-74cef4"></a>
</p>

<p align="center">
  <a href="#overview">Overview</a> ·
  <a href="#key-features">Features</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#getting-started">Getting started</a> ·
  <a href="#rest-api">REST API</a> ·
  <a href="#limitations-and-responsible-use">Limitations</a> ·
  <a href="#citation">Citation</a> ·
  <a href="#license">License</a>
</p>

---

## Overview

Federated networks built on the OMOP Common Data Model (CDM) and the OHDSI tool stack let many institutions develop patient-level prediction (PLP) models together without pooling their data. A network study, however, usually ends with a set of zipped result packages, one per data partner. Those packages are hard to compare, hard to keep track of, and hard to apply to a new patient.

FedMORE adds the operational layer that turns those results into models people can use:

1. **Discover**: browse network studies and data-partner submissions from Arachne.
2. **Review**: inspect each model's discrimination, calibration and key predictors before accepting it.
3. **Register**: file accepted models in a registry organised by clinical use case.
4. **Execute**: score individual patients through a REST API. Each patient's features are extracted at their own site.

FedMORE was developed in the EU-funded [**PREPARE**](https://prepare-rehab.eu/) project, where it manages prediction models for rehabilitation use cases across nine clinical sites. This repository accompanies the publication:

> **FedMORE: An MLOps Framework for Model Orchestration, Review, and Execution in Federated Health Data Networks.**<br>
> G. Giannios et al. *Manuscript in preparation.*

> [!NOTE]
> **Scope of this repository.** This repository contains the central FedMORE service: the web interface, REST API, model registry, performance review and central inference. The Local Prediction node that extracts features at each data partner is a separate service, in the companion repository [FedMORE_Local_Prediction_Node](https://github.com/BHVResearchGroup/FedMORE_Local_Prediction_Node). The federated-training experiments described in the paper are not part of this repository.

## Key features

| Stage | What FedMORE provides |
|---|---|
| **Discover** | Browse organisations, network studies, analyses and data-partner submissions from Arachne. Preview a submission's result package before importing anything. |
| **Review** | Headline metrics for each evaluation set (train, test, cross-validation), including AUROC, AUPRC, Brier score and calibration error. Interactive charts: ROC curve, precision–recall curve, metrics by threshold, predicted risk by outcome, calibration with 95% confidence intervals, and calibration by age and sex. Each chart has a built-in guide to reading it. A Key Predictors view ranks the model's coefficients by weight. Cohort definitions are shown from ATLAS/WebAPI. |
| **Register** | Import a single model or a whole scenario into the use case you choose. The use case that matches the study is suggested first, and you can create a new one without leaving the dialog. The Model Registry groups models by use case and scenario, and supports editing, deleting and downloading the original submission. |
| **Execute** | Asynchronous patient-level inference. FedMORE exports a model-specific `plpData.zip`. The Local Prediction node at the patient's site uses it to rebuild the model's cohorts and covariates from its own OMOP CDM, then returns `features.zip`. FedMORE scores the requested patient with the original PLP model in an R/HADES runtime. Scores are normalised and mapped to risk classes ([method](documentation/RISK_SCORE_NORMALIZATION_README.md)). |
| **Explain** | Patient Analysis Engine: the covariates that contribute most to a patient's score, and what-if predictions with modified covariate values ([method](documentation/PATIENT_ANALYSIS_ENGINE_MODIFIED_PREDICTION.md)). |

Models built on **custom cohorts** are supported. For those models, the export also contains the cohort-creation SQL and the custom covariate builders, so each site can rebuild the same cohorts locally.

## Architecture

```mermaid
flowchart LR
    subgraph NET["OHDSI network services"]
        ARACHNE["Arachne Central<br/>network study execution"]
        WEBAPI["ATLAS / WebAPI<br/>cohort definitions"]
    end

    FEDMORE["<b>FedMORE</b><br/>web UI · REST API<br/>model registry<br/>Celery · R/HADES"]

    CLIENT["Client application<br/>e.g. risk stratification tool"]

    subgraph SITE["Data partner site"]
        LPN["Local Prediction node<br/>feature extraction · HADES"]
        CDM[("OMOP CDM")]
    end

    ARACHNE -- "study results" --> FEDMORE
    WEBAPI -- "cohorts" --> FEDMORE
    FEDMORE <-->|"model export<br/>features → score"| CLIENT
    CLIENT <-->|"model export<br/>features"| LPN
    LPN --- CDM

    classDef core fill:#6a3f8a,stroke:#1f2559,color:#ffffff
    class FEDMORE core
```

### Services

| Service | Role |
|---|---|
| `web` | Django 4.2 and Django REST Framework (Gunicorn in production): web UI, REST API and model registry. |
| `celery_worker` | Runs long jobs: result evaluation, prediction, covariate analysis and what-if prediction. |
| `hades` | R runtime with OHDSI HADES and PatientLevelPrediction. It runs the scripts in [`prediction_middleware/R-Scripts/`](prediction_middleware/R-Scripts) against the stored models. |
| `pgdb` | PostgreSQL 14: use cases, scenarios, models and their metadata. |
| `redis` | Celery broker and result backend. |
| `nginx` | Serves static and media files. |
| Traefik (external) | Routes `/fedmore` to `web`, and `/fedmore/static` and `/fedmore/media` to `nginx`. |

### Patient-level prediction flow

A client application coordinates two asynchronous services: FedMORE, and the Local Prediction node at the patient's site. Both return a status link that the client polls.

```mermaid
sequenceDiagram
    autonumber
    participant C as Client application
    participant F as FedMORE
    participant O as Local Prediction node (site)
    participant D as OMOP CDM (site)

    C->>F: GET models/{id}/plpData/download/?patient_id=…
    F-->>C: plpData.zip
    C->>O: POST retrieve_patient_covariate_values (plpData.zip, patient_id)
    O-->>C: status link
    O->>D: generate cohorts, extract covariates
    C->>O: GET tasks/{task_id} until complete
    C->>O: GET tasks/{task_id}/download-results
    O-->>C: features.zip
    C->>F: POST models/{id}/inference/predict/ (features.zip)
    F-->>C: status link
    C->>F: GET tasks/{task_id}/status/ until complete
    F-->>C: risk class, model output, threshold
```

- **`plpData.zip`** (FedMORE → site) contains a feature-extraction script pre-filled with the patient id, the target and outcome cohort ids and the population settings. It also carries the cohort definitions (`Cohorts.csv` and SQL) and the model's `plpData` folder from the result package, whose metadata holds the covariate settings. For custom-cohort models it adds the cohort-creation SQL and the custom covariate builders. It contains no database connection details.
- **At the site**, the Local Prediction node adds the CDM connection details from its own configuration, so credentials never leave the site. It generates the cohorts and runs PatientLevelPrediction's `getPlpData` with the model's covariate settings in a local HADES container.
- **`features.zip`** (site → FedMORE) contains the extracted `plpData` for the target cohort and the patient's row in the study population (`patient.rds`).
- **Scoring.** FedMORE applies the original model to that patient only. It returns the risk class, the raw model output, and the model's maximum-F1 threshold on the test set. If the patient is not in the target cohort, the job returns an error message instead of a score.

### Local Prediction node (companion service)

The Local Prediction node is a small Django REST, Celery and R/HADES service that each data partner deploys next to its OMOP CDM. It is configured with the site's CDM connection (DBMS, host, port, user, password and CDM schema) and exposes three endpoints:

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/api/retrieve_patient_covariate_values` | Upload `plpData.zip` (`file`) and a `patient_id` (multipart form). Starts extraction and returns a status link. |
| `GET` | `/api/tasks/{task_id}` | Task status: `pending`, `processing`, `complete` or `failed`. |
| `GET` | `/api/tasks/{task_id}/download-results` | Download `features.zip`. |

Its source code, setup instructions and site deployment guide are in the [FedMORE_Local_Prediction_Node](https://github.com/BHVResearchGroup/FedMORE_Local_Prediction_Node) repository.

## Getting started

### Prerequisites

- Docker Engine with `docker-compose`, and `make`. The Makefile calls `sudo docker-compose`.
- A Traefik reverse proxy attached to an external Docker network named `traefik_net`. The routing labels are in [`docker-compose.traefik.yml`](docker-compose.traefik.yml).
- Accounts on an **Arachne Central** instance and an **OHDSI WebAPI** instance.
- Access to the FedMORE Docker registry. The Compose files pull the R/HADES runtime (`hades-prepare`) and the static-file server (`custom_nginx`) from `health.bhv.iti.gr`. Access is granted upon request: contact the [BHV group](https://bhv.iti.gr/), or open an issue.

### Run locally

```sh
git clone https://github.com/BHVResearchGroup/FedMORE.git
cd FedMORE
cp .env.example .env        # then fill in the values (see Configuration)

make dev-build
make dev-up
make dev-migrate
make dev-collectstatic
```

Create an administrator account:

```sh
make dev-shell-web
python manage.py createsuperuser
```

Open `http://localhost:8080/fedmore/`. Use your own host and port if Traefik listens elsewhere. In development the source folder is mounted into the containers and Django reloads on change.

Use `make dev-logs-web` and `make dev-logs-celery` to follow the logs, and `make dev-down` to stop the stack.

### Default use cases

Each `migrate` makes sure the use cases defined in [`prediction_middleware/default_use_cases.py`](prediction_middleware/default_use_cases.py) exist. These are the nine PREPARE use cases. To run FedMORE for a different network, replace or empty that dictionary, then create your use cases from the Model Registry.

### Production

```sh
make prod-build
make prod-up
make prod-migrate
make prod-collectstatic
```

| Compose file | Purpose |
|---|---|
| `docker-compose.dev.yml` | Local development with live reload (`make dev-*`). |
| `docker-compose.prod.yml` | Builds and runs production images (`make prod-*`). |
| `docker-compose.yml` | Deployment stack that pulls prebuilt images from a registry. The GitHub Actions workflow in [`.github/workflows/deploy.yml`](.github/workflows/deploy.yml) uses it. |
| `docker-compose.traefik.yml` | Traefik routing overlay, used with all three stacks. |

Containers, volumes and the network are named after `APP_PREFIX`, for example `fedmore_web`, `fedmore_celery_worker`, `fedmore_hades` and `fedmore_pgdata`.

## Configuration

All settings are read from `.env`. [`.env.example`](.env.example) lists every key.

| Variables | Purpose |
|---|---|
| `APP_PREFIX`, `URL_PREFIX` | Name prefix for containers and volumes, and the URL path the app is served under (`fedmore` and `/fedmore`). They must match. |
| `DOMAIN_NAME`, `TRAEFIK_ENTRYPOINTS` | Host and Traefik entrypoints used by the routing labels. |
| `NGINX_*` | Server name, upload size limit, and cache lifetimes for static and media files. |
| `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DJANGO_SETTINGS_MODULE`, `DJANGO_ALLOWED_HOSTS` | Core Django settings. |
| `DB_*` | PostgreSQL connection. |
| `CELERY_BROKER_URL` | Redis URL for Celery. The result backend defaults to the same Redis instance. |
| `ARACHNE_URL`, `ARACHNE_USERNAME`, `ARACHNE_PASSWORD` | Arachne Central account used to browse studies and download submissions. |
| `WEBAPI_HOST`, `WEBAPI_LDAP_USERNAME`, `WEBAPI_LDAP_PASSWORD` | OHDSI WebAPI account used to show cohort definitions. |
| `CERTH_API_USER`, `CERTH_API_PASS` | Service account (with an API token) that `migrate` creates for an external client application. Required. |
| `APP_VERSION`, `DOCKER_REGISTRY_TAG` | Image tags for the production and deployment stacks. |

## Using FedMORE

1. **Sign in** with a Django account.
2. **Network Studies.** Pick a study and an analysis to list the submissions from each data partner.
3. **Preview** a submission to see the analyses it contains. **Review** an analysis to inspect its performance charts and key predictors.
4. **Import** a model, or the whole scenario. Choose the use case it belongs to, or create a new one.
5. **Model Registry.** Browse use cases, their scenarios and models, and open any registered model to review it again.
6. **Integrate.** External applications use the REST API to run predictions against registered models.

## REST API

All endpoints live under `/fedmore/api/`. External clients authenticate with HTTP Basic authentication. The web interface uses its session.

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `use-cases/` | List use cases. |
| `GET` | `use-cases/{code}/` | One use case with its scenarios and models. |
| `GET` | `models/`, `models/{id}/` | List models, or show one model's details. |
| `GET` | `models/{id}/plpData/download/?patient_id=…` | Export for site-local feature extraction. |
| `POST` | `models/{id}/inference/predict/` | Score a `features.zip` (asynchronous). |
| `POST` | `models/{id}/inference/top-covariates/` | The patient's top contributing covariates (asynchronous). |
| `POST` | `models/{id}/inference/modified-predict/` | What-if prediction with modified covariate values (asynchronous). |
| `GET` | `tasks/{task_id}/status/` | Poll an asynchronous job: `pending`, `processing`, `complete` (with `result`) or `failed`. |

```sh
# Submit a patient's features for scoring
curl -u "username:password" -F "file=@features.zip" \
     https://your-host/fedmore/api/models/42/inference/predict/
# → {"message": "...", "status_link": "/fedmore/api/tasks/<task_id>/status/"}

# Poll until the job completes
curl -u "username:password" https://your-host/fedmore/api/tasks/<task_id>/status/
```

The full request and response reference is in [`documentation/REST_API_endpoints.md`](documentation/REST_API_endpoints.md).

## Repository structure

```text
.
├── FedMORE/                   Django project: settings, URLs, Celery app
├── prediction_middleware/     Core app: models, REST API, Arachne and WebAPI clients,
│   │                          Celery tasks, performance chart builders
│   ├── R-Scripts/             R scripts run in the HADES container (evaluation,
│   │                          inference, feature extraction, custom cohorts)
│   └── default_use_cases.py   Use cases created on migrate
├── demoUI/                    Demo pages: patient stratification, patient analysis engine
├── templates/                 Django templates
├── static/                    CSS, JavaScript, Bootstrap theme and brand assets
├── documentation/             API reference and methodology notes
├── docker-compose*.yml        Development, production, deployment and Traefik stacks
├── Makefile                   dev-* and prod-* shortcuts
├── .env.example               Configuration template
└── LICENSE                    Apache License 2.0
```

## Evaluation

The paper evaluates FedMORE in two settings:

- **Federated simulation on MIMIC-III.** Over 100 iterations, a federated model built by equal-weight averaging (FedAvg) of site-level LASSO logistic regression coefficients reached an AUROC of about 0.66. Models trained at a single site reached 0.58–0.60, and a centralised model trained on the pooled data about 0.69.
- **Deployment in PREPARE.** The deployment covered 9 sites, 9 network studies, more than 30 analyses and 20 registered models. Importing a model took about 10 s and central prediction about 30 s. Site-local feature extraction usually finished in under a minute.

See the publication for the full protocol and results.

## Limitations and responsible use

- FedMORE is **research software**. The models it serves are not clinically validated medical devices. Do not use their scores for clinical decisions without local validation and the required regulatory approval.
- Model coefficients and patient-level covariate contributions describe **associations** in the training data, not causal effects.
- The threshold highlighted in the review charts (maximum F1) is a statistical reference point, not a clinical decision threshold.
- What-if (modified prediction) analysis is **exploratory**. It shows how the model responds to changed inputs, not how a patient would respond to an intervention.
- Performance at a new site depends on how closely its data matches the development data, for example vocabulary versions and cohort definitions.

## Development notes

- **Theme.** The Bootstrap theme source is `static/bootstrap-5.3.8/scss/bootstrap-fedmore.scss`; the rebuild steps are in its header. Brand tokens (`--fm-navy`, `--fm-purple`, `--fm-sky`, …) live in `static/css/base-ui.css`.
- **Brand assets** are in `static/images/FedMORE-brand/`. The brand colours are Purple `#6a3f8a` (primary), Navy `#1f2559` (secondary), Sky `#74cef4` (info) and Mist `#f5f5fa` (background).
- **Static files.** After changing CSS or JavaScript, run `make dev-collectstatic`.
- **Migrations.** Use `make dev-makemigrations` and `make dev-migrate`. Both entrypoints also run `migrate` on start-up.

## Citation

If you use FedMORE in your research, please cite:

```bibtex
@unpublished{giannios_fedmore,
  title  = {FedMORE: An MLOps Framework for Model Orchestration, Review, and Execution in Federated Health Data Networks},
  author = {Giannios, Giorgos and others},
  note   = {Manuscript in preparation}
}
```

## License

FedMORE is released under the [Apache License 2.0](LICENSE).

## Acknowledgements

FedMORE is developed by the [BHV group](https://bhv.iti.gr/) at the Information Technologies Institute (ITI) of the Centre for Research and Technology Hellas (CERTH), within the [PREPARE](https://prepare-rehab.eu/) consortium. It builds on open-source OHDSI tools, including HADES, PatientLevelPrediction, Arachne and ATLAS/WebAPI.

**Funding.** The PREPARE project is funded by the European Union's Horizon Europe research and innovation programme under Grant Agreement No 101080288 (HORIZON-HLTH-2022-TOOL-12-01), and by UK Research and Innovation (UKRI) under grant No 10086219. Views and opinions expressed are those of the authors only and do not necessarily reflect those of the European Union or the European Health and Digital Executive Agency (HaDEA). Neither the European Union nor the granting authority can be held responsible for them.

## Contact

Questions, bug reports and feature requests are welcome as [GitHub issues](../../issues). For registry access or collaboration, contact the [BHV group](https://bhv.iti.gr/).

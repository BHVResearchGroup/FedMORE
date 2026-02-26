from django.db.models.signals import post_migrate, post_save, post_delete
import os, shutil
from django.dispatch import receiver
from django.contrib.auth.models import User
from PREPARE_predictions.settings import CERTH_API_USER, CERTH_API_PASS, MEDIA_ROOT
from rest_framework.authtoken.models import Token
from .models import UseCase, PLPModel, Scenario
from .helpers import extract_tar_start_date, extract_tar_end_date
import logging

logger = logging.getLogger(__name__)

@receiver(post_migrate)
def create_api_user(sender, **kwargs):
    if sender.name == 'prediction_middleware':
        user, created = User.objects.get_or_create(username=CERTH_API_USER)
        if created:
            user.set_password(CERTH_API_PASS)
            user.save()
            logger.info(f"Created user {CERTH_API_USER}")
        token, _ = Token.objects.get_or_create(user=user)
        logger.info(f"Token for {CERTH_API_USER}: {token.key}")


@receiver(post_migrate)
def populate_default_use_cases(sender, **kwargs):
    use_cases_dict = {
        "AUTH": {'label': "Stroke risk prediction in hypertension", "description": "The developed prediction models are designed to estimate the risk of ischemic or hemorrhagic stroke (and stroke-related death) in hypertensive patients. Specifically, the models were designed to reflect the effects of the four primary drug categories commonly prescribed for hypertension."},
        "ISICO": {'label': "Outcome prediction in idiopathic scoliosis", "description": "The developed prediction models are designed to estimate in individuals with idiopathic scoliosis undergoing different treatments, specific outcomes regarding radiographic progression, quality of life, aesthetics. Specifically, the models were designed to reflect the effects of three treatment options commonly followed for idiopathic scoliosis."},
        "EMC": {'label': "Outcome prediction for people with thumb base osteoarthritis", "description": "The developed prediction models are designed to estimate in people with thumb base osteoarthritis undergoing non-surgical treatment (i.e splinting, hand therapy, corticosteroid injection) specific outcomes regarding the likelihood of surgical intervention and satisfaction with the treatment results."},
        "RAD": {'label': "Estimated outcome of supervised exercise therapy for an individual with intermittent claudication", "description": "The developed prediction models are designed to estimate, in individuals with intermittent claudication undergoing supervised exercise therapy, specific outcomes regarding improvement in walking distance and quality of life."},
        "EUROSPINE": {'label': "Outcome prediction following surgical treatment for spinal disorders", "description": "The developed prediction models are designed to estimate, in patients with spinal disorders undergoing surgical treatment, specific outcomes at 3 months and 1 year after intervention. Primary outcomes include COMI score and pain levels (back/leg pain for back pain patients and neck/arm pain for neck pain patients). Secondary outcomes include patient satisfaction, global treatment outcome, and the occurrence of surgical and general complications."},
        "UNIVPM": {'label': "Outcome prediction in Parkinson’s disease and Parkinsonism", "description": "The developed prediction models are designed to estimate, in patients with Parkinson’s disease or Parkinsonism undergoing intensive rehabilitation or device-related drug/surgical treatments, changes in independence in activities of daily living as measured by UPDRS Part II. Outcomes are evaluated at 3 and 6 months after treatment, with clinical relevance defined by the minimal clinically important difference (MCID) of 3 points."},
        "OGSA": {'label': "Outcome prediction in inpatient rehabilitation after hip and knee replacement", "description": "The models estimate, at discharge, the length of stay and secondary outcomes including place of discharge, walking autonomy, care burden, and use of walking aids in patients undergoing inpatient rehabilitation after hip or knee replacement."},
        "UMIL": {'label': "Outcome prediction in temporomandibular joint disorders", "description": "The models estimate, in patients with temporomandibular joint disorders, outcomes of interventions aimed at improving quality of life, reducing pain, enhancing jaw function, and minimizing complications. They support clinical decisions across diagnosis, patient assessment, imaging, pain management, treatment planning, multidisciplinary care, and follow-up."},
        "URI": {'label': "Outcome prediction in lower limb loss rehabilitation", "description": "The models estimate, at admission, outcomes of comprehensive rehabilitation in patients with lower limb loss, including successful prosthesis fitting, prevention of falls, and avoidance of wounds."}
    }
    if sender.name == 'prediction_middleware':
        for owner, _label in UseCase.UseCaseOwner.choices:
            defaults = use_cases_dict.get(owner, {})
            obj, created = UseCase.objects.get_or_create(use_case_owner=owner, defaults=defaults)

            updated = False
            if not obj.label and "label" in defaults:
                obj.label = defaults["label"]
                updated = True
            if not obj.description and "description" in defaults:
                obj.description = defaults["description"]
                updated = True

            if updated:
                obj.save()
            

@receiver(post_save, sender=PLPModel)
def create_scenario_for_prediction_model(sender, instance, created, **kwargs):
    # If an empty scenario already exists for this target-outcome-tar pair, delete it
    Scenario.objects.filter(
        target_cohort=instance.target_cohort,
        outcome_cohort=instance.outcome_cohort,
        tar_start=extract_tar_start_date(instance.tar),
        tar_end=extract_tar_end_date(instance.tar),
        plp_model__isnull=True
    ).delete()

    # Then create a new scenario with model or update it
    scenario, scenario_created = Scenario.objects.get_or_create(
        plp_model=instance,
        defaults={
            "name": f"{instance.base_estimator} | {str(instance)}",
            "target_cohort": instance.target_cohort,
            "outcome_cohort": instance.outcome_cohort,
            "tar_start": extract_tar_start_date(instance.tar),
            "tar_end": extract_tar_end_date(instance.tar),
            "parent_scenario": None,
        }
    )

    # If it already existed, update its fields
    if not scenario_created:
        scenario.name = f"{instance.base_estimator} | {str(instance)}"
        scenario.target_cohort = instance.target_cohort
        scenario.outcome_cohort = instance.outcome_cohort
        scenario.tar_start = extract_tar_start_date(instance.tar)
        scenario.tar_end = extract_tar_end_date(instance.tar)
        scenario.save()


@receiver(post_save, sender=Scenario)
def sync_parent_outcome(sender, instance, **kwargs):
    if instance.parent_scenario:
        if instance.outcome_cohort != instance.parent_scenario.outcome_cohort:
            instance.outcome_cohort = instance.parent_scenario.outcome_cohort
            instance.save(update_fields=["outcome_cohort"])


@receiver(post_delete, sender=PLPModel)
def delete_model_evaluation_folder(sender, instance, **kwargs):
    """
    When a PLPModel is deleted, remove:
    MEDIA_ROOT/saved_model_evaluation/model_{instance.pk}
    """
    base_path = os.path.join(MEDIA_ROOT, "saved_model_evaluation")
    target_dir = os.path.join(base_path, f"model_{instance.pk}")

    if os.path.exists(target_dir):
        shutil.rmtree(target_dir)
        logger.info(f"[CLEANUP] Removed folder: {target_dir}")
    else:
        logger.warning(f"[CLEANUP] Folder not found: {target_dir}")
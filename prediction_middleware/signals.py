from django.db.models.signals import post_migrate, post_save, post_delete
import os, shutil
from django.dispatch import receiver
from django.contrib.auth.models import User
from FedMORE.settings import CERTH_API_USER, CERTH_API_PASS, MEDIA_ROOT
from rest_framework.authtoken.models import Token
from .models import UseCase, PLPModel, Scenario
from .default_use_cases import DEFAULT_USE_CASES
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
    if sender.name != 'prediction_middleware':
        return
    for owner, defaults in DEFAULT_USE_CASES.items():
        obj, created = UseCase.objects.get_or_create(use_case_owner=owner, defaults=defaults)

        # Fill in a label or description that is still empty, without overwriting edits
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
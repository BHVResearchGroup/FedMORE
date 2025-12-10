from django.db.models.signals import post_migrate, post_save, post_delete
import os, shutil
from django.dispatch import receiver
from django.contrib.auth.models import User
from PREPARE_predictions.settings import CERTH_API_USER, CERTH_API_PASS, MEDIA_ROOT
from rest_framework.authtoken.models import Token
from .models import UseCase, PLPModel, Scenario
from .helpers import extract_tar_start_date, extract_tar_end_date


@receiver(post_migrate)
def create_api_user(sender, **kwargs):
    if sender.name == 'prediction_middleware':
        user, created = User.objects.get_or_create(username=CERTH_API_USER)
        if created:
            user.set_password(CERTH_API_PASS)
            user.save()
            print(f"Created user {CERTH_API_USER}")
        token, _ = Token.objects.get_or_create(user=user)
        print(f"Token for {CERTH_API_USER}: {token.key}")


@receiver(post_migrate)
def populate_default_use_cases(sender, **kwargs):
    if sender.name == 'prediction_middleware':
        for owner, _label in UseCase.UseCaseOwner.choices:
            UseCase.objects.get_or_create(use_case_owner=owner)
        

@receiver(post_save, sender=PLPModel)
def create_scenario_for_prediction_model(sender, instance, created, **kwargs):
    if created:
        Scenario.objects.create(
            name=f"{instance.base_estimator} | {str(instance)}",
            target_cohort = instance.target_cohort,
            outcome_cohort = instance.outcome_cohort,
            tar_start = extract_tar_start_date(instance.tar),
            tar_end = extract_tar_end_date(instance.tar),
            plp_model=instance,
            parent_scenario=None
        )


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
        print(f"[CLEANUP] Removed folder: {target_dir}")
    else:
        print(f"[CLEANUP] Folder not found: {target_dir}")
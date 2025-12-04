from django.db.models.signals import post_migrate,post_save,pre_save
from django.dispatch import receiver
from django.contrib.auth.models import User
from PREPARE_predictions.settings import CERTH_API_USER, CERTH_API_PASS
from rest_framework.authtoken.models import Token
from django.db.models.signals import m2m_changed
from .models import UseCase, PLPModel, Scenario
from .helpers import extract_tar_start_date, extract_tar_end_date
@receiver(post_migrate)
def create_exeter_user(sender, **kwargs):
    if sender.name == 'prediction_middleware':
        user, created = User.objects.get_or_create(username=CERTH_API_USER)
        if created:
            user.set_password(CERTH_API_PASS)
            user.save()
            print(f"Created user {CERTH_API_USER}")
        token, _ = Token.objects.get_or_create(user=user)
        print(f"Token for {CERTH_API_USER}: {token.key}")
        
        
# @receiver(m2m_changed, sender=UseCase.possible_cohorts.through)
# def update_available_values_on_use_cases(sender, instance, **kwargs):
#     # Update only after items were added or removed
#     if kwargs["action"] in ("post_add", "post_remove", "post_clear"):
#         instance.update_possible_target_cohort()
#         instance.update_possible_outcome_cohort()
#         instance.update_possible_tars()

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
        )
        
@receiver(m2m_changed, sender=Scenario.sub_scenario.through)
def sync_sub_scenario_outcome(sender, instance, action, pk_set, **kwargs):
    if action == 'pre_add' and pk_set:
        # Bulk update all sub-scenarios to match parent's outcome_cohort
        Scenario.objects.filter(pk__in=pk_set).update(outcome_cohort=instance.outcome_cohort)
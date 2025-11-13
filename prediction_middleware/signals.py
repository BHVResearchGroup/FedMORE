from django.db.models.signals import post_migrate
from django.dispatch import receiver
from django.contrib.auth.models import User
from PREPARE_predictions.settings import CERTH_API_USER, CERTH_API_PASS
from rest_framework.authtoken.models import Token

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
import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):
    """Use cases are no longer limited to the built-in codes: they can be created in the UI."""

    dependencies = [
        ("prediction_middleware", "0002_remove_plpmodel_subcategory_model_and_more"),
    ]

    operations = [
        migrations.AlterField(
            model_name="usecase",
            name="use_case_owner",
            field=models.CharField(
                help_text="Short code that identifies the use case, e.g. RAD.",
                max_length=50,
                unique=True,
                validators=[
                    django.core.validators.RegexValidator(
                        "^[A-Z0-9][A-Z0-9_-]*$",
                        "Use capital letters, digits, '-' or '_', starting with a letter or digit (no spaces).",
                    )
                ],
            ),
        ),
    ]

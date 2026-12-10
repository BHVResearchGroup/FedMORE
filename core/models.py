from django.db import models
import uuid
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator


class Organization(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    arachne_id = models.IntegerField(default=None, blank=False, null=False)
    name = models.CharField(max_length=255,blank=False, null=False)
    
    class Meta:
        ordering = ["arachne_id"]
        verbose_name_plural = "organizations"
    
    def __str__(self):
        return self.name


class Datanode(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    arachne_id = models.IntegerField(default=None, blank=False, null=False)
    name = models.CharField(max_length=255,blank=False, null=False)
    description = models.CharField(max_length=255,blank=False, null=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name='datanodes'
    )
    
    class Meta:
        ordering = ["arachne_id"]
        verbose_name_plural = "datanodes"
    
    def __str__(self):
        return f"{self.name} hosted on {self.organization.name}'s OPW"


class Datasource(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    arachne_id = models.IntegerField(default=None, blank=False, null=False)
    name = models.CharField(max_length=64, unique=True, blank=False, null=False,
                            help_text="The name of the Datasource.")
    datanode = models.ForeignKey(
        Datanode,
        on_delete=models.CASCADE,
        related_name='datasources'
    )
    
    class Meta:
        ordering = ["arachne_id"]


class Study(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    arachne_id = models.IntegerField(default=None, blank=False, null=False)
    title = models.CharField(max_length=64, unique=True, blank=False, null=False,
                            help_text="The name of the Datasource.")
    datasources = models.ManyToManyField(
        Datasource,
        related_name='studies'
    )

    def __str__(self):
        return self.name

 
class PLPModel(models.Model):    
    submission_id = models.CharField(max_length=64, blank=False, null=False)
    name = models.CharField(max_length=64, blank=False, null=False, default="Add a name")
    description = models.TextField(max_length=256, blank=True, null=True, default="Add a description")
    federated_model = models.BooleanField(default=False)
    base_estimator = models.CharField(max_length=64, blank=True, null=False)
    analysis_folder_name = models.CharField(max_length=255, blank=False, null=False)
    target_cohort = models.CharField(max_length=255, blank=False, null=False)
    target_id = models.CharField(max_length=16, blank=True, null=True)
    outcome_cohort = models.CharField(max_length=255, blank=False, null=False)
    outcome_id = models.CharField(max_length=16, blank=True, null=True)
    file = models.FileField()
    plp_package_name = models.CharField(max_length=64)
    plp_data_path = models.CharField(max_length=64)
    tar = models.CharField(max_length=255, blank=False, null=False)
    datasource = models.CharField(max_length=64, blank=True, null=False)
    uploaded_at = models.DateTimeField()

    class Meta:
        unique_together = ('analysis_folder_name', 'submission_id')

    def __str__(self):
        return f'{self.target_cohort} and {self.outcome_cohort} for TAR: {self.tar}'
    
    
# Use case codes appear in URLs (/models/<code>/), so keep them short and URL-safe
use_case_code_validator = RegexValidator(
    r"^[A-Z0-9][A-Z0-9_-]*$",
    "Use capital letters, digits, '-' or '_', starting with a letter or digit (no spaces).",
)


class UseCase(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    use_case_owner = models.CharField(
        max_length=50,
        unique=True,
        validators=[use_case_code_validator],
        help_text="Short code that identifies the use case, e.g. RAD.",
    )
    description = models.TextField(max_length=512, blank=True, null=True)
    label = models.CharField(max_length=128, blank=True, null=True)
    pdf_report = models.FileField(upload_to="use_case_reports/", blank=True, null=True)
    
    def __str__(self):
        return f"Use case for: {self.use_case_owner}"


class Scenario(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(blank=True, null=True, default=None)
    description = models.TextField(blank=True, null=True)
    target_cohort = models.CharField(blank=False, null=False)
    outcome_cohort = models.CharField(blank=False, null=False)
    tar_start = models.IntegerField(blank=False, null=False)    
    tar_end = models.IntegerField(blank=False, null=False)
    use_case = models.ManyToManyField(
        UseCase,
        blank = True,
        related_name="scenarios"
    )
    plp_model = models.OneToOneField(
        PLPModel,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="scenario"
    )
    parent_scenario = models.ForeignKey(
        'self',
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name='sub_scenarios'
    )
    
    def __str__(self):
        if self.name:
            return self.name
        base_estimator = self.plp_model.base_estimator if self.plp_model else "none"
        return (
            f'{base_estimator} | {self.target_cohort} and {self.outcome_cohort} '
            f'for TAR: index date + {self.tar_start} | index date + {self.tar_end}'
        )
        
    def save(self, *args, **kwargs):
        if not self.name:
            base_estimator = self.plp_model.base_estimator if self.plp_model else "none"
            self.name = (
                f'{base_estimator} | {self.target_cohort} and {self.outcome_cohort} '
                f'for TAR: index date + {self.tar_start} | index date + {self.tar_end}'
            )
        super().save(*args, **kwargs)

    def clean(self):
        # Ensure the parent scenario has same outcome_cohort and TAR
        if self.parent_scenario:
            if self.parent_scenario.outcome_cohort != self.outcome_cohort:
                raise ValidationError(
                    f"Sub-scenario '{self}' must have the same outcome_cohort as the parent scenario."
                )
            if (self.parent_scenario.tar_start != self.tar_start 
                or self.parent_scenario.tar_end != self.tar_end):
                raise ValidationError(
                    f"Sub-scenario '{self}' must have the same Time At Risk (tar_start and tar_end) as the parent scenario."
                )

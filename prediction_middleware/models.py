from django.db import models
import uuid
from django.contrib.postgres.fields import ArrayField
from django.core.exceptions import ValidationError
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
    name = models.CharField(max_length=64, unique=False, blank=False, null=False, default="Add a name",
                            help_text="The name of the PLP Model")
    description = models.TextField(max_length=256, unique= False, blank=True, null=True, default="Add a description",
                                   help_text="A description of the prediction Model explaining what it predicts")
    federated_model = models.BooleanField(default=False,
                                          help_text="Whether the model created through a Federated Learning pipeline")
    base_estimator = models.CharField(max_length=64,unique=False, blank=True, null=False,
                                      help_text="Which estimator was used to train the model.")
    analysis_folder_name = models.CharField(max_length=255, blank=False, null=False)
    target_cohort = models.CharField(max_length=255, blank=False, null=False)
    outcome_cohort = models.CharField(max_length=255, blank=False, null=False)
    file = models.FileField()
    plp_package_name = models.CharField(max_length=64)
    plp_data_path = models.CharField(max_length=64)
    tar = models.CharField(max_length=255, blank=False, null=False)
    datasource =  models.CharField(max_length=64,unique=False, blank=True, null=False,
                                      help_text="The datasource where we the model was trained on")
                                        
    uploaded_at = models.DateTimeField(help_text="When was the model uploaded to the platform")
    class Meta:
        unique_together = ('analysis_folder_name', 'submission_id')

    def __str__(self):
        return f'{self.target_cohort} and {self.outcome_cohort} for TAR: {self.tar}'
    
    
class UseCase(models.Model):
    
    class UseCaseOwner(models.TextChoices):
        AUTH = 'AUTH', 'AUTH'
        ISICO = 'ISICO', 'ISICO'
        EMC = 'EMC', 'EMC'
        RAD = 'RAD', 'RAD'
        EUROSPINE = 'EUROSPINE', 'EUROSPINE'
        UNIVPN = 'UNIVPN', 'UNIVPN'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    use_case_owner = models.CharField(
        max_length=50,
        choices=UseCaseOwner.choices,
        unique=True
    )
    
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
    plp_model = models.ForeignKey(
        PLPModel,
        null = True,
        blank = True,
        on_delete=models.CASCADE,
        related_name="scenarios"
    )
    sub_scenario = models.ManyToManyField('self', 
                                          related_name="sub_scenarios",
                                          symmetrical=False,
                                          blank=True)
    
    def __str__(self):
        if self.name:
            return self.name
        else:
            return f'{self.target_cohort} and {self.outcome_cohort} for TAR: {self.tar}'
        
    def clean(self):
        for sub in self.sub_scenario.all():
            if sub.outcome_cohort != self.outcome_cohort:
                raise ValidationError(
                    f"Sub-scenario '{sub}' must have the same outcome_cohort as the parent scenario."
                )
            elif sub.tar_start != self.tar_start or sub.tar_end != self.tar_end:
                raise ValidationError(
                    f"Sub-scenario '{sub}' must have the Time At Risk start (tar_start) and end (tar_end)  outcome_cohort as the parent scenario."
                )
from django.db import models


class Investor(models.Model):
    """Table 1: investors — Basic investor demographic & research profile."""

    GENDER_CHOICES = [
        ('Male', 'Male'),
        ('Female', 'Female'),
        ('Non-Binary', 'Non-Binary'),
        ('Prefer not to say', 'Prefer not to say'),
    ]
    EDUCATION_CHOICES = [
        ('High School', 'High School'),
        ('Bachelor Degree', 'Bachelor Degree'),
        ('Master Degree', 'Master Degree'),
        ('Doctorate / PhD', 'Doctorate / PhD'),
        ('Professional Certification (CFA/CA/MBA)', 'Professional Certification (CFA/CA/MBA)'),
        ('Other', 'Other'),
    ]
    INCOME_CHOICES = [
        ('Under ₹5L / <$15K', 'Under ₹5L / <$15K'),
        ('₹5L - ₹15L / $15K-$50K', '₹5L - ₹15L / $15K-$50K'),
        ('₹15L - ₹35L / $50K-$100K', '₹15L - ₹35L / $50K-$100K'),
        ('₹35L - ₹75L / $100K-$200K', '₹35L - ₹75L / $100K-$200K'),
        ('Above ₹75L / $200K+', 'Above ₹75L / $200K+'),
    ]
    STATUS_CHOICES = [
        ('active', 'Active'),
        ('onboarding', 'Onboarding'),
        ('withdrawn', 'Withdrawn'),
    ]

    investor_id = models.AutoField(primary_key=True)
    participant_code = models.CharField(max_length=30, unique=True)
    gender = models.CharField(max_length=20, choices=GENDER_CHOICES, blank=True, default='')
    education_level = models.CharField(max_length=100, choices=EDUCATION_CHOICES, blank=True, default='')
    income_group = models.CharField(max_length=50, choices=INCOME_CHOICES, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active')

    class Meta:
        db_table = 'investors'
        ordering = ['-created_at']

    def __str__(self):
        return self.participant_code


class Consent(models.Model):
    """Table 2: consents — Research data consent and withdrawal records."""

    consent_id = models.AutoField(primary_key=True)
    investor = models.ForeignKey(
        Investor,
        on_delete=models.CASCADE,
        db_column='investor_id',
        related_name='consents',
    )
    consent_version = models.CharField(max_length=20, default='v1.0')
    consent_given = models.BooleanField(default=False)
    consent_date = models.DateTimeField(null=True, blank=True)
    withdrawal_date = models.DateTimeField(null=True, blank=True)
    data_use_scope = models.TextField(blank=True, default='')

    class Meta:
        db_table = 'consents'
        ordering = ['-consent_date', '-consent_id']

    def __str__(self):
        state = 'Granted' if self.consent_given else 'Withdrawn/Pending'
        return f'{self.investor.participant_code} - {self.consent_version} ({state})'


class BirthDetail(models.Model):
    """Table 3: birth_details — Investor natal birth date, time, and geo coordinates."""

    ACCURACY_CHOICES = [
        ('Exact (Hospital Record)', 'Exact (Hospital Record)'),
        ('Verified (+/- 5 mins)', 'Verified (+/- 5 mins)'),
        ('Approximate (+/- 30 mins)', 'Approximate (+/- 30 mins)'),
        ('Unknown / Noon Chart', 'Unknown / Noon Chart'),
    ]

    birth_id = models.AutoField(primary_key=True)
    investor = models.OneToOneField(
        Investor,
        on_delete=models.CASCADE,
        db_column='investor_id',
        related_name='birth_detail',
    )
    birth_date = models.DateField()
    birth_time = models.TimeField()
    birth_place = models.CharField(max_length=150)
    latitude = models.DecimalField(max_digits=10, decimal_places=7)
    longitude = models.DecimalField(max_digits=10, decimal_places=7)
    timezone = models.CharField(max_length=50, default='Asia/Kolkata')
    birth_time_accuracy = models.CharField(max_length=30, choices=ACCURACY_CHOICES, default='Exact (Hospital Record)')

    class Meta:
        db_table = 'birth_details'

    def __str__(self):
        return f'{self.investor.participant_code} ({self.birth_place})'


class SurveyResponse(models.Model):
    """Table 4: survey_responses — Financial behavior and psychology questionnaire data."""

    RISK_CHOICES = [
        ('Low', 'Low'),
        ('Medium', 'Medium'),
        ('High', 'High'),
    ]
    FREQUENCY_CHOICES = [
        ('Daily / Intraday', 'Daily / Intraday'),
        ('Weekly / Swing', 'Weekly / Swing'),
        ('Monthly / Positional', 'Monthly / Positional'),
        ('Quarterly / Long-Term', 'Quarterly / Long-Term'),
    ]

    survey_id = models.AutoField(primary_key=True)
    investor = models.ForeignKey(
        Investor,
        on_delete=models.CASCADE,
        db_column='investor_id',
        related_name='survey_responses',
    )
    survey_date = models.DateField()
    age_at_survey = models.IntegerField(null=True, blank=True)
    investment_experience_years = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    risk_tolerance = models.CharField(max_length=30, choices=RISK_CHOICES, blank=True, default='')
    trading_frequency = models.CharField(max_length=30, choices=FREQUENCY_CHOICES, blank=True, default='')
    financial_literacy_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    astrology_belief_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    overconfidence_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    loss_aversion_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    herd_behavior_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    questionnaire_version = models.CharField(max_length=20, default='v1.0')

    class Meta:
        db_table = 'survey_responses'
        ordering = ['-survey_date', '-survey_id']

    def __str__(self):
        return f'{self.investor.participant_code} Survey ({self.survey_date})'


class InvestorPerformance(models.Model):
    """Table 5: investor_performance — Investor portfolio performance records."""

    SOURCE_CHOICES = [
        ('self_reported', 'Self-Reported'),
        ('broker_statement', 'Broker Statement'),
        ('csv_import', 'CSV Import'),
    ]

    performance_id = models.AutoField(primary_key=True)
    investor = models.ForeignKey(
        Investor,
        on_delete=models.CASCADE,
        db_column='investor_id',
        related_name='performances',
    )
    period_start = models.DateField()
    period_end = models.DateField()
    roi_pct = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    profit_loss_amount = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True)
    sharpe_ratio = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    win_rate_pct = models.DecimalField(max_digits=7, decimal_places=4, null=True, blank=True)
    avg_holding_period_days = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    portfolio_return_pct = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    data_source_type = models.CharField(max_length=30, choices=SOURCE_CHOICES, default='self_reported')
    verified_status = models.BooleanField(default=False)

    class Meta:
        db_table = 'investor_performance'
        ordering = ['-period_end', '-performance_id']

    def __str__(self):
        return f'{self.investor.participant_code}: {self.period_start} to {self.period_end}'

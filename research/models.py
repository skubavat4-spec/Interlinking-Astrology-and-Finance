from django.db import models
from django.db.models import Q


# ==============================================================================
# Category B: Financial Market Tables (Tables 6 - 9)
# ==============================================================================

class Instrument(models.Model):
    """Table 6: instruments — Stocks, indices, and financial instruments."""

    instrument_id = models.AutoField(primary_key=True)
    symbol = models.CharField(max_length=30, unique=True)
    exchange = models.CharField(max_length=20)
    instrument_name = models.CharField(max_length=150)
    asset_type = models.CharField(max_length=30)
    currency = models.CharField(max_length=10, default='INR')
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'instruments'
        ordering = ['symbol']

    def __str__(self):
        return f'{self.symbol} ({self.exchange})'


class DataSource(models.Model):
    """Table 7: data_sources — Provenance and licensing of external/research datasets."""

    source_id = models.AutoField(primary_key=True)
    source_name = models.CharField(max_length=100)
    source_type = models.CharField(max_length=50)
    source_url = models.TextField(blank=True, default='')
    access_date = models.DateField(null=True, blank=True)
    license_terms = models.TextField(blank=True, default='')
    dataset_version = models.CharField(max_length=50, blank=True, default='')

    class Meta:
        db_table = 'data_sources'

    def __str__(self):
        return f'{self.source_name} ({self.dataset_version})'


class MarketPrice(models.Model):
    """Table 8: market_prices — Historical OHLCV market prices."""

    price_id = models.AutoField(primary_key=True)
    instrument = models.ForeignKey(
        Instrument,
        on_delete=models.CASCADE,
        db_column='instrument_id',
        related_name='prices',
    )
    source = models.ForeignKey(
        DataSource,
        on_delete=models.PROTECT,
        db_column='source_id',
        related_name='prices',
    )
    trade_date = models.DateField()
    open_price = models.DecimalField(max_digits=15, decimal_places=4)
    high_price = models.DecimalField(max_digits=15, decimal_places=4)
    low_price = models.DecimalField(max_digits=15, decimal_places=4)
    close_price = models.DecimalField(max_digits=15, decimal_places=4)
    adjusted_close = models.DecimalField(max_digits=15, decimal_places=4, null=True, blank=True)
    volume = models.BigIntegerField(default=0)

    class Meta:
        db_table = 'market_prices'
        ordering = ['-trade_date']

    def __str__(self):
        return f'{self.instrument.symbol} @ {self.trade_date}: {self.close_price}'


class TechnicalIndicator(models.Model):
    """Table 9: technical_indicators — RSI, EMA, MACD, volatility, and trend labels."""

    indicator_id = models.AutoField(primary_key=True)
    instrument = models.ForeignKey(
        Instrument,
        on_delete=models.CASCADE,
        db_column='instrument_id',
        related_name='indicators',
    )
    trade_date = models.DateField()
    rsi_14 = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    ema_20 = models.DecimalField(max_digits=15, decimal_places=4, null=True, blank=True)
    ema_50 = models.DecimalField(max_digits=15, decimal_places=4, null=True, blank=True)
    macd = models.DecimalField(max_digits=15, decimal_places=4, null=True, blank=True)
    macd_signal = models.DecimalField(max_digits=15, decimal_places=4, null=True, blank=True)
    macd_histogram = models.DecimalField(max_digits=15, decimal_places=4, null=True, blank=True)
    volatility_20 = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    trend_label = models.CharField(max_length=30, blank=True, default='')

    class Meta:
        db_table = 'technical_indicators'
        ordering = ['-trade_date']

    def __str__(self):
        return f'{self.instrument.symbol} Indicators ({self.trade_date})'


# ==============================================================================
# Category C: Astrology Tables (Tables 10 - 14)
# ==============================================================================

class NatalChart(models.Model):
    """Table 10: natal_charts — Calculated birth chart metadata and system settings."""

    chart_id = models.AutoField(primary_key=True)
    investor = models.ForeignKey(
        'investors.Investor',
        on_delete=models.CASCADE,
        db_column='investor_id',
        related_name='natal_charts',
    )
    astrology_system = models.CharField(max_length=30, default='Vedic')
    zodiac_type = models.CharField(max_length=30, default='Sidereal')
    ayanamsa = models.CharField(max_length=50, default='Lahiri')
    house_system = models.CharField(max_length=30, default='Whole Sign')
    ephemeris_version = models.CharField(max_length=50, default='Meeus-VSOP87-Sidereal')
    calculated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'natal_charts'
        ordering = ['-calculated_at']

    def __str__(self):
        return f'Chart #{self.chart_id} - {self.investor.participant_code}'


class PlanetaryPosition(models.Model):
    """Table 11: planetary_positions — Planet longitudes, signs, houses, speeds."""

    position_id = models.AutoField(primary_key=True)
    chart = models.ForeignKey(
        NatalChart,
        on_delete=models.CASCADE,
        db_column='chart_id',
        related_name='positions',
    )
    planet_name = models.CharField(max_length=30)
    longitude_degree = models.DecimalField(max_digits=12, decimal_places=8)
    zodiac_sign = models.CharField(max_length=30)
    degree_in_sign = models.DecimalField(max_digits=10, decimal_places=6)
    house_number = models.IntegerField()
    retrograde = models.BooleanField(default=False)
    latitude_degree = models.DecimalField(max_digits=12, decimal_places=8, default=0)
    speed = models.DecimalField(max_digits=12, decimal_places=8, default=0)

    class Meta:
        db_table = 'planetary_positions'
        ordering = ['house_number', 'position_id']

    def __str__(self):
        return f'{self.planet_name} in {self.zodiac_sign} (H{self.house_number})'


class PlanetaryAspect(models.Model):
    """Table 12: planetary_aspects — Angular aspects between pairs of planets."""

    aspect_id = models.AutoField(primary_key=True)
    chart = models.ForeignKey(
        NatalChart,
        on_delete=models.CASCADE,
        db_column='chart_id',
        related_name='aspects',
    )
    planet_1 = models.CharField(max_length=30)
    planet_2 = models.CharField(max_length=30)
    aspect_type = models.CharField(max_length=30)
    orb_degree = models.DecimalField(max_digits=10, decimal_places=6)

    class Meta:
        db_table = 'planetary_aspects'
        ordering = ['orb_degree']

    def __str__(self):
        return f'{self.planet_1} {self.aspect_type} {self.planet_2} (orb {self.orb_degree}°)'


class DashaPeriod(models.Model):
    """Table 13: dasha_periods — Vedic Vimshottari Mahadasha & Antardasha cycles."""

    dasha_id = models.AutoField(primary_key=True)
    chart = models.ForeignKey(
        NatalChart,
        on_delete=models.CASCADE,
        db_column='chart_id',
        related_name='dashas',
    )
    maha_dasha_lord = models.CharField(max_length=30)
    antar_dasha_lord = models.CharField(max_length=30)
    start_date = models.DateField()
    end_date = models.DateField()
    calculation_method = models.CharField(max_length=50, default='Vimshottari')

    class Meta:
        db_table = 'dasha_periods'
        ordering = ['start_date']

    def __str__(self):
        return f'{self.maha_dasha_lord}/{self.antar_dasha_lord} ({self.start_date} - {self.end_date})'


class AstroEvent(models.Model):
    """Table 14: astro_events — Date-wise planetary events and market comparison cycles."""

    astro_event_id = models.AutoField(primary_key=True)
    source = models.ForeignKey(
        DataSource,
        on_delete=models.PROTECT,
        db_column='source_id',
        related_name='astro_events',
    )
    event_date = models.DateField()
    event_type = models.CharField(max_length=50)
    planet_1 = models.CharField(max_length=30)
    planet_2 = models.CharField(max_length=30, blank=True, default='')
    zodiac_sign = models.CharField(max_length=30, blank=True, default='')
    start_datetime = models.DateTimeField(null=True, blank=True)
    end_datetime = models.DateTimeField(null=True, blank=True)
    description = models.TextField(blank=True, default='')

    class Meta:
        db_table = 'astro_events'
        ordering = ['-event_date']

    def __str__(self):
        return f'{self.event_type}: {self.planet_1} ({self.event_date})'


# ==============================================================================
# Category D: Machine Learning Tables (Tables 15 - 17)
# ==============================================================================

class ModelExperiment(models.Model):
    """Table 15: model_experiments — ML experiment configurations and splits."""

    experiment_id = models.AutoField(primary_key=True)
    model_name = models.CharField(max_length=100)
    algorithm_name = models.CharField(max_length=100)
    feature_group = models.CharField(max_length=100)
    target_variable = models.CharField(max_length=100)
    task_type = models.CharField(max_length=30)
    train_start_date = models.DateField()
    train_end_date = models.DateField()
    test_start_date = models.DateField()
    test_end_date = models.DateField()
    random_seed = models.IntegerField(default=42)
    hyperparameters_json = models.TextField(default='{}')
    dataset_version = models.CharField(max_length=50, default='v1.0')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'model_experiments'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.model_name} ({self.algorithm_name})'


class ModelMetric(models.Model):
    """Table 16: model_metrics — Evaluation metrics for trained ML experiments."""

    metric_id = models.AutoField(primary_key=True)
    experiment = models.ForeignKey(
        ModelExperiment,
        on_delete=models.CASCADE,
        db_column='experiment_id',
        related_name='metrics',
    )
    metric_name = models.CharField(max_length=50)
    metric_value = models.DecimalField(max_digits=15, decimal_places=6)
    data_split = models.CharField(max_length=30)
    calculated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'model_metrics'

    def __str__(self):
        return f'{self.experiment.model_name} {self.metric_name}={self.metric_value}'


class Prediction(models.Model):
    """Table 17: predictions — Investor-level OR instrument-level ML predictions."""

    prediction_id = models.AutoField(primary_key=True)
    experiment = models.ForeignKey(
        ModelExperiment,
        on_delete=models.CASCADE,
        db_column='experiment_id',
        related_name='predictions',
    )
    investor = models.ForeignKey(
        'investors.Investor',
        on_delete=models.CASCADE,
        db_column='investor_id',
        null=True,
        blank=True,
        related_name='predictions',
    )
    instrument = models.ForeignKey(
        Instrument,
        on_delete=models.CASCADE,
        db_column='instrument_id',
        null=True,
        blank=True,
        related_name='predictions',
    )
    prediction_date = models.DateField()
    target_variable = models.CharField(max_length=100)
    actual_value = models.DecimalField(max_digits=15, decimal_places=6, null=True, blank=True)
    predicted_value = models.DecimalField(max_digits=15, decimal_places=6, null=True, blank=True)
    predicted_class = models.CharField(max_length=50, blank=True, default='')
    probability = models.DecimalField(max_digits=8, decimal_places=6, null=True, blank=True)

    class Meta:
        db_table = 'predictions'
        ordering = ['-prediction_date']
        constraints = [
            models.CheckConstraint(
                condition=(
                    (Q(investor__isnull=False) & Q(instrument__isnull=True))
                    | (Q(investor__isnull=True) & Q(instrument__isnull=False))
                ),
                name='prediction_xor_investor_instrument',
            )
        ]

    def __str__(self):
        scope = self.investor.participant_code if self.investor_id else self.instrument.symbol
        return f'{scope} -> {self.target_variable} ({self.predicted_class or self.predicted_value})'


# ==============================================================================
# Category E: Statistical Analysis Table (Table 18)
# ==============================================================================

class StatisticalTest(models.Model):
    """Table 18: statistical_tests — Correlation, regression, ANOVA, Chi-square test logs."""

    test_id = models.AutoField(primary_key=True)
    test_name = models.CharField(max_length=100)
    method_name = models.CharField(max_length=100)
    variable_x = models.CharField(max_length=100)
    variable_y = models.CharField(max_length=100)
    test_statistic = models.DecimalField(max_digits=15, decimal_places=6)
    p_value = models.DecimalField(max_digits=15, decimal_places=8)
    confidence_level = models.DecimalField(max_digits=5, decimal_places=2, default=95.00)
    ci_lower = models.DecimalField(max_digits=15, decimal_places=6, null=True, blank=True)
    ci_upper = models.DecimalField(max_digits=15, decimal_places=6, null=True, blank=True)
    sample_size = models.IntegerField()
    result_interpretation = models.TextField()
    experiment = models.ForeignKey(
        ModelExperiment,
        on_delete=models.SET_NULL,
        db_column='experiment_id',
        null=True,
        blank=True,
        related_name='statistical_tests',
    )
    run_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'statistical_tests'
        ordering = ['-run_at']

    def __str__(self):
        return f'{self.test_name} (p={self.p_value})'


class InvestmentRecommendation(models.Model):
    """Saved investor-specific stock pick, sector/where-to-invest, and exact buy/sell date & time."""

    STATUS_CHOICES = [
        ('planned', 'Planned'),
        ('invested', 'Invested'),
        ('sold', 'Sold'),
    ]

    recommendation_id = models.AutoField(primary_key=True)
    investor = models.ForeignKey(
        'investors.Investor',
        on_delete=models.CASCADE,
        db_column='investor_id',
        related_name='recommendations',
    )
    instrument = models.ForeignKey(
        Instrument,
        on_delete=models.CASCADE,
        db_column='instrument_id',
        related_name='recommendations',
    )
    chart = models.ForeignKey(
        NatalChart,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column='chart_id',
        related_name='recommendations',
    )
    where_to_invest = models.CharField(max_length=150)
    stock_symbol = models.CharField(max_length=30)
    stock_name = models.CharField(max_length=150)
    action_type = models.CharField(max_length=30, default='BUY')
    allocation_pct = models.DecimalField(max_digits=5, decimal_places=2, default=25.00)
    invest_amount = models.DecimalField(max_digits=14, decimal_places=2, default=25000.00)
    entry_price_ref = models.DecimalField(max_digits=15, decimal_places=4)
    target_price = models.DecimalField(max_digits=15, decimal_places=4)
    stop_loss_price = models.DecimalField(max_digits=15, decimal_places=4)
    expected_return_pct = models.DecimalField(max_digits=7, decimal_places=2)
    buy_datetime = models.DateTimeField()
    sell_datetime = models.DateTimeField()
    horizon_label = models.CharField(max_length=50, default='Weekly / Swing')
    timezone_label = models.CharField(max_length=60, default='Asia/Kolkata (IST)')
    confidence_score = models.DecimalField(max_digits=5, decimal_places=2, default=72.00)
    astro_timing_reason = models.TextField(blank=True, default='')
    technical_reason = models.TextField(blank=True, default='')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='planned')
    notes = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'investment_recommendations'
        ordering = ['buy_datetime', '-confidence_score', '-recommendation_id']

    def __str__(self):
        return f'{self.investor.participant_code}: {self.stock_symbol} ({self.status})'


# ==============================================================================
# Category F: Admin 10-Module Schedule, Appointment, Reminder & Settings Tables
# ==============================================================================

class AdminSchedule(models.Model):
    """Admin Daily, Monthly, Yearly & Recurring Schedule Tasks."""

    CATEGORY_CHOICES = [
        ('Project Work', 'Project Work'),
        ('Meeting', 'Meeting'),
        ('Research Work', 'Research Work'),
        ('Important Event', 'Important Event'),
        ('Yearly Goal', 'Yearly Goal'),
        ('Annual Meeting', 'Annual Meeting'),
        ('Holiday', 'Holiday'),
        ('Personal', 'Personal'),
        ('Other', 'Other'),
    ]
    PRIORITY_CHOICES = [
        ('Low', 'Low'),
        ('Medium', 'Medium'),
        ('High', 'High'),
        ('Urgent', 'Urgent'),
    ]
    STATUS_CHOICES = [
        ('Pending', 'Pending'),
        ('In Progress', 'In Progress'),
        ('Completed', 'Completed'),
        ('Cancelled', 'Cancelled'),
    ]
    REPEAT_CHOICES = [
        ('None', 'Does Not Repeat'),
        ('Daily', 'Daily'),
        ('Weekly', 'Weekly'),
        ('Monthly', 'Monthly'),
        ('Yearly', 'Yearly'),
    ]
    REMINDER_CHOICES = [
        ('None', 'No Reminder'),
        ('15_min', '15 Minutes Before'),
        ('30_min', '30 Minutes Before'),
        ('1_hour', '1 Hour Before'),
        ('same_day_morning', 'Same-Day Morning (08:30 AM)'),
        ('custom', 'Custom Date & Time'),
    ]

    schedule_id = models.AutoField(primary_key=True)
    admin_user = models.ForeignKey(
        'accounts.AppUser',
        on_delete=models.CASCADE,
        db_column='admin_user_id',
        related_name='admin_schedules',
    )
    title = models.CharField(max_length=150)
    schedule_date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    category = models.CharField(max_length=40, choices=CATEGORY_CHOICES, default='Project Work')
    description = models.TextField(blank=True, default='')
    location = models.CharField(max_length=150, blank=True, default='')
    priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default='Medium')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Pending')
    repeat_option = models.CharField(max_length=20, choices=REPEAT_CHOICES, default='None')
    reminder_option = models.CharField(max_length=30, choices=REMINDER_CHOICES, default='30_min')
    custom_reminder_time = models.DateTimeField(null=True, blank=True)
    is_yearly_milestone = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'admin_schedules'
        ordering = ['schedule_date', 'start_time', '-schedule_id']

    def __str__(self):
        return f'{self.schedule_date} {self.start_time}: {self.title}'


class AdminAppointment(models.Model):
    """Admin Meetings & Client Appointments."""

    MEETING_TYPE_CHOICES = [
        ('In-Person', 'In-Person'),
        ('Video Call', 'Video Call'),
        ('Phone Call', 'Phone Call'),
        ('Research Review', 'Research Review'),
    ]
    STATUS_CHOICES = [
        ('Scheduled', 'Scheduled'),
        ('Completed', 'Completed'),
        ('Cancelled', 'Cancelled'),
        ('Rescheduled', 'Rescheduled'),
    ]

    appointment_id = models.AutoField(primary_key=True)
    admin_user = models.ForeignKey(
        'accounts.AppUser',
        on_delete=models.CASCADE,
        db_column='admin_user_id',
        related_name='admin_appointments',
    )
    title = models.CharField(max_length=150)
    person_name = models.CharField(max_length=120)
    appointment_date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    meeting_type = models.CharField(max_length=30, choices=MEETING_TYPE_CHOICES, default='Video Call')
    location = models.CharField(max_length=150, blank=True, default='')
    contact_details = models.CharField(max_length=150, blank=True, default='')
    notes = models.TextField(blank=True, default='')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Scheduled')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'admin_appointments'
        ordering = ['appointment_date', 'start_time', '-appointment_id']

    def __str__(self):
        return f'{self.appointment_date} {self.start_time}: {self.title} ({self.person_name})'


class AdminReminder(models.Model):
    """Reminders & Notification Alerts for Admin Schedules & Appointments."""

    TYPE_CHOICES = [
        ('Schedule', 'Upcoming Schedule Reminder'),
        ('Appointment', 'Appointment Reminder'),
        ('Same-Day', 'Same-Day Reminder'),
        ('Custom', 'Custom Reminder'),
        ('Missed Alert', 'Missed Appointment Alert'),
    ]

    reminder_id = models.AutoField(primary_key=True)
    admin_user = models.ForeignKey(
        'accounts.AppUser',
        on_delete=models.CASCADE,
        db_column='admin_user_id',
        related_name='admin_reminders',
    )
    title = models.CharField(max_length=150)
    reminder_type = models.CharField(max_length=30, choices=TYPE_CHOICES, default='Schedule')
    remind_at = models.DateTimeField()
    schedule = models.ForeignKey(
        AdminSchedule,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        db_column='schedule_id',
        related_name='reminders',
    )
    appointment = models.ForeignKey(
        AdminAppointment,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        db_column='appointment_id',
        related_name='reminders',
    )
    message = models.TextField(blank=True, default='')
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'admin_reminders'
        ordering = ['is_read', 'remind_at', '-reminder_id']

    def __str__(self):
        return f'{self.reminder_type}: {self.title}'


class AdminPreference(models.Model):
    """Admin Profile & Portal Display / Notification Preferences."""

    DATE_FORMAT_CHOICES = [
        ('%d-%m-%Y', 'DD-MM-YYYY (19-12-2026)'),
        ('%Y-%m-%d', 'YYYY-MM-DD (2026-12-19)'),
        ('%m/%d/%Y', 'MM/DD/YYYY (12/19/2026)'),
        ('%d %b %Y', 'DD Mon YYYY (19 Dec 2026)'),
    ]
    TIME_FORMAT_CHOICES = [
        ('12h', '12-Hour (09:00 AM)'),
        ('24h', '24-Hour (14:30)'),
    ]

    preference_id = models.AutoField(primary_key=True)
    admin_user = models.OneToOneField(
        'accounts.AppUser',
        on_delete=models.CASCADE,
        db_column='admin_user_id',
        related_name='admin_preference',
    )
    full_name = models.CharField(max_length=120, default='Jayy parmar')
    phone = models.CharField(max_length=40, blank=True, default='')
    designation = models.CharField(max_length=100, default='Portal Administrator')
    date_format = models.CharField(max_length=20, choices=DATE_FORMAT_CHOICES, default='%d %b %Y')
    time_format = models.CharField(max_length=10, choices=TIME_FORMAT_CHOICES, default='12h')
    default_reminder_minutes = models.IntegerField(default=30)
    enable_schedule_reminders = models.BooleanField(default=True)
    enable_appointment_reminders = models.BooleanField(default=True)
    enable_missed_alerts = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'admin_preferences'

    def __str__(self):
        return f'Preferences ({self.admin_user.username})'


class CommodityAstroForecast(models.Model):
    """Saved MCX Gold & Silver current + future price forecasts based on Birth Date, Kundali & Rashi."""

    COMMODITY_CHOICES = [
        ('GOLD', 'MCX Gold (10g)'),
        ('SILVER', 'MCX Silver (1 kg)'),
    ]

    forecast_id = models.AutoField(primary_key=True)
    investor = models.ForeignKey(
        'investors.Investor',
        on_delete=models.CASCADE,
        db_column='investor_id',
        related_name='commodity_forecasts',
    )
    instrument = models.ForeignKey(
        Instrument,
        on_delete=models.CASCADE,
        db_column='instrument_id',
        related_name='commodity_forecasts',
    )
    commodity = models.CharField(max_length=10, choices=COMMODITY_CHOICES)
    birth_date_used = models.DateField()
    rashi_name = models.CharField(max_length=50)
    nakshatra_name = models.CharField(max_length=50, blank=True, default='')
    lagna_sign = models.CharField(max_length=40, blank=True, default='')
    dasha_summary = models.CharField(max_length=100, blank=True, default='')
    current_price = models.DecimalField(max_digits=14, decimal_places=2)
    price_unit = models.CharField(max_length=30, default='INR / 10g')
    forecast_7d_price = models.DecimalField(max_digits=14, decimal_places=2)
    forecast_30d_price = models.DecimalField(max_digits=14, decimal_places=2)
    forecast_90d_price = models.DecimalField(max_digits=14, decimal_places=2)
    forecast_180d_price = models.DecimalField(max_digits=14, decimal_places=2)
    forecast_365d_price = models.DecimalField(max_digits=14, decimal_places=2)
    expected_1y_return_pct = models.DecimalField(max_digits=7, decimal_places=2)
    astro_suitability_score = models.DecimalField(max_digits=5, decimal_places=2)
    trend_signal = models.CharField(max_length=40, default='Bullish')
    auspicious_buy_datetime = models.DateTimeField()
    target_sell_datetime = models.DateTimeField()
    target_price = models.DecimalField(max_digits=14, decimal_places=2)
    stop_loss_price = models.DecimalField(max_digits=14, decimal_places=2)
    astro_rationale = models.TextField(blank=True, default='')
    price_source = models.CharField(max_length=80, default='MCX Historical & Live Reference')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'commodity_astro_forecasts'
        ordering = ['-created_at', '-forecast_id']

    def __str__(self):
        return f'{self.investor.participant_code} {self.commodity} ({self.rashi_name}) -> ₹{self.current_price}'


class CryptoAstroForecast(models.Model):
    """Saved Cryptocurrency (BTC, ETH, SOL, BNB, XRP) current + future price forecasts based on Birth Date, Kundali & Rashi."""

    forecast_id = models.AutoField(primary_key=True)
    investor = models.ForeignKey(
        'investors.Investor',
        on_delete=models.CASCADE,
        db_column='investor_id',
        related_name='crypto_forecasts',
    )
    instrument = models.ForeignKey(
        Instrument,
        on_delete=models.CASCADE,
        db_column='instrument_id',
        related_name='crypto_forecasts',
    )
    coin_symbol = models.CharField(max_length=20)
    coin_name = models.CharField(max_length=80)
    birth_date_used = models.DateField()
    rashi_name = models.CharField(max_length=50)
    nakshatra_name = models.CharField(max_length=50, blank=True, default='')
    lagna_sign = models.CharField(max_length=40, blank=True, default='')
    dasha_summary = models.CharField(max_length=100, blank=True, default='')
    current_price_inr = models.DecimalField(max_digits=15, decimal_places=2)
    current_price_usd = models.DecimalField(max_digits=15, decimal_places=2)
    forecast_7d_inr = models.DecimalField(max_digits=15, decimal_places=2)
    forecast_30d_inr = models.DecimalField(max_digits=15, decimal_places=2)
    forecast_90d_inr = models.DecimalField(max_digits=15, decimal_places=2)
    forecast_180d_inr = models.DecimalField(max_digits=15, decimal_places=2)
    forecast_365d_inr = models.DecimalField(max_digits=15, decimal_places=2)
    expected_1y_return_pct = models.DecimalField(max_digits=7, decimal_places=2)
    astro_suitability_score = models.DecimalField(max_digits=5, decimal_places=2)
    trend_signal = models.CharField(max_length=40, default='Bullish')
    auspicious_buy_datetime = models.DateTimeField()
    target_sell_datetime = models.DateTimeField()
    target_price_inr = models.DecimalField(max_digits=15, decimal_places=2)
    stop_loss_inr = models.DecimalField(max_digits=15, decimal_places=2)
    astro_rationale = models.TextField(blank=True, default='')
    price_source = models.CharField(max_length=80, default='Crypto Market & Astro-Technical Feed')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'crypto_astro_forecasts'
        ordering = ['-created_at', '-forecast_id']

    def __str__(self):
        return f'{self.investor.participant_code} {self.coin_symbol} ({self.rashi_name}) -> ₹{self.current_price_inr}'

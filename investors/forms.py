from decimal import Decimal
from django import forms
from accounts.models import AppUser
from investors.models import BirthDetail, Investor, InvestorPerformance, SurveyResponse
from research.services.geocoding import resolve_birth_place


class InvestorProfileForm(forms.ModelForm):
    email = forms.EmailField(max_length=100, required=True, label='Email Address')
    username = forms.CharField(max_length=50, required=True, label='Full Name / Display Handle')

    class Meta:
        model = Investor
        fields = ['gender', 'education_level', 'income_group']
        widgets = {
            'gender': forms.Select(attrs={'class': 'form-select'}),
            'education_level': forms.Select(attrs={'class': 'form-select'}),
            'income_group': forms.Select(attrs={'class': 'form-select'}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        if user:
            self.fields['email'].initial = user.email
            self.fields['username'].initial = user.username
        self.fields['email'].widget.attrs.update({'class': 'form-control'})
        self.fields['username'].widget.attrs.update({'class': 'form-control'})

    def clean_username(self):
        username = self.cleaned_data['username'].strip()
        qs = AppUser.objects.filter(username__iexact=username)
        if self.user:
            qs = qs.exclude(pk=self.user.pk)
        if qs.exists():
            raise forms.ValidationError('This username is already taken by another account.')
        return username

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        qs = AppUser.objects.filter(email__iexact=email)
        if self.user:
            qs = qs.exclude(pk=self.user.pk)
        if qs.exists():
            raise forms.ValidationError('This email is already linked to another account.')
        return email


class BirthDetailForm(forms.ModelForm):
    latitude = forms.DecimalField(
        required=False,
        max_digits=10,
        decimal_places=7,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Auto-filled from Birth Place (e.g. 22.3039)',
            'inputmode': 'decimal',
        }),
    )
    longitude = forms.DecimalField(
        required=False,
        max_digits=10,
        decimal_places=7,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Auto-filled from Birth Place (e.g. 70.8022)',
            'inputmode': 'decimal',
        }),
    )
    timezone = forms.CharField(
        required=False,
        max_length=50,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Auto-filled (e.g. Asia/Kolkata)'}),
    )

    class Meta:
        model = BirthDetail
        fields = [
            'birth_date',
            'birth_time',
            'birth_place',
            'latitude',
            'longitude',
            'timezone',
            'birth_time_accuracy',
        ]
        widgets = {
            'birth_date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date', 'class': 'form-control'}),
            'birth_time': forms.TimeInput(format='%H:%M', attrs={'type': 'time', 'class': 'form-control'}),
            'birth_place': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Type any city or town (e.g. Rajkot, Mumbai, London)',
                'autocomplete': 'off',
            }),
            'birth_time_accuracy': forms.Select(attrs={'class': 'form-select'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            if self.instance.latitude is not None:
                self.initial['latitude'] = f'{float(self.instance.latitude):.6f}'
            if self.instance.longitude is not None:
                self.initial['longitude'] = f'{float(self.instance.longitude):.6f}'

    def clean_latitude(self):
        lat = self.cleaned_data.get('latitude')
        if lat is not None and (lat < -90 or lat > 90):
            raise forms.ValidationError('Latitude must be between -90 and +90 degrees.')
        return lat

    def clean_longitude(self):
        lon = self.cleaned_data.get('longitude')
        if lon is not None and (lon < -180 or lon > 180):
            raise forms.ValidationError('Longitude must be between -180 and +180 degrees.')
        return lon

    def clean(self):
        cleaned = super().clean()
        place = (cleaned.get('birth_place') or '').strip()
        lat = cleaned.get('latitude')
        lon = cleaned.get('longitude')
        tz = (cleaned.get('timezone') or '').strip()

        needs_geo = (
            lat is None
            or lon is None
            or (abs(float(lat)) < 0.01 and abs(float(lon)) < 0.01)
        )
        if needs_geo and place:
            resolved = resolve_birth_place(place)
            if resolved:
                r_lat, r_lon, r_tz = resolved
                cleaned['latitude'] = Decimal(f'{r_lat:.7f}')
                cleaned['longitude'] = Decimal(f'{r_lon:.7f}')
                if not tz:
                    cleaned['timezone'] = r_tz
            elif lat is None or lon is None:
                raise forms.ValidationError(
                    f'Could not automatically find coordinates for "{place}". Please select a city suggestion or enter Latitude & Longitude.'
                )
        if not cleaned.get('timezone'):
            cleaned['timezone'] = 'Asia/Kolkata'
        return cleaned


class InvestmentQuestionnaireForm(forms.Form):
    age_at_survey = forms.IntegerField(
        min_value=18,
        max_value=100,
        widget=forms.NumberInput(attrs={'class': 'form-control'}),
        label='Current Age (Years)',
    )
    investment_experience_years = forms.DecimalField(
        min_value=0,
        max_value=80,
        max_digits=5,
        decimal_places=2,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.5'}),
        label='Years of Investing Experience',
    )
    trading_frequency = forms.ChoiceField(
        choices=SurveyResponse.FREQUENCY_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select'}),
        label='Primary Trading / Investing Frequency',
    )
    risk_tolerance = forms.ChoiceField(
        choices=SurveyResponse.RISK_CHOICES,
        widget=forms.RadioSelect,
        label='Risk Tolerance Level',
    )


class BehavioralFinanceForm(forms.Form):
    overconfidence_q1 = forms.IntegerField(
        min_value=1, max_value=5, initial=3,
        label='I believe my investment analysis consistently beats the market benchmark.',
    )
    overconfidence_q2 = forms.IntegerField(
        min_value=1, max_value=5, initial=3,
        label='My winning trades are primarily due to my personal skill rather than market luck.',
    )
    loss_aversion_q1 = forms.IntegerField(
        min_value=1, max_value=5, initial=3,
        label='A 10% portfolio drop causes significantly more stress than a 10% gain brings satisfaction.',
    )
    loss_aversion_q2 = forms.IntegerField(
        min_value=1, max_value=5, initial=3,
        label='I often hold losing positions longer than planned hoping they return to breakeven.',
    )
    herd_behavior_q1 = forms.IntegerField(
        min_value=1, max_value=5, initial=3,
        label='I feel more confident buying an asset when peers and market sentiment are bullish.',
    )
    herd_behavior_q2 = forms.IntegerField(
        min_value=1, max_value=5, initial=3,
        label='Trending news or social media discussions strongly influence my entry/exit timing.',
    )
    financial_literacy_score = forms.DecimalField(
        min_value=0,
        max_value=100,
        max_digits=5,
        decimal_places=2,
        initial=75,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '1'}),
        label='Financial Literacy Score (0 - 100)',
    )
    astrology_belief_score = forms.DecimalField(
        min_value=0,
        max_value=100,
        max_digits=5,
        decimal_places=2,
        initial=60,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '1'}),
        label='Astrology Belief & Market Timing Interest (0 - 100)',
    )


class InvestorPerformanceForm(forms.ModelForm):
    class Meta:
        model = InvestorPerformance
        fields = [
            'period_start',
            'period_end',
            'roi_pct',
            'profit_loss_amount',
            'sharpe_ratio',
            'win_rate_pct',
            'avg_holding_period_days',
            'portfolio_return_pct',
            'data_source_type',
        ]
        widgets = {
            'period_start': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date', 'class': 'form-control'}),
            'period_end': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date', 'class': 'form-control'}),
            'roi_pct': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'placeholder': 'e.g. 14.50'}),
            'profit_loss_amount': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'placeholder': 'e.g. 72500'}),
            'sharpe_ratio': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'placeholder': 'e.g. 1.35'}),
            'win_rate_pct': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0', 'max': '100', 'placeholder': 'e.g. 62.0'}),
            'avg_holding_period_days': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.5', 'min': '0', 'placeholder': 'e.g. 30'}),
            'portfolio_return_pct': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'placeholder': 'e.g. 13.80'}),
            'data_source_type': forms.Select(attrs={'class': 'form-select'}),
        }

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get('period_start')
        end = cleaned.get('period_end')
        if start and end and end < start:
            self.add_error('period_end', 'Period end date must be on or after start date.')
        win = cleaned.get('win_rate_pct')
        if win is not None and (win < 0 or win > 100):
            self.add_error('win_rate_pct', 'Win rate must be between 0% and 100%.')
        return cleaned

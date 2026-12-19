from django import forms
from accounts.models import AppUser
from research.models import AdminAppointment, AdminPreference, AdminReminder, AdminSchedule


class AdminScheduleForm(forms.ModelForm):
    class Meta:
        model = AdminSchedule
        fields = [
            'title',
            'schedule_date',
            'start_time',
            'end_time',
            'category',
            'description',
            'location',
            'priority',
            'status',
            'repeat_option',
            'reminder_option',
            'custom_reminder_time',
            'is_yearly_milestone',
        ]
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Project Work / Client Review'}),
            'schedule_date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date', 'class': 'form-control'}),
            'start_time': forms.TimeInput(format='%H:%M', attrs={'type': 'time', 'class': 'form-control'}),
            'end_time': forms.TimeInput(format='%H:%M', attrs={'type': 'time', 'class': 'form-control'}),
            'category': forms.Select(attrs={'class': 'form-select'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Details or agenda...'}),
            'location': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Office / Zoom / Conference Room'}),
            'priority': forms.Select(attrs={'class': 'form-select'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
            'repeat_option': forms.Select(attrs={'class': 'form-select'}),
            'reminder_option': forms.Select(attrs={'class': 'form-select'}),
            'custom_reminder_time': forms.DateTimeInput(
                format='%Y-%m-%dT%H:%M',
                attrs={'type': 'datetime-local', 'class': 'form-control'},
            ),
            'is_yearly_milestone': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def clean(self):
        cleaned = super().clean()
        st = cleaned.get('start_time')
        et = cleaned.get('end_time')
        if st and et and et < st:
            self.add_error('end_time', 'End time must be after start time.')
        return cleaned


class AdminAppointmentForm(forms.ModelForm):
    class Meta:
        model = AdminAppointment
        fields = [
            'title',
            'person_name',
            'appointment_date',
            'start_time',
            'end_time',
            'meeting_type',
            'location',
            'contact_details',
            'notes',
            'status',
        ]
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Portfolio Strategy Meeting'}),
            'person_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Client / Person full name'}),
            'appointment_date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date', 'class': 'form-control'}),
            'start_time': forms.TimeInput(format='%H:%M', attrs={'type': 'time', 'class': 'form-control'}),
            'end_time': forms.TimeInput(format='%H:%M', attrs={'type': 'time', 'class': 'form-control'}),
            'meeting_type': forms.Select(attrs={'class': 'form-select'}),
            'location': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Meet link / Office address'}),
            'contact_details': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Phone or Email'}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Meeting notes...'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
        }

    def clean(self):
        cleaned = super().clean()
        st = cleaned.get('start_time')
        et = cleaned.get('end_time')
        if st and et and et < st:
            self.add_error('end_time', 'End time must be after start time.')
        return cleaned


class AdminReminderForm(forms.ModelForm):
    class Meta:
        model = AdminReminder
        fields = ['title', 'reminder_type', 'remind_at', 'message']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Reminder title'}),
            'reminder_type': forms.Select(attrs={'class': 'form-select'}),
            'remind_at': forms.DateTimeInput(
                format='%Y-%m-%dT%H:%M',
                attrs={'type': 'datetime-local', 'class': 'form-control'},
            ),
            'message': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Reminder note...'}),
        }


class AdminProfileSettingsForm(forms.ModelForm):
    username = forms.CharField(max_length=50, widget=forms.TextInput(attrs={'class': 'form-control'}))
    email = forms.EmailField(max_length=100, widget=forms.EmailInput(attrs={'class': 'form-control'}))

    class Meta:
        model = AdminPreference
        fields = [
            'full_name',
            'phone',
            'designation',
            'date_format',
            'time_format',
            'default_reminder_minutes',
            'enable_schedule_reminders',
            'enable_appointment_reminders',
            'enable_missed_alerts',
        ]
        widgets = {
            'full_name': forms.TextInput(attrs={'class': 'form-control'}),
            'phone': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '+91 ...'}),
            'designation': forms.TextInput(attrs={'class': 'form-control'}),
            'date_format': forms.Select(attrs={'class': 'form-select'}),
            'time_format': forms.Select(attrs={'class': 'form-select'}),
            'default_reminder_minutes': forms.NumberInput(attrs={'class': 'form-control', 'min': 5, 'max': 1440}),
            'enable_schedule_reminders': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'enable_appointment_reminders': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'enable_missed_alerts': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        if user:
            self.fields['username'].initial = user.username
            self.fields['email'].initial = user.email

    def clean_username(self):
        uname = self.cleaned_data['username'].strip()
        qs = AppUser.objects.filter(username__iexact=uname)
        if self.user:
            qs = qs.exclude(pk=self.user.pk)
        if qs.exists():
            raise forms.ValidationError('This username is already in use.')
        return uname

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        qs = AppUser.objects.filter(email__iexact=email)
        if self.user:
            qs = qs.exclude(pk=self.user.pk)
        if qs.exists():
            raise forms.ValidationError('This email is already in use.')
        return email

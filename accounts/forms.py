from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password

from accounts.models import AppUser


class LoginForm(forms.Form):
    username = forms.CharField(
        max_length=100,
        label='Username or Email',
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter your username or email',
            'autocomplete': 'username',
        }),
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter your password',
            'autocomplete': 'current-password',
        }),
    )

    def clean(self):
        cleaned = super().clean()
        identifier = (cleaned.get('username') or '').strip()
        password = cleaned.get('password')
        if identifier and password:
            lookup_username = identifier
            if '@' in identifier:
                matched = AppUser.objects.filter(email__iexact=identifier).first()
                if matched:
                    lookup_username = matched.username
            user = authenticate(username=lookup_username, password=password)
            if user is None:
                raise forms.ValidationError('Invalid username/email or password.')
            if not user.is_active:
                raise forms.ValidationError('This account is inactive.')
            cleaned['user'] = user
        return cleaned


class RegistrationForm(forms.Form):
    username = forms.CharField(
        max_length=50,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Choose a unique username',
            'autocomplete': 'username',
        }),
    )
    email = forms.EmailField(
        max_length=100,
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'you@example.com',
            'autocomplete': 'email',
        }),
    )
    password = forms.CharField(
        help_text='At least 8 characters (letters + numbers recommended).',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Minimum 8 characters',
            'autocomplete': 'new-password',
        }),
    )
    confirm_password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Re-enter your password',
            'autocomplete': 'new-password',
        }),
    )
    consent_given = forms.BooleanField(
        required=True,
        label='I consent to participate in the Astrology & Behavioral Finance academic research study (v1.0).',
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        error_messages={'required': 'Please accept the research consent checkbox to continue.'},
    )

    def clean_username(self):
        username = self.cleaned_data['username'].strip()
        if AppUser.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError('This username is already taken.')
        return username

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if AppUser.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email already exists.')
        return email

    def clean(self):
        cleaned = super().clean()
        pw = cleaned.get('password')
        cpw = cleaned.get('confirm_password')
        if pw and cpw and pw != cpw:
            self.add_error('confirm_password', 'Passwords do not match.')
        if pw:
            try:
                validate_password(pw)
            except forms.ValidationError as exc:
                self.add_error('password', exc)
        return cleaned

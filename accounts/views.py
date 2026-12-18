import json

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.hashers import check_password
from django.core import signing
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.forms import LoginForm, RegistrationForm
from accounts.models import AppUser
from investors.models import Consent, Investor

ACCT_COOKIE = 'astro_acct_token'
REG_FLAG_COOKIE = 'astro_registered'
COOKIE_MAX_AGE = 60 * 60 * 24 * 365  # 1 year


def _authenticated_home_redirect(user):
    if user.role == 'admin' and not getattr(user, 'investor_id', None):
        return redirect('research_overview')
    return redirect('investor_home')


def _next_participant_code() -> str:
    last = Investor.objects.order_by('-investor_id').first()
    next_num = (last.investor_id + 1) if last else 1
    code = f'INV-2026-{next_num:03d}'
    while Investor.objects.filter(participant_code=code).exists():
        next_num += 1
        code = f'INV-2026-{next_num:03d}'
    return code


def _restore_user_from_cookie(request, identifier: str, raw_password: str):
    """Restores a registered user on ephemeral serverless SQLite cold starts via HMAC-signed token."""
    token = request.COOKIES.get(ACCT_COOKIE)
    if not token or not identifier or not raw_password:
        return None
    try:
        payload = signing.loads(token, salt='astro-acct-v1')
    except signing.BadSignature:
        return None

    uname = payload.get('u', '')
    email = payload.get('e', '')
    pw_hash = payload.get('h', '')
    pcode = payload.get('p', '')
    if identifier.lower() not in (uname.lower(), email.lower()):
        return None
    if not pw_hash or not check_password(raw_password, pw_hash):
        return None

    with transaction.atomic():
        if AppUser.objects.filter(username__iexact=uname).exists():
            return AppUser.objects.get(username__iexact=uname)
        if Investor.objects.filter(participant_code=pcode).exists() or not pcode:
            pcode = _next_participant_code()
        investor = Investor.objects.create(participant_code=pcode, status='onboarding')
        user = AppUser(
            username=uname,
            email=email,
            password=pw_hash,
            role='user',
            investor=investor,
            is_active=True,
        )
        user.save()
        Consent.objects.create(
            investor=investor,
            consent_version='v1.0',
            consent_given=True,
            consent_date=timezone.now(),
            data_use_scope='Anonymized academic research on astrology features, behavioral biases, and market returns.',
        )
        return user


def _set_persistent_auth_cookies(response, user, request):
    response.set_cookie(
        REG_FLAG_COOKIE,
        '1',
        max_age=COOKIE_MAX_AGE,
        httponly=True,
        samesite='Lax',
        secure=request.is_secure(),
    )
    if getattr(user, 'investor_id', None):
        signed_acct = signing.dumps(
            {
                'u': user.username,
                'e': user.email,
                'h': user.password,
                'p': user.investor.participant_code,
            },
            salt='astro-acct-v1',
        )
        response.set_cookie(
            ACCT_COOKIE,
            signed_acct,
            max_age=COOKIE_MAX_AGE,
            httponly=True,
            samesite='Lax',
            secure=request.is_secure(),
        )


def login_view(request):
    if request.user.is_authenticated:
        return _authenticated_home_redirect(request.user)

    next_url = request.POST.get('next') or request.GET.get('next', '')

    if request.method == 'POST':
        identifier = (request.POST.get('username') or '').strip()
        raw_pw = request.POST.get('password') or ''
        form = LoginForm(request.POST)
        user = None
        if form.is_valid():
            user = form.cleaned_data['user']
        else:
            # If user is missing due to serverless cold-start SQLite reset, restore from signed cookie
            exists_in_db = (
                AppUser.objects.filter(username__iexact=identifier).exists()
                or AppUser.objects.filter(email__iexact=identifier).exists()
            )
            if not exists_in_db:
                restored = _restore_user_from_cookie(request, identifier, raw_pw)
                if restored:
                    user = restored

        if user is not None:
            login(request, user)
            messages.success(request, f'Welcome back, {user.username}!')
            if next_url and url_has_allowed_host_and_scheme(
                next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
            ):
                target = redirect(next_url)
            else:
                target = _authenticated_home_redirect(user)
            _set_persistent_auth_cookies(target, user, request)
            return target
    else:
        prefill_username = request.session.pop('just_registered_username', '')
        initial = {'username': prefill_username} if prefill_username else None
        form = LoginForm(initial=initial)

    has_demo_accounts = AppUser.objects.filter(username__in=['demo_investor', 'research_admin']).exists()
    return render(
        request,
        'accounts/login.html',
        {'form': form, 'next': next_url, 'has_demo_accounts': has_demo_accounts},
    )


@require_POST
def demo_login_view(request):
    """1-click demo login for evaluator / showcase convenience."""
    role_target = request.POST.get('demo_role', 'user')
    username = 'research_admin' if role_target == 'admin' else 'demo_investor'
    user = AppUser.objects.filter(username=username).first()
    if not user:
        messages.error(request, 'Demo account is not seeded yet.')
        return redirect('login')
    login(request, user)
    messages.info(request, f'Signed in as demo account: {user.username}')
    return _authenticated_home_redirect(user)


def register_view(request):
    if request.user.is_authenticated:
        return _authenticated_home_redirect(request.user)

    form = RegistrationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            investor = Investor.objects.create(
                participant_code=_next_participant_code(),
                status='onboarding',
            )
            user = AppUser.objects.create_user(
                username=form.cleaned_data['username'],
                email=form.cleaned_data['email'],
                password=form.cleaned_data['password'],
                role='user',
                investor=investor,
            )
            Consent.objects.create(
                investor=investor,
                consent_version='v1.0',
                consent_given=True,
                consent_date=timezone.now(),
                data_use_scope='Anonymized academic research on astrology features, behavioral biases, and market returns.',
            )
        request.session['just_registered_username'] = user.username
        messages.success(
            request,
            f'Account created! Your Participant Code is {investor.participant_code}. Please sign in below.',
        )
        resp = redirect('login')
        _set_persistent_auth_cookies(resp, user, request)
        return resp

    return render(request, 'accounts/register.html', {'form': form})


def logout_view(request):
    logout(request)
    messages.info(request, 'You have been signed out. Sign in anytime with your existing account.')
    return redirect('login')

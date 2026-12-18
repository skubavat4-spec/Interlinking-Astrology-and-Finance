from django.test import TestCase
from django.urls import reverse

from accounts.models import AppUser
from investors.models import Consent, Investor


class AuthFlowTests(TestCase):
    def test_login_and_register_pages_render_without_readonly(self):
        login_resp = self.client.get(reverse('login'))
        self.assertEqual(login_resp.status_code, 200)
        self.assertContains(login_resp, 'data-enter-nav="true"')
        self.assertNotContains(login_resp, 'readonly="readonly"')

        reg_resp = self.client.get(reverse('register'))
        self.assertEqual(reg_resp.status_code, 200)
        self.assertContains(reg_resp, 'data-enter-nav="true"')
        self.assertContains(reg_resp, 'pwStrengthBar')
        self.assertNotContains(reg_resp, 'readonly="readonly"')

    def test_registration_creates_investor_consent_and_prefills_login(self):
        resp = self.client.post(
            reverse('register'),
            {
                'username': 'aarav_mehta',
                'email': 'aarav@example.com',
                'password': 'AstroFinance#2026',
                'confirm_password': 'AstroFinance#2026',
                'consent_given': 'on',
            },
            follow=True,
        )
        self.assertRedirects(resp, reverse('login'))

        user = AppUser.objects.get(username='aarav_mehta')
        self.assertIsNotNone(user.investor)
        self.assertTrue(user.investor.participant_code.startswith('INV-2026-'))
        self.assertTrue(Consent.objects.filter(investor=user.investor, consent_given=True).exists())
        self.assertContains(resp, 'value="aarav_mehta"')

    def test_login_with_username_and_email_and_next_redirect(self):
        inv = Investor.objects.create(participant_code='INV-2026-001', status='onboarding')
        AppUser.objects.create_user(
            username='kiran_rao',
            email='kiran@example.com',
            password='StrongPassword!99',
            investor=inv,
        )

        # Login with email + next URL
        resp = self.client.post(
            reverse('login'),
            {
                'username': 'kiran@example.com',
                'password': 'StrongPassword!99',
                'next': reverse('birth_details'),
            },
        )
        self.assertRedirects(resp, reverse('birth_details'), fetch_redirect_response=False)

        self.client.get(reverse('logout'))

        # Login with username
        resp2 = self.client.post(
            reverse('login'),
            {
                'username': 'kiran_rao',
                'password': 'StrongPassword!99',
            },
        )
        self.assertRedirects(resp2, reverse('investor_home'), fetch_redirect_response=False)

    def test_registration_validation_errors(self):
        resp = self.client.post(
            reverse('register'),
            {
                'username': 'testuser',
                'email': 'test@example.com',
                'password': 'StrongPassword!99',
                'confirm_password': 'MismatchPassword!99',
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Passwords do not match.')
        self.assertContains(resp, 'Please accept the research consent checkbox to continue.')
        self.assertFalse(AppUser.objects.filter(username='testuser').exists())

    def test_participant_code_avoids_collision(self):
        Investor.objects.create(participant_code='INV-2026-002', status='active')
        resp = self.client.post(
            reverse('register'),
            {
                'username': 'nina_shah',
                'email': 'nina@example.com',
                'password': 'StrongPassword!99',
                'confirm_password': 'StrongPassword!99',
                'consent_given': 'on',
            },
        )
        self.assertRedirects(resp, reverse('login'))
        user = AppUser.objects.get(username='nina_shah')
        self.assertEqual(user.investor.participant_code, 'INV-2026-003')

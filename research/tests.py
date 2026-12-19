from datetime import date, timedelta
from django.test import TestCase
from django.urls import reverse

from accounts.models import AppUser
from research.models import AdminAppointment, AdminPreference, AdminReminder, AdminSchedule


class AdminDashboardTests(TestCase):
    def setUp(self):
        self.admin = AppUser.objects.create_superuser(
            username='Jayy parmar',
            email='jayy.parmar@astrofinance.org',
            password='JayyAdmin@2026',
        )

    def test_admin_login_and_all_10_modules(self):
        # 1. Login as Jayy parmar
        login_resp = self.client.post(
            reverse('login'),
            {'username': 'Jayy parmar', 'password': 'JayyAdmin@2026'},
        )
        self.assertRedirects(login_resp, reverse('admin_home'), fetch_redirect_response=False)

        # Single-URL '/' renders Admin Home for authenticated admin
        root_resp = self.client.get(reverse('root'))
        self.assertEqual(root_resp.status_code, 200)
        self.assertContains(root_resp, 'Quick Add Schedule')
        self.assertContains(root_resp, 'Quick Add Appointment')

        today = date.today()

        # 2. Daily Schedule + Add New Schedule (with Repeat & Reminder)
        self.client.post(
            reverse('admin_add_schedule'),
            {
                'title': 'Project Work',
                'schedule_date': today.isoformat(),
                'start_time': '09:00',
                'end_time': '10:00',
                'category': 'Project Work',
                'description': 'Core AstroFinance module review',
                'location': 'Main Office',
                'priority': 'High',
                'status': 'Pending',
                'repeat_option': 'Weekly',
                'reminder_option': '30_min',
            },
        )
        self.assertTrue(AdminSchedule.objects.filter(admin_user=self.admin, title='Project Work').count() >= 2)
        self.assertTrue(AdminReminder.objects.filter(admin_user=self.admin).exists())

        # 3 & 4. Monthly & Yearly Schedule views
        self.assertEqual(self.client.get(reverse('admin_monthly_schedule')).status_code, 200)
        self.assertEqual(self.client.get(reverse('admin_yearly_schedule')).status_code, 200)

        # 5. Appointment Management
        self.client.post(
            reverse('admin_appointments'),
            {
                'action': 'save',
                'title': 'Client Portfolio Review',
                'person_name': 'Rohan Mehta',
                'appointment_date': (today + timedelta(days=1)).isoformat(),
                'start_time': '11:00',
                'end_time': '12:00',
                'meeting_type': 'Video Call',
                'location': 'Google Meet',
                'contact_details': '+91 9876543210',
                'notes': 'Discuss monthly equity plan',
                'status': 'Scheduled',
            },
        )
        self.assertTrue(AdminAppointment.objects.filter(admin_user=self.admin, person_name='Rohan Mehta').exists())

        # 7 & 8. Reminders & Calendar views
        self.assertEqual(self.client.get(reverse('admin_reminders')).status_code, 200)
        for mode in ('daily', 'weekly', 'monthly', 'yearly'):
            self.assertEqual(self.client.get(reverse('admin_calendar_view'), {'mode': mode}).status_code, 200)

        # 9. Reports & History + PDF & Excel exports
        rep_resp = self.client.get(reverse('admin_reports_history'), {'q': 'Project'})
        self.assertEqual(rep_resp.status_code, 200)
        self.assertContains(rep_resp, 'Project Work')

        pdf_resp = self.client.get(reverse('admin_export_pdf'))
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertEqual(pdf_resp['Content-Type'], 'application/pdf')

        xlsx_resp = self.client.get(reverse('admin_export_excel'))
        self.assertEqual(xlsx_resp.status_code, 200)
        self.assertIn('spreadsheetml', xlsx_resp['Content-Type'])

        # 10. Admin Profile & Settings
        self.client.post(
            reverse('admin_profile_settings'),
            {
                'action': 'save_profile',
                'username': 'Jayy parmar',
                'email': 'jayy.parmar@astrofinance.org',
                'full_name': 'Jayy parmar',
                'phone': '+91 9999999999',
                'designation': 'Lead Admin',
                'date_format': '%d-%m-%Y',
                'time_format': '24h',
                'default_reminder_minutes': 15,
                'enable_schedule_reminders': 'on',
                'enable_appointment_reminders': 'on',
                'enable_missed_alerts': 'on',
            },
        )
        prefs = AdminPreference.objects.get(admin_user=self.admin)
        self.assertEqual(prefs.time_format, '24h')
        self.assertEqual(prefs.default_reminder_minutes, 15)

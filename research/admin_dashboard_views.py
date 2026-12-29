import calendar
import io
from datetime import date, datetime, time, timedelta
from functools import wraps
from zoneinfo import ZoneInfo

from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from research.admin_forms import (
    AdminAppointmentForm,
    AdminProfileSettingsForm,
    AdminReminderForm,
    AdminScheduleForm,
)
from research.models import AdminAppointment, AdminPreference, AdminReminder, AdminSchedule

IST = ZoneInfo('Asia/Kolkata')

ADMIN_SPA_VIEWS = {
    'admin_home',
    'admin_daily_schedule',
    'admin_monthly_schedule',
    'admin_yearly_schedule',
    'admin_appointments',
    'admin_add_schedule',
    'admin_reminders',
    'admin_calendar_view',
    'admin_reports_history',
    'admin_profile_settings',
    'research_overview',
}


def admin_portal_required(view_func):
    @wraps(view_func)
    @login_required
    def _wrapped(request, *args, **kwargs):
        if request.user.role != 'admin':
            messages.error(request, 'Access restricted: Admin role required.')
            return redirect('investor_home')
        if (
            request.method == 'GET'
            and getattr(request, 'resolver_match', None)
            and request.resolver_match.url_name in ADMIN_SPA_VIEWS
        ):
            request.session['spa_active_view'] = request.resolver_match.url_name
        return view_func(request, *args, **kwargs)
    return _wrapped


def _get_admin_prefs(user):
    prefs, _ = AdminPreference.objects.get_or_create(
        admin_user=user,
        defaults={'full_name': user.username or 'Jayy parmar'},
    )
    return prefs


def _now_ist():
    return datetime.now(IST)


def _format_time(t: time, prefs: AdminPreference) -> str:
    if not t:
        return ''
    return t.strftime('%H:%M') if prefs.time_format == '24h' else t.strftime('%I:%M %p')


def _format_date(d: date, prefs: AdminPreference) -> str:
    if not d:
        return ''
    return d.strftime(prefs.date_format or '%d %b %Y')


def _sync_schedule_reminder(user, sched: AdminSchedule):
    AdminReminder.objects.filter(admin_user=user, schedule=sched).delete()
    if sched.reminder_option == 'None' or sched.status in ('Completed', 'Cancelled'):
        return

    base_dt = datetime.combine(sched.schedule_date, sched.start_time, tzinfo=IST)
    if sched.reminder_option == '15_min':
        remind_at = base_dt - timedelta(minutes=15)
        rtype = 'Schedule'
    elif sched.reminder_option == '30_min':
        remind_at = base_dt - timedelta(minutes=30)
        rtype = 'Schedule'
    elif sched.reminder_option == '1_hour':
        remind_at = base_dt - timedelta(hours=1)
        rtype = 'Schedule'
    elif sched.reminder_option == 'same_day_morning':
        remind_at = datetime.combine(sched.schedule_date, time(8, 30), tzinfo=IST)
        rtype = 'Same-Day'
    elif sched.reminder_option == 'custom' and sched.custom_reminder_time:
        remind_at = sched.custom_reminder_time
        if timezone.is_naive(remind_at):
            remind_at = timezone.make_aware(remind_at, IST)
        rtype = 'Custom'
    else:
        remind_at = base_dt - timedelta(minutes=30)
        rtype = 'Schedule'

    AdminReminder.objects.create(
        admin_user=user,
        title=f'{sched.title} ({sched.category})',
        reminder_type=rtype,
        remind_at=remind_at,
        schedule=sched,
        message=f'Scheduled on {sched.schedule_date.strftime("%d %b %Y")} at {sched.start_time.strftime("%I:%M %p")} ({sched.location or "No location"}).',
    )


def _sync_appointment_reminder(user, appt: AdminAppointment, prefs: AdminPreference):
    AdminReminder.objects.filter(admin_user=user, appointment=appt).delete()
    if appt.status in ('Completed', 'Cancelled'):
        return
    base_dt = datetime.combine(appt.appointment_date, appt.start_time, tzinfo=IST)
    remind_at = base_dt - timedelta(minutes=prefs.default_reminder_minutes or 30)
    AdminReminder.objects.create(
        admin_user=user,
        title=f'Meeting: {appt.title} with {appt.person_name}',
        reminder_type='Appointment',
        remind_at=remind_at,
        appointment=appt,
        message=f'{appt.meeting_type} on {appt.appointment_date.strftime("%d %b %Y")} at {appt.start_time.strftime("%I:%M %p")} ({appt.location or appt.contact_details or "Details inside"}).',
    )


def _create_recurring_schedules(user, base_sched: AdminSchedule):
    rep = base_sched.repeat_option
    if rep == 'None':
        return 0
    count = 0
    d = base_sched.schedule_date
    occurrences = 6 if rep == 'Daily' else (4 if rep == 'Weekly' else (3 if rep == 'Monthly' else 2))
    for i in range(1, occurrences + 1):
        if rep == 'Daily':
            next_d = d + timedelta(days=i)
        elif rep == 'Weekly':
            next_d = d + timedelta(weeks=i)
        elif rep == 'Monthly':
            m = d.month - 1 + i
            y = d.year + m // 12
            m = m % 12 + 1
            last_day = calendar.monthrange(y, m)[1]
            next_d = date(y, m, min(d.day, last_day))
        else:  # Yearly
            y = d.year + i
            last_day = calendar.monthrange(y, d.month)[1]
            next_d = date(y, d.month, min(d.day, last_day))

        dup = AdminSchedule.objects.create(
            admin_user=user,
            title=base_sched.title,
            schedule_date=next_d,
            start_time=base_sched.start_time,
            end_time=base_sched.end_time,
            category=base_sched.category,
            description=base_sched.description,
            location=base_sched.location,
            priority=base_sched.priority,
            status='Pending',
            repeat_option=rep,
            reminder_option=base_sched.reminder_option,
            custom_reminder_time=base_sched.custom_reminder_time,
            is_yearly_milestone=base_sched.is_yearly_milestone,
        )
        _sync_schedule_reminder(user, dup)
        count += 1
    return count


def _admin_base_ctx(request, active_section):
    now = _now_ist()
    today = now.date()
    prefs = _get_admin_prefs(request.user)
    unread_reminders = AdminReminder.objects.filter(admin_user=request.user, is_read=False).count()
    missed_appts_cnt = AdminAppointment.objects.filter(
        admin_user=request.user,
        status='Scheduled',
    ).filter(
        Q(appointment_date__lt=today) | Q(appointment_date=today, end_time__lt=now.time())
    ).count()
    return {
        'active_section': active_section,
        'admin_prefs': prefs,
        'now_ist': now,
        'today_date': today,
        'unread_reminders_count': unread_reminders + missed_appts_cnt,
    }


# ==============================================================================
# 1. Admin Dashboard Home
# ==============================================================================

@admin_portal_required
def admin_home(request):
    ctx = _admin_base_ctx(request, 'admin_home')
    today = ctx['today_date']
    now_t = ctx['now_ist'].time()
    user = request.user

    todays_schedules = list(
        AdminSchedule.objects.filter(admin_user=user, schedule_date=today).order_by('start_time')
    )
    todays_appointments = list(
        AdminAppointment.objects.filter(admin_user=user, appointment_date=today).order_by('start_time')
    )
    upcoming_appointments = list(
        AdminAppointment.objects.filter(
            admin_user=user,
            status__in=('Scheduled', 'Rescheduled'),
        ).filter(
            Q(appointment_date__gt=today) | Q(appointment_date=today, start_time__gte=now_t)
        ).order_by('appointment_date', 'start_time')[:8]
    )

    completed_tasks = AdminSchedule.objects.filter(admin_user=user, status='Completed').count()
    pending_tasks = AdminSchedule.objects.filter(admin_user=user, status__in=('Pending', 'In Progress')).count()
    missed_appointments = list(
        AdminAppointment.objects.filter(admin_user=user, status='Scheduled').filter(
            Q(appointment_date__lt=today) | Q(appointment_date=today, end_time__lt=now_t)
        )[:5]
    )
    recent_reminders = list(
        AdminReminder.objects.filter(admin_user=user, is_read=False).order_by('remind_at')[:5]
    )

    ctx.update({
        'todays_schedules': todays_schedules,
        'todays_appointments': todays_appointments,
        'upcoming_appointments': upcoming_appointments,
        'completed_tasks_count': completed_tasks,
        'pending_tasks_count': pending_tasks,
        'missed_appointments': missed_appointments,
        'recent_reminders': recent_reminders,
        'total_schedules_count': AdminSchedule.objects.filter(admin_user=user).count(),
        'total_appointments_count': AdminAppointment.objects.filter(admin_user=user).count(),
    })
    return render(request, 'research/admin_home.html', ctx)


# ==============================================================================
# 2. Daily Schedule Management
# ==============================================================================

@admin_portal_required
def admin_daily_schedule(request):
    ctx = _admin_base_ctx(request, 'admin_daily')
    user = request.user
    date_str = request.GET.get('date') or request.POST.get('filter_date') or ctx['today_date'].isoformat()
    try:
        selected_date = date.fromisoformat(date_str)
    except ValueError:
        selected_date = ctx['today_date']

    edit_id = request.GET.get('edit')
    edit_instance = (
        get_object_or_404(AdminSchedule, schedule_id=edit_id, admin_user=user)
        if edit_id else None
    )

    if request.method == 'POST':
        action = request.POST.get('action', 'save')
        if action == 'delete':
            sched = get_object_or_404(AdminSchedule, schedule_id=request.POST.get('schedule_id'), admin_user=user)
            d_keep = sched.schedule_date.isoformat()
            sched.delete()
            messages.info(request, 'Daily schedule item deleted.')
            return redirect(f"{request.path}?date={d_keep}")

        if action == 'toggle_status':
            sched = get_object_or_404(AdminSchedule, schedule_id=request.POST.get('schedule_id'), admin_user=user)
            sched.status = request.POST.get('new_status', 'Completed')
            sched.save(update_fields=['status', 'updated_at'])
            _sync_schedule_reminder(user, sched)
            messages.success(request, f'"{sched.title}" marked as {sched.status}.')
            return redirect(f"{request.path}?date={sched.schedule_date.isoformat()}")

        target_id = request.POST.get('schedule_id')
        inst = get_object_or_404(AdminSchedule, schedule_id=target_id, admin_user=user) if target_id else None
        form = AdminScheduleForm(request.POST, instance=inst)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.admin_user = user
            obj.save()
            _sync_schedule_reminder(user, obj)
            if not inst and obj.repeat_option != 'None':
                _create_recurring_schedules(user, obj)
            messages.success(request, f'Schedule "{obj.title}" saved!')
            return redirect(f"{request.path}?date={obj.schedule_date.isoformat()}")
    else:
        form = AdminScheduleForm(
            instance=edit_instance,
            initial={'schedule_date': selected_date, 'start_time': '09:00', 'end_time': '10:00'}
            if not edit_instance else None,
        )

    daily_items = list(
        AdminSchedule.objects.filter(admin_user=user, schedule_date=selected_date).order_by('start_time')
    )
    ctx.update({
        'selected_date': selected_date,
        'daily_items': daily_items,
        'form': form,
        'edit_instance': edit_instance,
        'prev_date': (selected_date - timedelta(days=1)).isoformat(),
        'next_date': (selected_date + timedelta(days=1)).isoformat(),
    })
    return render(request, 'research/admin_daily_schedule.html', ctx)


# ==============================================================================
# 3. Monthly Schedule Management
# ==============================================================================

@admin_portal_required
def admin_monthly_schedule(request):
    ctx = _admin_base_ctx(request, 'admin_monthly')
    user = request.user
    today = ctx['today_date']

    try:
        year = int(request.GET.get('year') or request.POST.get('year') or today.year)
        month = int(request.GET.get('month') or request.POST.get('month') or today.month)
        if not (1 <= month <= 12):
            month = today.month
    except ValueError:
        year, month = today.year, today.month

    day_str = request.GET.get('day')
    try:
        selected_day = date.fromisoformat(day_str) if day_str else (today if (today.year == year and today.month == month) else date(year, month, 1))
    except ValueError:
        selected_day = date(year, month, 1)

    if request.method == 'POST':
        action = request.POST.get('action', 'add')
        if action == 'delete':
            sched = get_object_or_404(AdminSchedule, schedule_id=request.POST.get('schedule_id'), admin_user=user)
            sched.delete()
            messages.info(request, 'Monthly schedule activity deleted.')
            return redirect(f'{request.path}?year={year}&month={month}&day={selected_day.isoformat()}')

        if action == 'toggle_status':
            sched = get_object_or_404(AdminSchedule, schedule_id=request.POST.get('schedule_id'), admin_user=user)
            sched.status = 'Completed' if sched.status != 'Completed' else 'Pending'
            sched.save(update_fields=['status', 'updated_at'])
            _sync_schedule_reminder(user, sched)
            messages.success(request, f'"{sched.title}" updated to {sched.status}.')
            return redirect(f'{request.path}?year={year}&month={month}&day={sched.schedule_date.isoformat()}')

        target_id = request.POST.get('schedule_id')
        inst = get_object_or_404(AdminSchedule, schedule_id=target_id, admin_user=user) if target_id else None
        form = AdminScheduleForm(request.POST, instance=inst)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.admin_user = user
            obj.save()
            _sync_schedule_reminder(user, obj)
            messages.success(request, f'Saved "{obj.title}" for {obj.schedule_date}.')
            return redirect(f'{request.path}?year={obj.schedule_date.year}&month={obj.schedule_date.month}&day={obj.schedule_date.isoformat()}')
    else:
        form = AdminScheduleForm(initial={'schedule_date': selected_day, 'start_time': '10:00', 'end_time': '11:00'})

    month_items = list(
        AdminSchedule.objects.filter(
            admin_user=user,
            schedule_date__year=year,
            schedule_date__month=month,
        ).order_by('schedule_date', 'start_time')
    )
    by_day = {}
    for item in month_items:
        by_day.setdefault(item.schedule_date.day, []).append(item)

    cal = calendar.Calendar(firstweekday=0)
    weeks = []
    for wk in cal.monthdayscalendar(year, month):
        row = []
        for d_num in wk:
            if d_num == 0:
                row.append(None)
            else:
                d_obj = date(year, month, d_num)
                row.append({
                    'day': d_num,
                    'date': d_obj,
                    'iso': d_obj.isoformat(),
                    'is_today': d_obj == today,
                    'is_selected': d_obj == selected_day,
                    'items': by_day.get(d_num, []),
                })
        weeks.append(row)

    selected_day_items = [i for i in month_items if i.schedule_date == selected_day]
    upcoming_events = [i for i in month_items if i.schedule_date >= today and i.status in ('Pending', 'In Progress')]
    completed_activities = [i for i in month_items if i.status == 'Completed']

    ctx.update({
        'year': year,
        'month': month,
        'month_name': calendar.month_name[month],
        'months_list': [(m, calendar.month_name[m]) for m in range(1, 13)],
        'years_list': list(range(today.year - 2, today.year + 5)),
        'weeks': weeks,
        'selected_day': selected_day,
        'selected_day_items': selected_day_items,
        'upcoming_events': upcoming_events,
        'completed_activities': completed_activities,
        'form': form,
    })
    return render(request, 'research/admin_monthly_schedule.html', ctx)


# ==============================================================================
# 4. Yearly Schedule Management
# ==============================================================================

@admin_portal_required
def admin_yearly_schedule(request):
    ctx = _admin_base_ctx(request, 'admin_yearly')
    user = request.user
    today = ctx['today_date']
    try:
        year = int(request.GET.get('year') or request.POST.get('year') or today.year)
    except ValueError:
        year = today.year

    if request.method == 'POST':
        action = request.POST.get('action', 'add')
        if action == 'delete':
            sched = get_object_or_404(AdminSchedule, schedule_id=request.POST.get('schedule_id'), admin_user=user)
            sched.delete()
            messages.info(request, 'Yearly milestone deleted.')
            return redirect(f'{request.path}?year={year}')

        form = AdminScheduleForm(request.POST)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.admin_user = user
            obj.is_yearly_milestone = True
            obj.save()
            _sync_schedule_reminder(user, obj)
            messages.success(request, f'Added yearly item "{obj.title}".')
            return redirect(f'{request.path}?year={obj.schedule_date.year}')
    else:
        form = AdminScheduleForm(
            initial={
                'schedule_date': date(year, today.month, 1),
                'start_time': '09:00',
                'end_time': '10:00',
                'category': 'Yearly Goal',
                'is_yearly_milestone': True,
            }
        )

    year_items = list(
        AdminSchedule.objects.filter(admin_user=user, schedule_date__year=year).order_by('schedule_date', 'start_time')
    )
    months_grid = []
    for m in range(1, 13):
        m_items = [i for i in year_items if i.schedule_date.month == m]
        months_grid.append({
            'num': m,
            'name': calendar.month_name[m],
            'short': calendar.month_abbr[m],
            'count': len(m_items),
            'completed': sum(1 for i in m_items if i.status == 'Completed'),
            'items': m_items[:5],
        })

    ctx.update({
        'year': year,
        'years_list': list(range(today.year - 2, today.year + 6)),
        'months_grid': months_grid,
        'important_dates': [i for i in year_items if i.is_yearly_milestone or i.category in ('Important Event', 'Yearly Goal', 'Annual Meeting', 'Holiday')],
        'yearly_goals': [i for i in year_items if i.category == 'Yearly Goal'],
        'annual_meetings': [i for i in year_items if i.category in ('Annual Meeting', 'Meeting')],
        'holidays': [i for i in year_items if i.category == 'Holiday'],
        'important_events': [i for i in year_items if i.category == 'Important Event'],
        'year_items': year_items,
        'form': form,
    })
    return render(request, 'research/admin_yearly_schedule.html', ctx)


# ==============================================================================
# 5. Appointment Management
# ==============================================================================

@admin_portal_required
def admin_appointments(request):
    ctx = _admin_base_ctx(request, 'admin_appointments')
    user = request.user
    prefs = ctx['admin_prefs']
    status_filter = request.GET.get('status', '')

    edit_id = request.GET.get('edit')
    edit_instance = (
        get_object_or_404(AdminAppointment, appointment_id=edit_id, admin_user=user)
        if edit_id else None
    )

    if request.method == 'POST':
        action = request.POST.get('action', 'save')
        if action == 'delete':
            appt = get_object_or_404(AdminAppointment, appointment_id=request.POST.get('appointment_id'), admin_user=user)
            appt.delete()
            messages.info(request, 'Appointment deleted.')
            return redirect('admin_appointments')

        if action == 'quick_status':
            appt = get_object_or_404(AdminAppointment, appointment_id=request.POST.get('appointment_id'), admin_user=user)
            appt.status = request.POST.get('new_status', appt.status)
            appt.save(update_fields=['status', 'updated_at'])
            _sync_appointment_reminder(user, appt, prefs)
            messages.success(request, f'Appointment "{appt.title}" marked {appt.status}.')
            return redirect('admin_appointments')

        target_id = request.POST.get('appointment_id')
        inst = get_object_or_404(AdminAppointment, appointment_id=target_id, admin_user=user) if target_id else None
        form = AdminAppointmentForm(request.POST, instance=inst)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.admin_user = user
            obj.save()
            _sync_appointment_reminder(user, obj, prefs)
            messages.success(request, f'Appointment "{obj.title}" with {obj.person_name} saved!')
            return redirect('admin_appointments')
    else:
        form = AdminAppointmentForm(
            instance=edit_instance,
            initial={'appointment_date': ctx['today_date'], 'start_time': '11:00', 'end_time': '12:00'}
            if not edit_instance else None,
        )

    qs = AdminAppointment.objects.filter(admin_user=user)
    if status_filter:
        qs = qs.filter(status=status_filter)

    ctx.update({
        'form': form,
        'edit_instance': edit_instance,
        'appointments': list(qs.order_by('-appointment_date', 'start_time')),
        'status_filter': status_filter,
        'status_choices': [c[0] for c in AdminAppointment.STATUS_CHOICES],
    })
    return render(request, 'research/admin_appointments.html', ctx)


# ==============================================================================
# 6. Add New Schedule (Common Form)
# ==============================================================================

@admin_portal_required
def admin_add_schedule(request):
    ctx = _admin_base_ctx(request, 'admin_add_schedule')
    user = request.user

    if request.method == 'POST':
        form = AdminScheduleForm(request.POST)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.admin_user = user
            obj.save()
            _sync_schedule_reminder(user, obj)
            extra = _create_recurring_schedules(user, obj)
            msg = f'Schedule "{obj.title}" added for {obj.schedule_date}!'
            if extra:
                msg += f' (+{extra} recurring {obj.repeat_option} entries created)'
            messages.success(request, msg)
            return redirect('admin_daily_schedule')
    else:
        form = AdminScheduleForm(
            initial={
                'schedule_date': ctx['today_date'],
                'start_time': '09:00',
                'end_time': '10:00',
                'priority': 'Medium',
                'status': 'Pending',
            }
        )

    ctx.update({'form': form})
    return render(request, 'research/admin_add_schedule.html', ctx)


# ==============================================================================
# 7. Reminder & Notification
# ==============================================================================

@admin_portal_required
def admin_reminders(request):
    ctx = _admin_base_ctx(request, 'admin_reminders')
    user = request.user
    today = ctx['today_date']
    now_t = ctx['now_ist'].time()

    if request.method == 'POST':
        action = request.POST.get('action', 'create')
        if action == 'mark_read':
            rem = get_object_or_404(AdminReminder, reminder_id=request.POST.get('reminder_id'), admin_user=user)
            rem.is_read = True
            rem.save(update_fields=['is_read'])
            messages.success(request, 'Reminder marked as read.')
            return redirect('admin_reminders')
        if action == 'mark_all_read':
            AdminReminder.objects.filter(admin_user=user, is_read=False).update(is_read=True)
            messages.success(request, 'All notifications cleared.')
            return redirect('admin_reminders')
        if action == 'delete':
            rem = get_object_or_404(AdminReminder, reminder_id=request.POST.get('reminder_id'), admin_user=user)
            rem.delete()
            messages.info(request, 'Reminder removed.')
            return redirect('admin_reminders')

        form = AdminReminderForm(request.POST)
        if form.is_valid():
            rem = form.save(commit=False)
            rem.admin_user = user
            if timezone.is_naive(rem.remind_at):
                rem.remind_at = timezone.make_aware(rem.remind_at, IST)
            rem.save()
            messages.success(request, f'Custom reminder "{rem.title}" saved!')
            return redirect('admin_reminders')
    else:
        form = AdminReminderForm(
            initial={
                'reminder_type': 'Custom',
                'remind_at': ctx['now_ist'].strftime('%Y-%m-%dT%H:%M'),
            }
        )

    all_rems = list(AdminReminder.objects.filter(admin_user=user).order_by('is_read', 'remind_at'))
    upcoming_sched_rems = [r for r in all_rems if r.reminder_type == 'Schedule' and not r.is_read]
    appt_rems = [r for r in all_rems if r.reminder_type == 'Appointment' and not r.is_read]
    same_day_rems = [
        r for r in all_rems
        if not r.is_read and timezone.localtime(r.remind_at, IST).date() == today
    ]
    missed_appts = list(
        AdminAppointment.objects.filter(admin_user=user, status='Scheduled').filter(
            Q(appointment_date__lt=today) | Q(appointment_date=today, end_time__lt=now_t)
        ).order_by('-appointment_date', '-start_time')
    )

    ctx.update({
        'form': form,
        'all_reminders': all_rems,
        'upcoming_sched_rems': upcoming_sched_rems,
        'appt_rems': appt_rems,
        'same_day_rems': same_day_rems,
        'missed_appts': missed_appts,
    })
    return render(request, 'research/admin_reminders.html', ctx)


# ==============================================================================
# 8. Calendar View (Daily / Weekly / Monthly / Yearly / Date-wise / Time-wise)
# ==============================================================================

@admin_portal_required
def admin_calendar_view(request):
    ctx = _admin_base_ctx(request, 'admin_calendar')
    user = request.user
    today = ctx['today_date']
    mode = request.GET.get('mode', 'weekly')
    if mode not in ('daily', 'weekly', 'monthly', 'yearly'):
        mode = 'weekly'

    ref_str = request.GET.get('date') or today.isoformat()
    try:
        ref_date = date.fromisoformat(ref_str)
    except ValueError:
        ref_date = today

    schedules = list(AdminSchedule.objects.filter(admin_user=user).order_by('schedule_date', 'start_time'))
    appointments = list(AdminAppointment.objects.filter(admin_user=user).order_by('appointment_date', 'start_time'))

    week_start = ref_date - timedelta(days=ref_date.weekday())
    week_days = []
    for i in range(7):
        d_obj = week_start + timedelta(days=i)
        week_days.append({
            'date': d_obj,
            'is_today': d_obj == today,
            'schedules': [s for s in schedules if s.schedule_date == d_obj],
            'appointments': [a for a in appointments if a.appointment_date == d_obj],
        })

    # Time-wise slots (07:00 AM to 09:00 PM) for Daily view
    time_slots = []
    day_scheds = [s for s in schedules if s.schedule_date == ref_date]
    day_appts = [a for a in appointments if a.appointment_date == ref_date]
    for hr in range(7, 22):
        slot_label = time(hr, 0).strftime('%I:00 %p') if ctx['admin_prefs'].time_format == '12h' else f'{hr:02d}:00'
        time_slots.append({
            'hour': hr,
            'label': slot_label,
            'schedules': [s for s in day_scheds if s.start_time.hour == hr],
            'appointments': [a for a in day_appts if a.start_time.hour == hr],
        })

    # Monthly matrix
    cal = calendar.Calendar(firstweekday=0)
    month_weeks = []
    for wk in cal.monthdayscalendar(ref_date.year, ref_date.month):
        row = []
        for d_num in wk:
            if d_num == 0:
                row.append(None)
            else:
                d_obj = date(ref_date.year, ref_date.month, d_num)
                row.append({
                    'day': d_num,
                    'date': d_obj,
                    'is_today': d_obj == today,
                    'schedules': [s for s in schedules if s.schedule_date == d_obj],
                    'appointments': [a for a in appointments if a.appointment_date == d_obj],
                })
        month_weeks.append(row)

    # Yearly summary
    year_months = []
    for m in range(1, 13):
        year_months.append({
            'num': m,
            'name': calendar.month_name[m],
            'sched_count': sum(1 for s in schedules if s.schedule_date.year == ref_date.year and s.schedule_date.month == m),
            'appt_count': sum(1 for a in appointments if a.appointment_date.year == ref_date.year and a.appointment_date.month == m),
        })

    ctx.update({
        'mode': mode,
        'ref_date': ref_date,
        'week_start': week_start,
        'week_end': week_start + timedelta(days=6),
        'week_days': week_days,
        'time_slots': time_slots,
        'day_scheds': day_scheds,
        'day_appts': day_appts,
        'month_weeks': month_weeks,
        'month_name': calendar.month_name[ref_date.month],
        'year_months': year_months,
    })
    return render(request, 'research/admin_calendar.html', ctx)


# ==============================================================================
# 9. Reports & History (+ PDF & Excel Exports)
# ==============================================================================

def _filtered_reports_data(request):
    user = request.user
    today = _now_ist().date()
    scope = request.GET.get('scope', 'all')
    q = (request.GET.get('q') or '').strip()
    from_str = request.GET.get('from_date', '')
    to_str = request.GET.get('to_date', '')

    scheds = AdminSchedule.objects.filter(admin_user=user)
    appts = AdminAppointment.objects.filter(admin_user=user)

    if scope == 'daily':
        scheds = scheds.filter(schedule_date=today)
        appts = appts.filter(appointment_date=today)
    elif scope == 'monthly':
        scheds = scheds.filter(schedule_date__year=today.year, schedule_date__month=today.month)
        appts = appts.filter(appointment_date__year=today.year, appointment_date__month=today.month)
    elif scope == 'yearly':
        scheds = scheds.filter(schedule_date__year=today.year)
        appts = appts.filter(appointment_date__year=today.year)

    if from_str:
        try:
            fd = date.fromisoformat(from_str)
            scheds = scheds.filter(schedule_date__gte=fd)
            appts = appts.filter(appointment_date__gte=fd)
        except ValueError:
            pass
    if to_str:
        try:
            td = date.fromisoformat(to_str)
            scheds = scheds.filter(schedule_date__lte=td)
            appts = appts.filter(appointment_date__lte=td)
        except ValueError:
            pass
    if q:
        scheds = scheds.filter(Q(title__icontains=q) | Q(category__icontains=q) | Q(location__icontains=q))
        appts = appts.filter(Q(title__icontains=q) | Q(person_name__icontains=q) | Q(location__icontains=q))

    return {
        'scope': scope,
        'q': q,
        'from_date': from_str,
        'to_date': to_str,
        'schedules': list(scheds.order_by('-schedule_date', 'start_time')),
        'appointments': list(appts.order_by('-appointment_date', 'start_time')),
        'completed_appts': list(appts.filter(status='Completed').order_by('-appointment_date')),
        'cancelled_appts': list(appts.filter(status='Cancelled').order_by('-appointment_date')),
        'pending_tasks': list(scheds.filter(status__in=('Pending', 'In Progress')).order_by('schedule_date', 'start_time')),
    }


@admin_portal_required
def admin_reports_history(request):
    ctx = _admin_base_ctx(request, 'admin_reports')
    ctx.update(_filtered_reports_data(request))
    return render(request, 'research/admin_reports.html', ctx)


@admin_portal_required
def admin_export_pdf(request):
    from investors.reports import (
        build_pdf_banner,
        build_pdf_kpi_row,
        build_pdf_section,
        draw_pdf_chrome,
        get_pdf_styles,
        styled_pdf_table,
    )

    data = _filtered_reports_data(request)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, title='Admin Schedule & Appointment Report',
        leftMargin=36, rightMargin=36, topMargin=38, bottomMargin=42,
    )
    st = get_pdf_styles()
    sched_list = list(data['schedules'][:80])
    appt_list = list(data['appointments'][:80])
    completed_sched = sum(1 for s in sched_list if s.status == 'Completed')
    completed_appt = sum(1 for a in appt_list if a.status == 'Completed')

    story = [
        build_pdf_banner(
            'Admin Schedule &amp; Appointment Report',
            'Executive Activity, Daily/Monthly Planning &amp; Client Appointments Summary',
            f'Admin: <b>{request.user.username}</b><br/>Scope: {data["scope"].title()}<br/>{_now_ist().strftime("%d %b %Y, %I:%M %p")} IST',
            st,
        ),
        Spacer(1, 10),
        build_pdf_kpi_row([
            ('Total Schedules', str(len(sched_list)), '#eef2ff', '#4f46e5'),
            ('Schedules Done', str(completed_sched), '#ecfdf5', '#059669'),
            ('Total Appointments', str(len(appt_list)), '#fffbeb', '#d97706'),
            ('Appointments Done', str(completed_appt), '#f0f9ff', '#0284c7'),
        ], st),
        Spacer(1, 12),
        build_pdf_section('1. Schedule History', st),
        Spacer(1, 5),
    ]

    sched_rows = [['Date', 'Time', 'Title', 'Category', 'Priority', 'Status']]
    for s in sched_list:
        sched_rows.append([
            str(s.schedule_date),
            f'{s.start_time.strftime("%H:%M")}-{s.end_time.strftime("%H:%M")}',
            s.title[:34],
            s.category,
            s.priority,
            s.status,
        ])
    if len(sched_rows) == 1:
        sched_rows.append(['-', '-', 'No schedule records found', '-', '-', '-'])

    story.append(styled_pdf_table(sched_rows, col_widths=[70, 74, 162, 84, 62, 71]))
    story.append(Spacer(1, 14))
    story.append(build_pdf_section('2. Appointments History', st))
    story.append(Spacer(1, 5))

    appt_rows = [['Date', 'Time', 'Title', 'Person / Client', 'Type', 'Status']]
    for a in appt_list:
        appt_rows.append([
            str(a.appointment_date),
            f'{a.start_time.strftime("%H:%M")}-{a.end_time.strftime("%H:%M")}',
            a.title[:32],
            a.person_name[:24],
            a.meeting_type,
            a.status,
        ])
    if len(appt_rows) == 1:
        appt_rows.append(['-', '-', 'No appointment records found', '-', '-', '-'])

    story.append(styled_pdf_table(appt_rows, col_widths=[70, 74, 140, 105, 70, 64]))

    doc.build(story, onFirstPage=draw_pdf_chrome, onLaterPages=draw_pdf_chrome)
    buf.seek(0)
    resp = HttpResponse(buf.getvalue(), content_type='application/pdf')
    resp['Content-Disposition'] = 'attachment; filename="Admin_Schedule_Appointments_Report.pdf"'
    return resp


@admin_portal_required
def admin_export_excel(request):
    data = _filtered_reports_data(request)
    wb = Workbook()

    ws1 = wb.active
    ws1.title = 'Schedules'
    headers1 = ['Date', 'Start Time', 'End Time', 'Title', 'Category', 'Location', 'Priority', 'Status', 'Repeat']
    ws1.append(headers1)
    header_fill = PatternFill(start_color='1E1B4B', end_color='1E1B4B', fill_type='solid')
    header_font = Font(color='FFFFFF', bold=True)
    for cell in ws1[1]:
        cell.fill = header_fill
        cell.font = header_font
    for s in data['schedules']:
        ws1.append([
            str(s.schedule_date),
            s.start_time.strftime('%H:%M'),
            s.end_time.strftime('%H:%M'),
            s.title,
            s.category,
            s.location,
            s.priority,
            s.status,
            s.repeat_option,
        ])

    ws2 = wb.create_sheet(title='Appointments')
    headers2 = ['Date', 'Start Time', 'End Time', 'Title', 'Person / Client', 'Type', 'Location', 'Contact', 'Status']
    ws2.append(headers2)
    for cell in ws2[1]:
        cell.fill = header_fill
        cell.font = header_font
    for a in data['appointments']:
        ws2.append([
            str(a.appointment_date),
            a.start_time.strftime('%H:%M'),
            a.end_time.strftime('%H:%M'),
            a.title,
            a.person_name,
            a.meeting_type,
            a.location,
            a.contact_details,
            a.status,
        ])

    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    resp = HttpResponse(
        out.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    resp['Content-Disposition'] = 'attachment; filename="Admin_Schedule_Appointments_Report.xlsx"'
    return resp


# ==============================================================================
# 10. Admin Profile & Settings
# ==============================================================================

@admin_portal_required
def admin_profile_settings(request):
    ctx = _admin_base_ctx(request, 'admin_profile')
    user = request.user
    prefs = ctx['admin_prefs']
    pw_form = PasswordChangeForm(user)
    profile_form = AdminProfileSettingsForm(instance=prefs, user=user)

    if request.method == 'POST':
        action = request.POST.get('action', 'save_profile')
        if action == 'save_profile':
            profile_form = AdminProfileSettingsForm(request.POST, instance=prefs, user=user)
            if profile_form.is_valid():
                profile_form.save()
                user.username = profile_form.cleaned_data['username']
                user.email = profile_form.cleaned_data['email']
                user.save(update_fields=['username', 'email'])
                messages.success(request, 'Admin profile & preferences saved!')
                return redirect('admin_profile_settings')
        elif action == 'change_password':
            pw_form = PasswordChangeForm(user, request.POST)
            if pw_form.is_valid():
                u = pw_form.save()
                update_session_auth_hash(request, u)
                messages.success(request, 'Admin password updated successfully!')
                return redirect('admin_profile_settings')

    ctx.update({
        'profile_form': profile_form,
        'pw_form': pw_form,
    })
    return render(request, 'research/admin_profile_settings.html', ctx)

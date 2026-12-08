import calendar
from datetime import date, timedelta
from collections import defaultdict
from urllib import request
from urllib.parse import urlencode

from django.contrib.auth.decorators import login_required
from django.contrib.auth import login
from django.db.models import Q
from django.core.mail import send_mail
from django.urls import reverse
from django.shortcuts import get_object_or_404, redirect, render

from .forms import AccountCreationForm, CalendarShareForm, EventForm, EventShareForm
from .holidays import us_holidays
from .models import Calendar, CalendarShare, Event

from django.views.decorators.http import require_POST

def register_view(request):
    if request.method == 'POST':
        form = AccountCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            Calendar.objects.create(owner=user, name='My Calendar') #create default calendar for new user
            login(request, user) # Automatically log them in after sign-up
            return redirect('calendar')
    else:
        form = AccountCreationForm()
    return render(request, 'registration/register.html', {'form': form})


def send_calendar_share_email(request, viewer, owner, is_event=False, event=None, calendar=None):
    if not viewer.email:
        return

    if is_event:
        calendar_url = request.build_absolute_uri(reverse('calendar') + '?calendar_id=shared') 
        subject = f'{owner.username} shared an event with you'
        message = (
            f'{owner.username} shared "{event.title}" with you in the calendar app.\n\n'
            f'Open the app: {calendar_url}'
        )
    elif calendar:
        calendar_url = request.build_absolute_uri(reverse('calendar'))
        subject = f'{owner.username} invited you to a calendar'
        message = (
            f'{owner.username} invited you to access "{calendar.name}"\n\n'
            f'Log in to accept or decline the invitation: {calendar_url}'
        )
    else:
        return
    

    send_mail(
        subject,
        message,
        None,
        [viewer.email],
        fail_silently=True,
    )

#only accseible calendars are the ones that the user owns or has been shared with them and accepted
def accessible_calendars(user):
    owned_calendars = Calendar.objects.filter(owner=user)
    shared_calendars = Calendar.objects.filter(shares__viewer=user, shares__status='accepted')
    return (owned_calendars | shared_calendars).distinct()


def selected_calendar(request):
    available_calendars = accessible_calendars(request.user)
    calendar_id = request.GET.get('calendar_id') or request.session.get('active_calendar_id')

    if calendar_id == 'shared':
        request.session['active_calendar_id'] = 'shared'
        return None
    active_calendar = None

    if calendar_id:
        try:
            active_calendar = available_calendars.get(id=calendar_id)
        except (Calendar.DoesNotExist, ValueError, TypeError, OverflowError):
            active_calendar = None          
    if active_calendar is None:
        active_calendar = available_calendars.filter(owner=request.user).first()

    if active_calendar is None:
         active_calendar = available_calendars.first()

    if active_calendar is None:
        active_calendar = Calendar.objects.create(owner=request.user, name='My Calendar')
        
    request.session['active_calendar_id'] = active_calendar.id
    return active_calendar


def can_edit_calendar(user, calendar):
    if calendar is None:
        return False
    if calendar.owner == user:
        return True
    share = CalendarShare.objects.filter(calendar=calendar, viewer=user, status='accepted').first()
    return share is not None and share.permission == CalendarShare.EDIT

def selected_profile(request):
    profile = request.GET.get('profile', 'all')
    return profile if profile in ['all', *Event.Profile.values] else 'all'


def calendar_url(profile):
    return reverse('calendar') + '?' + urlencode({'profile': profile})


@login_required(login_url='/accounts/login/')
def calendar_view(request):
    active_calendar = selected_calendar(request)
    is_shared_events = active_calendar is None
    available_calendars = accessible_calendars(request.user)
    today = date.today()
    profile = 'holidays' if request.GET.get('profile') == 'holidays' else selected_profile(request)
    preference_key = f'calendar-holidays-{request.user.pk}'
    if request.method == 'POST' and profile == 'all':
        preference = request.POST.get('show_holidays')
        if preference in ('0', '1'):
            query = request.GET.urlencode()
            url = reverse('calendar')
            response = redirect(f'{url}?{query}' if query else url)
            response.set_cookie(preference_key, preference, max_age=365 * 24 * 60 * 60,
                                httponly=True, samesite='Lax', secure=request.is_secure())
            return response
    show_holidays = profile == 'holidays' or (
        profile == 'all' and request.COOKIES.get(preference_key) != '0'
    )
    try:
        selected_date = date.fromisoformat(request.GET.get('date', ''))
    except ValueError:
        selected_date = None
    try:
        requested_month = date.fromisoformat(request.GET.get('month', '') + '-01')
    except ValueError:
        requested_month = today
    displayed_month = selected_date or requested_month
    month_index = (displayed_month.year - 1) * 12 + displayed_month.month - 1
    previous_index = month_index - 1
    previous_month = date(previous_index // 12 + 1, previous_index % 12 + 1, 1) if previous_index >= 0 else None
    next_index = month_index + 1
    next_month = date(next_index // 12 + 1, next_index % 12 + 1, 1) if next_index < 9999 * 12 else None
    calendar_shares = CalendarShare.objects.filter(viewer=request.user, status='accepted')
    if is_shared_events:
        visible = Event.objects.filter(shared_with=request.user).select_related('user', 'calendar')
    else:   
        visible = Event.objects.filter( calendar= active_calendar).select_related('user', 'calendar')
    all_visible = visible
    # Counts change only at event boundaries; avoid expanding long date ranges.
    boundaries = defaultdict(lambda: defaultdict(int))
    canon_events = visible.none() if profile == 'holidays' else visible
    for event in canon_events.filter(Q(date__gte=today) | Q(end_date__gte=today)):
        boundaries[max(event.date, today).toordinal()][event.profile] += 1
        boundaries[(event.end_date or event.date).toordinal() + 1][event.profile] -= 1
    counts = defaultdict(int)
    upcoming_canon = None
    for ordinal, changes in sorted(boundaries.items()):
        for event_profile, change in changes.items():
            counts[event_profile] += change
        if sum(counts.values()) >= 3:
            upcoming_canon = {
                'date': date.fromordinal(ordinal), 'count': sum(counts.values()),
                'profiles': sorted(key for key, count in counts.items() if count),
            }
            break
    if profile == 'holidays':
        visible = visible.none()
        all_visible = all_visible.none()
    elif profile != 'all':
        visible = visible.filter(profile=profile)
    events = list(visible.filter(
        Q(date=selected_date) | Q(date__lte=selected_date, end_date__gte=selected_date)
    ).order_by('id') if selected_date else visible.filter(
        Q(date__gte=today) | Q(end_date__gte=today)
    ).order_by('date', 'id'))
    month_start = displayed_month.replace(day=1)
    month_end = displayed_month.replace(day=calendar.monthrange(displayed_month.year, displayed_month.month)[1])
    month_events = all_visible.filter(date__lte=month_end).filter(
        Q(date__gte=month_start) | Q(end_date__gte=month_start)
    )
    can_edit = can_edit_calendar(request.user, active_calendar) 
    by_date = defaultdict(list)
    for event in month_events:
        start = max(event.date, month_start)
        end = min(event.end_date or event.date, month_end)
        for offset in range((end - start).days + 1):
            by_date[start + timedelta(days=offset)].append(event)
    holidays_by_date = defaultdict(list)
    agenda_holidays = []
    if show_holidays:
        month_start = displayed_month.replace(day=1)
        month_end = displayed_month.replace(
            day=calendar.monthrange(displayed_month.year, displayed_month.month)[1]
        )
        for holiday in us_holidays(month_start, month_end):
            holidays_by_date[holiday.date].append(holiday.title)
        if selected_date:
            agenda_holidays = us_holidays(selected_date, selected_date)
        else:
            agenda_holidays = us_holidays(today, today + timedelta(days=365))

    agenda = sorted(
        [(max(event.date, today), {'event': event}) for event in events]
        + [(holiday.date, {'holiday': holiday}) for holiday in agenda_holidays],
        key=lambda item: item[0],
    )
    weeks = []
    for week in calendar.Calendar(firstweekday=6).monthdayscalendar(displayed_month.year, displayed_month.month):
        cells = []
        for day in week:
            cell_date = date(displayed_month.year, displayed_month.month, day) if day else None
            day_events = by_date[cell_date] if day else []
            if len(day_events) < 3 and profile != 'all':
                day_events = [event for event in day_events if event.profile == profile]
            cells.append({
                'date': cell_date, 'is_today': cell_date == today, 'selected': cell_date == selected_date and bool(day),
                'number': day, 'events': day_events, 'count': len(day_events),
                'markers': day_events[:2],
                'profiles': sorted({event.profile for event in day_events}),
                'holidays': holidays_by_date[cell_date],
                'summary': '; '.join(f'{event.get_profile_display()}: {event.title}' for event in day_events),
            })
        weeks.append(cells)
    return render(request, 'calendar.html', {
        'events': events,
        'agenda_size': len(agenda),
        'day_agenda': [entry for _, entry in agenda],
        'today_agenda': [entry for day, entry in agenda if day == today],
        'upcoming_agenda': [entry for day, entry in agenda if day > today],
        'show_holidays': show_holidays,
        'editable_event_ids': [] if is_shared_events else [event.id for event in events if can_edit_calendar(request.user, event.calendar)],
        'today': today, 'weeks': weeks, 'active_profile': profile,
        'selected_date': selected_date, 'displayed_month': displayed_month,
        'previous_month': previous_month, 'next_month': next_month,
        'upcoming_canon': upcoming_canon,
        'profile_label': dict([*Event.Profile.choices, ('holidays', 'Holidays')]).get(profile, 'All'),
        'profiles': [*Event.Profile.choices, ('holidays', 'Holidays'), ('all', 'ALL')],
        'today_events': [event for event in events if event.date <= today <= (event.end_date or event.date)],
        'upcoming_events': [event for event in events if event.date > today],
        'active_calendar': active_calendar,
        'available_calendars': available_calendars,
        'can_edit_calendar': can_edit_calendar(request.user, active_calendar),
        'is_calendar_owner': not is_shared_events and active_calendar.owner == request.user,
        'pending_calendar_shares': CalendarShare.objects.filter(viewer=request.user, status=CalendarShare.PENDING),
        'incoming_calendar_shares': calendar_shares,
        'is_shared_events': is_shared_events,
        'active_calendar_id': 'shared' if is_shared_events else active_calendar.id,
        'owned_calendar_count': Calendar.objects.filter(owner=request.user).count(),
    })


@login_required(login_url='/accounts/login/')
def add_event_view(request):
    active_calendar = get_object_or_404(accessible_calendars(request.user), id=request.GET.get('calendar_id'))

    if not can_edit_calendar(request.user, active_calendar):
        return redirect('calendar')
    profile = selected_profile(request)
    fixed_profile = profile if profile != 'all' else None
    form = EventForm(request.POST if request.method == 'POST' else None,
                     initial={'profile': fixed_profile or ''}, fixed_profile=fixed_profile)
    if request.method == 'POST' and form.is_valid():
        event = form.save(commit=False)
        event.user = request.user
        event.calendar = active_calendar
        event.save()
        return redirect(reverse('calendar') + '?' + urlencode({'profile': profile, 'calendar_id': active_calendar.id})
        )
    return render(request, 'add_event.html', {
        'form': form, 'active_profile': profile,
        'profile_label': dict(Event.Profile.choices).get(profile, 'All'),
        'active_calendar': active_calendar,
    })


@login_required(login_url='/accounts/login/')
def edit_event_view(request, event_id):
    event = get_object_or_404(Event, id=event_id)
    active_calendar = event.calendar
    if not can_edit_calendar(request.user, active_calendar):
        return redirect('calendar')
    profile = selected_profile(request)
    form = EventForm(request.POST if request.method == 'POST' else None, instance=event)
    if request.method == 'POST' and form.is_valid():
        form.save()
        return redirect(reverse('calendar') + '?' + urlencode({'profile': profile, 'calendar_id': active_calendar.id}))
    return render(request, 'add_event.html', {
        'form': form, 'editing': True, 'active_profile': profile,
        'active_calendar': active_calendar,
    })


@login_required(login_url='/accounts/login/')
def share_event_view(request, event_id):
    event = get_object_or_404(Event, id=event_id, user=request.user)
    active_calendar = event.calendar
    if not can_edit_calendar(request.user, active_calendar):
        return redirect('calendar')
    profile = selected_profile(request)
    if request.method == 'POST':
        form = EventShareForm(request.POST)
        if form.is_valid():
            viewer = form.cleaned_data['username']
            if viewer == request.user:
                form.add_error('username', 'You cannot share an event with yourself.')
            else:
                event.shared_with.add(viewer)
                send_calendar_share_email(
                    request, viewer, request.user, is_event=True, event=event
                )
                return redirect(reverse('share_event', args=[event.id]) + '?' + urlencode({'profile': profile, 'calendar_id': active_calendar.id}))
    else:
        form = EventShareForm()
    return render(request, 'share_event.html', {
        'event': event,
        'form': form,
        'shared_users': event.shared_with.all(),
        'active_profile': profile,
        'active_calendar': active_calendar,
    })


@login_required(login_url='/accounts/login/')
@require_POST
def unshare_event_view(request, event_id, user_id):
    event = get_object_or_404(Event, id=event_id, user=request.user)
    active_calendar = event.calendar
    if not can_edit_calendar(request.user, active_calendar):
        return redirect('calendar')
    profile = selected_profile(request)
    event.shared_with.remove(user_id)
    return redirect(reverse('share_event', args=[event.id]) + '?' + urlencode({'profile': profile, 'calendar_id': active_calendar.id}))


@login_required(login_url='/accounts/login/')
def share_calendar_view(request):
    active_calendar = get_object_or_404(Calendar, id = request.GET.get('calendar_id'), owner=request.user)
    
    if request.method == 'POST':
        form = CalendarShareForm(request.POST)
        if form.is_valid():
            viewer = form.cleaned_data['username']
            if viewer == request.user:
                form.add_error('username', 'You cannot share your calendar with yourself.')
            else:
                existing_share = CalendarShare.objects.filter(calendar=active_calendar, viewer=viewer).first()
                pending_calendar_shares = CalendarShare.objects.filter(viewer=request.user, status=CalendarShare.PENDING)
                if existing_share:
                    existing_share.permission = form.cleaned_data['permission']
                    if existing_share.status == CalendarShare.DECLINED:
                        existing_share.status = CalendarShare.PENDING
                    existing_share.save()
                else:
                    CalendarShare.objects.create(
                        calendar=active_calendar,
                        viewer=viewer,
                        permission=form.cleaned_data['permission'],
                    )
                send_calendar_share_email(request, viewer, request.user, calendar=active_calendar)
                return redirect(reverse('share_calendar') + '?' + urlencode({'calendar_id': active_calendar.id}))
    else:
        form = CalendarShareForm()
    return render(request, 'share_calendar.html', {
        'form': form,
        'shares': CalendarShare.objects.filter(calendar=active_calendar),
        'active_calendar': active_calendar,
    })


@login_required(login_url='/accounts/login/')
@require_POST
def unshare_calendar_view(request, share_id):
    share = get_object_or_404(CalendarShare, id=share_id, calendar__owner=request.user)
    calendar_id = share.calendar.id
    share.delete()
    return redirect(reverse('share_calendar') + '?' + urlencode({'calendar_id': calendar_id}))

@login_required(login_url='/accounts/login/')
@require_POST
def delete_event_view(request, event_id):
    event = get_object_or_404(Event, id=event_id)
    active_calendar = event.calendar
    if not can_edit_calendar(request.user, active_calendar):
        return redirect('calendar')
    event.delete()
    return redirect(reverse('calendar') + '?' + urlencode({'profile': selected_profile(request), 'calendar_id': active_calendar.id}))

@login_required(login_url='/accounts/login/')
def create_calendar_view(request):
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        if name and len(name) <= 100:
            new_calendar = Calendar.objects.create(owner=request.user, name=name)
            return redirect(reverse('calendar') + '?' + urlencode({'profile': selected_profile(request), 'calendar_id': new_calendar.id}))
    return render(request, 'create_calendar.html', {'active_calendar': None})

@login_required(login_url='/accounts/login/')
def rename_calendar_view(request, calendar_id):
    calendar = get_object_or_404(Calendar, id=calendar_id, owner=request.user)
    if request.method == 'POST':
        new_name = request.POST.get('name', '').strip()
        if new_name and len(new_name) <= 100:
            calendar.name = new_name
            calendar.save()
            return redirect(reverse('calendar') + '?' + urlencode({'profile': selected_profile(request), 'calendar_id': calendar.id}))
    return render(request, 'rename_calendar.html', {'active_calendar': calendar})

@login_required(login_url='/accounts/login/')
@require_POST
def delete_calendar_view(request, calendar_id):
    calendar = get_object_or_404(Calendar, id=calendar_id, owner=request.user)
    if Calendar.objects.filter(owner=request.user).count() > 1:
        calendar.delete()
    return redirect(reverse('calendar') + '?' + urlencode({'profile': selected_profile(request)}))

@login_required(login_url='/accounts/login/')
@require_POST
def accept_calendar_share_view(request, share_id):
    share = get_object_or_404(CalendarShare, id=share_id, viewer=request.user, status=CalendarShare.PENDING)
    share.status = CalendarShare.ACCEPTED
    share.save()
    return redirect(reverse('calendar') + '?' + urlencode({'profile': selected_profile(request), 'calendar_id': share.calendar.id}))

@login_required(login_url='/accounts/login/')
@require_POST
def decline_calendar_share_view(request, share_id):
    share = get_object_or_404(CalendarShare, id=share_id, viewer=request.user, status=CalendarShare.PENDING)
    share.status = CalendarShare.DECLINED
    share.save()
    return redirect(reverse('calendar') + '?' + urlencode({'profile': selected_profile(request)}))
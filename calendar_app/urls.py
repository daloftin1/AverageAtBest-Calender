from django.urls import path

from .views import (
    add_event_view, calendar_view, edit_event_view, share_calendar_view,
    share_event_view, unshare_calendar_view, unshare_event_view, delete_event_view,
    create_calendar_view, accept_calendar_share_view, decline_calendar_share_view,
    rename_calendar_view, delete_calendar_view,
)

urlpatterns = [
    path('', calendar_view, name='calendar'),
    path('add/', add_event_view, name='add_event'),
    path('events/<int:event_id>/edit/', edit_event_view, name='edit_event'),
    path('events/<int:event_id>/share/', share_event_view, name='share_event'),
    path('events/<int:event_id>/unshare/<int:user_id>/', unshare_event_view, name='unshare_event'),
    path('calendar/share/', share_calendar_view, name='share_calendar'),
    path('calendar/unshare/<int:share_id>/', unshare_calendar_view, name='unshare_calendar'),
    path('events/<int:event_id>/delete/', delete_event_view, name='delete_event'),
    path('calendar/create/', create_calendar_view, name='create_calendar'),
    path('calendar/<int:share_id>/accept/', accept_calendar_share_view, name='accept_calendar_share'),
    path('calendar/<int:share_id>/decline/', decline_calendar_share_view, name='decline_calendar_share'),
    path('calendar/<int:calendar_id>/rename/', rename_calendar_view, name='rename_calendar'),
    path('calendar/<int:calendar_id>/delete/', delete_calendar_view, name='delete_calendar'),
]
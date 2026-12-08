from django.db import models
from django.core.exceptions import ValidationError
from django.contrib.auth.models import User


class Event(models.Model):
    class Profile(models.TextChoices):
        WORK = 'work', 'Work'
        SCHOOL = 'school', 'School'
        PERSONAL = 'personal', 'Personal'
    #added calendar field to link events to a specific calendar
    calendar = models.ForeignKey('Calendar', on_delete=models.CASCADE, related_name='events')
    profile = models.CharField(max_length=8, choices=Profile.choices, default=Profile.PERSONAL)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    shared_with = models.ManyToManyField(User, blank=True, related_name='shared_events')
    title = models.CharField(max_length=100)
    date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    time = models.TimeField(null=True, blank=True)
    description = models.TextField(blank=True)

    def clean(self):
        super().clean()
        if self.date and self.end_date and self.end_date < self.date:
            raise ValidationError({'end_date': 'End date cannot precede the start date.'})

    def __str__(self):
        return f"{self.title} ({self.date})"
    #added a calendar class to link events to a specific calendar and allow for sharing of calendars with other users
class Calendar(models.Model):
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='owned_calendars')
    created_at = models.DateTimeField(auto_now_add=True)
    name = models.CharField(max_length=100, default='My Calendar')

    def __str__(self):
        return f"{self.name}"

#added a status-_choices field to the CalendarShare model to allow for tracking of the status of shared calendars (pending, accepted, declined)
class CalendarShare(models.Model):
    READ = 'read'
    EDIT = 'edit'
    PERMISSION_CHOICES = [(READ, 'View only'), (EDIT, 'Can edit')]
    PENDING = 'pending'
    ACCEPTED = 'accepted'
    DECLINED = 'declined'
    STATUS_CHOICES = [(PENDING, 'Pending'),(ACCEPTED, 'Accepted'),(DECLINED, 'Declined')]

    calendar = models.ForeignKey(Calendar, on_delete=models.CASCADE, related_name='shares')
    viewer = models.ForeignKey(User, on_delete=models.CASCADE, related_name='calendars_shared_with_me')
    permission = models.CharField(max_length=4, choices=PERMISSION_CHOICES, default=READ)
    status = models.CharField(max_length=8, choices=STATUS_CHOICES, default=PENDING)

    class Meta:
        unique_together = ('calendar', 'viewer')

    def __str__(self):
        return f"{self.calendar.name} shared with {self.viewer.username}"
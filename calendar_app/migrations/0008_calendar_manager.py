from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def migrate_existing_calendars(apps, schema_editor):
    User = apps.get_model('auth', 'User')
    Calendar = apps.get_model('calendar_app', 'Calendar')
    Event = apps.get_model('calendar_app', 'Event')
    CalendarShare = apps.get_model('calendar_app', 'CalendarShare')

    db_alias = schema_editor.connection.alias

    # Create a default calendar for every existing user
    for user in User.objects.using(db_alias).all():
        calendar = Calendar.objects.using(db_alias).create(owner_id=user.id,name='My Calendar',)

        
        Event.objects.using(db_alias).filter(user_id=user.id).update(calendar_id=calendar.id)

        
        CalendarShare.objects.using(db_alias).filter(
            owner_id=user.id).update(
            calendar_id=calendar.id,status='pending')


class Migration(migrations.Migration):

    dependencies = [('calendar_app', '0007_merge_20261109_1947'),migrations.swappable_dependency(settings.AUTH_USER_MODEL),]

    operations = [
        # Create the Calendar model
        migrations.CreateModel(
            name='Calendar',
            fields=[('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID',
                )),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('name', models.CharField(
                    max_length=100,
                    default='My Calendar',
                )),
                ('owner', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='owned_calendars',
                    to=settings.AUTH_USER_MODEL,)),],),

        # Temporarily allow events without a calendar
        migrations.AddField(
            model_name='event',
            name='calendar',
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name='events',
                to='calendar_app.calendar',),),

        # Temporarily allow calendar shares without a calendar
        migrations.AddField(
            model_name='calendarshare',
            name='calendar',
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name='shares',
                to='calendar_app.calendar',),),

        # Add invitation statuses
        migrations.AddField(
            model_name='calendarshare',
            name='status',
            field=models.CharField(
                choices=[
                    ('pending', 'Pending'),
                    ('accepted', 'Accepted'),
                    ('declined', 'Declined'),],
                default='pending',
                max_length=8,),),

        # Transfer existing events and shares
        migrations.RunPython(migrate_existing_calendars),

        # Remove the old uniqueness constraint
        migrations.AlterUniqueTogether(
            name='calendarshare',
            unique_together=set(),),

        
        migrations.RemoveField(
            model_name='calendarshare',
            name='owner',),

        # Require every event to belong to a calendar
        migrations.AlterField(
            model_name='event',
            name='calendar',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name='events',
                to='calendar_app.calendar',),),

        
        migrations.AlterField(
            model_name='calendarshare',
            name='calendar',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name='shares',
                to='calendar_app.calendar',),),

        # Re-add the uniqueness constraint/ no duplicates allowed for calendar and viewer combination
        migrations.AlterUniqueTogether(
            name='calendarshare',
            unique_together={('calendar', 'viewer')},),
        migrations.AlterField(
            model_name='event',
            name= 'id',
            field=models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID'),),
        migrations.AlterField(
            model_name='calendarshare',
            name='id',  
            field=models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID'),),]

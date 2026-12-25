from datetime import time

from django.db import migrations


def normalize_period_times(apps, schema_editor):
    SchoolTimetable = apps.get_model("schools", "SchoolTimetable")
    database = schema_editor.connection.alias
    for lesson in SchoolTimetable.objects.using(database).only(
        "id", "period_number", "start_time"
    ).iterator():
        if lesson.start_time is None:
            period_number = lesson.period_number
        else:
            start_minutes = lesson.start_time.hour * 60 + lesson.start_time.minute
            period_number = min(7, max(1, (max(0, start_minutes - 450) // 60) + 1))

        period_start = 450 + (period_number - 1) * 60
        period_end = period_start + 60
        SchoolTimetable.objects.using(database).filter(pk=lesson.pk).update(
            period_number=period_number,
            start_time=time(period_start // 60, period_start % 60),
            end_time=time(period_end // 60, period_end % 60),
        )


class Migration(migrations.Migration):

    dependencies = [
        (
            "schools",
            "0005_remove_schooltimetable_school_timetable_dates_both_set_or_null_and_more",
        ),
    ]

    operations = [
        migrations.RunPython(normalize_period_times, migrations.RunPython.noop),
    ]

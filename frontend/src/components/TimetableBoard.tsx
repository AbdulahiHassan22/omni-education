import { useMemo } from "react";

import { labelForLookup } from "../data/recordOptions";
import { RecordItem } from "../types";

type TimetableBoardProps = {
  records: RecordItem[];
  lookups: Record<string, RecordItem[]>;
};

const weekDays = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];

export default function TimetableBoard({
  records,
  lookups,
}: TimetableBoardProps) {
  const periods = useMemo(
    () => [...(lookups["timetable-periods"] ?? [])].sort(
      (a, b) => Number(a.period_index) - Number(b.period_index),
    ),
    [lookups],
  );

  return (
    <section className="timetable-board" aria-label="Weekly timetable">
      <div className="table-wrap timetable-grid-wrap">
        <table className="timetable-grid">
          <thead>
            <tr>
              <th>Day</th>
              {periods.map((period) => (
                <th key={period.id}>
                  <strong>{labelForLookup("timetable-periods", period, lookups)}</strong>
                  <small className="timetable-period-time">
                    {String(period.start_time).slice(0, 5)}
                    {"–"}
                    {String(period.end_time).slice(0, 5)}
                  </small>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {weekDays.map((day, dayIndex) => (
              <tr key={day}>
                <th scope="row">{day}</th>
                {periods.map((period) => {
                  const lessons = records.filter((record) =>
                    Number(record.day_of_week) === dayIndex
                    && String(record.school_period) === String(period.id),
                  );
                  return (
                    <td key={period.id}>
                      {lessons.map((lesson) => {
                        const classSection = lookups["class-sections"]?.find(
                          (item) => String(item.id) === String(lesson.class_section),
                        );
                        const subject = lookups.subjects?.find(
                          (item) => String(item.id) === String(lesson.subject),
                        );
                        return (
                          <div className="timetable-lesson" key={lesson.id}>
                            <strong>
                              {classSection
                                ? labelForLookup("class-sections", classSection, lookups)
                                : "Class"}
                            </strong>
                            <span>
                              {subject ? labelForLookup("subjects", subject, lookups) : "Subject"}
                            </span>
                          </div>
                        );
                      })}
                      {!lessons.length && <span className="timetable-empty">—</span>}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!records.length && (
        <p className="muted timetable-empty-note">
          No lessons are scheduled in the configured periods.
        </p>
      )}
    </section>
  );
}

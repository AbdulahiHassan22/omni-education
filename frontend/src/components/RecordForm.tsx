import { FormEvent, useEffect, useState } from "react";

import { InstitutionMode, RecordItem } from "../types";
import { labelForLookup, relationLookups } from "../data/recordOptions";

type Field = [name: string, label: string, type?: string, required?: boolean];

type RecordFormProps = {
  section: string;
  mode: InstitutionMode;
  roleCodes: string[];
  studentRecordId: number | null;
  editingRecord: RecordItem | null;
  lookups: Record<string, RecordItem[]>;
  lookupLoading: boolean;
  resetKey: number;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
  onCancelEdit: () => void;
};

const createRoles: Record<string, string[]> = {
  accounts: ["institution_admin", "principal"],
  admissions: ["institution_admin", "principal", "guardian"],
  students: ["institution_admin", "principal"],
  periods: ["institution_admin"],
  "fee-plans": ["institution_admin", "finance_officer"],
  invoices: ["institution_admin", "finance_officer"],
  payments: ["institution_admin", "finance_officer"],
  "grade-levels": ["institution_admin", "principal"],
  "class-sections": ["institution_admin", "principal"],
  "class-placements": ["institution_admin", "principal"],
  subjects: ["institution_admin", "principal"],
  assignments: ["institution_admin", "principal"],
  "timetable-periods": ["institution_admin", "principal"],
  timetable: ["institution_admin", "principal"],
  attendance: ["institution_admin", "principal", "class_teacher", "subject_teacher"],
  assessments: ["institution_admin", "principal", "subject_teacher"],
  marks: ["institution_admin", "principal", "subject_teacher"],
  "term-results": ["institution_admin", "principal"],
  "promotion-decisions": ["institution_admin", "principal"],
  faculties: ["institution_admin", "dean"],
  departments: ["institution_admin", "dean", "dept_head"],
  programs: ["institution_admin", "dean", "dept_head"],
  curricula: ["institution_admin", "dean", "dept_head"],
  courses: ["institution_admin", "dean", "dept_head"],
  prerequisites: ["institution_admin", "dean", "dept_head"],
  semesters: ["institution_admin", "dept_head", "adviser"],
  offerings: ["institution_admin", "dept_head"],
  registrations: ["institution_admin", "adviser", "uni_student"],
  grades: ["institution_admin", "dept_head", "lecturer"],
  "grade-approvals": ["institution_admin", "dean", "dept_head"],
  "graduation-clearances": ["institution_admin", "dean", "adviser"],
};

const updateRoles: Record<string, string[]> = {
  accounts: ["institution_admin", "principal"],
  admissions: ["institution_admin", "principal"],
  students: ["institution_admin", "principal"],
  periods: ["institution_admin"],
  "fee-plans": ["institution_admin", "finance_officer"],
  invoices: ["institution_admin", "finance_officer"],
  "grade-levels": ["institution_admin", "principal"],
  "class-sections": ["institution_admin", "principal"],
  "class-placements": ["institution_admin", "principal"],
  subjects: ["institution_admin", "principal"],
  assignments: ["institution_admin", "principal"],
  "timetable-periods": ["institution_admin", "principal"],
  timetable: ["institution_admin", "principal"],
  attendance: ["institution_admin", "principal", "class_teacher", "subject_teacher"],
  assessments: ["institution_admin", "principal", "subject_teacher"],
  marks: ["institution_admin", "principal", "subject_teacher"],
  "term-results": ["institution_admin", "principal", "class_teacher"],
  "promotion-decisions": ["institution_admin", "principal"],
  faculties: ["institution_admin"],
  departments: ["institution_admin", "dean", "dept_head"],
  programs: ["institution_admin", "dean", "dept_head"],
  curricula: ["institution_admin", "dean", "dept_head"],
  courses: ["institution_admin", "dean", "dept_head"],
  prerequisites: ["institution_admin", "dean", "dept_head"],
  semesters: ["institution_admin", "dept_head", "adviser"],
  offerings: ["institution_admin", "dept_head"],
  grades: ["institution_admin", "dept_head", "lecturer"],
  "grade-approvals": ["institution_admin", "dean", "dept_head"],
  "graduation-clearances": ["institution_admin", "dean", "adviser"],
};

const deleteRoles: Record<string, string[]> = {
  accounts: ["institution_admin", "principal"],
  admissions: ["institution_admin", "principal"],
  students: ["institution_admin", "principal"],
  periods: ["institution_admin"],
  courses: ["institution_admin", "dean", "dept_head"],
  "fee-plans": ["institution_admin", "finance_officer"],
  invoices: ["institution_admin", "finance_officer"],
  "grade-levels": ["institution_admin", "principal"],
  "class-sections": ["institution_admin", "principal"],
  "class-placements": ["institution_admin", "principal"],
  subjects: ["institution_admin", "principal"],
  assignments: ["institution_admin", "principal"],
  "timetable-periods": ["institution_admin", "principal"],
  timetable: ["institution_admin", "principal"],
  attendance: ["institution_admin", "principal"],
  assessments: ["institution_admin", "principal"],
  marks: ["institution_admin", "principal"],
  "term-results": ["institution_admin", "principal"],
  "promotion-decisions": ["institution_admin", "principal"],
  faculties: ["institution_admin"],
  departments: ["institution_admin", "dean", "dept_head"],
  programs: ["institution_admin", "dean", "dept_head"],
  curricula: ["institution_admin", "dean", "dept_head"],
  prerequisites: ["institution_admin", "dean", "dept_head"],
  semesters: ["institution_admin", "dept_head", "adviser"],
  offerings: ["institution_admin", "dept_head"],
  grades: ["institution_admin", "dept_head", "lecturer"],
  "grade-approvals": ["institution_admin", "dean", "dept_head"],
  "graduation-clearances": ["institution_admin", "dean", "adviser"],
};

const commonFields: Record<string, Field[]> = {
  accounts: [
    ["username", "Username"],
    ["first_name", "First name"],
    ["last_name", "Last name"],
    ["email", "Email", "email"],
    ["role", "Account role", "select"],
    ["password", "Password", "password", false],
    ["phone", "Phone", "tel", false],
    ["employee_id", "Employee ID (auto-generated if blank)", "text", false],
    ["job_title", "Job title", "text", false],
    ["existing_student_id", "Existing admitted pupil", "select", false],
    ["level", "Grade or program", "text", false],
    ["linked_student_id", "Link a child (optional)", "select", false],
    ["is_active", "Active account", "boolean", false],
  ],
  admissions: [
    ["applicant_name", "Applicant name"],
    ["email", "Applicant email", "email"],
    ["requested_level", "Grade or program", "select"],
  ],
  students: [
    ["full_name", "Full name"],
    ["email", "Student email", "email", false],
    ["level", "Grade or program", "select", false],
  ],
  periods: [
    ["name", "Academic period name"],
    ["academic_year", "Academic year"],
    ["starts_on", "Start date", "date"],
    ["ends_on", "End date", "date"],
    ["is_current", "Current academic period", "boolean"],
  ],
  "fee-plans": [
    ["name", "Fee plan name"],
    ["target_level_or_program", "Grade or program", "select", false],
    ["academic_period", "Academic period", "select", false],
    ["amount", "Amount", "number"],
  ],
  invoices: [
    ["student", "Student"],
    ["description", "Invoice description"],
    ["amount", "Amount", "number"],
    ["fee_plan", "Fee plan", "select", false],
    ["academic_period", "Academic period", "select", false],
  ],
  payments: [
    ["invoice", "Invoice"],
    ["amount", "Payment amount", "number"],
    ["reference", "Payment reference", "text", false],
  ],
};

const schoolAdmissionFields: Field[] = [
  ["first_name", "Pupil first name"],
  ["middle_name", "Pupil middle name", "text", false],
  ["last_name", "Pupil last name"],
  ["date_of_birth", "Date of birth", "date", false],
  ["gender", "Gender", "select", false],
  ["applicant_phone", "Pupil phone", "tel", false],
  ["email", "Pupil email", "email", false],
  ["father_name", "Father / parent name", "text", false],
  ["father_phone", "Father / parent phone", "tel", false],
  ["mother_name", "Mother / parent name", "text", false],
  ["mother_phone", "Mother / parent phone", "tel", false],
  ["admission_type", "Admission type", "select"],
  ["profile_picture", "Pupil profile picture", "file", false],
  ["transfer_letter", "Transfer letter", "file", false],
];

const universityAdmissionFields: Field[] = [
  ["first_name", "Student first name"],
  ["middle_name", "Student middle name"],
  ["last_name", "Student last name"],
  ["mother_name", "Mother's name"],
  ["applicant_phone", "Student phone", "tel"],
  ["email", "Student email", "email"],
  ["admission_photo", "Student photo", "file"],
  ["high_school_certificate", "High school certificate", "file"],
  ["high_school_transcript", "High school transcript", "file"],
  ["requested_level", "Requested program", "select"],
];

const schoolFields: Record<string, Field[]> = {
  "grade-levels": [
    ["name", "Grade name"],
    ["sequence_order", "Order in school", "number"],
    ["is_final_grade", "Final grade", "boolean"],
  ],
  "class-sections": [
    ["grade_level", "Grade level", "select"],
    ["academic_year", "Academic year", "select"],
    ["name", "Section name (optional)", "text", false],
    ["homeroom_teacher", "Class teacher", "select", false],
    ["capacity", "Pupil capacity", "number"],
  ],
  "class-placements": [
    ["class_section", "Class section"],
    ["academic_year", "Academic year", "auto"],
    ["pupil", "Pupil"],
    ["started_on", "Placement start date", "date", false],
  ],
  subjects: [
    ["code", "Subject code"],
    ["name", "Subject name"],
  ],
  "timetable-periods": [
    ["name", "Period name"],
    ["period_index", "Period index", "number"],
    ["start_time", "Start time", "time"],
    ["end_time", "End time", "time"],
  ],
  assignments: [
    ["class_section", "Class section", "select"],
    ["subject", "Subject", "select"],
    ["teacher", "Teacher", "select"],
  ],
  timetable: [
    ["class_section", "Class section", "select"],
    ["day_of_week", "Day of week", "select"],
    ["school_period", "Period", "select"],
    ["subject", "Subject", "select"],
    ["teacher", "Teacher", "select"],
  ],
  attendance: [
    ["class_section", "Class section", "select"],
    ["pupil", "Pupil", "select"],
    ["academic_period", "Academic period", "select", false],
    ["date", "Attendance date", "date"],
    ["status", "Attendance status", "select"],
    ["subject", "Subject (for lesson attendance)", "select", false],
    ["reason", "Absence reason", "text", false],
  ],
  assessments: [
    ["class_section", "Class section", "select"],
    ["subject", "Subject", "select"],
    ["academic_period", "Academic period", "select"],
    ["title", "Assessment title"],
    ["category", "Category", "select"],
    ["max_score", "Maximum score", "number"],
    ["weight_percent", "Weight percent", "number"],
  ],
  marks: [
    ["assessment", "Assessment", "select"],
    ["pupil", "Pupil", "select"],
    ["score", "Score", "number"],
    ["remarks", "Teacher remarks", "text", false],
  ],
  "term-results": [
    ["class_section", "Class section", "select"],
    ["pupil", "Pupil", "select"],
    ["academic_period", "Academic period", "select"],
    ["homeroom_remarks", "Homeroom remarks", "text", false],
  ],
  "promotion-decisions": [
    ["pupil", "Pupil", "select"],
    ["academic_year", "Academic year", "select"],
    ["from_grade", "Current grade", "select"],
    ["to_grade", "Next grade", "select", false],
    ["decision", "Decision", "select"],
  ],
};

const universityFields: Record<string, Field[]> = {
  faculties: [
    ["code", "Faculty code"],
    ["name", "Faculty name"],
    ["dean", "Dean", "select", false],
  ],
  departments: [
    ["faculty", "Faculty", "select"],
    ["code", "Department code"],
    ["name", "Department name"],
    ["head", "Department head", "select", false],
  ],
  programs: [
    ["department", "Department", "select"],
    ["code", "Program code"],
    ["name", "Program name"],
    ["degree_type", "Degree type"],
    ["total_required_credits", "Required credits", "number"],
  ],
  curricula: [
    ["program", "Program", "select"],
    ["version_year", "Version year", "number"],
    ["is_active", "Active curriculum", "boolean"],
  ],
  courses: [
    ["department", "Department", "select"],
    ["code", "Course code"],
    ["title", "Course title"],
    ["credit_hours", "Credit hours", "number"],
  ],
  prerequisites: [
    ["course", "Course", "select"],
    ["prerequisite_course", "Prerequisite course", "select"],
    ["min_grade_point", "Minimum grade point", "number"],
  ],
  semesters: [
    ["academic_period", "Academic period", "select"],
    ["registration_open", "Registration opens", "datetime-local"],
    ["add_drop_deadline", "Add/drop deadline", "datetime-local"],
    ["min_credits", "Minimum credits", "number"],
    ["max_credits", "Maximum credits", "number"],
  ],
  offerings: [
    ["semester", "Semester", "select"],
    ["course", "Course", "select"],
    ["section_code", "Section code"],
    ["lecturer", "Lecturer", "select", false],
    ["capacity", "Seat capacity", "number"],
    ["day_of_week", "Day of week (0–6)", "number", false],
    ["start_time", "Start time", "time", false],
    ["end_time", "End time", "time", false],
    ["room", "Room", "text", false],
  ],
  registrations: [
    ["student", "Student", "select"],
    ["course_offering", "Course section", "select"],
    ["semester", "Semester (from course section)", "auto"],
  ],
  assessments: [
    ["course_offering", "Course section", "select"],
    ["title", "Assessment title"],
    ["max_score", "Maximum score", "number"],
    ["weight_percent", "Weight percent", "number"],
  ],
  grades: [
    ["registration", "Student course registration", "select"],
  ],
  "grade-approvals": [
    ["course_offering", "Course section", "select"],
    ["comments", "Review comments", "text", false],
  ],
  "graduation-clearances": [
    ["student", "Student", "select"],
    ["program", "Program", "select"],
    ["notes", "Clearance notes", "text", false],
  ],
};

const selectOptions: Record<string, Array<[string, string]>> = {
  role: [],
  day_of_week: [
    ["0", "Monday"],
    ["1", "Tuesday"],
    ["2", "Wednesday"],
    ["3", "Thursday"],
    ["4", "Friday"],
    ["5", "Saturday"],
    ["6", "Sunday"],
  ],
  status: [
    ["active", "Active"],
    ["completed", "Completed"],
    ["transferred", "Transferred"],
  ],
  admission_type: [
    ["new", "New pupil (first school)"],
    ["transfer", "Transfer pupil"],
  ],
  gender: [
    ["female", "Female"],
    ["male", "Male"],
    ["other", "Other"],
    ["unspecified", "Prefer not to say"],
  ],
  category: [
    ["homework", "Homework"],
    ["quiz", "Quiz"],
    ["exam", "Exam"],
  ],
  decision: [
    ["promoted", "Promoted"],
    ["repeated", "Repeated"],
    ["graduated", "Graduated"],
    ["transferred", "Transferred"],
  ],
};

export function canCreateRecord(section: string, roleCodes: string[]) {
  return Boolean(createRoles[section]?.some((role) => roleCodes.includes(role)));
}

export function canUpdateRecord(section: string, roleCodes: string[]) {
  return Boolean(updateRoles[section]?.some((role) => roleCodes.includes(role)));
}

export function canDeleteRecord(section: string, roleCodes: string[]) {
  return Boolean(deleteRoles[section]?.some((role) => roleCodes.includes(role)));
}

function relatedRecord(
  records: RecordItem[] | undefined,
  id: unknown,
): RecordItem | undefined {
  return records?.find((record) => String(record.id) === String(id));
}

export default function RecordForm({
  section,
  mode,
  roleCodes,
  studentRecordId,
  editingRecord,
  lookups,
  lookupLoading,
  resetKey,
  onSubmit,
  onCancelEdit,
}: RecordFormProps) {
  const [selectedValues, setSelectedValues] = useState<Record<string, string>>({});
  const fields = section === "admissions"
    ? mode === "school" ? schoolAdmissionFields : universityAdmissionFields
    : commonFields[section]
      ?? (mode === "school" ? schoolFields[section] : universityFields[section]);
  const canCreate = canCreateRecord(section, roleCodes);
  const canEdit = canUpdateRecord(section, roleCodes);
  const classSection = relatedRecord(lookups["class-sections"], selectedValues.class_section);
  const selectedRegistration = relatedRecord(lookups.registrations, selectedValues.registration);
  const selectedOffering = relatedRecord(
    lookups.offerings,
    selectedValues.course_offering ?? selectedRegistration?.course_offering,
  );
  const studentRoles = ["pupil", "uni_student"];
  const staffRoles = [
    "principal",
    "teacher",
    "class_teacher",
    "subject_teacher",
    "finance_officer",
    "dean",
    "dept_head",
    "lecturer",
    "adviser",
  ];
  const selectedAccountRole = selectedValues.role ?? "";

  useEffect(() => {
    if (!editingRecord || !fields) {
      setSelectedValues({});
      return;
    }
    const values = Object.fromEntries(
      fields
        .filter(([name]) => editingRecord[name] !== null && editingRecord[name] !== undefined)
        .map(([name]) => [name, String(editingRecord[name])]),
    );
    setSelectedValues(values);
  }, [section, resetKey, editingRecord, fields]);

  if (!fields || (!canCreate && !(editingRecord && canEdit))) return null;

  const fieldsToRender = editingRecord
    && section === "term-results"
    && roleCodes.includes("class_teacher")
    && !roleCodes.some((role) => ["institution_admin", "principal"].includes(role))
    ? [["homeroom_remarks", "Homeroom remarks", "text", false] as Field]
    : fields;
  const admissionType = selectedValues.admission_type
    ?? String(editingRecord?.admission_type ?? "");

  const attendanceOptions: Array<[string, string]> = [
    ["present", "Present"],
    ["absent", "Absent"],
    ["late", "Late"],
    ["excused", "Excused"],
  ];
  const accountRoleOptions: Array<[string, string]> = mode === "school"
    ? [
      ["principal", "School principal"],
      ["teacher", "Teacher"],
      ["guardian", "Parent / guardian"],
      ["pupil", "Pupil"],
      ["finance_officer", "Finance officer"],
    ]
    : [
      ["dean", "Dean"],
      ["dept_head", "Department head"],
      ["lecturer", "Lecturer"],
      ["adviser", "Academic adviser"],
      ["uni_student", "University student"],
      ["finance_officer", "Finance officer"],
    ];
  const visibleAccountRoleOptions = roleCodes.includes("principal")
    ? accountRoleOptions.filter(([value]) => value !== "principal")
    : accountRoleOptions;

  function isVisibleAccountField(name: string) {
    if (section !== "accounts") return true;
    if (name === "is_active") return editingRecord !== null;
    if (["employee_id", "job_title"].includes(name)) {
      return staffRoles.includes(selectedAccountRole);
    }
    if (name === "existing_student_id") return studentRoles.includes(selectedAccountRole);
    if (name === "linked_student_id") return selectedAccountRole === "guardian";
    if (name === "level") return studentRoles.includes(selectedAccountRole);
    return true;
  }

  function lookupForField(name: string) {
    const relationLookup = relationLookups[section]?.[name];
    if (relationLookup) return { key: relationLookup, valueField: "id" };
    if (["requested_level", "level", "target_level_or_program"].includes(name)) {
      return {
        key: mode === "school" ? "grade-levels" : "programs",
        valueField: "name",
      };
    }
    return undefined;
  }

  function optionsFor(field: string, lookup: string) {
    let options = lookups[lookup] ?? [];
    if (field === "pupil" && section === "class-placements") {
      const year = String(classSection?.academic_year ?? "");
      const alreadyPlaced = new Set(
        (lookups["class-placements"] ?? [])
          .filter((placement) => String(placement.academic_year) === year)
          .map((placement) => String(placement.pupil)),
      );
      options = year ? options.filter((pupil) => !alreadyPlaced.has(String(pupil.id))) : [];
    } else if (
      field === "pupil"
      && ["attendance", "term-results"].includes(section)
    ) {
      const placedPupils = new Set(
        (lookups["class-placements"] ?? [])
          .filter((placement) =>
            placement.status === "active"
            && String(placement.class_section) === String(selectedValues.class_section),
          )
          .map((placement) => String(placement.pupil)),
      );
      options = selectedValues.class_section
        ? options.filter((pupil) => placedPupils.has(String(pupil.id)))
        : [];
    } else if (field === "pupil" && section === "marks") {
      const assessment = relatedRecord(lookups.assessments, selectedValues.assessment);
      const placedPupils = new Set(
        (lookups["class-placements"] ?? [])
          .filter((placement) =>
            placement.status === "active"
            && String(placement.class_section) === String(assessment?.class_section),
          )
          .map((placement) => String(placement.pupil)),
      );
      options = assessment
        ? options.filter((pupil) => placedPupils.has(String(pupil.id)))
        : [];
    } else if (
      field === "academic_period"
      && ["attendance", "assessments", "term-results"].includes(section)
    ) {
      const year = String(classSection?.academic_year ?? "");
      options = year
        ? options.filter((period) => String(period.academic_year) === year)
        : [];
    } else if (
      field === "subject"
      && ["attendance", "assessments"].includes(section)
    ) {
      const assignedSubjects = new Set(
        (lookups.assignments ?? [])
          .filter((assignment) => String(assignment.class_section) === String(selectedValues.class_section))
          .map((assignment) => String(assignment.subject)),
      );
      options = selectedValues.class_section
        ? options.filter((subject) => assignedSubjects.has(String(subject.id)))
        : [];
    } else if (field === "course_offering" && section === "registrations" && selectedValues.semester) {
      options = options.filter((offering) => String(offering.semester) === selectedValues.semester);
    }

    return [...options].sort((a, b) =>
      labelForLookup(lookup, a, lookups).localeCompare(labelForLookup(lookup, b, lookups)),
    );
  }

  const academicYears = [...new Set(
    (lookups.periods ?? [])
      .map((period) => String(period.academic_year ?? ""))
      .filter(Boolean),
  )].sort();
  const semesterId = selectedOffering?.semester ? String(selectedOffering.semester) : "";
  const semesterRecord = relatedRecord(lookups.semesters, semesterId);
  const gradeAssessments = selectedRegistration
    ? (lookups.assessments ?? []).filter(
      (assessment) => String(assessment.course_offering) === String(selectedRegistration.course_offering),
    )
    : [];

  return (
    <form className="record-form" onSubmit={onSubmit}>
      <div className="form-heading">
        <div>
          <h3>{editingRecord ? "Update" : "Create"} {section.split("-").join(" ")}</h3>
          <p className={section === "accounts" ? "account-role-note" : "muted"}>
            {section === "accounts"
              ? editingRecord
                ? "Update account details, set a new password if needed, or deactivate access. Leave the password blank to keep it unchanged."
                : "Accounts belong to this institution. Set a password of at least 12 characters or leave it blank to generate one; generated passwords are shown once."
              : lookupLoading
                ? "Loading available records…"
                : section === "timetable"
                  ? "Choose a period; its start and end times are calculated automatically."
                : "Choose related records by name from the available lists."}
          </p>
        </div>
      </div>
      <div className="form-grid">
        {fieldsToRender.filter(([name]) =>
          !(section === "attendance" && name === "subject" && !roleCodes.includes("subject_teacher"))
          && !(section === "admissions" && mode === "school"
            && name === "transfer_letter" && admissionType !== "transfer")
          && isVisibleAccountField(name)
          && (!editingRecord || section !== "accounts" || [
            "username", "first_name", "last_name", "email", "phone", "password", "is_active",
          ].includes(name)),
        ).map(([name, label, type, required = true]) => {
          const fieldRequired = section === "attendance"
            && name === "subject"
            && roleCodes.includes("subject_teacher")
            && !roleCodes.includes("class_teacher")
            ? true
            : section === "admissions" && mode === "school"
              && name === "transfer_letter" && admissionType === "transfer"
              ? !editingRecord?.transfer_letter
              : section === "admissions" && mode === "university" && type === "file"
              ? !editingRecord?.[`has_${name}`]
              : required;
          const fieldLookup = lookupForField(name);
          const selectedValue = selectedValues[name]
            ?? (name === "student" && roleCodes.includes("uni_student") && studentRecordId
              ? String(studentRecordId)
              : "");
          if (type === "auto" && section === "class-placements" && name === "academic_year") {
            return (
              <label key={name}>
                {label}
                <input name={name} value={String(classSection?.academic_year ?? "")} readOnly required={fieldRequired} />
              </label>
            );
          }

          if (type === "auto" && section === "registrations" && name === "semester") {
            return (
              <label key={name}>
                {label}
                <input type="hidden" name={name} value={semesterId} />
                <input value={semesterRecord ? labelForLookup("semesters", semesterRecord, lookups) : ""} readOnly />
              </label>
            );
          }

          if (name === "academic_year" && type === "select") {
            return (
              <label key={name}>
                {label}
                <select
                  name={name}
                  value={selectedValue}
                  required={fieldRequired}
                  onChange={(event) => setSelectedValues((current) => ({ ...current, [name]: event.target.value }))}
                >
                  <option value="">Choose academic year…</option>
                  {selectedValue && !academicYears.includes(selectedValue) && (
                    <option value={selectedValue}>{selectedValue}</option>
                  )}
                  {academicYears.map((year) => <option value={year} key={year}>{year}</option>)}
                </select>
              </label>
            );
          }

          if (fieldLookup) {
            const options = optionsFor(name, fieldLookup.key);
            const placeholder = lookupLoading
              ? "Loading choices…"
              : options.length
                ? `Choose ${label.toLowerCase()}…`
                : `No ${label.toLowerCase()} available`;
            return (
              <label key={name}>
                {label}
                <select
                  name={name}
                  value={selectedValue}
                  required={fieldRequired}
                  disabled={lookupLoading || options.length === 0}
                  onChange={(event) => setSelectedValues((current) => {
                    const next = { ...current, [name]: event.target.value };
                    if (name === "class_section") {
                      delete next.pupil;
                      delete next.academic_period;
                      if (section !== "timetable") delete next.subject;
                    }
                    if (name === "assessment") delete next.pupil;
                    if (name === "course_offering") delete next.semester;
                    return next;
                  })}
                >
                  <option value="">{placeholder}</option>
                  {selectedValue && !options.some(
                    (record) => String(record[fieldLookup.valueField] ?? record.id) === selectedValue,
                  ) && <option value={selectedValue}>{selectedValue} (current value)</option>}
                  {options.map((record) => (
                    <option
                      value={String(record[fieldLookup.valueField] ?? record.id)}
                      key={record.id}
                    >
                      {labelForLookup(fieldLookup.key, record, lookups)}
                    </option>
                  ))}
                </select>
                {name === "pupil" && section === "class-placements" && !classSection && (
                  <small className="muted">Choose a class section first to load its eligible pupils.</small>
                )}
              </label>
            );
          }

          return (
            <label key={name}>
              {section === "accounts" && name === "password"
                ? editingRecord
                  ? "New password (leave blank to keep current)"
                  : "Initial password (leave blank to generate)"
                : label}
              {type === "select" ? (
                (() => {
                  const options = name === "role" && section === "accounts"
                    ? visibleAccountRoleOptions
                    : name === "status" && section === "attendance"
                      ? attendanceOptions
                      : selectOptions[name] ?? [];
                  return (
                    <select
                      name={name}
                      value={selectedValue}
                      required={fieldRequired}
                      onChange={(event) => setSelectedValues((current) => ({ ...current, [name]: event.target.value }))}
                    >
                      <option value="">Select…</option>
                      {selectedValue && !options.some(([value]) => value === selectedValue) && (
                        <option value={selectedValue}>{selectedValue} (current value)</option>
                      )}
                      {options.map(([value, optionLabel]) => (
                        <option value={value} key={value}>{optionLabel}</option>
                      ))}
                    </select>
                  );
                })()
              ) : type === "boolean" ? (
                <select
                  name={name}
                  value={selectedValue || (section === "periods" && name === "is_current" ? "true" : "false")}
                  onChange={(event) => setSelectedValues((current) => ({ ...current, [name]: event.target.value }))}
                >
                  <option value="true">Yes</option>
                  <option value="false">No</option>
                </select>
              ) : type === "file" ? (
                <>
                  <input
                    name={name}
                    type="file"
                    accept={name === "profile_picture" || name === "admission_photo"
                      ? "image/png,image/jpeg,image/webp"
                      : mode === "university" ? ".pdf,.jpg,.jpeg,.png" : ".pdf,.doc,.docx,.jpg,.jpeg,.png"}
                    required={fieldRequired}
                  />
                  {name === "transfer_letter" && editingRecord?.transfer_letter && (
                    <small className="muted">
                      A transfer letter is already attached; upload another file only to replace it.
                    </small>
                  )}
                  {mode === "university" && editingRecord?.[`has_${name}`] && (
                    <small className="muted">Already attached; upload another file only to replace it.</small>
                  )}
                  {(name === "profile_picture" || name === "admission_photo") && (
                    <small className="muted">PNG, JPEG, or WebP; maximum 5 MB.</small>
                  )}
                  {mode === "university" && name !== "admission_photo" && (
                    <small className="muted">PDF, PNG, or JPEG; maximum 15 MB.</small>
                  )}
                </>
              ) : (
                <input
                  name={name}
                  type={type ?? "text"}
                  readOnly={section === "accounts" && editingRecord !== null && name === "username"}
                  autoComplete={name === "password" ? "new-password" : undefined}
                  defaultValue={type !== "file" && editingRecord && editingRecord[name] !== null && editingRecord[name] !== undefined
                    ? String(editingRecord[name]).slice(
                      0,
                      type === "date" ? 10 : type === "datetime-local" ? 16 : type === "time" ? 5 : undefined,
                    )
                    : undefined}
                  min={type === "number" ? (["sequence_order", "capacity", "credit_hours", "max_credits", "total_required_credits", "period_index"].includes(name) ? "1" : "0") : undefined}
                  step={type === "number" && name === "period_index" ? "1" : type === "number" && !["sequence_order", "capacity", "credit_hours", "max_credits", "total_required_credits"].includes(name) ? "0.01" : undefined}
                  minLength={name === "password" ? 12 : undefined}
                  maxLength={name === "password" ? 128 : undefined}
                  required={fieldRequired}
                />
              )}
            </label>
          );
        })}
        {section === "grades" && mode === "university" && selectedRegistration && (
          gradeAssessments.map((assessment) => (
            <label key={assessment.id}>
              {String(assessment.title)} · Max {String(assessment.max_score)}
              <input
                name={`assessment_score_${assessment.id}`}
                type="number"
                min="0"
                max={String(assessment.max_score)}
                step="0.01"
                required
                defaultValue={editingRecord?.assessment_scores_json
                  && typeof editingRecord.assessment_scores_json === "object"
                  && !Array.isArray(editingRecord.assessment_scores_json)
                  ? String((editingRecord.assessment_scores_json as Record<string, unknown>)[String(assessment.id)] ?? "")
                  : ""}
              />
            </label>
          ))
        )}
        {section === "accounts" && editingRecord && (
          <label>
            Account enabled
            <select name="is_active" defaultValue={String(editingRecord.is_active ?? true)}>
              <option value="true">Yes</option>
              <option value="false">No</option>
            </select>
          </label>
        )}
      </div>
      <div className="form-actions">
        <button className="primary compact" type="submit">{editingRecord ? "Update record" : "Save record"} <span>→</span></button>
        {editingRecord && <button className="outline compact" type="button" onClick={onCancelEdit}>Cancel</button>}
      </div>
    </form>
  );
}

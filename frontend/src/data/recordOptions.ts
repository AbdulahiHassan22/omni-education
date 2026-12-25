import { RecordItem } from "../types";

export const relationLookups: Record<string, Record<string, string>> = {
  accounts: {
    existing_student_id: "students",
    linked_student_id: "students",
  },
  invoices: {
    student: "students",
    fee_plan: "fee-plans",
    academic_period: "periods",
  },
  payments: {
    invoice: "invoices",
  },
  "fee-plans": {
    academic_period: "periods",
  },
  "class-sections": {
    grade_level: "grade-levels",
    homeroom_teacher: "teachers",
  },
  "class-placements": {
    pupil: "students",
    class_section: "class-sections",
  },
  assignments: {
    class_section: "class-sections",
    subject: "subjects",
    teacher: "teachers",
  },
  timetable: {
    class_section: "class-sections",
    school_period: "timetable-periods",
    subject: "subjects",
    teacher: "teachers",
  },
  attendance: {
    pupil: "students",
    class_section: "class-sections",
    academic_period: "periods",
    subject: "subjects",
  },
  assessments: {
    class_section: "class-sections",
    subject: "subjects",
    academic_period: "periods",
    course_offering: "offerings",
  },
  marks: {
    assessment: "assessments",
    pupil: "students",
  },
  "term-results": {
    pupil: "students",
    class_section: "class-sections",
    academic_period: "periods",
  },
  "promotion-decisions": {
    pupil: "students",
    from_grade: "grade-levels",
    to_grade: "grade-levels",
  },
  faculties: {
    dean: "staff",
  },
  departments: {
    faculty: "faculties",
    head: "staff",
  },
  programs: {
    department: "departments",
  },
  curricula: {
    program: "programs",
  },
  courses: {
    department: "departments",
  },
  prerequisites: {
    course: "courses",
    prerequisite_course: "courses",
  },
  semesters: {
    academic_period: "periods",
  },
  offerings: {
    semester: "semesters",
    course: "courses",
    lecturer: "staff",
  },
  registrations: {
    student: "students",
    course_offering: "offerings",
    semester: "semesters",
  },
  grades: {
    registration: "registrations",
  },
  "grade-approvals": {
    course_offering: "offerings",
  },
  transcripts: {
    student: "students",
    semester: "semesters",
    course: "courses",
  },
  "graduation-clearances": {
    student: "students",
    program: "programs",
  },
};

export const lookupKeysBySection: Record<string, string[]> = {
  accounts: ["students"],
  "school:admissions": ["grade-levels"],
  "university:admissions": ["programs"],
  "school:students": ["grade-levels"],
  "university:students": ["programs"],
  "school:fee-plans": ["grade-levels", "periods"],
  "university:fee-plans": ["programs", "periods"],
  invoices: ["students", "fee-plans", "periods"],
  payments: ["invoices", "students"],
  "class-sections": ["grade-levels", "teachers", "periods"],
  "class-placements": ["students", "class-sections", "grade-levels", "class-placements"],
  assignments: ["class-sections", "grade-levels", "subjects", "teachers"],
  "timetable-periods": [],
  timetable: ["class-sections", "grade-levels", "subjects", "teachers", "timetable-periods"],
  attendance: ["students", "class-sections", "grade-levels", "periods", "subjects", "assignments", "class-placements"],
  "school:assessments": ["class-sections", "grade-levels", "subjects", "periods", "assignments"],
  "university:assessments": ["offerings", "courses", "semesters", "periods"],
  marks: ["assessments", "class-sections", "grade-levels", "subjects", "students", "class-placements"],
  "term-results": ["students", "class-sections", "grade-levels", "periods"],
  "promotion-decisions": ["students", "grade-levels", "periods"],
  faculties: ["staff"],
  departments: ["faculties", "staff"],
  programs: ["departments"],
  curricula: ["programs"],
  courses: ["departments"],
  prerequisites: ["courses"],
  semesters: ["periods"],
  offerings: ["semesters", "periods", "courses", "staff"],
  registrations: ["students", "offerings", "courses", "semesters", "periods"],
  grades: ["registrations", "students", "offerings", "courses", "assessments", "semesters", "periods"],
  "grade-approvals": ["offerings", "courses", "semesters", "periods"],
  transcripts: ["students", "semesters", "periods", "courses"],
  "graduation-clearances": ["students", "programs", "departments"],
};

export const lookupEndpoints: Record<string, string> = {
  students: "students",
  periods: "periods",
  staff: "staff",
  teachers: "staff?teachers_only=true",
  "fee-plans": "fee-plans",
  invoices: "invoices",
  "grade-levels": "schools/grade-levels",
  "class-sections": "schools/class-sections",
  "class-placements": "schools/class-placements",
  "timetable-periods": "schools/timetable-periods",
  subjects: "schools/subjects",
  assignments: "schools/assignments",
  assessments: "schools/assessments",
  "term-results": "schools/term-results",
  faculties: "universities/faculties",
  departments: "universities/departments",
  programs: "universities/programs",
  courses: "universities/courses",
  semesters: "universities/semesters",
  offerings: "universities/offerings",
  registrations: "universities/registrations",
};

function value(record: RecordItem | undefined, field: string): string {
  const fieldValue = record?.[field];
  return fieldValue === null || fieldValue === undefined ? "" : String(fieldValue);
}

function related(
  lookup: string,
  id: unknown,
  lookups: Record<string, RecordItem[]>,
): RecordItem | undefined {
  if (id === null || id === undefined || id === "") return undefined;
  return lookups[lookup]?.find((record) => String(record.id) === String(id));
}

function nestedLabel(
  lookup: string,
  record: RecordItem | undefined,
  lookups: Record<string, RecordItem[]>,
): string {
  if (!record) return "";
  switch (lookup) {
    case "students":
      return [value(record, "full_name"), value(record, "level")].filter(Boolean).join(" · ");
    case "staff":
    case "teachers":
      return value(record, "person_name");
    case "grade-levels":
    case "subjects":
    case "faculties":
    case "departments":
    case "programs":
      return [value(record, "code"), value(record, "name") || value(record, "title")]
        .filter(Boolean)
        .join(" · ");
    case "class-sections": {
      const grade = nestedLabel("grade-levels", related("grade-levels", record.grade_level, lookups), lookups);
      return [grade, value(record, "name"), value(record, "academic_year")].filter(Boolean).join(" · ");
    }
    case "timetable-periods":
      return [
        value(record, "period_index"),
        value(record, "name"),
      ].filter(Boolean).join(" · ");
    case "periods":
      return [value(record, "name"), value(record, "academic_year")].filter(Boolean).join(" · ");
    case "fee-plans":
      return [value(record, "name"), value(record, "target_level_or_program")].filter(Boolean).join(" · ");
    case "invoices": {
      const student = nestedLabel("students", related("students", record.student, lookups), lookups);
      return [student, value(record, "description")].filter(Boolean).join(" · ");
    }
    case "class-placements": {
      const student = nestedLabel("students", related("students", record.pupil, lookups), lookups);
      const section = nestedLabel("class-sections", related("class-sections", record.class_section, lookups), lookups);
      return [student, section].filter(Boolean).join(" — ");
    }
    case "assignments": {
      const section = nestedLabel("class-sections", related("class-sections", record.class_section, lookups), lookups);
      const subject = nestedLabel("subjects", related("subjects", record.subject, lookups), lookups);
      const teacher = nestedLabel("staff", related("staff", record.teacher, lookups), lookups);
      return [section, subject, teacher].filter(Boolean).join(" · ");
    }
    case "timetable": {
      const section = nestedLabel("class-sections", related("class-sections", record.class_section, lookups), lookups);
      const subject = nestedLabel("subjects", related("subjects", record.subject, lookups), lookups);
      const teacher = nestedLabel("staff", related("staff", record.teacher, lookups), lookups);
      return [section, subject, teacher].filter(Boolean).join(" · ");
    }
    case "assessments":
      return [
        nestedLabel("class-sections", related("class-sections", record.class_section, lookups), lookups),
        nestedLabel("subjects", related("subjects", record.subject, lookups), lookups),
        value(record, "title"),
      ].filter(Boolean).join(" · ");
    case "marks":
      return [
        nestedLabel("assessments", related("assessments", record.assessment, lookups), lookups),
        nestedLabel("students", related("students", record.pupil, lookups), lookups),
      ].filter(Boolean).join(" · ");
    case "term-results":
      return [
        nestedLabel("students", related("students", record.pupil, lookups), lookups),
        nestedLabel("class-sections", related("class-sections", record.class_section, lookups), lookups),
        nestedLabel("periods", related("periods", record.academic_period, lookups), lookups),
      ].filter(Boolean).join(" · ");
    case "courses":
      return [value(record, "code"), value(record, "title")].filter(Boolean).join(" · ");
    case "semesters":
      return nestedLabel("periods", related("periods", record.academic_period, lookups), lookups);
    case "offerings":
      return [
        nestedLabel("courses", related("courses", record.course, lookups), lookups),
        nestedLabel("semesters", related("semesters", record.semester, lookups), lookups),
        value(record, "section_code"),
      ].filter(Boolean).join(" · ");
    case "registrations":
      return [
        nestedLabel("students", related("students", record.student, lookups), lookups),
        nestedLabel("offerings", related("offerings", record.course_offering, lookups), lookups),
      ].filter(Boolean).join(" — ");
    case "grades":
      return nestedLabel("registrations", related("registrations", record.registration, lookups), lookups);
    default:
      return value(record, "name")
        || value(record, "title")
        || value(record, "full_name")
        || value(record, "description")
        || value(record, "username")
        || value(record, "code")
        || "";
  }
}

export function labelForLookup(
  lookup: string,
  record: RecordItem,
  lookups: Record<string, RecordItem[]>,
): string {
  return nestedLabel(lookup, record, lookups) || "Unnamed record";
}

export function relatedLabel(
  section: string,
  field: string,
  id: unknown,
  lookups: Record<string, RecordItem[]>,
): string {
  const lookup = relationLookups[section]?.[field];
  if (!lookup) return id === null || id === undefined ? "—" : String(id);
  const record = related(lookup, id, lookups);
  return record ? labelForLookup(lookup, record, lookups) : "Unavailable record";
}

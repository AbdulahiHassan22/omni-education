import { InstitutionMode } from "../types";

export type NavigationItem = {
  id: string;
  label: string;
  icon: string;
  roles: string[];
};

const platformNavigation: NavigationItem[] = [
  { id: "overview", label: "Overview", icon: "◫", roles: ["platform_admin"] },
  { id: "institutions", label: "Institutions", icon: "⌂", roles: ["platform_admin"] },
  { id: "plans", label: "Subscription plans", icon: "▣", roles: ["platform_admin"] },
];

const schoolNavigation: NavigationItem[] = [
  { id: "overview", label: "Overview", icon: "◫", roles: ["institution_admin", "principal", "guardian", "pupil", "finance_officer"] },
  { id: "accounts", label: "User accounts", icon: "♙", roles: ["institution_admin", "principal"] },
  { id: "admissions", label: "Admissions", icon: "↗", roles: ["institution_admin", "principal", "guardian"] },
  { id: "students", label: "Pupils", icon: "◉", roles: ["institution_admin", "principal", "guardian", "pupil"] },
  { id: "periods", label: "Academic calendar", icon: "▦", roles: ["institution_admin", "principal"] },
  { id: "grade-levels", label: "Grade levels", icon: "▤", roles: ["institution_admin", "principal"] },
  { id: "class-sections", label: "Class sections", icon: "▥", roles: ["institution_admin", "principal"] },
  { id: "class-placements", label: "Class placement", icon: "＋", roles: ["institution_admin", "principal", "guardian", "pupil"] },
  { id: "subjects", label: "Subjects", icon: "▧", roles: ["institution_admin", "principal"] },
  { id: "assignments", label: "Teacher assignments", icon: "↔", roles: ["institution_admin", "principal"] },
  { id: "timetable-periods", label: "Timetable periods", icon: "◷", roles: ["institution_admin", "principal"] },
  { id: "timetable", label: "Timetable", icon: "◷", roles: ["institution_admin", "principal", "guardian", "pupil"] },
  { id: "attendance", label: "Attendance", icon: "◷", roles: ["institution_admin", "principal", "guardian", "pupil"] },
  { id: "assessments", label: "Assessments", icon: "▧", roles: ["institution_admin", "principal"] },
  { id: "marks", label: "Marks", icon: "▥", roles: ["institution_admin", "principal", "guardian", "pupil"] },
  { id: "term-results", label: "Term reports", icon: "▤", roles: ["institution_admin", "principal", "guardian", "pupil"] },
  { id: "promotion-decisions", label: "Promotion decisions", icon: "↗", roles: ["institution_admin", "principal"] },
  { id: "fee-plans", label: "Fee structures", icon: "▧", roles: ["institution_admin", "finance_officer"] },
  { id: "invoices", label: "Fee ledger", icon: "＄", roles: ["institution_admin", "finance_officer", "guardian", "pupil"] },
  { id: "payments", label: "Payments", icon: "↙", roles: ["institution_admin", "finance_officer", "guardian", "pupil"] },
];

const schoolTeacherNavigation: NavigationItem[] = [
  { id: "overview", label: "Overview", icon: "◫", roles: ["teacher", "class_teacher", "subject_teacher"] },
  { id: "class-sections", label: "My classes", icon: "▥", roles: ["class_teacher", "subject_teacher"] },
  { id: "class-placements", label: "Class rosters", icon: "＋", roles: ["class_teacher", "subject_teacher"] },
  { id: "subjects", label: "My subjects", icon: "▧", roles: ["subject_teacher"] },
  { id: "timetable", label: "My timetable", icon: "◷", roles: ["class_teacher", "subject_teacher"] },
  { id: "attendance", label: "Attendance", icon: "◷", roles: ["class_teacher", "subject_teacher"] },
  { id: "assessments", label: "Assessments", icon: "▧", roles: ["subject_teacher"] },
  { id: "marks", label: "Marks", icon: "▥", roles: ["class_teacher", "subject_teacher"] },
  { id: "term-results", label: "Term reports", icon: "▤", roles: ["class_teacher"] },
];

const schoolGuardianNavigation: NavigationItem[] = [
  { id: "overview", label: "Overview", icon: "◫", roles: ["guardian"] },
  { id: "admissions", label: "Admissions", icon: "↗", roles: ["guardian"] },
  { id: "students", label: "Linked pupils", icon: "◉", roles: ["guardian"] },
  { id: "class-placements", label: "Class placement", icon: "＋", roles: ["guardian"] },
  { id: "timetable", label: "Timetable", icon: "◷", roles: ["guardian"] },
  { id: "attendance", label: "Attendance", icon: "◷", roles: ["guardian"] },
  { id: "marks", label: "Marks", icon: "▥", roles: ["guardian"] },
  { id: "term-results", label: "Published term reports", icon: "▤", roles: ["guardian"] },
  { id: "invoices", label: "Fee ledger", icon: "＄", roles: ["guardian"] },
  { id: "payments", label: "Payments", icon: "↙", roles: ["guardian"] },
];

const schoolPupilNavigation: NavigationItem[] = [
  { id: "overview", label: "Overview", icon: "◫", roles: ["pupil"] },
  { id: "students", label: "My profile", icon: "◉", roles: ["pupil"] },
  { id: "class-placements", label: "Class placement", icon: "＋", roles: ["pupil"] },
  { id: "timetable", label: "Timetable", icon: "◷", roles: ["pupil"] },
  { id: "attendance", label: "Attendance", icon: "◷", roles: ["pupil"] },
  { id: "marks", label: "My marks", icon: "▥", roles: ["pupil"] },
  { id: "term-results", label: "Term reports", icon: "▤", roles: ["pupil"] },
  { id: "invoices", label: "Fee ledger", icon: "＄", roles: ["pupil"] },
  { id: "payments", label: "Payments", icon: "↙", roles: ["pupil"] },
];

const schoolFinanceNavigation: NavigationItem[] = [
  { id: "overview", label: "Overview", icon: "◫", roles: ["finance_officer"] },
  { id: "fee-plans", label: "Fee structures", icon: "▧", roles: ["finance_officer"] },
  { id: "invoices", label: "Fee ledger", icon: "＄", roles: ["finance_officer"] },
  { id: "payments", label: "Payments", icon: "↙", roles: ["finance_officer"] },
];

const universityNavigation: NavigationItem[] = [
  { id: "overview", label: "Overview", icon: "◫", roles: ["institution_admin", "dean", "dept_head", "lecturer", "adviser", "uni_student", "finance_officer"] },
  { id: "accounts", label: "User accounts", icon: "♙", roles: ["institution_admin"] },
  { id: "admissions", label: "Admissions", icon: "↗", roles: ["institution_admin"] },
  { id: "students", label: "Students", icon: "◉", roles: ["institution_admin", "dean", "dept_head", "lecturer", "adviser", "uni_student"] },
  { id: "faculties", label: "Faculties", icon: "▤", roles: ["institution_admin", "dean"] },
  { id: "departments", label: "Departments", icon: "▥", roles: ["institution_admin", "dean", "dept_head"] },
  { id: "programs", label: "Programs", icon: "▤", roles: ["institution_admin", "dean", "dept_head"] },
  { id: "curricula", label: "Curriculum versions", icon: "▧", roles: ["institution_admin", "dean", "dept_head"] },
  { id: "periods", label: "Semesters", icon: "▦", roles: ["institution_admin", "dean", "dept_head", "adviser", "uni_student"] },
  { id: "courses", label: "Course catalog", icon: "▤", roles: ["institution_admin", "dean", "dept_head", "lecturer", "adviser", "uni_student"] },
  { id: "prerequisites", label: "Prerequisites", icon: "↔", roles: ["institution_admin", "dean", "dept_head"] },
  { id: "offerings", label: "Course sections", icon: "▥", roles: ["institution_admin", "dept_head", "lecturer", "uni_student"] },
  { id: "registrations", label: "Registrations", icon: "＋", roles: ["institution_admin", "adviser", "lecturer", "uni_student"] },
  { id: "assessments", label: "Assessments", icon: "▧", roles: ["institution_admin", "dept_head", "lecturer"] },
  { id: "grades", label: "Gradebook", icon: "▥", roles: ["institution_admin", "dean", "dept_head", "lecturer", "adviser", "uni_student"] },
  { id: "grade-approvals", label: "Grade approvals", icon: "✓", roles: ["institution_admin", "dean", "dept_head"] },
  { id: "transcripts", label: "Transcripts", icon: "▤", roles: ["institution_admin", "dean", "dept_head", "adviser", "uni_student"] },
  { id: "graduation-clearances", label: "Graduation clearance", icon: "◆", roles: ["institution_admin", "dean", "adviser"] },
  { id: "fee-plans", label: "Tuition plans", icon: "▧", roles: ["institution_admin", "finance_officer"] },
  { id: "invoices", label: "Fee ledger", icon: "＄", roles: ["institution_admin", "finance_officer", "uni_student"] },
  { id: "payments", label: "Payments", icon: "↙", roles: ["institution_admin", "finance_officer", "uni_student"] },
];

export function getNavigation(
  mode: InstitutionMode | null,
  roleCodes: string[],
): NavigationItem[] {
  const isPlatformAdmin = roleCodes.includes("platform_admin");
  const isSchoolAdmin = roleCodes.some((role) => ["institution_admin", "principal"].includes(role));
  const isSchoolTeacher = roleCodes.some((role) =>
    ["teacher", "class_teacher", "subject_teacher"].includes(role),
  );
  const items = isPlatformAdmin
    ? platformNavigation
    : mode === "school" && isSchoolTeacher && !isSchoolAdmin
      ? schoolTeacherNavigation
      : mode === "school" && roleCodes.includes("guardian")
        ? schoolGuardianNavigation
        : mode === "school" && roleCodes.includes("pupil")
          ? schoolPupilNavigation
          : mode === "school" && roleCodes.includes("finance_officer") && !isSchoolAdmin
            ? schoolFinanceNavigation
            : mode === "school"
              ? schoolNavigation
              : universityNavigation;
  return items.filter((item) => item.roles.some((role) => roleCodes.includes(role)));
}

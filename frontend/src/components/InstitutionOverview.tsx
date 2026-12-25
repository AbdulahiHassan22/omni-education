import { InstitutionMode } from "../types";

type InstitutionOverviewProps = {
  mode: InstitutionMode;
  students: number;
  roleCodes: string[];
  onNavigate: (section: string) => void;
};

export default function InstitutionOverview({
  mode,
  students,
  roleCodes,
  onNavigate,
}: InstitutionOverviewProps) {
  const isSchoolAdmin = roleCodes.some((role) =>
    ["institution_admin", "principal"].includes(role),
  );
  const isTeacher = roleCodes.some((role) =>
    ["teacher", "class_teacher", "subject_teacher"].includes(role),
  );
  const isFinanceOfficer = roleCodes.includes("finance_officer") && !isSchoolAdmin;
  const cards = isFinanceOfficer
    ? [
      { label: mode === "school" ? "Fee structures" : "Tuition plans", value: "Manage", detail: "View assigned fee plans", section: "fee-plans" },
      { label: mode === "school" ? "Fee ledger" : "Tuition ledger", value: "Ledger", detail: "Issue invoices and review balances", section: "invoices" },
      { label: "Payments", value: "Review", detail: "Record and reconcile payments", section: "payments" },
    ]
    : mode === "school"
    ? isSchoolAdmin
      ? [
      { label: "Enrolled pupils", value: String(students || "—"), detail: "View pupil records", section: "students" },
      { label: "Admissions", value: "Review", detail: "Review applications", section: "admissions" },
      { label: "Attendance", value: "Today", detail: "Record roll call", section: "attendance" },
      { label: "Fee collection", value: "Ledger", detail: "Track balances", section: "invoices" },
      ]
      : isTeacher
        ? [
          ...(roleCodes.includes("class_teacher") || roleCodes.includes("subject_teacher")
            ? [{ label: "My classes", value: "Assigned", detail: "View assigned class rosters", section: "class-sections" }]
            : []),
          ...(roleCodes.includes("subject_teacher")
            ? [{ label: "My subjects", value: "Assigned", detail: "View assigned subjects", section: "subjects" }]
            : []),
          ...(roleCodes.includes("class_teacher") || roleCodes.includes("subject_teacher")
            ? [{ label: "Attendance", value: "Record", detail: "Take class or lesson attendance", section: "attendance" }]
            : []),
          ...(roleCodes.includes("subject_teacher")
            ? [{ label: "Assessments", value: "Manage", detail: "Create assessments and enter marks", section: "assessments" }]
            : []),
          ...(roleCodes.includes("class_teacher")
            ? [{ label: "Term reports", value: "Review", detail: "Add homeroom remarks", section: "term-results" }]
            : []),
        ]
        : roleCodes.includes("guardian")
          ? [
            { label: "Linked pupils", value: String(students || "—"), detail: "View your linked children", section: "students" },
            { label: "Attendance", value: "Review", detail: "Check linked pupil attendance", section: "attendance" },
            { label: "Term reports", value: "Published", detail: "View published results", section: "term-results" },
            { label: "Fee ledger", value: "Ledger", detail: "Review balances and payments", section: "invoices" },
          ]
          : roleCodes.includes("pupil")
            ? [
              { label: "My profile", value: "View", detail: "See your school profile", section: "students" },
              { label: "Attendance", value: "Review", detail: "Check your attendance", section: "attendance" },
              { label: "My marks", value: "View", detail: "Review your scores", section: "marks" },
              { label: "Term reports", value: "Published", detail: "View published results", section: "term-results" },
            ]
            : [
              { label: "Fee structures", value: "Manage", detail: "View assigned fee plans", section: "fee-plans" },
              { label: "Fee ledger", value: "Ledger", detail: "Issue invoices and review balances", section: "invoices" },
              { label: "Payments", value: "Review", detail: "Record and reconcile payments", section: "payments" },
            ]
    : [
      { label: "Students", value: String(students || "—"), detail: "View student records", section: "students" },
      { label: "Course registration", value: "Manage", detail: "Review semester registrations", section: "registrations" },
      { label: "Gradebook", value: "Review", detail: "Manage academic results", section: "grades" },
      { label: "Tuition", value: "Ledger", detail: "Track outstanding balances", section: "invoices" },
    ];

  return (
    <>
      <div className="stat-grid">
        {cards.map((card, index) => (
          <button
            className="stat-card"
            key={card.label}
            onClick={() => onNavigate(card.section)}
          >
            <span className={`stat-icon tone-${index % 4}`} aria-hidden="true">
              {["◉", "↗", "◷", "＄"][index % 4]}
            </span>
            <span className="stat-label">{card.label}</span>
            <strong>{card.value}</strong>
            <span className="stat-detail">{card.detail} →</span>
          </button>
        ))}
      </div>
      <div className="content-grid">
        <section className="panel welcome">
          <div className="welcome-icon" aria-hidden="true">✳</div>
          <div>
            <p className="eyebrow">YOUR WORKSPACE</p>
            <h2>{mode === "school" ? "School operations, in sync." : "University operations, in sync."}</h2>
            <p className="muted">
              Use your role-specific workspace to manage records and complete academic workflows.
              All institution data is scoped to your account.
            </p>
            <button
              className="primary compact"
              onClick={() => onNavigate(cards[0]?.section ?? "overview")}
              disabled={!cards.length}
            >
              {cards[0]?.detail ?? "No assigned workflows"} <span>→</span>
            </button>
          </div>
        </section>
        <section className="panel quick-links">
          <h2>Quick access</h2>
          {cards.slice(0, 3).map((card) => (
            <button key={card.section} onClick={() => onNavigate(card.section)}>
              {card.label}<span>→</span>
            </button>
          ))}
        </section>
      </div>
    </>
  );
}

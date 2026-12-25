import { FormEvent, useEffect, useState } from "react";

import { apiRequest, apiRequestAll, downloadAdmissionDocument } from "./api/client";
import InstitutionOverview from "./components/InstitutionOverview";
import LoginPage from "./components/LoginPage";
import RecordForm, { canDeleteRecord, canUpdateRecord } from "./components/RecordForm";
import RecordTable from "./components/RecordTable";
import TimetableBoard from "./components/TimetableBoard";
import AppShell from "./layout/AppShell";
import PlatformWorkspace from "./features/platform/PlatformWorkspace";
import { getNavigation } from "./config/navigation";
import { CurrentUser, InstitutionMode, RecordItem, Tenant } from "./types";
import { lookupEndpoints, lookupKeysBySection } from "./data/recordOptions";

type ApiList<T> = T[] | { results?: T[] };

const commonEndpoints: Record<string, string> = {
  accounts: "accounts",
  admissions: "admissions",
  students: "students",
  periods: "periods",
  "fee-plans": "fee-plans",
  invoices: "invoices",
  payments: "payments",
};

const schoolEndpoints: Record<string, string> = {
  "grade-levels": "schools/grade-levels",
  "class-sections": "schools/class-sections",
  "class-placements": "schools/class-placements",
  subjects: "schools/subjects",
  assignments: "schools/assignments",
  "timetable-periods": "schools/timetable-periods",
  timetable: "schools/timetable",
  attendance: "schools/attendance",
  assessments: "schools/assessments",
  marks: "schools/marks",
  "term-results": "schools/term-results",
  "promotion-decisions": "schools/promotion-decisions",
};

const universityEndpoints: Record<string, string> = {
  faculties: "universities/faculties",
  departments: "universities/departments",
  programs: "universities/programs",
  curricula: "universities/curricula",
  courses: "universities/courses",
  prerequisites: "universities/prerequisites",
  semesters: "universities/semesters",
  offerings: "universities/offerings",
  registrations: "universities/registrations",
  assessments: "universities/assessments",
  grades: "universities/grades",
  "grade-approvals": "universities/grade-approvals",
  transcripts: "universities/transcripts",
  "graduation-clearances": "universities/graduation-clearances",
};

const fieldsBySection: Record<string, string[]> = {
  accounts: ["username", "email", "role", "is_active", "employee_id", "job_title"],
  admissions: ["applicant_name", "email", "requested_level", "status"],
  "school:admissions": [
    "first_name", "middle_name", "last_name", "applicant_phone",
    "father_name", "father_phone", "mother_name", "mother_phone",
    "admission_type", "profile_picture", "transfer_letter", "status",
  ],
  "university:admissions": [
    "first_name", "middle_name", "last_name", "mother_name", "applicant_phone", "email",
    "requested_level", "has_admission_photo", "has_high_school_certificate",
    "has_high_school_transcript", "status",
  ],
  students: ["full_name", "level", "status"],
  periods: ["name", "academic_year", "starts_on", "ends_on", "is_current"],
  "fee-plans": ["name", "target_level_or_program", "academic_period", "amount"],
  invoices: ["student", "fee_plan", "academic_period", "description", "amount", "amount_paid", "balance"],
  payments: ["invoice", "amount", "reference", "created_at"],
  "grade-levels": ["name", "sequence_order", "is_final_grade"],
  "class-sections": ["grade_level", "academic_year", "name", "homeroom_teacher", "capacity"],
  "class-placements": ["pupil", "class_section", "academic_year", "started_on", "status"],
  subjects: ["code", "name"],
  assignments: ["class_section", "subject", "teacher"],
  "timetable-periods": ["name", "period_index", "start_time", "end_time"],
  timetable: ["class_section", "day_of_week", "school_period", "subject", "teacher"],
  attendance: ["pupil", "class_section", "academic_period", "subject", "date", "status", "reason"],
  assessments: ["title", "class_section", "subject", "academic_period", "category", "max_score", "weight_percent"],
  marks: ["assessment", "pupil", "score", "remarks"],
  "term-results": ["pupil", "class_section", "academic_period", "total_average", "grade_letter", "class_rank", "is_published"],
  "promotion-decisions": ["pupil", "academic_year", "from_grade", "to_grade", "decision"],
  faculties: ["code", "name", "dean"],
  departments: ["faculty", "code", "name", "head"],
  programs: ["department", "code", "name", "degree_type", "total_required_credits"],
  curricula: ["program", "version_year", "is_active"],
  courses: ["department", "code", "title", "credit_hours"],
  prerequisites: ["course", "prerequisite_course", "min_grade_point"],
  semesters: ["academic_period", "registration_open", "add_drop_deadline", "min_credits", "max_credits"],
  offerings: ["semester", "course", "section_code", "lecturer", "capacity", "day_of_week", "start_time", "end_time", "room"],
  registrations: ["student", "course_offering", "semester", "status"],
  grades: ["registration", "assessment_scores_json", "total_score", "letter_grade", "grade_point", "status"],
  "grade-approvals": ["course_offering", "status", "comments"],
  transcripts: ["student", "semester", "course", "credit_hours", "letter_grade", "grade_point"],
  "graduation-clearances": ["student", "program", "status", "notes"],
};

function endpointFor(section: string, mode: InstitutionMode | null) {
  if (mode === "school" && schoolEndpoints[section]) return schoolEndpoints[section];
  if (mode === "university" && universityEndpoints[section]) return universityEndpoints[section];
  return commonEndpoints[section];
}

function listRows<T>(response: ApiList<T>): T[] {
  return Array.isArray(response) ? response : response.results ?? [];
}

function roleCodesFor(user: CurrentUser) {
  return user.role_codes?.length ? user.role_codes : [user.role];
}

function errorText(error: unknown) {
  return error instanceof Error ? error.message : "The request could not be completed.";
}

function App() {
  const [token, setToken] = useState(localStorage.getItem("omni-token") ?? "");
  const [user, setUser] = useState<CurrentUser | null>(null);
  const [tenant, setTenant] = useState<Tenant | null>(null);
  const [mode, setMode] = useState<InstitutionMode | null>(null);
  const [section, setSection] = useState("overview");
  const [records, setRecords] = useState<RecordItem[]>([]);
  const [editingRecord, setEditingRecord] = useState<RecordItem | null>(null);
  const [lookups, setLookups] = useState<Record<string, RecordItem[]>>({});
  const [notice, setNotice] = useState("");
  const [sessionNotice, setSessionNotice] = useState("");
  const [loading, setLoading] = useState(false);
  const [lookupLoading, setLookupLoading] = useState(false);
  const [formResetKey, setFormResetKey] = useState(0);
  const [lookupRefreshKey, setLookupRefreshKey] = useState(0);
  const [identityLoading, setIdentityLoading] = useState(Boolean(token));

  const roleCodes = user ? roleCodesFor(user) : [];
  const isPlatformAdmin = roleCodes.includes("platform_admin");

  useEffect(() => {
    function expireSession() {
      localStorage.removeItem("omni-token");
      setToken("");
      setUser(null);
      setTenant(null);
      setMode(null);
      setSection("overview");
      setSessionNotice("Your session expired. Please sign in again.");
    }

    window.addEventListener("omni:unauthorized", expireSession);
    return () => window.removeEventListener("omni:unauthorized", expireSession);
  }, []);

  useEffect(() => {
    let active = true;
    if (!token) {
      setUser(null);
      setTenant(null);
      setMode(null);
      setIdentityLoading(false);
      return () => { active = false; };
    }

    setIdentityLoading(true);
    async function loadIdentity() {
      try {
        const currentUser = await apiRequest<CurrentUser>("auth/me", token);
        if (!active) return;
        setUser(currentUser);
        const roles = roleCodesFor(currentUser);
        if (roles.includes("platform_admin")) {
          setTenant(null);
          setMode(null);
          return;
        }

        const tenantResponse = await apiRequest<ApiList<Tenant>>("tenants", token);
        const tenantRows = listRows(tenantResponse);
        const currentTenant = tenantRows.find((item) => item.id === currentUser.tenant)
          ?? tenantRows[0]
          ?? null;
        if (!currentTenant) throw new Error("No institution is assigned to this account.");
        setTenant(currentTenant);
        setMode(currentTenant.mode);
      } catch (error) {
        setNotice(`Error: ${errorText(error)}`);
      } finally {
        if (active) setIdentityLoading(false);
      }
    }

    void loadIdentity();
    return () => { active = false; };
  }, [token]);

  async function loadRecords() {
    if (!token || !user || isPlatformAdmin || !mode) return;
    const endpoint = section === "overview" ? "students" : endpointFor(section, mode);
    if (!endpoint) {
      setRecords([]);
      return;
    }
    setLoading(true);
    try {
      setRecords(await apiRequestAll<RecordItem>(endpoint, token));
    } catch (error) {
      setNotice(`Error: ${errorText(error)}`);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadRecords();
  }, [token, user, isPlatformAdmin, mode, section]);

  useEffect(() => {
    setEditingRecord(null);
  }, [section]);

  useEffect(() => {
    let active = true;
    const lookupKeys = lookupKeysBySection[`${mode}:${section}`]
      ?? lookupKeysBySection[section]
      ?? [];
    if (!token || !user || isPlatformAdmin || !mode || lookupKeys.length === 0) {
      setLookups({});
      setLookupLoading(false);
      return () => { active = false; };
    }

    setLookupLoading(true);
    async function loadLookups() {
      try {
        const entries = await Promise.all(lookupKeys.map(async (key) => {
          const endpoint = key === "assessments"
            ? mode === "school" ? "schools/assessments" : "universities/assessments"
            : lookupEndpoints[key];
          if (!endpoint) throw new Error(`No lookup endpoint is configured for ${key}.`);
          return [key, await apiRequestAll<RecordItem>(endpoint, token)] as const;
        }));
        if (active) setLookups(Object.fromEntries(entries));
      } catch (error) {
        if (active) {
          setLookups({});
          setNotice(`Error loading related records: ${errorText(error)}`);
        }
      } finally {
        if (active) setLookupLoading(false);
      }
    }

    void loadLookups();
    return () => { active = false; };
  }, [token, user, isPlatformAdmin, mode, section, lookupRefreshKey]);

  async function createRecord(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const payload: Record<string, unknown> = Object.fromEntries(
      new FormData(form).entries(),
    );
    if (section === "class-sections" && payload.homeroom_teacher === "") {
      payload.homeroom_teacher = null;
    }
    if (section === "grades" && mode === "university") {
      const assessmentScores: Record<string, string> = {};
      for (const [field, score] of Object.entries(payload)) {
        if (field.startsWith("assessment_score_")) {
          assessmentScores[field.slice("assessment_score_".length)] = String(score);
          delete payload[field];
        }
      }
      if (Object.keys(assessmentScores).length === 0) {
        setNotice("Error: Select a registration with assessments and enter the scores.");
        return;
      }
      payload.assessment_scores_json = assessmentScores;
    }
    const endpoint = endpointFor(section, mode);
    if (!endpoint) return;
    try {
      const requestPath = editingRecord ? `${endpoint}/${editingRecord.id}` : endpoint;
      let requestBody: BodyInit;
      if (section === "admissions") {
        const multipartPayload = new FormData(form);
        for (const field of [
          "profile_picture", "transfer_letter", "admission_photo", "high_school_certificate", "high_school_transcript",
        ]) {
          const file = multipartPayload.get(field);
          if (file instanceof File && file.size === 0) multipartPayload.delete(field);
        }
        requestBody = multipartPayload;
      } else {
        requestBody = JSON.stringify(payload);
      }
      const saved = await apiRequest<RecordItem & { temporary_password?: string; username?: string }>(requestPath, token, {
        method: editingRecord ? "PATCH" : "POST",
        body: requestBody,
      });
      setNotice(
        editingRecord
          ? "Record updated."
          : section === "accounts" && saved.temporary_password
          ? `Account ${saved.username} created. Temporary password: ${saved.temporary_password}. Share it securely; it is shown only once.`
          : section === "accounts" && payload.password
          ? `Account ${saved.username} created with the password you set.`
          : "Record saved.",
      );
      setEditingRecord(null);
      form.reset();
      setFormResetKey((current) => current + 1);
      setLookupRefreshKey((current) => current + 1);
      await loadRecords();
    } catch (error) {
      setNotice(`Error: ${errorText(error)}`);
    }
  }

  async function deleteRecord(record: RecordItem) {
    const endpoint = endpointFor(section, mode);
    if (!endpoint) return;
    const label = String(record.full_name ?? record.name ?? record.title ?? record.id);
    if (!window.confirm(`Delete "${label}"? This cannot be undone.`)) return;
    try {
      await apiRequest(`${endpoint}/${record.id}`, token, { method: "DELETE" });
      if (editingRecord?.id === record.id) setEditingRecord(null);
      setFormResetKey((current) => current + 1);
      setNotice(`"${label}" deleted.`);
      await loadRecords();
      setLookupRefreshKey((current) => current + 1);
    } catch (error) {
      setNotice(`Error: ${errorText(error)}`);
    }
  }

  async function decideAdmission(id: number, status: "approved" | "rejected") {
    try {
      const result = await apiRequest<{ username?: string; temporary_password?: string }>(`admissions/${id}/decide`, token, {
        method: "POST",
        body: JSON.stringify({ status }),
      });
      setNotice(result.username && result.temporary_password
        ? `Application approved. Username: ${result.username}. Temporary password: ${result.temporary_password}. Share securely; shown only once.`
        : `Application ${status}.`);
      setLookupRefreshKey((current) => current + 1);
      await loadRecords();
    } catch (error) {
      setNotice(`Error: ${errorText(error)}`);
    }
  }

  async function openAdmissionDocument(id: number, kind: string) {
    try {
      await downloadAdmissionDocument(id, kind, token);
    } catch (error) {
      setNotice(`Error: ${errorText(error)}`);
    }
  }

  async function runWorkflowAction(actionSection: string, id: number, requestedAction?: string) {
    try {
      if (actionSection === "term-results" && mode === "school") {
        await apiRequest(`schools/term-results/${id}/calculate`, token, {
          method: "POST",
          body: JSON.stringify({}),
        });
        await apiRequest(`schools/term-results/${id}/publish`, token, {
          method: "POST",
          body: JSON.stringify({}),
        });
        setNotice("Term result calculated and published.");
      } else {
        const actionBySection: Record<string, string> = {
          registrations: "approve",
          grades: "submit",
          "grade-approvals": "approve",
        };
        const action = requestedAction ?? actionBySection[actionSection];
        if (!action) return;
        await apiRequest(`universities/${actionSection}/${id}/${action}`, token, {
          method: "POST",
          body: JSON.stringify({}),
        });
        setNotice("Workflow action completed.");
      }
      await loadRecords();
      setLookupRefreshKey((current) => current + 1);
    } catch (error) {
      setNotice(`Error: ${errorText(error)}`);
    }
  }

  function signOut() {
    localStorage.removeItem("omni-token");
    setToken("");
    setSection("overview");
    setRecords([]);
    setNotice("");
  }

  if (!token) {
    return (
      <LoginPage
        initialNotice={sessionNotice}
        onSignedIn={(accessToken) => {
          localStorage.setItem("omni-token", accessToken);
          setNotice("");
          setSessionNotice("");
          setToken(accessToken);
        }}
      />
    );
  }

  if (identityLoading || !user) {
    return <main className="loading-screen" role="status">Loading your secure workspace…</main>;
  }

  const navigation = getNavigation(mode, roleCodes);
  const activeItem = navigation.find((item) => item.id === section) ?? navigation[0];
  const pageTitle = activeItem?.label ?? "Overview";
  const subtitle = isPlatformAdmin
    ? section === "institutions"
      ? "Provision institutions, subscription plans, custom domains and tenant administrators."
      : section === "plans"
        ? "Create and manage subscription options available to institutions."
      : "Manage tenant setup while keeping private institutional records isolated."
    : `Manage ${pageTitle.toLowerCase()} for ${tenant?.name ?? "your institution"}.`;
  const allowRecordUpdate = canUpdateRecord(section, roleCodes);
  const allowRecordDelete = canDeleteRecord(section, roleCodes);
  const isSchoolAdmin = roleCodes.some((role) =>
    ["institution_admin", "principal"].includes(role),
  );
  const showTimetableBoard = section === "timetable"
    && mode === "school"
    && !isSchoolAdmin
    && roleCodes.some((role) =>
      ["teacher", "class_teacher", "subject_teacher", "pupil", "guardian"].includes(role),
    );

  return (
    <AppShell
      user={user}
      roleCodes={roleCodes}
      tenant={tenant}
      mode={mode}
      activeSection={section}
      title={pageTitle}
      subtitle={subtitle}
      notice={notice}
      onNavigate={setSection}
      onLogout={signOut}
      onDismissNotice={() => setNotice("")}
      onRefresh={isPlatformAdmin ? undefined : () => {
        void loadRecords();
        setLookupRefreshKey((current) => current + 1);
      }}
    >
      {isPlatformAdmin ? (
        <PlatformWorkspace
          token={token}
          section={section === "institutions" ? "institutions" : section === "plans" ? "plans" : "overview"}
          onNotice={setNotice}
        />
      ) : section === "overview" && mode ? (
        <InstitutionOverview
          mode={mode}
          students={records.length}
          roleCodes={roleCodes}
          onNavigate={setSection}
        />
      ) : (
        <section className="panel">
          <div className="panel-head">
            <div><h2>{pageTitle}</h2><p className="muted">{records.length} records shown</p></div>
            {loading && <span className="caption">Loading…</span>}
          </div>
          {showTimetableBoard && (
            <TimetableBoard records={records} lookups={lookups} />
          )}
          {!(section === "timetable" && mode === "school" && !allowRecordUpdate) && (
            <RecordTable
              rows={records}
              fields={section === "admissions" && mode
                ? fieldsBySection[`${mode}:admissions`]
                : section === "assessments" && mode === "university"
                ? ["course_offering", "title", "max_score", "weight_percent"]
                : fieldsBySection[section] ?? []}
              section={section}
              mode={mode ?? "school"}
              lookups={lookups}
              roleCodes={roleCodes}
              currentUserId={user.id}
              allowUpdate={allowRecordUpdate}
              allowDelete={allowRecordDelete}
              onEdit={(record) => {
                setEditingRecord(record);
                setFormResetKey((current) => current + 1);
              }}
              onDelete={deleteRecord}
              onDecision={decideAdmission}
              onAdmissionDocument={openAdmissionDocument}
              onWorkflowAction={runWorkflowAction}
              allowDecision={roleCodes.some((role) => ["institution_admin", "principal"].includes(role))}
            />
          )}
          {mode && (
            <RecordForm
              key={`${section}-${editingRecord?.id ?? "new"}-${formResetKey}`}
              section={section}
              mode={mode}
              roleCodes={roleCodes}
              studentRecordId={user.student_record}
              editingRecord={editingRecord}
              lookups={lookups}
              lookupLoading={lookupLoading}
              resetKey={formResetKey}
              onSubmit={createRecord}
              onCancelEdit={() => setEditingRecord(null)}
            />
          )}
        </section>
      )}
    </AppShell>
  );
}

export default App;

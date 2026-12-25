# Architecture and data model

## System architecture

```text
Browser (React/Vite) -> Nginx (static SPA + reverse proxy) -> Django REST Framework -> PostgreSQL
                                                             -> JWT authentication
```

The React application has dedicated platform, school, and university navigation. The platform administrator only sees Overview and Institutions; an institution user is resolved to the tenant attached to their account, and the interface uses that tenant's name, logo, and primary color. The API and relational database are authoritative for permissions and workflow rules; tenant filtering is applied in Django querysets, not trusted to the browser. `Tenant.mode` selects the institution's primary workflow.

The Django project separates shared identity/finance (`core`) from school (`schools`) and higher-education (`universities`) entities. Platform provisioning creates a tenant, optional plan and domain, and the first institution administrator in one transaction. The generated initial password is returned once and only its hash is stored.

## Data model overview

- `Plan` can be assigned to many tenants; each `TenantDomain` belongs to one tenant and has a globally unique hostname.
- `Tenant` owns user accounts and institution-scoped admissions, identity, enrollment, fee, and audit records.
- `Student` carries a per-tenant unique student ID, institution mode, current level/program, optional linked account/guardian, and enrollment history.
- School: `AcademicPeriod` represents a term; `TimetablePeriod` stores each school's named, ordered lesson slots and times. `SchoolTimetable` lessons reference one configured slot. `schools` also owns grade levels, class sections, year-specific pupil placements, subjects, assignments, attendance, assessments, marks, term results, and promotion decisions.
- University: `AcademicPeriod` represents a semester; `universities` owns faculties, departments, programs, curriculum versions, courses, prerequisites, offerings, registrations, assessments, grades, approvals, transcripts, and graduation clearances.
- Finance: `Invoice` belongs to a student and optional fee plan; `Payment` entries are append-only through the API and outstanding balance is computed from all payments.
- `AuditEvent` records selected high-impact workflow actions.

The schema includes the challenge's minimum shared, school, and university entities plus platform plans and custom domains. Presence of an entity or API endpoint does not imply a complete end-to-end screen or production-ready workflow; see `roles-and-rules.md` for current limitations.

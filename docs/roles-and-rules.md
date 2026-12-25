# Role matrix and business rules

## Platform and tenant access

| Role | Scope and responsibility |
|---|---|
| Platform super administrator | Provisions institutions, assigns subscription plans/domains, and creates the first institution administrator. May list institution setup metadata; private student, admissions, finance, and academic-record APIs deny platform access. |
| Institution administrator / registrar | Manages records within its assigned tenant: admissions, student administration, academic periods, staff accounts, and institution settings. Cannot change the tenant's mode, subscription plan, or active status. |
| School principal | Second-level school administrator. Can provision teacher, guardian, pupil, and finance accounts, manage school academic structures, and handle admissions/results/promotion workflows. Cannot appoint another principal or an institution administrator. |
| Teacher | One school account role. Assigning the teacher as a class section's homeroom teacher grants class-teacher access; assigning them to a subject grants subject-teacher access. Teachers see only their assigned classes, rosters, subjects and timetable. Subject teachers record lesson attendance, assessments and marks for their assignments; class teachers record daily roll call, view all marks for their homeroom class and edit only homeroom remarks on unpublished term reports. Teachers cannot publish reports or delete academic records. |
| Guardian / pupil | Guardians can submit and track their own admission applications and access linked-child records on endpoints that implement those scopes; pupils access their own records where supported. |
| University dean / department head | University-domain administration and approval according to the resource's allowed-role policy. |
| Lecturer | Access to assigned course offerings, assessments, and grades; submitted/approved grades follow the approval workflow. |
| Academic adviser | Reviews pending university registrations and supported student academic records. |
| Finance officer | Manages fee plans, invoices, and payments within the assigned tenant. |
| University student | Accesses own registration, grade, transcript, and finance records where supported. |

Platform navigation is intentionally limited to **Overview** and **Institutions**. Tenant creation accepts one institution contact email, optional plan and domain, and the initial administrator's name, username, and email. The API generates an initial password and returns it once to the platform administrator; it stores only the password hash. Share that credential securely.

## Enforced assumptions

- Institution-owned records are scoped to the authenticated tenant; cross-tenant references are rejected.
- A platform administrator can provision tenants, plans, domains, and tenant administrators but cannot access private student or academic APIs.
- Every account belongs to one tenant; account creation creates role-appropriate staff, guardian, or pupil profiles. Temporary passwords are generated server-side and returned only in the create response.
- A principal may create teachers, guardians, pupils, and finance officers, but may not grant their own role or institution-administrator privileges. Class-teacher and subject-teacher access is derived from class and subject assignments rather than separate user roles.
- Tenant mode is selected at provisioning and cannot be changed by institution staff.
- School administrators and principals configure timetable periods, including each period's name, index, and start/end times; teachers and pupils can read the configuration through their timetable views.
- A student ID, course code, domain, and plan code are unique within their documented scope.
- School subject-teacher queries are limited to assigned subjects/classes and class-teacher queries to homeroom classes; legacy generic attendance/grade endpoints do not grant teacher access.
- Guardians can read only linked pupil records and published term reports. Finance accounts use the fee workflows and a limited student directory for invoice creation, not general staff, attendance or grade records.
- School attendance, assessment, term-result, and promotion resources are separate from university semester registration, course credits, grade approval, and transcript records.
- University registration validates tenant and mode, prerequisites, duplicate registration, offering capacity, credit limits, registration dates, and timetable conflicts.
- University students may drop their own pending or registered course only before the semester add/drop deadline; administrators may perform the same action within their tenant.
- School promotion requires published results for the relevant academic year.
- Approved university grades are locked; grade approval creates transcript entries.
- Payments must be positive and cannot exceed invoice balance. Payment integration is a mock ledger, not a payment processor.

## Known gaps and priorities

1. Extend school class-placement integration across class rosters, attendance, and term reports, and broaden testing of historical placements.
2. Expand automated tests across every role, tenant boundary, workflow transition, and interface.
3. Implement secure password recovery/MFA, email-backed invitations and account recovery, and a forced change for the one-time initial administrator password.
4. Expand guardian self-service beyond admission submission and supported linked-child records; implement document upload/export, downloadable report cards/transcripts, and CSV/PDF reporting.
5. Add complete dashboards, fee discounts/scholarships/arrears reports, and university academic standing, repeat-course, and degree-audit policies.
6. Configure production security headers, HTTPS, backups, email delivery, rate limits, and deployment secrets.

The remaining items are not represented as complete merely because database models or routes exist.

# ER diagram

```mermaid
erDiagram
    PLAN o|--o{ TENANT : assigned
    TENANT ||--o{ TENANT_DOMAIN : owns
    TENANT ||--o{ USER : contains
    TENANT ||--o{ PERSON : profiles
    TENANT ||--o{ APPLICATION : receives
    TENANT ||--o{ STUDENT : enrolls
    TENANT ||--o{ ACADEMIC_PERIOD : schedules
    TENANT ||--o{ FEE_PLAN : defines
    TENANT ||--o{ INVOICE : issues
    TENANT ||--o{ AUDIT_EVENT : records
    PERSON o|--o| USER : account
    USER }o--o{ ROLE : assigned
    ROLE }o--o{ PERMISSION : grants
    APPLICATION ||--o| STUDENT : "approval creates"
    STUDENT ||--o{ ENROLLMENT : enrolls
    STUDENT ||--o{ GUARDIAN_LINK : linked
    GUARDIAN ||--o{ GUARDIAN_LINK : supervises
    PERSON ||--o| GUARDIAN : profile
    PERSON ||--o| STAFF : profile

    GRADE_LEVEL ||--o{ CLASS_SECTION : groups
    CLASS_SECTION ||--o{ PUPIL_CLASS_PLACEMENT : contains
    STUDENT ||--o{ PUPIL_CLASS_PLACEMENT : placed
    CLASS_SECTION ||--o{ CLASS_ASSIGNMENT : assigns
    SUBJECT ||--o{ CLASS_ASSIGNMENT : taught
    STAFF ||--o{ CLASS_ASSIGNMENT : teaches
    TENANT ||--o{ TIMETABLE_PERIOD : configures
    TIMETABLE_PERIOD ||--o{ SCHOOL_TIMETABLE : defines
    CLASS_SECTION ||--o{ SCHOOL_TIMETABLE : schedules
    STUDENT ||--o{ PUPIL_ATTENDANCE : attends
    SCHOOL_ASSESSMENT ||--o{ SCHOOL_MARK : evaluates
    STUDENT ||--o{ SCHOOL_MARK : receives
    STUDENT ||--o{ TERM_RESULT : receives
    CLASS_SECTION ||--o{ TERM_RESULT : reports
    STUDENT ||--o{ PROMOTION_DECISION : advances

    FACULTY ||--o{ DEPARTMENT : contains
    DEPARTMENT ||--o{ PROGRAM : offers
    PROGRAM ||--o{ CURRICULUM : versions
    DEPARTMENT ||--o{ UNIVERSITY_COURSE : owns
    UNIVERSITY_COURSE ||--o{ COURSE_OFFERING : scheduled
    SEMESTER ||--o{ COURSE_OFFERING : offers
    STUDENT ||--o{ COURSE_REGISTRATION : registers
    COURSE_OFFERING ||--o{ COURSE_REGISTRATION : enrolls
    COURSE_REGISTRATION ||--o| UNIVERSITY_GRADE : graded
    COURSE_OFFERING ||--o{ GRADE_APPROVAL : reviewed
    STUDENT ||--o{ TRANSCRIPT_ENTRY : records
    STUDENT ||--o{ GRADUATION_CLEARANCE : clears

    STUDENT ||--o{ INVOICE : billed
    FEE_PLAN o|--o{ INVOICE : prices
    INVOICE ||--o{ PAYMENT : settled_by
    USER o|--o{ AUDIT_EVENT : performs
```

School-year pupil placement is modeled separately from the university semester registration model so historical class placement remains distinct from course-credit history.

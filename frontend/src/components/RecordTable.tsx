import { RecordItem } from "../types";
import { InstitutionMode } from "../types";
import { relatedLabel, relationLookups } from "../data/recordOptions";

type RecordTableProps = {
  rows: RecordItem[];
  fields: string[];
  section: string;
  mode: InstitutionMode;
  lookups: Record<string, RecordItem[]>;
  roleCodes: string[];
  currentUserId: number;
  allowUpdate: boolean;
  allowDelete: boolean;
  onEdit: (row: RecordItem) => void;
  onDelete: (row: RecordItem) => void;
  onDecision: (id: number, status: "approved" | "rejected") => void;
  onAdmissionDocument: (id: number, kind: string) => void;
  onWorkflowAction: (section: string, id: number, action?: string) => void;
  allowDecision: boolean;
};

function displayValue(value: unknown, section: string, field: string, lookups: Record<string, RecordItem[]>) {
  if (section === "accounts" && field === "role" && value === "teacher") return "Teacher";
  if (section === "periods" && field === "is_current" && typeof value === "boolean") {
    return value ? "Yes" : "No";
  }
  if (relationField(section, field) && value !== null && value !== undefined && value !== "") {
    return relatedLabel(section, field, value, lookups);
  }
  if (value === null || value === undefined || value === "") return "—";
  if (section === "grades" && field === "assessment_scores_json" && typeof value === "object") {
    return Object.entries(value as Record<string, unknown>)
      .map(([assessmentId, score]) => {
        const assessment = lookups.assessments?.find(
          (item) => String(item.id) === assessmentId,
        );
        return `${assessment?.title ?? "Assessment"}: ${String(score)}`;
      })
      .join(", ") || "—";
  }
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

function relationField(section: string, field: string) {
  return Boolean(relationLookups[section]?.[field]);
}

export default function RecordTable({
  rows,
  fields,
  section,
  mode,
  lookups,
  roleCodes,
  currentUserId,
  allowUpdate,
  allowDelete,
  onEdit,
  onDelete,
  onDecision,
  onAdmissionDocument,
  onWorkflowAction,
  allowDecision,
}: RecordTableProps) {
  const canApproveRegistration = roleCodes.some((role) => ["institution_admin", "adviser"].includes(role));
  const canDropRegistration = roleCodes.some((role) => ["institution_admin", "uni_student"].includes(role));
  const canSubmitGrade = roleCodes.some((role) => ["institution_admin", "dept_head", "lecturer"].includes(role));
  const canApproveGrades = roleCodes.some((role) => ["institution_admin", "dean", "dept_head"].includes(role));
  const canManageResults = roleCodes.some((role) => ["institution_admin", "principal"].includes(role));
  const hasWorkflowActions = mode === "university" && (
    (section === "registrations" && (canApproveRegistration || canDropRegistration))
    || (section === "grades" && canSubmitGrade)
    || (section === "grade-approvals" && canApproveGrades)
  ) || (mode === "school" && section === "term-results" && canManageResults);
  const hasActions = (section === "admissions" && allowDecision) || hasWorkflowActions;
  const hasManage = allowUpdate || allowDelete;

  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            {fields.map((field) => <th key={field}>{field.split("_").join(" ")}</th>)}
            {hasActions && <th>Actions</th>}
            {hasManage && <th>Manage</th>}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id}>
            {fields.map((field) => (
              <td key={field}>
                {section === "admissions" && mode === "university" && field.startsWith("has_")
                  ? row[field]
                    ? <button type="button" onClick={() => onAdmissionDocument(row.id, field.slice(4))}>Download</button>
                    : "—"
                  : section === "admissions"
                  && mode === "school"
                  && ["profile_picture", "transfer_letter"].includes(field)
                  && typeof row[field] === "string"
                  && row[field]
                  ? field === "profile_picture"
                    ? (
                      <a href={String(row[field])} target="_blank" rel="noreferrer">
                        <img
                          className="admission-photo"
                          src={String(row[field])}
                          alt="Pupil profile"
                        />
                      </a>
                    )
                    : (
                      <a href={String(row[field])} target="_blank" rel="noreferrer">
                        View letter
                      </a>
                    )
                  : displayValue(row[field], section, field, lookups)}
              </td>
            ))}
              {section === "admissions" && allowDecision && (
                <td className="row-actions">
                  <button disabled={row.status !== "pending"} onClick={() => onDecision(row.id, "approved")}>Approve</button>
                  <button disabled={row.status !== "pending"} onClick={() => onDecision(row.id, "rejected")}>Reject</button>
                </td>
              )}
              {section === "registrations" && mode === "university" && (canApproveRegistration || canDropRegistration) && (
                <td className="row-actions">
                  {(() => {
                    const canApprove = row.status === "pending_adviser" && canApproveRegistration;
                    const canDrop = ["pending_adviser", "registered"].includes(String(row.status))
                      && canDropRegistration;
                    return (
                      <button
                        disabled={!canApprove && !canDrop}
                        onClick={() => onWorkflowAction(section, row.id, canApprove ? "approve" : "drop")}
                      >
                        {canApprove ? "Approve" : canDrop ? "Drop" : String(row.status ?? "Reviewed")}
                      </button>
                    );
                  })()}
                </td>
              )}
              {section === "grades" && mode === "university" && canSubmitGrade && (
                <td className="row-actions">
                  <button
                    disabled={row.status !== "draft"}
                    onClick={() => onWorkflowAction(section, row.id)}
                  >
                    {row.status === "draft" ? "Submit grade" : String(row.status ?? "Submitted")}
                  </button>
                </td>
              )}
              {section === "grade-approvals" && mode === "university" && canApproveGrades && (
                <td className="row-actions">
                  <button
                    disabled={row.status !== "pending"}
                    onClick={() => onWorkflowAction(section, row.id)}
                  >
                    {row.status === "pending" ? "Approve grades" : String(row.status ?? "Reviewed")}
                  </button>
                </td>
              )}
              {section === "term-results" && mode === "school" && canManageResults && (
                <td className="row-actions">
                  <button
                    disabled={Boolean(row.is_published)}
                    onClick={() => onWorkflowAction(section, row.id)}
                  >
                    {row.is_published ? "Published" : "Calculate & publish"}
                  </button>
                </td>
              )}
              {hasManage && (
                <td className="row-actions">
                  {(() => {
                    const protectedAccount = section === "accounts" && (
                      row.id === currentUserId
                      || row.role === "institution_admin"
                      || (roleCodes.includes("principal") && row.role === "principal")
                    );
                    const cannotDeleteAccount = section === "accounts"
                      && ["guardian", "pupil", "uni_student"].includes(String(row.role));
                    const immutable = protectedAccount
                      || (section === "admissions" && mode === "university" && row.status !== "pending")
                      || (section === "term-results" && Boolean(row.is_published))
                      || (section === "grades" && mode === "university" && row.status !== "draft");
                    return (
                      <>
                  {allowUpdate && (
                    <button
                      disabled={immutable}
                      onClick={() => onEdit(row)}
                    >
                      Edit
                    </button>
                  )}
                  {allowDelete && (
                    <button
                      className="danger"
                      disabled={immutable || cannotDeleteAccount}
                      onClick={() => onDelete(row)}
                    >
                      Delete
                    </button>
                  )}
                      </>
                    );
                  })()}
                </td>
              )}
            </tr>
          ))}
          {!rows.length && (
            <tr>
              <td className="empty" colSpan={fields.length + (hasActions ? 1 : 0) + (hasManage ? 1 : 0)}>
                No records found.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}

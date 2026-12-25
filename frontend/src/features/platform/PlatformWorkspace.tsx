import { FormEvent, useCallback, useEffect, useState } from "react";

import { apiRequest } from "../../api/client";
import { Plan, ProvisionedTenant, Tenant } from "../../types";

type PlatformWorkspaceProps = {
  token: string;
  section: "overview" | "institutions" | "plans";
  onNotice: (message: string) => void;
};

type ListResponse<T> = T[] | { results?: T[] };

function rowsFrom<T>(response: ListResponse<T>) {
  return Array.isArray(response) ? response : response.results ?? [];
}

export default function PlatformWorkspace({
  token,
  section,
  onNotice,
}: PlatformWorkspaceProps) {
  const [tenants, setTenants] = useState<Tenant[]>([]);
  const [plans, setPlans] = useState<Plan[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [credentials, setCredentials] = useState<ProvisionedTenant["tenant_administrator"] | null>(null);
  const [editingTenant, setEditingTenant] = useState<Tenant | null>(null);
  const [editingPlan, setEditingPlan] = useState<Plan | null>(null);
  const [planForm, setPlanForm] = useState({
    name: "",
    code: "",
    monthly_price: "",
    max_students: "",
    max_staff: "",
  });

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [tenantResponse, planResponse] = await Promise.all([
        apiRequest<ListResponse<Tenant>>("tenants", token),
        apiRequest<ListResponse<Plan>>("plans", token),
      ]);
      setTenants(rowsFrom(tenantResponse));
      setPlans(rowsFrom(planResponse));
    } catch (error) {
      onNotice(`Error: ${error instanceof Error ? error.message : "Could not load platform records."}`);
    } finally {
      setLoading(false);
    }
  }, [onNotice, token]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function createInstitution(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const payload = new FormData(form);
    if (!editingTenant && !payload.get("plan")) payload.delete("plan");
    const logoImage = payload.get("logo_image");
    if (logoImage instanceof File && !logoImage.name) payload.delete("logo_image");

    setSaving(true);
    setCredentials(null);
    try {
      const requestPath = editingTenant ? `tenants/${editingTenant.id}` : "tenants";
      const saved = await apiRequest<ProvisionedTenant | Tenant>(requestPath, token, {
        method: editingTenant ? "PATCH" : "POST",
        body: payload,
      });
      setCredentials("tenant_administrator" in saved ? saved.tenant_administrator : null);
      setEditingTenant(null);
      form.reset();
      onNotice(editingTenant
        ? `Institution "${saved.name}" updated.`
        : `Institution "${saved.name}" was created with its tenant administrator.`);
      await loadData();
    } catch (error) {
      onNotice(`Error: ${error instanceof Error ? error.message : "Could not save institution."}`);
    } finally {
      setSaving(false);
    }
  }

  async function createPlan(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    try {
      const requestPlan = {
        ...planForm,
        monthly_price: Number(planForm.monthly_price || 0),
        max_students: planForm.max_students ? Number(planForm.max_students) : null,
        max_staff: planForm.max_staff ? Number(planForm.max_staff) : null,
        ...(!editingPlan ? { features: [], is_active: true } : {}),
      };
      await apiRequest<Plan>(editingPlan ? `plans/${editingPlan.id}` : "plans", token, {
        method: editingPlan ? "PATCH" : "POST",
        body: JSON.stringify(requestPlan),
      });
      setEditingPlan(null);
      setPlanForm({ name: "", code: "", monthly_price: "", max_students: "", max_staff: "" });
      onNotice(editingPlan ? "Subscription plan updated." : "Subscription plan created.");
      await loadData();
    } catch (error) {
      onNotice(`Error: ${error instanceof Error ? error.message : "Could not save plan."}`);
    } finally {
      setSaving(false);
    }
  }

  function editPlan(plan: Plan) {
    setEditingPlan(plan);
    setPlanForm({
      name: plan.name,
      code: plan.code,
      monthly_price: plan.monthly_price,
      max_students: plan.max_students === null ? "" : String(plan.max_students),
      max_staff: plan.max_staff === null ? "" : String(plan.max_staff),
    });
  }

  async function deletePlan(plan: Plan) {
    if (!window.confirm(`Delete plan "${plan.name}"? Institutions using it will become unassigned.`)) return;
    setSaving(true);
    try {
      await apiRequest(`plans/${plan.id}`, token, { method: "DELETE" });
      if (editingPlan?.id === plan.id) {
        setEditingPlan(null);
        setPlanForm({ name: "", code: "", monthly_price: "", max_students: "", max_staff: "" });
      }
      onNotice(`Plan "${plan.name}" deleted.`);
      await loadData();
    } catch (error) {
      onNotice(`Error: ${error instanceof Error ? error.message : "Could not delete plan."}`);
    } finally {
      setSaving(false);
    }
  }

  async function deleteInstitution(tenant: Tenant) {
    const confirmation = window.prompt(`Deleting "${tenant.name}" permanently removes its institution data. Type "${tenant.slug}" to confirm.`);
    if (confirmation !== tenant.slug) return;
    setSaving(true);
    try {
      await apiRequest(`tenants/${tenant.id}`, token, { method: "DELETE" });
      if (editingTenant?.id === tenant.id) setEditingTenant(null);
      onNotice(`Institution "${tenant.name}" and its data were deleted.`);
      await loadData();
    } catch (error) {
      onNotice(`Error: ${error instanceof Error ? error.message : "Could not delete institution."}`);
    } finally {
      setSaving(false);
    }
  }

  if (section === "overview") {
    return (
      <>
        <div className="stat-grid">
          <div className="stat-card platform-stat"><span className="stat-label">Institutions</span><strong>{tenants.length}</strong><span className="stat-detail">Provisioned tenants</span></div>
          <div className="stat-card platform-stat"><span className="stat-label">Active plans</span><strong>{plans.filter((plan) => plan.is_active).length}</strong><span className="stat-detail">Subscription options</span></div>
          <div className="stat-card platform-stat"><span className="stat-label">School tenants</span><strong>{tenants.filter((tenant) => tenant.mode === "school").length}</strong><span className="stat-detail">Primary and secondary</span></div>
          <div className="stat-card platform-stat"><span className="stat-label">University tenants</span><strong>{tenants.filter((tenant) => tenant.mode === "university").length}</strong><span className="stat-detail">Higher education</span></div>
        </div>
        <section className="panel welcome">
          <div className="welcome-icon" aria-hidden="true">⌂</div>
          <div>
            <p className="eyebrow">PLATFORM OPERATIONS</p>
            <h2>Provision institutions, not student records.</h2>
            <p className="muted">
              Platform access is limited to tenant setup, subscription plans and domains.
              Private student and academic records remain within each institution.
            </p>
            <button className="primary compact" onClick={() => onNotice("Select Institutions in the platform menu to provision a tenant.")}>
              Platform access boundary <span>✓</span>
            </button>
          </div>
        </section>
      </>
    );
  }

  if (section === "plans") {
    return (
      <div className="platform-grid">
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>Subscription plans</h2>
              <p className="muted">{loading ? "Loading…" : `${plans.length} plans available`}</p>
            </div>
          </div>
          <div className="plan-list">
            {plans.map((plan) => (
              <div className="plan-row" key={plan.id}>
                <div>
                  <strong>{plan.name}</strong>
                  <small>{plan.code} · {plan.is_active ? "Active" : "Inactive"}</small>
                  <small>
                    {plan.max_students === null ? "Unlimited students" : `Up to ${plan.max_students} students`}
                    {" · "}
                    {plan.max_staff === null ? "Unlimited staff" : `Up to ${plan.max_staff} staff`}
                  </small>
                </div>
                <strong>{plan.monthly_price}/month</strong>
                <div className="row-actions">
                  <button type="button" onClick={() => editPlan(plan)}>Edit</button>
                  <button type="button" className="danger" disabled={saving} onClick={() => deletePlan(plan)}>Delete</button>
                </div>
              </div>
            ))}
            {!loading && plans.length === 0 && <p className="muted">No subscription plans yet.</p>}
          </div>
        </section>

        <section className="panel">
          <div className="panel-head">
            <div><h2>Create a subscription plan</h2><p className="muted">Plans can be assigned while provisioning an institution.</p></div>
          </div>
          <form className="record-form" onSubmit={createPlan}>
            <h3>{editingPlan ? "Update subscription plan" : "Create a subscription plan"}</h3>
            <div className="form-grid">
              <label>Plan name<input name="name" value={planForm.name} onChange={(event) => setPlanForm((current) => ({ ...current, name: event.target.value }))} required /></label>
              <label>Plan code<input name="code" value={planForm.code} onChange={(event) => setPlanForm((current) => ({ ...current, code: event.target.value }))} required pattern="[a-z0-9]+(?:-[a-z0-9]+)*" /></label>
              <label>Monthly price<input name="monthly_price" type="number" min="0" step="0.01" value={planForm.monthly_price} onChange={(event) => setPlanForm((current) => ({ ...current, monthly_price: event.target.value }))} required /></label>
              <label>Maximum students<input name="max_students" type="number" min="1" value={planForm.max_students} onChange={(event) => setPlanForm((current) => ({ ...current, max_students: event.target.value }))} /></label>
              <label>Maximum staff<input name="max_staff" type="number" min="1" value={planForm.max_staff} onChange={(event) => setPlanForm((current) => ({ ...current, max_staff: event.target.value }))} /></label>
            </div>
            <button className="primary compact" type="submit" disabled={saving}>
              {saving ? "Saving…" : editingPlan ? "Update plan" : "Create plan"} <span>→</span>
            </button>
            {editingPlan && <button className="outline compact" type="button" onClick={() => {
              setEditingPlan(null);
              setPlanForm({ name: "", code: "", monthly_price: "", max_students: "", max_staff: "" });
            }}>Cancel</button>}
          </form>
        </section>
      </div>
    );
  }

  return (
    <div className="platform-grid">
      <section className="panel">
        <div className="panel-head"><div><h2>Create institution</h2><p className="muted">Provision a tenant and its administrator in one step.</p></div></div>
        <form key={editingTenant?.id ?? "new"} className="record-form platform-form" onSubmit={createInstitution}>
          <h3>{editingTenant ? "Update institution" : "Institution details"}</h3>
          <div className="form-grid">
            <label>Institution name<input name="name" defaultValue={editingTenant?.name} required maxLength={180} /></label>
            <label>URL slug<input name="slug" defaultValue={editingTenant?.slug} required pattern="[a-z0-9]+(?:-[a-z0-9]+)*" /></label>
            <label>Institution type<select name="mode" defaultValue={editingTenant?.mode ?? "school"} disabled={Boolean(editingTenant)}><option value="school">School (K–12)</option><option value="university">College / university</option></select></label>
            <label>Contact email<input name="contact_email" type="email" defaultValue={editingTenant?.contact_email} required={!editingTenant} autoComplete="organization" /></label>
            <label>Contact phone<input name="contact_phone" type="tel" defaultValue={editingTenant?.contact_phone} /></label>
            {!editingTenant && <label>Custom domain<input name="domain" placeholder="school.example.com" /></label>}
            <label>Subscription plan<select name="plan" defaultValue={editingTenant?.plan ? String(editingTenant.plan) : ""}><option value="">No plan selected</option>{plans.filter((plan) => plan.is_active).map((plan) => <option value={plan.id} key={plan.id}>{plan.name} · {plan.monthly_price}/month</option>)}</select></label>
            <label>Institution logo<input name="logo_image" type="file" accept="image/png,image/jpeg,image/webp" /></label>
            <label>Brand color<input name="primary_color" type="color" defaultValue={editingTenant?.primary_color ?? "#00bfff"} /></label>
          </div>
          {!editingTenant && (
            <>
              <h3>Tenant administrator account</h3>
              <p className="muted">Set an initial password (at least 12 characters) or leave it blank to generate one. It is shown only once after creation.</p>
              <div className="form-grid">
                <label>First name<input name="administrator_first_name" required autoComplete="given-name" /></label>
                <label>Last name<input name="administrator_last_name" required autoComplete="family-name" /></label>
                <label>Username<input name="administrator_username" required autoComplete="off" /></label>
                <label>Administrator email<input name="administrator_email" type="email" required autoComplete="email" /></label>
                <label>Initial password<input name="administrator_password" type="password" minLength={12} autoComplete="new-password" /></label>
              </div>
            </>
          )}
          <button className="primary compact" type="submit" disabled={saving}>
            {saving ? "Saving…" : editingTenant ? "Update institution" : "Create institution"} <span>→</span>
          </button>
          {editingTenant && <button className="outline compact" type="button" onClick={() => setEditingTenant(null)}>Cancel</button>}
        </form>
        {credentials && (
          <div className="notice credentials" role="status">
            <div>
              <strong>Administrator created — save these credentials now</strong>
              <p>Username: <code>{credentials.username}</code> · Email: <code>{credentials.email}</code></p>
              <p>Initial password: <code>{credentials.temporary_password}</code></p>
              <small>This password is only shown in this response. It is not stored in plain text.</small>
            </div>
            <button onClick={() => setCredentials(null)} aria-label="Dismiss credentials">×</button>
          </div>
        )}
      </section>

      <section className="panel institution-list-panel">
        <div className="panel-head"><div><h2>Institutions</h2><p className="muted">{loading ? "Loading…" : `${tenants.length} tenants`}</p></div></div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Institution</th><th>Type</th><th>Plan</th><th>Domain</th><th>Status</th><th>Manage</th></tr></thead>
            <tbody>
              {tenants.map((tenant) => (
                <tr key={tenant.id}>
                  <td>{tenant.name}<small className="table-subtitle">{tenant.slug}</small></td>
                  <td>{tenant.mode === "school" ? "School" : "University"}</td>
                  <td>{tenant.plan_name || "Unassigned"}</td>
                  <td>{tenant.domains?.join(", ") || "Not configured"}</td>
                  <td>{tenant.is_active ? "Active" : "Inactive"}</td>
                  <td className="row-actions">
                    <button type="button" onClick={() => {
                      setEditingTenant(tenant);
                      setCredentials(null);
                      window.scrollTo({ top: 0, behavior: "smooth" });
                    }}>Edit</button>
                    <button type="button" className="danger" disabled={saving} onClick={() => deleteInstitution(tenant)}>Delete</button>
                  </td>
                </tr>
              ))}
              {!loading && tenants.length === 0 && <tr><td className="empty" colSpan={6}>No institutions have been provisioned.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

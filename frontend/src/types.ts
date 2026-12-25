export type InstitutionMode = "school" | "university";

export type Tenant = {
  id: number;
  name: string;
  slug: string;
  mode: InstitutionMode;
  primary_color: string;
  logo_url: string;
  contact_email: string;
  contact_phone: string;
  address: string;
  plan: number | null;
  plan_name: string;
  domains: string[];
  is_active: boolean;
};

export type CurrentUser = {
  id: number;
  username: string;
  role: string;
  role_codes?: string[];
  tenant: number | null;
  institution: string | null;
  student_record: number | null;
};

export type RecordItem = { id: number; [key: string]: unknown };

export type Plan = {
  id: number;
  code: string;
  name: string;
  monthly_price: string;
  max_students: number | null;
  max_staff: number | null;
  is_active: boolean;
};

export type ProvisionedTenant = Tenant & {
  tenant_administrator: {
    username: string;
    email: string;
    temporary_password: string;
  };
};

import { getNavigation } from "../config/navigation";
import { InstitutionMode, Tenant } from "../types";

type SidebarProps = {
  username: string;
  roleCodes: string[];
  mode: InstitutionMode | null;
  tenant: Tenant | null;
  activeSection: string;
  onNavigate: (section: string) => void;
  onLogout: () => void;
};

function roleLabel(role: string) {
  return role.split("_").join(" ");
}

export default function Sidebar({
  username,
  roleCodes,
  mode,
  tenant,
  activeSection,
  onNavigate,
  onLogout,
}: SidebarProps) {
  const navigation = getNavigation(mode, roleCodes);
  const isPlatformAdmin = roleCodes.includes("platform_admin");
  const primaryRole = roleCodes.find((role) => role !== "platform_admin") ?? roleCodes[0] ?? "";
  const logo = !isPlatformAdmin && tenant?.logo_url
    ? tenant.logo_url
    : "/omniteckno-logo.png";

  return (
    <aside className="sidebar">
      <a className="brand" href="#" aria-label="OmniEducation home">
        <img className="brand-logo" src={logo} alt={tenant?.name ?? "OmniTeckno"} />
        {!tenant?.logo_url && <span className="brand-light">Education</span>}
      </a>
      {tenant && (
        <div className="tenant-switch">
          <span className="caption">YOUR INSTITUTION</span>
          <strong className="sidebar-tenant-name">{tenant.name}</strong>
          <small>{tenant.slug}</small>
        </div>
      )}
      <nav aria-label="Main navigation">
        <span className="caption nav-caption">{isPlatformAdmin ? "PLATFORM" : "WORKSPACE"}</span>
        {navigation.map((item) => (
          <button
            key={item.id}
            className={`nav-item ${activeSection === item.id ? "active" : ""}`}
            onClick={() => onNavigate(item.id)}
            aria-current={activeSection === item.id ? "page" : undefined}
          >
            <span className="nav-icon" aria-hidden="true">{item.icon}</span>
            {item.label}
          </button>
        ))}
      </nav>
      <div className="sidebar-bottom">
        <div className="avatar">{username.slice(0, 2).toUpperCase()}</div>
        <div className="sidebar-user">
          <strong>{username}</strong>
          <small>{roleLabel(primaryRole)}</small>
        </div>
        <button className="logout" onClick={onLogout} aria-label="Sign out">↗</button>
      </div>
    </aside>
  );
}

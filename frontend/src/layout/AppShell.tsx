import { ReactNode } from "react";

import Sidebar from "./Sidebar";
import { CurrentUser, InstitutionMode, Tenant } from "../types";

type AppShellProps = {
  user: CurrentUser;
  roleCodes: string[];
  tenant: Tenant | null;
  mode: InstitutionMode | null;
  activeSection: string;
  title: string;
  subtitle: string;
  notice: string;
  onNavigate: (section: string) => void;
  onLogout: () => void;
  onDismissNotice: () => void;
  onRefresh?: () => void;
  children: ReactNode;
};

export default function AppShell({
  user,
  roleCodes,
  tenant,
  mode,
  activeSection,
  title,
  subtitle,
  notice,
  onNavigate,
  onLogout,
  onDismissNotice,
  onRefresh,
  children,
}: AppShellProps) {
  const isPlatformAdmin = roleCodes.includes("platform_admin");
  const brandColor = tenant?.primary_color ?? "#00BFFF";

  return (
    <div className="app-shell" style={{ "--tenant-color": brandColor } as React.CSSProperties}>
      <Sidebar
        username={user.username}
        roleCodes={roleCodes}
        mode={mode}
        tenant={tenant}
        activeSection={activeSection}
        onNavigate={onNavigate}
        onLogout={onLogout}
      />
      <main className="main-content">
        <header className="topbar">
          <div>
            <span className="breadcrumb">{isPlatformAdmin ? "Platform /" : `${tenant?.name ?? "Workspace"} /`}</span>
            {" "}{title}
          </div>
          <div className="top-actions">
            {mode && <span className="mode-pill">{mode === "school" ? "K–12 SCHOOL" : "HIGHER EDUCATION"}</span>}
            <span className="avatar" aria-label={`${user.username} account`}>
              {user.username.slice(0, 2).toUpperCase()}
            </span>
          </div>
        </header>
        <div className="page">
          <div className="page-heading">
            <div>
              <p className="eyebrow">{tenant?.name ?? "OMNIEDUCATION PLATFORM"}</p>
              <h1>{title}</h1>
              <p className="muted">{subtitle}</p>
            </div>
            {onRefresh && (
              <button className="outline" onClick={onRefresh}>↻ <span>Refresh</span></button>
            )}
          </div>
          {notice && (
            <div className={`notice ${notice.startsWith("Error:") ? "error" : ""}`} role="status">
              <span>{notice}</span>
              <button onClick={onDismissNotice} aria-label="Dismiss message">×</button>
            </div>
          )}
          {children}
          <footer>© 2026 OmniTeckno <span>·</span> OmniEducation platform</footer>
        </div>
      </main>
    </div>
  );
}

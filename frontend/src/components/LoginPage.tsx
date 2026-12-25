import { FormEvent, useState } from "react";

import { signIn } from "../api/client";

type LoginPageProps = {
  onSignedIn: (token: string) => void;
  initialNotice?: string;
};

export default function LoginPage({ onSignedIn, initialNotice = "" }: LoginPageProps) {
  const [username, setUsername] = useState("schooladmin");
  const [password, setPassword] = useState("");
  const [notice, setNotice] = useState(initialNotice);
  const [submitting, setSubmitting] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitting(true);
    setNotice("");
    try {
      const response = await signIn(username, password);
      onSignedIn(response.access);
      setNotice("");
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Sign in failed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="login-shell">
      <section className="login-card">
        <div className="login-logo">
          <img src="/omniteckno-logo.png" alt="OmniTeckno" />
        </div>
        <p className="eyebrow">OMNITECKNO · OMNIEDUCATION</p>
        <h1>Welcome back</h1>
        <p className="muted">Sign in to your institution workspace.</p>
        <form onSubmit={submit} className="stack">
          <label>
            Username
            <input
              value={username}
              onChange={(event) => setUsername(event.target.value)}
              autoComplete="username"
              required
            />
          </label>
          <label>
            Password
            <input
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              autoComplete="current-password"
              required
            />
          </label>
          <button className="primary" type="submit" disabled={submitting}>
            {submitting ? "Signing in…" : "Sign in"} <span>→</span>
          </button>
        </form>
        {notice && <p className="notice error" role="alert">{notice}</p>}
        <p className="footnote">Demo accounts are listed in the project README.</p>
      </section>
      <aside className="login-art">
        <span>LEARNING, CONNECTED.</span>
        <h2>One platform.<br />Every learning journey.</h2>
        <p>Purpose-built administration for schools and universities.</p>
      </aside>
    </main>
  );
}

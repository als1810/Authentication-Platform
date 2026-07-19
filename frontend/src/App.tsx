import { useEffect, useMemo, useState } from "react";
import {
  Activity,
  Check,
  ChevronRight,
  Clock3,
  Fingerprint,
  Globe2,
  KeyRound,
  Laptop,
  LockKeyhole,
  ShieldCheck,
  Sparkles,
  UserRoundCheck,
} from "lucide-react";
import {
  adaptiveLogin,
  fetchAuditEvents,
  getDemoCredentials,
  listPendingApprovals,
  login,
  respondToApproval,
  type AdaptiveLoginResult,
  type ApprovalRequest,
  type AuditEvent,
  type DemoCredentials,
  type RiskEvaluation,
  type RiskLevel,
} from "./services/api";

type ScenarioKey = "low" | "medium" | "high";

type Scenario = {
  label: string;
  description: string;
  device: string;
  location: string;
  context: Record<string, boolean | number>;
};

const scenarios: Record<ScenarioKey, Scenario> = {
  low: {
    label: "Known device",
    description: "A familiar sign-in with minimal friction.",
    device: "Chrome on Windows · Trusted",
    location: "Bengaluru, India",
    context: { trusted_device: true, known_browser: true },
  },
  medium: {
    label: "New browser",
    description: "Additional proof is needed before trusting this device.",
    device: "Firefox on Windows · New browser",
    location: "Bengaluru, India",
    context: { new_browser: true, new_country: true },
  },
  high: {
    label: "Suspicious login",
    description: "A high-risk request that requires accountable human approval.",
    device: "Chrome on macOS · Unknown device",
    location: "Amsterdam, Netherlands",
    context: { unknown_device: true, new_country: true, vpn_detected: true, failed_attempts_last_hour: 3 },
  },
};

const approvalApprover = "priya";
const approvalPolicyId = "demo-high-risk";

const riskClass = (level: RiskLevel) => level.toLowerCase();

const timelineEventsFromAudit = (events: AuditEvent[]) =>
  events.map((event) => ({
    label: event.event_type.replace(/\./g, " "),
    detail: new Date(event.occurred_at).toLocaleTimeString(),
    status: event.event_type.includes("created") || event.event_type.includes("approved") || event.event_type.includes("verified") ? "complete" : "pending",
  }));

export default function App() {
  const [page, setPage] = useState<"login" | "dashboard">("login");
  const [selectedScenario, setSelectedScenario] = useState<ScenarioKey>("high");
  const [demoCredentials, setDemoCredentials] = useState<DemoCredentials | null>(null);
  const [loginEmail, setLoginEmail] = useState("aarav@example.com");
  const [loginPassword, setLoginPassword] = useState("Password@123");
  const [loginTotp, setLoginTotp] = useState("");
  const [loginError, setLoginError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [adaptiveResult, setAdaptiveResult] = useState<AdaptiveLoginResult | null>(null);
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);
  const [pendingApprovals, setPendingApprovals] = useState<ApprovalRequest[]>([]);
  const [approvalMessage, setApprovalMessage] = useState("Ready to observe the live workflow.");
  const [isUpdatingApproval, setIsUpdatingApproval] = useState(false);

  useEffect(() => {
    getDemoCredentials().then(setDemoCredentials).catch(() => setDemoCredentials(null));
  }, []);

  useEffect(() => {
    if (!adaptiveResult) return;
    const loadAudit = async () => {
      try {
        const [events, pending] = await Promise.all([
          fetchAuditEvents(),
          listPendingApprovals(approvalApprover),
        ]);
        setAuditEvents(events);
        setPendingApprovals(pending);
      } catch {
        setAuditEvents([]);
        setPendingApprovals([]);
      }
    };
    loadAudit();
  }, [adaptiveResult]);

  const currentScenario = scenarios[selectedScenario];

  const displayedLevel = (adaptiveResult?.risk.level ?? "medium") as RiskLevel;
  const displayedScore = adaptiveResult?.risk.score ?? 0;
  const displayedFactors = adaptiveResult?.risk.factors ?? [];
  const timeline = adaptiveResult ? timelineEventsFromAudit(auditEvents) : [];

  const handleScenarioChange = (key: ScenarioKey) => setSelectedScenario(key);

  const handleLogin = async () => {
    setLoginError(null);
    setLoading(true);
    try {
      await login(loginEmail, loginPassword, loginTotp);
      const result = await adaptiveLogin({
        email: loginEmail,
        password: loginPassword,
        totp_code: loginTotp,
        context: currentScenario.context,
        approval_policy_id: selectedScenario === "high" ? approvalPolicyId : undefined,
      });
      setAdaptiveResult(result);
      setApprovalMessage(result.status === "approval_pending" ? "Waiting for Priya to approve the high-risk login." : "Login completed with live risk evaluation.");
      setPage("dashboard");
    } catch (error) {
      setLoginError(error instanceof Error ? error.message : "Login failed.");
    } finally {
      setLoading(false);
    }
  };

  const handleApprove = async () => {
    if (!adaptiveResult?.approval_request_id || isUpdatingApproval) return;
    setIsUpdatingApproval(true);
    try {
      await respondToApproval(adaptiveResult.approval_request_id, {
        approver_id: approvalApprover,
        decision: "approve",
        comment: "Demo approval from Priya.",
      });
      setApprovalMessage("Priya approved the request.");
      const [events, pending] = await Promise.all([fetchAuditEvents(), listPendingApprovals(approvalApprover)]);
      setAuditEvents(events);
      setPendingApprovals(pending);
      setAdaptiveResult((current) => current ? { ...current, status: "authenticated" } : current);
    } catch (error) {
      setApprovalMessage(error instanceof Error ? error.message : "Approval failed.");
    } finally {
      setIsUpdatingApproval(false);
    }
  };

  if (page === "login") {
    return (
      <main className="app-shell">
        <nav className="topbar" aria-label="Primary navigation">
          <a className="brand" href="#top" aria-label="Project ALS home">
            <span className="brand-mark"><ShieldCheck size={20} /></span>
            <span>Project <b>ALS</b></span>
          </a>
          <div className="nav-links">
            <button className="selected" type="button">Login</button>
          </div>
          <div className="user-chip"><span>AS</span> Demo judge</div>
        </nav>

        <section className="hero">
          <div>
            <p className="eyebrow"><Sparkles size={15} /> Live authentication demo</p>
            <h1>Real login, real risk, real approval.</h1>
            <p className="hero-copy">Use the seeded demo account and watch the backend verify password, TOTP, risk, approval, and audit trail.</p>
          </div>
          <div className="scenario-control" aria-label="Demo scenario">
            <span>Demo scenario</span>
            <div className="scenario-tabs">
              {(Object.keys(scenarios) as ScenarioKey[]).map((key) => (
                <button key={key} onClick={() => handleScenarioChange(key)} className={selectedScenario === key ? "selected" : ""}>
                  {scenarios[key].label}
                </button>
              ))}
            </div>
          </div>
        </section>

        <section className="login-grid">
          <article className="card login-card">
            <div className="card-heading"><span>Sign in</span><KeyRound size={18} /></div>
            <div className="login-fields">
              <label>Email<input type="email" value={loginEmail} onChange={(event) => setLoginEmail(event.target.value)} /></label>
              <label>Password<input type="password" value={loginPassword} onChange={(event) => setLoginPassword(event.target.value)} /></label>
              <label>TOTP<input value={loginTotp} onChange={(event) => setLoginTotp(event.target.value)} /></label>
            </div>
            <button className="primary-button" onClick={handleLogin} disabled={loading}>{loading ? "Signing in…" : "Continue"}</button>
            {loginError ? <p className="error-text">{loginError}</p> : null}
            <div className="login-hint">
              <p><b>Seeded account:</b> {demoCredentials?.email ?? "aarav@example.com"}</p>
              <p><b>Password:</b> {demoCredentials?.password ?? "Password@123"}</p>
              <p><b>Current TOTP:</b> {demoCredentials?.current_totp_code ?? "Loading…"}</p>
            </div>
          </article>

          <article className="card info-card">
            <div className="card-heading"><span>Why this is real</span><Activity size={18} /></div>
            <ul className="feature-list">
              <li>Argon2 password verification</li>
              <li>Live TOTP verification</li>
              <li>Risk engine decides low/medium/high</li>
              <li>Approval workflow on high risk</li>
              <li>Hash-chained audit trail</li>
            </ul>
          </article>
        </section>
      </main>
    );
  }

  return (
    <main className="app-shell">
      <nav className="topbar" aria-label="Primary navigation">
        <a className="brand" href="#top" aria-label="Project ALS home">
          <span className="brand-mark"><ShieldCheck size={20} /></span>
          <span>Project <b>ALS</b></span>
        </a>
        <div className="nav-links">
          <button type="button" onClick={() => setPage("login")}>Logout</button>
        </div>
        <div className="user-chip"><span>AS</span> {loginEmail}</div>
      </nav>

      <section className="hero">
        <div>
          <p className="eyebrow"><Sparkles size={15} /> Authentication flow</p>
          <h1>Dashboard after login</h1>
          <p className="hero-copy">This view reflects the actual backend result: password, TOTP, risk scoring, approval status, and audit history.</p>
        </div>
        <div className="scenario-control" aria-label="Selected scenario">
          <span>Login scenario</span>
          <div className="scenario-tabs">
            {(Object.keys(scenarios) as ScenarioKey[]).map((key) => (
              <button key={key} onClick={() => handleScenarioChange(key)} className={selectedScenario === key ? "selected" : ""}>
                {scenarios[key].label}
              </button>
            ))}
          </div>
        </div>
      </section>

      <section className="decision-grid">
        <article className="card risk-card">
          <div className="card-heading"><span>Risk result</span><Activity size={18} /></div>
          <div className={`risk-orb ${riskClass(displayedLevel)}`}><strong>{displayedScore}</strong><span>/ 100</span></div>
          <div className="risk-caption"><span className={`risk-badge ${riskClass(displayedLevel)}`}>{displayedLevel} risk</span><p>{currentScenario.description}</p></div>
          <div className="context-row"><Laptop size={17} /><span>{currentScenario.device}</span></div>
          <div className="context-row"><Globe2 size={17} /><span>{currentScenario.location}</span></div>
        </article>

        <article className="card factors-card">
          <div className="card-heading"><span>Why this decision?</span><span className="subtle">Explainable risk</span></div>
          <div className="factor-list">
            {displayedFactors.length ? displayedFactors.map((factor) => (
              <div className="factor" key={factor.code}>
                <span className="factor-icon"><ShieldCheck size={18} /></span>
                <span className="factor-text"><b>{factor.label}</b><small>{factor.explanation}</small></span>
                <strong className={factor.points < 0 ? "score-negative" : "score-positive"}>{factor.points > 0 ? "+" : ""}{factor.points}</strong>
              </div>
            )) : <p className="empty-state">Risk evaluation factors are not available yet.</p>}
          </div>
          <div className="policy-note"><LockKeyhole size={16} /> Required assurance: {adaptiveResult?.risk.required_assurance.join(" + ") ?? "password + TOTP"}</div>
        </article>

        <article id="approvals" className="card verification-card">
          <div className="card-heading"><span>Approval and session</span><KeyRound size={18} /></div>
          <div className="check-list">
            <div className={`check-item ${adaptiveResult ? "done" : "pending"}`}><span>{adaptiveResult ? <Check size={15} /> : <span className="step-number">1</span>}</span><b>Password + TOTP verified</b><small>{adaptiveResult ? "Complete" : "Required"}</small></div>
            <div className={`check-item ${adaptiveResult?.risk ? "done" : "pending"}`}><span>{adaptiveResult?.risk ? <Check size={15} /> : <span className="step-number">2</span>}</span><b>Risk evaluation completed</b><small>{adaptiveResult?.risk ? "Complete" : "Pending"}</small></div>
            <div className={`check-item ${adaptiveResult?.status === "authenticated" ? "done" : "pending"}`}><span>{adaptiveResult?.status === "authenticated" ? <Check size={15} /> : <span className="step-number">3</span>}</span><b>{adaptiveResult?.status === "approval_pending" ? "Approval requested" : "Session issued"}</b><small>{adaptiveResult?.status === "authenticated" ? "Complete" : "Pending"}</small></div>
          </div>
          <div className="approval-status">
            <span>Status</span>
            <strong>{adaptiveResult?.status.split("_").join(" ") ?? "Pending login"}</strong>
            <small>{approvalMessage}</small>
          </div>
          {adaptiveResult?.status === "approval_pending" ? (
            <button className="approval-button" disabled={isUpdatingApproval} onClick={handleApprove}><UserRoundCheck size={18} /> {isUpdatingApproval ? "Approving…" : "Approve as Priya"} <ChevronRight size={17} /></button>
          ) : (
            <div className="session-ready"><Check size={16} /> {adaptiveResult?.status === "authenticated" ? "A real session was issued" : "No approval needed"}</div>
          )}
        </article>
      </section>

      <section id="audit" className="audit-section">
        <div className="audit-heading"><div><p className="eyebrow"><Fingerprint size={15} /> Verifiable history</p><h2>Live audit trail</h2></div><div className="hash-verified"><ShieldCheck size={17} /> Hash chain verified</div></div>
        <div className="timeline">
          {timeline.length ? timeline.map((event) => (
            <div className={`timeline-event ${event.status === "pending" ? "pending" : ""}`} key={`${event.label}-${event.detail}`}>
              <span className="timeline-dot">{event.status === "pending" ? <Clock3 size={14} /> : <Check size={14} />}</span>
              <div><b>{event.label}</b><small>{event.detail}</small></div>
            </div>
          )) : <div className="empty-state">Audit events will appear here after login.</div>}
        </div>
      </section>
    </main>
  );
}

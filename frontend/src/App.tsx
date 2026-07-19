import { useEffect, useMemo, useState } from "react";
import {
  Activity,
  Check,
  ChevronRight,
  CircleAlert,
  Clock3,
  Fingerprint,
  Globe2,
  KeyRound,
  Laptop,
  LockKeyhole,
  ShieldCheck,
  Sparkles,
  UserRoundCheck,
  Wifi,
} from "lucide-react";
import {
  createApprovalPolicy,
  createApprovalRequest,
  evaluateRisk,
  listPendingApprovals,
  respondToApproval,
  type ApprovalRequest,
  type RiskEvaluation,
  type RiskLevel,
} from "./services/api";

type ScenarioKey = "low" | "medium" | "high";

type Scenario = {
  label: string;
  score: number;
  level: "Low" | "Medium" | "High";
  description: string;
  device: string;
  location: string;
  factors: { label: string; detail: string; score: number; icon: typeof Laptop }[];
  checks: { label: string; status: "complete" | "pending" }[];
};

const scenarios: Record<ScenarioKey, Scenario> = {
  low: {
    label: "Known device",
    score: 0,
    level: "Low",
    description: "A familiar sign-in with minimal friction.",
    device: "Chrome on Windows · Trusted",
    location: "Bengaluru, India",
    factors: [
      { label: "Trusted device", detail: "Recognised for 42 days", score: -20, icon: Fingerprint },
      { label: "Known browser", detail: "Previously verified", score: -10, icon: Laptop },
    ],
    checks: [
      { label: "Password verified", status: "complete" },
      { label: "TOTP verified", status: "complete" },
      { label: "Session created", status: "complete" },
    ],
  },
  medium: {
    label: "New browser",
    score: 48,
    level: "Medium",
    description: "Additional proof is needed before trusting this device.",
    device: "Firefox on Windows · New browser",
    location: "Bengaluru, India",
    factors: [
      { label: "New browser", detail: "First use of Firefox", score: 18, icon: Laptop },
      { label: "New country", detail: "Outside known locations", score: 30, icon: Globe2 },
    ],
    checks: [
      { label: "Password verified", status: "complete" },
      { label: "TOTP verified", status: "complete" },
      { label: "Device verification required", status: "pending" },
    ],
  },
  high: {
    label: "Suspicious login",
    score: 90,
    level: "High",
    description: "A high-risk request that requires accountable human approval.",
    device: "Chrome on macOS · Unknown device",
    location: "Amsterdam, Netherlands",
    factors: [
      { label: "New device", detail: "No trusted-device match", score: 25, icon: Fingerprint },
      { label: "New country", detail: "Outside known locations", score: 30, icon: Globe2 },
      { label: "Recent failed attempts", detail: "3 attempts in the last hour", score: 20, icon: CircleAlert },
      { label: "VPN detected", detail: "Network reputation signal", score: 15, icon: Wifi },
    ],
    checks: [
      { label: "Password verified", status: "complete" },
      { label: "TOTP verified", status: "complete" },
      { label: "Human approval pending", status: "pending" },
    ],
  },
};

const riskClass = (level: Scenario["level"]) => level.toLowerCase();

const contextByScenario: Record<ScenarioKey, Record<string, boolean | number>> = {
  low: { trusted_device: true, known_browser: true },
  medium: { new_browser: true, new_country: true },
  high: { unknown_device: true, new_country: true, vpn_detected: true, failed_attempts_last_hour: 3 },
};

export default function App() {
  const [selectedScenario, setSelectedScenario] = useState<ScenarioKey>("high");
  const [approvalGranted, setApprovalGranted] = useState(false);
  const [liveRisk, setLiveRisk] = useState<RiskEvaluation | null>(null);
  const [apiStatus, setApiStatus] = useState<"loading" | "connected" | "offline">("loading");
  const [approvalRequest, setApprovalRequest] = useState<ApprovalRequest | null>(null);
  const [pendingApprovals, setPendingApprovals] = useState<ApprovalRequest[]>([]);
  const [approvalMessage, setApprovalMessage] = useState("Live approvals are ready to use.");
  const [isUpdatingApproval, setIsUpdatingApproval] = useState(false);
  const scenario = scenarios[selectedScenario];
  const requiresApproval = selectedScenario === "high" && !approvalGranted;
  const displayedScore = liveRisk?.score ?? scenario.score;
  const displayedLevel = (liveRisk?.level ?? scenario.level.toLowerCase()) as RiskLevel;

  useEffect(() => {
    let active = true;
    setApiStatus("loading");
    evaluateRisk(contextByScenario[selectedScenario])
      .then((result) => {
        if (active) {
          setLiveRisk(result);
          setApiStatus("connected");
        }
      })
      .catch(() => {
        if (active) {
          setLiveRisk(null);
          setApiStatus("offline");
        }
      });
    return () => { active = false; };
  }, [selectedScenario]);

  useEffect(() => {
    if (selectedScenario !== "high") {
      setApprovalRequest(null);
      setPendingApprovals([]);
      setApprovalGranted(false);
      setApprovalMessage("Switch to the high-risk scenario to open a live approval request.");
      return;
    }

    let active = true;
    const initialiseApproval = async () => {
      try {
        await createApprovalPolicy({
          id: "demo-high-risk",
          name: "Demo high-risk approvals",
          approver_ids: ["priya"],
          required_approvals: 1,
          expires_in_minutes: 15,
        });
      } catch {
        // The backend may already have the demo policy registered; continue anyway.
      }

      try {
        const request = await createApprovalRequest({
          policy_id: "demo-high-risk",
          requester_id: "aarav",
          action_type: "adaptive_login",
          action_payload: {
            scenario: selectedScenario,
            score: displayedScore,
            level: displayedLevel,
          },
        });
        if (!active) {
          return;
        }
        setApprovalRequest(request);
        setApprovalGranted(request.status === "approved");
        setApprovalMessage(request.status === "approved" ? "This approval request was already granted." : "A new request is waiting for Priya.");
        const pending = await listPendingApprovals("priya");
        if (active) {
          setPendingApprovals(pending);
        }
      } catch {
        if (active) {
          setApprovalMessage("The approval queue is unavailable right now.");
        }
      }
    };

    initialiseApproval();
    return () => { active = false; };
  }, [displayedLevel, displayedScore, selectedScenario]);

  const displayedFactors = useMemo(() => {
    if (liveRisk?.factors?.length) {
      return liveRisk.factors.map((factor) => ({
        label: factor.label,
        detail: factor.explanation,
        score: factor.points,
      }));
    }
    return scenario.factors.map(({ label, detail, score }) => ({ label, detail, score }));
  }, [liveRisk, scenario.factors]);

  const timeline = useMemo(() => {
    const events = [
      "Login request received",
      "Device and context analysed",
      `Risk calculated — ${displayedScore} (${displayedLevel})`,
      "Password and TOTP verified",
    ];
    if (selectedScenario === "high") {
      events.push(approvalGranted ? "Priya approved this request" : "Human approval requested");
    } else if (selectedScenario === "medium") {
      events.push("Device verification requested");
    }
    events.push(requiresApproval ? "Session awaiting approval" : "Secure session created");
    return events;
  }, [approvalGranted, displayedLevel, displayedScore, requiresApproval, selectedScenario]);

  async function handleApprove() {
    if (!approvalRequest || isUpdatingApproval) {
      return;
    }
    setIsUpdatingApproval(true);
    try {
      const updated = await respondToApproval(approvalRequest.id, {
        approver_id: "priya",
        decision: "approve",
        comment: "Demo approval from Priya.",
      });
      setApprovalRequest(updated);
      setApprovalGranted(updated.status === "approved");
      setApprovalMessage("Priya approved this request.");
      const pending = await listPendingApprovals("priya");
      setPendingApprovals(pending);
    } catch {
      setApprovalMessage("Approval could not be sent. Please retry.");
    } finally {
      setIsUpdatingApproval(false);
    }
  }

  function chooseScenario(key: ScenarioKey) {
    setSelectedScenario(key);
    setApprovalGranted(false);
    setLiveRisk(null);
  }

  return (
    <main className="app-shell">
      <nav className="topbar" aria-label="Primary navigation">
        <a className="brand" href="#top" aria-label="Project ALS home">
          <span className="brand-mark"><ShieldCheck size={20} /></span>
          <span>Project <b>ALS</b></span>
        </a>
        <div className="nav-links">
          <a className="active" href="#decision">Security decision</a>
          <a href="#audit">Audit trail</a>
          <a href="#approvals">Approvals</a>
        </div>
        <div className="user-chip"><span>AS</span> Aarav Sharma</div>
      </nav>

      <section id="top" className="hero">
        <div>
          <p className="eyebrow"><Sparkles size={15} /> Context-aware protection <span className={`api-indicator ${apiStatus}`}>{apiStatus === "connected" ? "Live risk engine" : apiStatus === "loading" ? "Connecting…" : "Demo fallback"}</span></p>
          <h1>Security that adapts<br />to the moment.</h1>
          <p className="hero-copy">Project ALS evaluates each request, asks only for the verification it needs, and makes every decision explainable.</p>
        </div>
        <div className="scenario-control" aria-label="Demo scenario">
          <span>Demo scenario</span>
          <div className="scenario-tabs">
            {(Object.keys(scenarios) as ScenarioKey[]).map((key) => (
              <button key={key} onClick={() => chooseScenario(key)} className={selectedScenario === key ? "selected" : ""}>
                {scenarios[key].level}
              </button>
            ))}
          </div>
        </div>
      </section>

      <section id="decision" className="decision-grid">
        <article className="card risk-card">
          <div className="card-heading"><span>Current authentication decision</span><Activity size={18} /></div>
          <div className={`risk-orb ${displayedLevel}`}><strong>{displayedScore}</strong><span>/ 100</span></div>
          <div className="risk-caption"><span className={`risk-badge ${displayedLevel}`}>{displayedLevel} risk</span><p>{scenario.description}</p></div>
          <div className="context-row"><Laptop size={17} /><span>{scenario.device}</span></div>
          <div className="context-row"><Globe2 size={17} /><span>{scenario.location}</span></div>
        </article>

        <article className="card factors-card">
          <div className="card-heading"><span>Why this decision?</span><span className="subtle">Explainable risk</span></div>
          <div className="factor-list">
            {displayedFactors.map(({ label, detail, score }) => (
              <div className="factor" key={label}>
                <span className="factor-icon"><ShieldCheck size={18} /></span>
                <span className="factor-text"><b>{label}</b><small>{detail}</small></span>
                <strong className={score < 0 ? "score-negative" : "score-positive"}>{score > 0 ? "+" : ""}{score}</strong>
              </div>
            ))}
          </div>
          <div className="policy-note"><LockKeyhole size={16} /> Live policy: {liveRisk?.required_assurance?.join(" + ") ?? "password + TOTP"}</div>
        </article>

        <article id="approvals" className="card verification-card">
          <div className="card-heading"><span>Required verification</span><KeyRound size={18} /></div>
          <div className="check-list">
            {scenario.checks.map((check, index) => {
              const done = check.status === "complete" || (check.label.includes("Human") && approvalGranted);
              return <div className={`check-item ${done ? "done" : "pending"}`} key={check.label}>
                <span>{done ? <Check size={15} /> : <span className="step-number">{index + 1}</span>}</span>
                <b>{done && check.label.includes("Human") ? "Human approval granted" : check.label}</b>
                {done ? <small>Complete</small> : <small>Required</small>}
              </div>;
            })}
          </div>
          {selectedScenario === "high" ? (
            <>
              <div className="approval-status">
                <span>Approver view</span>
                <strong>{approvalMessage}</strong>
                {approvalRequest ? <small>Request {approvalRequest.id.slice(0, 8)} • {approvalRequest.status}</small> : null}
              </div>
              <div className="approval-queue">
                {pendingApprovals.length > 0 ? pendingApprovals.map((item) => (
                  <div key={item.id} className="approval-item">
                    <b>{item.requester_id}</b>
                    <small>{item.status}</small>
                  </div>
                )) : <p>No pending approvals yet.</p>}
              </div>
              <button className="approval-button" disabled={isUpdatingApproval || approvalGranted} onClick={handleApprove}><UserRoundCheck size={18} /> {isUpdatingApproval ? "Submitting approval…" : "Approve with Priya"} <ChevronRight size={17} /></button>
            </>
          ) : (
            <div className="session-ready"><Check size={16} /> Secure session is active</div>
          )}
        </article>
      </section>

      <section id="audit" className="audit-section">
        <div className="audit-heading"><div><p className="eyebrow"><Fingerprint size={15} /> Verifiable history</p><h2>Security timeline</h2></div><div className="hash-verified"><ShieldCheck size={17} /> Hash chain verified</div></div>
        <div className="timeline">
          {timeline.map((event, index) => {
            const pending = event.includes("awaiting") || event.includes("requested") || event.includes("verification requested");
            return <div className={`timeline-event ${pending ? "pending" : ""}`} key={event}>
              <span className="timeline-dot">{pending ? <Clock3 size={14} /> : <Check size={14} />}</span>
              <div><b>{event}</b><small>ALS-{String(1042 + index).padStart(5, "0")} · Just now</small></div>
            </div>;
          })}
        </div>
      </section>
    </main>
  );
}

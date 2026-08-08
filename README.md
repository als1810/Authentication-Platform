# Adaptive Authentication Platform

**Adaptive Authentication Platform** is designed to balance security and usability by dynamically adjusting authentication requirements based on the risk of a login attempt.

Instead of treating every login equally, the system evaluates contextual signals such as **new devices, new countries, VPN usage, failed attempts, unusual login times, and impossible travel** to determine the appropriate level of authentication.

---

## Key Features

* **Password + TOTP MFA** with QR-code enrollment
* **Explainable risk scoring** with a 0–100 risk score
* **Adaptive authentication**

  * Low risk → authenticate
  * Medium risk → device verification
  * High risk → human approval
* **Threshold-based approval workflows** with configurable approvers
* **JWT access tokens + rotating refresh tokens**
* **Tamper-evident audit ledger** using hash-linked SHA-256 events
* Interactive React frontend demonstrating the authentication flow
* Automated backend tests covering authentication, risk, approvals, and audit integrity

---

## Authentication Flow

```text
                 Login Request
                      │
               Password + TOTP
                      │
                      ▼
                Risk Engine
                      │
        ┌─────────────┼─────────────┐
        ▼             ▼             ▼
      LOW          MEDIUM          HIGH
        │             │             │
        ▼             ▼             ▼
    Session       Device          Human
     Issued      Verification     Approval
                                  │
                                  ▼
                            Session Issued
```

### Risk Scoring

| Risk Level | Score  | Action                         |
| ---------- | ------ | ------------------------------ |
| Low        | 0–30   | Password + TOTP                |
| Medium     | 31–70  | Additional device verification |
| High       | 71–100 | Human approval                 |

Risk factors include:

* Unknown device `+25`
* New browser `+18`
* New country `+30`
* VPN detected `+15`
* Failed attempts `+20`
* Unusual login time `+10`
* Impossible travel `+35`
* Trusted device `−20`
* Known browser `−10`

The system returns the individual factors contributing to the score, making authentication decisions **transparent and auditable**.

---

## Approval Workflow

High-risk authentication can be escalated to a configurable approval policy.

The approval engine supports:

* Configurable approvers
* Threshold-based approvals
* Request expiration
* Approval and rejection decisions
* Approval comments
* Action hashing

It prevents:

* Unauthorized approvers
* Duplicate responses
* Self-approval
* Responses after expiration
* Changes after rejection or approval

---

## Auditability

Security events are stored in a **hash-linked audit ledger**.

Each event contains:

* Event metadata
* Actor information
* Event type
* Event payload
* Previous event hash
* Current event hash

The ledger can detect:

* Modified event contents
* Reordered events
* Broken hash links
* Invalid event sequences

This provides a tamper-evident record of authentication and security decisions.

---

## Architecture

```text
React + TypeScript
        │
        │ REST API
        ▼
     FastAPI
        │
 ┌──────┼────────┬──────────┐
 ▼      ▼        ▼          ▼
Auth   Risk   Approval    Audit
 │      │        │          │
 ▼      ▼        ▼          ▼
TOTP  Scoring  Policies   Hash Chain
JWT   Context  Thresholds  Verification
```

---

## Tech Stack

### Frontend

* React
* TypeScript
* Vite
* Tailwind CSS
* Lucide React
* React QR Code

### Backend

* Python
* FastAPI
* Uvicorn
* SQLite
* PyOTP
* Passlib / Argon2
* python-jose / JWT

### Security

* Argon2 password hashing
* TOTP MFA
* JWT authentication
* Refresh-token rotation
* SHA-256 hashing
* Hash-linked audit trail

---

## Project Structure

```text
adaptive-authentication-platform/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── auth/
│   │   ├── risk/
│   │   ├── approval/
│   │   └── audit/
│   ├── tests/
│   └── requirements.txt
│
├── frontend/
│   ├── src/
│   │   ├── App.tsx
│   │   ├── services/
│   │   └── styles.css
│   ├── package.json
│   └── vite.config.ts
│
└── README.md
```

---

## Running Locally

### Backend

```bash
cd backend

python -m venv .venv

# Windows
.venv\Scripts\activate

# Linux/macOS
source .venv/bin/activate

pip install -r requirements.txt

uvicorn app.main:app --reload
```

Backend:

```text
http://127.0.0.1:8000
```

API documentation:

```text
http://127.0.0.1:8000/docs
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Frontend:

```text
http://localhost:5173
```

---

## Testing

Backend tests cover:

* Authentication and TOTP
* JWT and refresh-token rotation
* Adaptive risk decisions
* Approval thresholds and expiration
* Audit-chain integrity
* End-to-end adaptive login flows

Run:

```bash
cd backend
python -m unittest discover -s tests
```

---

## Design Philosophy

The platform is built around one principle:

> **Authentication should be proportional to risk.**

Low-risk users should not face unnecessary friction, while suspicious authentication attempts should require progressively stronger assurance and, when necessary, human intervention.

"""Curated BA knowledge chunks for Chroma (features, roles, admin, risks, integrations).

Domains align with typical IT agency work: SaaS, marketplaces, booking, ERP, CRM, HRMS,
healthcare, fintech, logistics, plus generic delivery patterns.
"""

from typing import TypedDict

from app.knowledge.excel_template_corpus import EXCEL_FORMAT_SEGMENTS


class KnowledgeSegment(TypedDict):
    id: str
    domain: str
    topic: str
    text: str


def all_segments() -> list[KnowledgeSegment]:
    return [
        {
            "id": "generic_sow_backbone",
            "domain": "generic",
            "topic": "sow_structure",
            "text": (
                "Enterprise SOWs should explicitly separate in-scope vs out-of-scope, list "
                "deliverables with acceptance criteria, define assumptions/dependencies, "
                "include change-control and a RACI for client vs vendor responsibilities. "
                "Commercial sections should separate one-time build, recurring run-cost, and "
                "optional modules. Always document environments (dev/stage/prod), release "
                "cadence, and defect SLAs for warranty vs maintenance."
            ),
        },
        {
            "id": "generic_raci_qa",
            "domain": "generic",
            "topic": "roles_qa",
            "text": (
                "Typical delivery roles: Product Owner (client), Tech Lead, Backend/Frontend "
                "engineers, QA (manual+automation), DevOps/SRE, UX designer, Scrum Master. "
                "QA should cover functional, regression, API contract tests, performance "
                "smoke, accessibility basics, and security hygiene (OWASP ASVS L1 for most "
                "B2B SaaS unless regulated)."
            ),
        },
        {
            "id": "saas_core_features",
            "domain": "saas",
            "topic": "features",
            "text": (
                "Multi-tenant SaaS baseline: tenant isolation (DB schema or row-level), org/user "
                "invites, SSO (SAML/OIDC), RBAC with audit logs, subscription & billing hooks "
                "(even if MVP uses manual invoicing), feature flags, admin impersonation with "
                "consent trail, usage metering, export/delete for privacy, email notifications, "
                "webhooks/API keys, and observability (logs/metrics/traces)."
            ),
        },
        {
            "id": "saas_admin_modules",
            "domain": "saas",
            "topic": "admin",
            "text": (
                "Admin console modules: tenant lifecycle, user/role management, plan/entitlement "
                "mapping, support tools (read-only customer context), content/system settings, "
                "job queue visibility, integration credentials vault (encrypted), announcement "
                "banners, maintenance mode, and impersonation controls."
            ),
        },
        {
            "id": "saas_risks",
            "domain": "saas",
            "topic": "risks",
            "text": (
                "SaaS risks: noisy-neighbor performance, data residency, SSO misconfiguration, "
                "webhook retries/idempotency, billing edge cases (proration, tax), tenant export "
                "timeouts, and third-party API rate limits. Mitigate with caching, queues, "
                "backpressure, per-tenant quotas, and clear SLAs on background jobs."
            ),
        },
        {
            "id": "marketplace_core",
            "domain": "marketplace",
            "topic": "workflows",
            "text": (
                "Marketplaces need listings, search/filter, cart/checkout or lead flow, seller "
                "onboarding/KYC level, commissions, payouts (Stripe Connect or equivalent), "
                "dispute/chargeback handling, reviews moderation, messaging rules, inventory "
                "or availability models, and fraud signals (velocity checks, device/IP risk)."
            ),
        },
        {
            "id": "marketplace_admin",
            "domain": "marketplace",
            "topic": "admin",
            "text": (
                "Ops consoles: category taxonomy, fee rules, payout holds, seller verification "
                "queues, content moderation, refund policies, SLA dashboards for order states, "
                "and manual adjustments with audit trail."
            ),
        },
        {
            "id": "booking_scheduling",
            "domain": "booking",
            "topic": "features",
            "text": (
                "Booking systems: resource calendars, timezone rules, buffers, recurrence, "
                "waitlists, cancellations/no-show policies, payments/deposits, reminders "
                "(SMS/email/push), staff assignments, capacity rules, and ICS exports."
            ),
        },
        {
            "id": "booking_integrations",
            "domain": "booking",
            "topic": "integrations",
            "text": (
                "Common integrations: Google/Microsoft calendars, Zoom/Meet links, payment "
                "gateways, CRM sync for customer records, and mapping to POS where applicable."
            ),
        },
        {
            "id": "erp_core",
            "domain": "erp",
            "topic": "modules",
            "text": (
                "ERP-style scope often includes inventory/WMS basics, procurement POs, GRN, "
                "multi-warehouse, BOM/light manufacturing, finance hooks (AP/AR ledgers), "
                "tax configuration, period close constraints, and master data governance "
                "(SKU, vendors, customers)."
            ),
        },
        {
            "id": "erp_risks",
            "domain": "erp",
            "topic": "risks",
            "text": (
                "ERP delivery risks: data migration complexity, UAT sign-off delays, "
                "integration mismatches with legacy systems, duplicate master data, and "
                "performance on large stock movements. Plan phased cutover, reconciliation "
                "reports, and rollback drills."
            ),
        },
        {
            "id": "crm_core",
            "domain": "crm",
            "topic": "features",
            "text": (
                "CRM foundations: accounts/contacts, pipeline stages, activities/tasks, email "
                "templates, sequences (careful with compliance), lead scoring, custom fields, "
                "import/export, deduplication, territory rules, and reporting dashboards."
            ),
        },
        {
            "id": "crm_integrations",
            "domain": "crm",
            "topic": "integrations",
            "text": (
                "Typical CRM integrations: email/calendar, telephony (CTI), marketing "
                "automation, e-sign, billing/invoicing, support desk, and data warehouse sync."
            ),
        },
        {
            "id": "hrms_core",
            "domain": "hrms",
            "topic": "features",
            "text": (
                "HRMS modules: employee records, org chart, leave/attendance, payroll "
                "integrations (or exports), performance cycles, recruitment pipeline, "
                "onboarding checklists, asset assignments, and policy acknowledgements."
            ),
        },
        {
            "id": "hrms_compliance",
            "domain": "hrms",
            "topic": "compliance",
            "text": (
                "HRMS compliance notes: PII minimization, access logging, retention schedules, "
                "right-to-erasure workflows, consent for monitoring, and secure document "
                "storage with encryption at rest."
            ),
        },
        {
            "id": "healthcare_clinical",
            "domain": "healthcare",
            "topic": "features",
            "text": (
                "Healthcare IT (non-diagnostic): patient demographics (PHI), appointments, "
                "referrals, provider schedules, basic clinical notes structure, e-prescribing "
                "only if licensed integrations, lab/imaging result display via interfaces, "
                "and break-glass access patterns for emergencies."
            ),
        },
        {
            "id": "healthcare_compliance",
            "domain": "healthcare",
            "topic": "compliance",
            "text": (
                "Expect HIPAA-style controls when PHI is involved: BAAs, encryption in transit/"
                "at rest, audit trails, minimum necessary access, session timeouts, breach "
                "procedures. Scope HL7/FHIR interfaces explicitly with message contracts."
            ),
        },
        {
            "id": "fintech_payments",
            "domain": "fintech",
            "topic": "features",
            "text": (
                "Fintech build patterns: ledger double-entry model, immutable transaction log, "
                "idempotency keys, reconciliation jobs, KYC/AML provider hooks, limits & "
                "velocity rules, dispute states, PCI scope reduction via hosted fields/tokenization."
            ),
        },
        {
            "id": "fintech_risk",
            "domain": "fintech",
            "topic": "risks",
            "text": (
                "Fintech risks: race conditions on balances, partial failures in payment "
                "orchestration, regulatory reporting gaps, clock skew in settlements, and "
                "sandbox vs prod parity. Add strong auditability and deterministic replay tests."
            ),
        },
        {
            "id": "logistics_tracking",
            "domain": "logistics",
            "topic": "features",
            "text": (
                "Logistics software: shipments, parcels, hubs, routes, manifests, label "
                "generation, carrier APIs, rate shopping, tracking events, POD capture, "
                "exceptions (delay/loss), returns, and SLA dashboards."
            ),
        },
        {
            "id": "logistics_integrations",
            "domain": "logistics",
            "topic": "integrations",
            "text": (
                "Carrier integrations vary by region; define supported carriers, webhook vs "
                "polling for tracking, idempotent event ingestion, and dead-letter queues for "
                "bad payloads."
            ),
        },
        {
            "id": "delivery_milestones",
            "domain": "generic",
            "topic": "milestones",
            "text": (
                "Phased delivery template: Discovery & BRD sign-off, UX wireframes, "
                "architecture baseline, vertical slice in staging, MVP feature complete, "
                "hardening & performance, UAT, production cutover, hypercare. Each phase ends "
                "with exit criteria and artifact list."
            ),
        },
        {
            "id": "integrations_patterns",
            "domain": "generic",
            "topic": "integrations",
            "text": (
                "Integration SOW language: specify auth (OAuth2 client creds vs API keys), "
                "SLAs/latency, retry/backoff, pagination, sandbox availability, data mapping "
                "owner, error codes, webhook signing, and mock servers for parallel dev."
            ),
        },
        {
            "id": "security_baseline",
            "domain": "generic",
            "topic": "security",
            "text": (
                "Security baseline for B2B builds: RBAC, secrets management, dependency scanning, "
                "SAST/DAST hooks, rate limiting, CSRF for cookie auth, CSP for XSS reduction, "
                "encrypted backups, and incident response contacts. For regulated clients add "
                "threat modeling and pen-test windows."
            ),
        },
        *EXCEL_FORMAT_SEGMENTS,
    ]

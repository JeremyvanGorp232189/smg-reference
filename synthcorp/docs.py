"""Document renderers for the Ostraveen corpus.

Each renderer turns world objects into a markdown document that reads like
something a real company would have written. The design goals, in order:

1. Every document states facts that are checkable against the world model.
2. Facts are spread across documents, so some questions need two hops.
3. Documents of the same type look alike, so lexical overlap alone is not
   enough to find the right one. That is what makes this a retrieval test
   rather than a keyword test.
"""

from __future__ import annotations

from datetime import date, timedelta

from .world import (
    BRAND,
    COMPANY,
    DIVISIONS,
    FOUNDED,
    HQ,
    KVK,
    OFFICES,
    PRODUCTS,
    RITUALS,
    Customer,
    Decision,
    Incident,
    Policy,
    Project,
    System,
    Team,
    World,
    _rng,
    stable_hash,
)

Doc = tuple[str, str]  # (title hint used only for the golden set, body)


def _q(d: date) -> str:
    return f"Q{(d.month - 1) // 3 + 1} {d.year}"


def _eur(n: int) -> str:
    return f"EUR {n:,}".replace(",", ".")


def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {i}" for i in items)


# --- org and team -----------------------------------------------------------

def team_charter(w: World, t: Team) -> Doc:
    r = _rng("charter", t.name)
    roster = "\n".join(
        f"- {p.name} ({p.role}), based in {p.office}, joined {p.started.isoformat()}"
        for p in t.members
    )
    body = f"""# Team charter: {t.name}

{t.name} sits in the {t.division} division of {BRAND}. The team {t.mission}.

## Reporting line

The team is led by {t.lead.name}, who joined {BRAND} on {t.lead.started.isoformat()}
and works out of the {t.lead.office} office. Questions that cannot wait for the
next {t.ritual} session go to {t.lead.email} directly.

## Members

{roster}

## Systems owned

{_bullets([f"{s} is owned by this team and no other" for s in t.systems])}

Ownership here means the team carries the pager for it, approves changes to it,
and is the escalation point when {t.division} leadership needs a decision about it.

## Working agreements

The team meets in {t.room}. The recurring ritual for this team is {t.ritual}.
Reviews require two approvals for anything touching a tier one system, and one
approval otherwise.

## The number the team is judged on

{t.name} is measured on {t.metric}. The current target is {t.metric_target}.
This target was last revised in {_q(date(2025, r.randint(1, 12), 1))} and is
reviewed whenever the division changes its planning horizon.

## Escalation

If {t.lead.name} is unavailable, escalate to the {t.division} division lead.
For anything with customer impact, open a case in THISTLEBOURNE first so the
support desk can attach it to the right account.
"""
    return (f"team charter {t.name}", body)


def team_weekly(w: World, t: Team, week: int) -> Doc:
    r = _rng("weekly", t.name, week)
    when = date(2025, 1, 6) + timedelta(weeks=week)
    attendees = r.sample(t.members, k=min(len(t.members), r.randint(3, 6)))
    value = round(r.uniform(0.4, 9.5), 2)
    body = f"""# {t.name} weekly, {when.isoformat()}

Chair: {t.lead.name}. Present: {", ".join(p.name for p in attendees)}.
Room {t.room}.

## Metric check

{t.metric.capitalize()} came in at {value} against a target of {t.metric_target}.
{"That is inside target and nobody had anything to add." if r.random() > 0.45 else
 "That is outside target for the " + r.choice(["second", "third", "first"]) + " week running, so it goes on the Fathom agenda."}

## Discussion

{r.choice([
    f"{r.choice(attendees).name} raised that the {r.choice(t.systems) if t.systems else 'shared'} dashboards still show the pre-migration field names, which keeps confusing new joiners.",
    "The team agreed to stop taking ad-hoc requests through direct messages and route everything through the board instead.",
    f"{r.choice(attendees).name} walked through the draft runbook and asked for reviewers before it goes into PELTWORTH.",
    f"There was a long discussion about whether the current alert thresholds are too tight. No decision; {t.lead.name} will bring numbers next week.",
    f"{r.choice(attendees).name} is picking up the on-call handover documentation because the current version predates the DRAYCOTT migration.",
])}

## Actions

{_bullets([
    f"{r.choice(attendees).name} to {r.choice(['draft', 'review', 'close out', 'measure'])} {r.choice(['the runbook update', 'the alert threshold change', 'the open escalation', 'the capacity note'])} by {(when + timedelta(days=r.randint(3, 20))).isoformat()}",
    f"{t.lead.name} to raise {r.choice(['headcount', 'the dependency on another team', 'the target revision', 'the tooling gap'])} at the next {t.ritual}",
])}
"""
    return (f"{t.name} weekly {when.isoformat()}", body)


def team_retro(w: World, t: Team, quarter: int) -> Doc:
    r = _rng("retro", t.name, quarter)
    when = date(2024, 1, 1) + timedelta(days=quarter * 91)
    body = f"""# {t.name} retrospective, {_q(when)}

Facilitated by {r.choice(t.members).name}. {t.lead.name} attended as team lead
but did not facilitate, which is the standing convention for retrospectives at
{BRAND}.

## What went well

{_bullets(r.sample([
    "The on-call rotation held without a single unplanned handover.",
    "The migration landed a week early and nothing needed rolling back.",
    "Two new joiners shipped to production inside their first fortnight.",
    "The team said no to three requests that would have derailed the quarter.",
    "Documentation finally caught up with the code.",
    "Cross-team reviews got noticeably faster after the Driftwood change.",
], k=3))}

## What did not

{_bullets(r.sample([
    "Interrupt work ate roughly a third of the quarter and nobody tracked it.",
    "The dependency on another team blocked a deliverable for five weeks.",
    "The team kept postponing the tooling work and paid for it every sprint.",
    "Alert fatigue got worse; several pages were pure noise.",
    "Hiring took longer than planned and the backlog absorbed the difference.",
    "Two incidents had the same root cause because the first follow-up was never done.",
], k=3))}

## Decisions

{t.name} agreed to protect one day a week for maintenance work, to be reviewed
at the end of {_q(when + timedelta(days=91))}. The team also agreed that
{t.metric} stays the single headline metric; the target of {t.metric_target}
is unchanged.
"""
    return (f"{t.name} retro {_q(when)}", body)


def onboarding_guide(w: World, t: Team) -> Doc:
    r = _rng("onboarding", t.name)
    sysline = ", ".join(t.systems) if t.systems else "shared platform services"
    body = f"""# Joining {t.name}

Welcome. This is the first thing to read on your first day with {t.name}.

## Who to talk to

Your team lead is {t.lead.name} ({t.lead.email}). Your onboarding buddy for the
first month is {r.choice(t.members).name}. The {t.division} division covers
{DIVISIONS[t.division]}.

## What you get access to

Ask in your first week for access to {sysline}. Access requests go through
TARNHELM and are approved by your team lead, never by a peer. Access is
reviewed on the cadence set out in OP-171, so expect to reconfirm what you have.

## Week one

{_bullets([
    "Attend Slipway, the new-hire cohort week, which runs monthly.",
    f"Sit in on the {t.name} weekly in {t.room}.",
    f"Read the {t.name} charter and the runbooks for {sysline}.",
    "Pair with your buddy on a small change and ship it end to end.",
    "Do not go on the pager. Nobody joins the rotation before week six.",
])}

## What the team is judged on

{t.name} is measured on {t.metric}, currently targeted at {t.metric_target}.
You will see this number every week at the team meeting.

## House rules

Deployments go through HARBINGER and need a Green Card before they reach
production. Incidents are declared in DRAYCOTT, and every incident above
severity three gets a Blackwater review. Nobody is blamed in those sessions;
that is the entire point of the format.
"""
    return (f"onboarding {t.name}", body)


# --- systems ----------------------------------------------------------------

def system_overview(w: World, s: System) -> Doc:
    r = _rng("sysdoc", s.name)
    team = w.team(s.owner_team)
    body = f"""# {s.name}

{s.name} handles {s.purpose}. It is a tier {s.tier} system, written mainly in
{s.language}, and lives in the {s.repo} repository.

## Ownership

{s.name} is owned by the {s.owner_team} team in the {s.division} division.
The responsible team lead is {team.lead.name}. Changes to {s.name} are approved
by {s.owner_team} and by nobody else, even for one-line fixes.

## What tier {s.tier} means here

{"Tier one means an outage is customer-visible within minutes and pages immediately, day or night." if s.tier == 1 else
 "Tier two means degradation is tolerable for a short window and paging is limited to working hours unless customer impact is confirmed." if s.tier == 2 else
 "Tier three means the system can be down overnight without customer impact, and issues are picked up on the next working day."}

## Dependencies

{s.name} depends on {", ".join(r.sample([x.name for x in w.systems if x.name != s.name], k=3))}.
A hard dependency here means {s.name} cannot serve its primary function without it.

## Operating notes

Capacity is reviewed every {r.randint(30, 120)} days. The current steady-state
load is roughly {r.randint(40, 9000)} requests per second at peak, and the
system is provisioned for {r.randint(2, 5)} times that. Retention for anything
{s.name} writes follows OP-140 unless a customer contract says otherwise.
"""
    return (f"system {s.name}", body)


def system_runbook(w: World, s: System) -> Doc:
    team = w.team(s.owner_team)
    body = f"""# Runbook: {s.name}

For the on-call engineer. {s.name} is owned by {s.owner_team}; the escalation
contact is {team.lead.name} ({team.lead.email}).

## First checks

{_bullets([
    "Confirm the alert in HOLLOWAY before doing anything else.",
    "Check whether a deploy went out in the last hour via HARBINGER.",
    "Check BRAMBLECUT for a flag changed in the last 24 hours.",
    "If a customer is affected, open the case in THISTLEBOURNE immediately.",
])}

## Common failures

{_bullets([
    "Queue depth climbing steadily: usually a slow consumer, not a fast producer. Check consumer lag before scaling anything.",
    "Authentication failures across many devices at once: check certificate validity in TARNHELM first.",
    f"Sudden drop in readings from one region: almost always network, not {s.name}.",
    "Latency up but error rate flat: look at the database plan before blaming the service.",
])}

## What not to do

Do not restart {s.name} to clear a symptom before capturing the current state.
Do not disable an alert during an incident; silence it with an expiry instead.
Do not roll back a schema change without checking whether a consumer has already
written data in the new shape.

## Declaring an incident

Severity is set from OP-127, not from how stressful it feels. If you are unsure
between two levels, pick the higher one and downgrade later. The incident
commander is whoever declared it until they explicitly hand over.
"""
    return (f"runbook {s.name}", body)


def release_notes(w: World, s: System, n: int) -> Doc:
    r = _rng("release", s.name, n)
    when = date(2025, 1, 1) + timedelta(days=n * r.randint(9, 30))
    ver = f"{r.randint(1, 9)}.{r.randint(0, 20)}.{r.randint(0, 9)}"
    body = f"""# {s.name} {ver}

Released {when.isoformat()} by the {s.owner_team} team.

## Changes

{_bullets(r.sample([
    "Reduced memory use on the hot path by reusing buffers between batches.",
    "Added a compatibility check that refuses to start against an older schema.",
    "Fixed a case where retries could duplicate a write after a timeout.",
    "Timestamps are now stored in UTC everywhere, matching the decision in ADR-113.",
    "Added structured logging with a request identifier that survives async hops.",
    "Removed the deprecated endpoint that was scheduled for removal last quarter.",
    "Improved the error returned when a tenant exceeds its quota.",
    "Backfill job now checkpoints, so an interrupted run resumes instead of restarting.",
], k=r.randint(3, 5)))}

## Upgrade notes

{r.choice([
    "This release is backwards compatible and needs no coordination.",
    "Deploy the consumer before the producer. The reverse order will drop messages.",
    "This release contains a migration that takes roughly " + str(r.randint(2, 40)) + " minutes on the largest tenant.",
    "Roll this out to one region first and wait a full day before continuing.",
])}

Rollback is supported to the previous minor version only.
"""
    return (f"release {s.name} {ver}", body)


# --- incidents --------------------------------------------------------------

def postmortem(w: World, inc: Incident) -> Doc:
    sysobj = w.system(inc.system)
    hours = inc.duration_min // 60
    mins = inc.duration_min % 60
    dur = f"{hours} hours {mins} minutes" if hours else f"{mins} minutes"
    # State the total in plain minutes too. Readers compare incidents by a
    # single number, and it keeps the figure literally present in the text.
    dur = f"{dur} ({inc.duration_min} minutes total)" if hours else dur
    body = f"""# Postmortem {inc.iid}

Severity {inc.severity}. {inc.system}. {inc.when.isoformat()}.
Incident commander: {inc.commander.name} ({inc.commander.role}, {inc.team}).
Total time to restore: {dur}.

## Summary

{inc.system}, which handles {sysobj.purpose}, degraded on {inc.when.isoformat()}.
The problem was detected by {inc.detection}. The result was {inc.customer_impact}.

## Root cause

The direct cause was {inc.root_cause}.

This had not been caught earlier because the condition only appears under a
combination that no test covers: production data volume, real device timing,
and a deploy in flight. The {inc.team} team had discussed a similar risk before
but had not prioritised the work.

## Timeline

- {inc.when.isoformat()}: first symptom visible in the data, unnoticed at the time.
- Detection came from {inc.detection}.
- {inc.commander.name} declared the incident and took command.
- Mitigation was applied and service returned to normal after {dur}.

## Follow-up actions

{_bullets(inc.actions)}

Each action has an owner on the {inc.team} team and is tracked to completion.
Per OP-127 a severity {inc.severity} incident requires a Blackwater review
{"within five working days" if inc.severity <= 2 else "at the next scheduled session"}.

## What went well

Escalation was fast and the right people were in the channel early. Nobody
worked around the incident process, and the customer communication went out
before customers had to ask.
"""
    return (f"postmortem {inc.iid}", body)


# --- customers --------------------------------------------------------------

def customer_account(w: World, c: Customer) -> Doc:
    r = _rng("account", c.contract_id)
    body = f"""# Account: {c.name}

Contract {c.contract_id}. Customer since {c.since.isoformat()}.

## Commercials

{c.name} is based in {c.city}, {c.country}, and runs {BRAND} {c.product}
across {c.sites} sites with {c.devices} devices deployed. Annual recurring
revenue on this account is {_eur(c.arr_eur)}. The contract comes up for
renewal on {c.renewal.isoformat()}.

## Service level

The agreed response time for a severity one issue is {c.sla_minutes} minutes.
That clock starts when the case is created in THISTLEBOURNE, not when the
customer first notices something. Escalation follows OP-238.

## Relationship

The customer success manager for this account is {c.csm.name}
({c.csm.email}), working out of {c.csm.office}. Technical escalations go to
the Fathomline team.

## Notes

{r.choice([
    "This customer runs an unusually cold site and has been a useful early tester for low-temperature firmware.",
    "The customer's own IT team polls the API aggressively; this has twice been mistaken for an attack.",
    "Procurement at this customer is slow. Start renewal conversations at least two quarters ahead.",
    "This account has a contractual requirement that data stays inside the EU, which constrains where we can process it.",
    "The site has poor connectivity and relies on store-and-forward more than any other account.",
])}
"""
    return (f"account {c.name}", body)


def qbr_notes(w: World, c: Customer, n: int) -> Doc:
    r = _rng("qbr", c.contract_id, n)
    when = c.since + timedelta(days=180 + n * 91)
    body = f"""# Quarterly business review, {c.name}, {_q(when)}

Attending for {BRAND}: {c.csm.name} and the Capstan team.

## Service performance

Availability over the quarter was {round(r.uniform(99.0, 99.99), 2)} percent
against a contractual floor of {round(r.uniform(98.5, 99.5), 1)} percent.
There were {r.randint(0, 6)} incidents affecting this account, of which
{r.randint(0, 2)} breached the {c.sla_minutes} minute response target.

## Usage

{c.devices} devices are active across {c.sites} sites. Ingest volume grew
roughly {r.randint(-5, 45)} percent quarter on quarter.

## Customer asks

{_bullets(r.sample([
    "Longer retention for raw readings than the standard schedule in OP-140 allows.",
    "A dedicated environment for their own acceptance testing.",
    "Export of the underlying data rather than only the reports in the portal.",
    "Earlier notice before firmware rollouts touch their sites.",
    "Training for a new group of operators after internal reorganisation.",
    "A written statement on where their data is processed and by whom.",
], k=2))}

## Renewal

Renewal is {c.renewal.isoformat()}. Current ARR is {_eur(c.arr_eur)}.
{r.choice(["No expansion signals this quarter.", "The customer hinted at adding sites next year.", "Budget pressure on their side; expect a hard negotiation."])}
"""
    return (f"QBR {c.name} {_q(when)}", body)


# --- governance -------------------------------------------------------------

def policy_doc(w: World, p: Policy) -> Doc:
    rules = "\n".join(f"- {label}: {value}" for label, value in p.rules)
    body = f"""# {p.code} {p.title}

Version {p.version}. Effective {p.effective.isoformat()}.
Policy owner: {p.owner.name} ({p.owner.role}).

## Scope

This policy applies to everyone employed by or contracted to {COMPANY},
including contractors working on customer sites.

## Requirements

{rules}

## Exceptions

Exceptions to {p.code} must be requested in writing and approved by the policy
owner, {p.owner.name}. An approved exception is time limited and is recorded
against the requesting team, not against the individual.

## Review

{p.code} is reviewed annually, or sooner if an incident or audit finding shows
the policy did not work as written. The owner is accountable for the review
happening, even when someone else does the drafting.
"""
    return (f"policy {p.code}", body)


def decision_record(w: World, d: Decision) -> Doc:
    body = f"""# {d.aid}: {d.title}

Status: {d.status}. Date: {d.when.isoformat()}. System: {d.system}.
Author: {d.author.name} ({d.author.role}).

## Context

{d.context}.

## Decision

We will {d.decision}.

## Consequences

{d.consequence}.

## Notes

This record supersedes nothing and is superseded by nothing unless the status
field above says otherwise. If you disagree with this decision, the way to
change it is a new record, not an edit to this one.
"""
    return (f"decision {d.aid}", body)


def project_brief(w: World, pr: Project) -> Doc:
    r = _rng("project", pr.codename)
    body = f"""# Project {pr.codename}

Division: {pr.division}. Status: {pr.status}.
Executive sponsor: {pr.sponsor.name} ({pr.sponsor.role}).
Project lead: {pr.lead.name}.

## Goal

{pr.goal.capitalize()}.

## Budget and timing

Approved budget is {_eur(pr.budget_eur)}. The project started
{pr.start.isoformat()} and targets {pr.target.isoformat()}.
Spend above the approved budget needs a fresh approval under OP-133.

## Teams involved

{_bullets(pr.teams)}

## Risks

{_bullets(r.sample([
    "The work depends on a hardware revision that has not passed environmental testing.",
    "Two of the named teams are already at capacity for the quarter.",
    "The migration path has no rehearsal environment that matches production scale.",
    "A key supplier has a lead time longer than the remaining schedule.",
    "The success criteria are not yet measurable, which makes 'done' a matter of opinion.",
], k=2))}

## How we will know it worked

{pr.codename} is complete when the goal above is demonstrably met in production
for at least one full month, not when the last task is closed.
"""
    return (f"project {pr.codename}", body)


def allhands_notes(w: World, n: int) -> Doc:
    r = _rng("allhands", n)
    when = date(2024, 1, 25) + timedelta(days=n * 30)
    execs = [p for p in w.people if p.division == "Executive"]
    ceo = next(p for p in execs if "Executive Officer" in p.role)
    pr = r.choice(w.projects)
    body = f"""# The Sounding, {when.isoformat()}

The monthly all-hands for {COMPANY}, hosted from {HQ}.

## Opening

{ceo.name} opened with headcount: {BRAND} now employs
{r.randint(1180, 1310)} people across {len(OFFICES)} offices. The largest
office by headcount remains Utrecht.

## Business update

{r.choice(execs).name} reported that annual recurring revenue across the
customer base stands at roughly {_eur(r.randint(18, 34) * 1000000)}, with
{r.randint(2, 7)} new logos signed this quarter and {r.randint(0, 3)} churned.

## Project spotlight

This month the spotlight was on {pr.codename}, sponsored by {pr.sponsor.name}
and led by {pr.lead.name}. The project is {pr.status} against a target of
{pr.target.isoformat()}. Its goal is to {pr.goal}.

## Questions from the floor

{_bullets(r.sample([
    "Whether the on-call compensation scheme in OP-210 will be revisited this year.",
    "Why the Porto office is still waiting on a decision about its lease.",
    "How the company decides which customer asks become roadmap items.",
    "Whether the hiring pause applies to backfills as well as new roles.",
    "What happens to the legacy portal once the replacement is generally available.",
], k=2))}

Answers were given in the room and the recording is in PELTWORTH.
"""
    return (f"all-hands {when.isoformat()}", body)


def audit_finding(w: World, n: int) -> Doc:
    r = _rng("audit", n)
    when = date(2024, 3, 1) + timedelta(days=r.randint(0, 900))
    pol = r.choice(w.policies)
    team = r.choice(w.teams)
    sev = r.choice(["low", "medium", "medium", "high"])
    body = f"""# Audit finding AF-{500 + n}

Raised {when.isoformat()}. Severity: {sev}.
Against: {pol.code} {pol.title}. Owning team: {team.name}.

## Finding

During the review of {pol.code}, the auditor found that
{r.choice([
    "the required review interval had lapsed on a subset of records",
    "approvals were recorded after the fact rather than before the change",
    "the register of active exceptions was incomplete",
    "evidence of the control operating could not be produced for two quarters",
    "the documented process and the process actually followed had diverged",
])}.

## Why it matters

{pol.code} exists so that {r.choice([
    "decisions are traceable to a named approver",
    "access does not quietly accumulate over time",
    "spend is authorised before it is committed",
    "customer data is handled the same way regardless of who is on shift",
])}. The finding does not mean harm occurred; it means we cannot demonstrate
that it did not.

## Response

{team.name}, under {team.lead.name}, accepted the finding and committed to
remediation by {(when + timedelta(days=r.randint(30, 180))).isoformat()}.
The policy owner {pol.owner.name} will confirm closure.
"""
    return (f"audit AF-{500 + n}", body)


def vendor_assessment(w: World, n: int) -> Doc:
    r = _rng("vendor", n)
    vendors = [
        "Halbeck Kalibratie", "Norrsken Componenten", "Praxel Connectivity",
        "Ostmark Enclosures", "Vantage Grid Power", "Kelvin & Sturge Metrology",
        "Brandvoort Logistiek", "Sable Ridge Silicon", "Terhoeve Kunststoffen",
        "Wendelmark Certificering",
    ]
    v = vendors[n % len(vendors)]
    when = date(2024, 2, 1) + timedelta(days=r.randint(0, 880))
    body = f"""# Vendor assessment: {v}

Assessed {when.isoformat()} under OP-162. Assessor:
{r.choice([p for t in w.teams for p in t.members]).name}.

## Supplier

{v} supplies {r.choice([
    "calibration services for the sensor production line",
    "connectors and cable assemblies for field installations",
    "network connectivity for remote sites",
    "machined enclosures rated for marine environments",
    "power conditioning modules for the gateway family",
    "third-party certification of firmware releases",
])}.

## Risk rating

Overall rating: {r.choice(["low", "moderate", "moderate", "elevated"])}.
Annual spend is approximately {_eur(r.randint(15, 600) * 1000)}, which
{r.choice(["is below", "is above", "sits just under"])} the approval threshold
in OP-133.

## Concerns

{_bullets(r.sample([
    "Single source with no qualified alternative, so a disruption stops the line.",
    "Lead times have drifted from six to eleven weeks over the past year.",
    "The supplier subcontracts part of the work and will not name the subcontractor.",
    "No independent security attestation is available.",
    "Financial position looks thin; a credit check was inconclusive.",
    "The contract auto-renews unless cancelled 90 days ahead, which is easy to miss.",
], k=2))}

## Decision

{r.choice([
    "Approved for continued use, reassess in twelve months.",
    "Approved with conditions: a second source must be qualified within two quarters.",
    "Approved for this contract term only; do not extend without a fresh assessment.",
])}
"""
    return (f"vendor {v}", body)


def capacity_note(w: World, s: System, n: int) -> Doc:
    r = _rng("capacity", s.name, n)
    when = date(2025, 2, 1) + timedelta(days=n * 120)
    body = f"""# Capacity note: {s.name}, {_q(when)}

Prepared by the Broadwater working group for the {s.owner_team} team.

## Current position

{s.name} is running at roughly {r.randint(35, 88)} percent of provisioned
capacity at peak. Growth over the last two quarters was
{r.randint(3, 40)} percent, driven mainly by
{r.choice(["new sites coming online", "higher sampling rates on existing devices",
           "a single large customer expanding", "longer retention windows"])}.

## Forecast

At the current rate {s.name} reaches its headroom limit in approximately
{r.randint(2, 14)} months. The recommendation is to
{r.choice([
    "scale horizontally before the next planning cycle rather than react later",
    "reduce retention in line with OP-140 before buying more capacity",
    "move cold data to SILTGRAVE, which would free meaningful headroom",
    "revisit the sampling rate with the customers driving the growth",
])}.

## Cost

Current run cost is approximately {_eur(r.randint(4, 90) * 1000)} per quarter.
The proposed change would {r.choice(["increase", "reduce"])} that by
{r.randint(5, 60)} percent.
"""
    return (f"capacity {s.name} {_q(when)}", body)


def support_escalation(w: World, c: Customer, n: int) -> Doc:
    r = _rng("esc", c.contract_id, n)
    when = date(2025, 1, 1) + timedelta(days=r.randint(0, 600))
    tid = f"ESC-{7000 + (stable_hash(c.contract_id) % 900) + n}"
    body = f"""# Escalation {tid}

Customer: {c.name} (contract {c.contract_id}).
Raised {when.isoformat()}. Handled by Fathomline.

## What the customer reported

{r.choice([
    "Readings from one site stopped updating overnight with no alert raised.",
    "The portal showed a maintenance recommendation that the customer says is clearly wrong.",
    "An invoice did not match the customer's own device count.",
    "A firmware update was applied to a site that was supposed to be excluded.",
    "Two operators received contradictory alerts for the same asset within a minute.",
])}

## Response against SLA

The contractual response time for this account is {c.sla_minutes} minutes.
First response went out in {r.randint(3, 200)} minutes.
{r.choice(["Within target.", "Within target.", "Outside target; a credit was discussed."])}

## Resolution

{r.choice([
    "A gateway had lost its certificate and silently stopped reporting. Reissued through TARNHELM.",
    "The recommendation came from a model that had not been retrained since the asset was refitted.",
    "The device count included units that had been returned but never marked as such in GANTRIDGE.",
    "The exclusion list had been applied to the wrong site group in WRACKSPINDLE.",
    "Duplicate alerting caused by a retry that was not idempotent.",
])}

The customer success manager {c.csm.name} was kept in the loop throughout and
handled the written follow-up.
"""
    return (f"escalation {tid}", body)


def budget_memo(w: World, n: int) -> Doc:
    r = _rng("budget", n)
    when = date(2024, 4, 1) + timedelta(days=n * 90)
    div = list(DIVISIONS)[n % len(DIVISIONS)]
    cfo = next(p for p in w.people if "Financial" in p.role)
    body = f"""# Budget memo: {div} division, {_q(when)}

From the office of {cfo.name}, {cfo.role}.

## Position

The {div} division, which covers {DIVISIONS[div]}, is running
{r.choice(["under", "over", "on"])} budget for the quarter by
{r.randint(1, 18)} percent. Headcount cost is the largest line at
{_eur(r.randint(900, 4200) * 1000)}.

## Drivers

{_bullets(r.sample([
    "Two roles were filled earlier than the plan assumed.",
    "Contractor spend continued past the point where it was meant to taper.",
    "Cloud cost rose with ingest volume, roughly in line with revenue.",
    "A hardware prototype run was pulled forward a quarter.",
    "Travel came in below plan because two customer visits moved to video.",
], k=2))}

## Approvals

Anything above the threshold in OP-133 needs sign-off before commitment, not
after. This memo is not an approval; it is a statement of position.
"""
    return (f"budget {div} {_q(when)}", body)


def interview_debrief(w: World, n: int) -> Doc:
    r = _rng("interview", n)
    t = w.teams[n % len(w.teams)]
    when = date(2025, 1, 1) + timedelta(days=r.randint(0, 560))
    ref = f"REQ-{300 + n}"
    body = f"""# Interview debrief {ref}

Role: {r.choice(['Software Engineer', 'Senior Software Engineer', 'Field Engineer', 'Site Reliability Engineer', 'Product Manager'])}
in {t.name} ({t.division}). Debrief held {when.isoformat()}.
Hiring manager: {t.lead.name}.

## Panel

{_bullets([f"{p.name} ({p.role})" for p in r.sample(t.members, k=min(len(t.members), 3))])}

## Signal

{r.choice([
    "Strong on systems reasoning, thin on the operational side. The panel split on whether that is trainable here.",
    "Clear communicator who explained a past failure without defensiveness, which the panel weighted heavily.",
    "Deep experience but only in a much larger organisation; questions remain about working without that scaffolding.",
    "Good technical depth, but did not ask a single question about the customer or the domain.",
    "Comfortable with ambiguity and pushed back on the problem statement, which the panel liked.",
])}

## Outcome

{r.choice(['Advance to final stage.', 'Offer.', 'No offer, encourage to reapply.', 'No offer.'])}
Decision recorded in ORRIDGE. Feedback to the candidate goes out within the
window set in the hiring standard, regardless of outcome.
"""
    return (f"interview {ref}", body)


def newsletter(w: World, n: int) -> Doc:
    r = _rng("news", n)
    when = date(2024, 2, 8) + timedelta(days=n * 30)
    t = w.teams[n % len(w.teams)]
    body = f"""# Ostraveen internal, issue {40 + n}

{when.isoformat()}. Circulated to everyone at {COMPANY}.

## Team in focus

This issue features {t.name} from the {t.division} division. The team
{t.mission}, is led by {t.lead.name}, and is measured on {t.metric}
with a target of {t.metric_target}.

## Shipped

{_bullets(r.sample([
    "The new component library reached parity with the legacy portal widgets.",
    "Firmware rollbacks are now retained on every device in the field.",
    "Invoice generation moved onto the event log and restatements became explainable.",
    "The build farm dropped average pipeline time by a third.",
    "Cold telemetry now moves to SILTGRAVE automatically at the retention boundary.",
], k=2))}

## People

{r.randint(3, 14)} people joined this month across
{r.randint(2, 5)} offices. The next Slipway cohort starts
{(when + timedelta(days=r.randint(5, 25))).isoformat()}.

## Reminder

{r.choice([
    "Access reviews under OP-171 are due. Your team lead approves, not your neighbour.",
    "Expenses need a receipt and a reason, per OP-156.",
    "If you are on call, check that DRAYCOTT has your current number.",
    "Anything customer-facing goes through THISTLEBOURNE, even if a customer asked you directly.",
])}
"""
    return (f"newsletter {40 + n}", body)


def company_handbook(w: World) -> Doc:
    lines = []
    for name, purpose, freq in RITUALS:
        lines.append(f"- {name}: {purpose}, held {freq}")
    prod = "\n".join(f"- {n} ({d}): {desc}" for n, d, desc in PRODUCTS)
    offices = "\n".join(f"- {c}, {cc}, {addr} ({kind})" for c, cc, addr, kind in OFFICES)
    divs = "\n".join(f"- {k}: {v}" for k, v in DIVISIONS.items())
    body = f"""# {COMPANY} handbook

## The company

{COMPANY}, trading as {BRAND}, was founded on {FOUNDED.isoformat()} and is
registered under Chamber of Commerce number {KVK}. The registered office is
{HQ}.

{BRAND} builds sensor networks and predictive maintenance software for port,
lock and bridge infrastructure. Customers are port authorities, waterway
managers and heavy logistics operators.

## Offices

{offices}

## Divisions

{divs}

## Products

{prod}

## Rituals

{lines and chr(10).join(lines)}

## How decisions are recorded

Architecture decisions are written as records with a number, a status and a
consequence, and they are never edited after the fact. Changing a decision
means writing a new record.

## How incidents work

Incidents are declared in DRAYCOTT, severity comes from OP-127, and anything
above severity three gets a Blackwater review. Reviews are blameless by
construction: the question is what made the failure possible, not who typed.
"""
    return ("company handbook", body)

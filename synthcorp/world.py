"""Deterministic world model for the Ostraveen synthetic corpus.

The corpus exists to benchmark retrieval, not recall. Every proper noun,
identifier and number in here is coined: none of it appears in any public
dataset, so a language model cannot answer questions about it from
pretraining. A correct answer is therefore evidence that retrieval worked.

Everything is derived from a single seed, so the world is reproducible and
the golden question set can be generated from the same objects that produced
the documents.
"""

from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass, field
from datetime import date, timedelta

SEED = 20260728

# --- name pools -------------------------------------------------------------
# Deliberately uncommon combinations. Surnames are coined or rare enough that
# a first+last pair is effectively unique on the open web.

FIRST_NAMES = [
    "Marleen", "Idris", "Anneke", "Joris", "Sanne", "Ruben", "Fenna", "Wouter",
    "Bram", "Elske", "Tomasz", "Nadia", "Casper", "Ilja", "Merel", "Sef",
    "Ravi", "Lieke", "Bastiaan", "Yara", "Douwe", "Nynke", "Olav", "Roosmarijn",
    "Thijs", "Amina", "Gerlof", "Sigrid", "Pepijn", "Machteld", "Hidde", "Zofia",
    "Egbert", "Marit", "Lucas", "Wieke", "Arend", "Tessel", "Joost", "Hanne",
    "Feike", "Noor", "Menno", "Saar", "Rutger", "Iris", "Boudewijn", "Aleid",
    "Steven", "Fleur", "Diederik", "Maud", "Govert", "Anouk", "Wibe", "Doutzen",
]

LAST_NAMES = [
    "Vosskuijl", "Tenhaeff", "Brummelkamp", "Wendelaar", "Ostendorp",
    "Kaltenbrink", "Doornbosch", "Ganzeveld", "Nieuwstadt", "Haverkort",
    "Wierzbicki", "Kalverboer", "Rensenbrink", "Stellingwerf", "Bruinsma",
    "Oosterhuis", "Veldkamp", "Hoogeveen", "Zandbergen", "Terlouw",
    "Prinsenberg", "Waalkens", "Meerdink", "Slootweg", "Boermans",
    "Grevelink", "Hulshoff", "Aldershof", "Reinders", "Kuipershoek",
    "Nauta", "Vermeulen-Roze", "Steenbergen", "Dijkgraaf", "Elzinga",
    "Portegies", "Bergsma", "Klaassens", "Oomkens", "Wijngaarden",
    "Sikkema", "Boonstra", "Havelaar", "Rozenburg", "Deinum",
    "Kwakkel", "Feddema", "Ubbink", "Tolhuis", "Sneijders",
]

OFFICES = [
    ("Utrecht", "NL", "Kanaalweg 217", "HQ"),
    ("Groningen", "NL", "Damsterdiep 84", "engineering"),
    ("Antwerpen", "BE", "Napelsstraat 39", "field operations"),
    ("Porto", "PT", "Rua do Freixo 512", "engineering"),
    ("Tallinn", "EE", "Sadama 21", "field operations"),
    ("Bergen", "NO", "Bryggen 14", "field operations"),
]

DIVISIONS = {
    "Terra": "sensor hardware, enclosures and field-installable gateways",
    "Flux": "the software platform, telemetry pipeline and customer-facing apps",
    "Verrin": "professional services, deployment and customer engineering",
    "Kelder": "research: signal processing, failure models and applied ML",
}

# Internal systems. The names are the highest-value needles in the corpus:
# each is a coined single word bound to exactly one owning team and purpose.
SYSTEMS = [
    ("HARBINGER", "release orchestration and staged rollout", "Flux"),
    ("PELTWORTH", "internal knowledge base and document archive", "Flux"),
    ("DRAYCOTT", "incident management and on-call paging", "Flux"),
    ("MOSSVANE", "telemetry lake for raw sensor readings", "Flux"),
    ("QUILLBACK", "continuous integration and build farm", "Flux"),
    ("TARNHELM", "secrets management and credential rotation", "Flux"),
    ("SILTGRAVE", "cold archive for expired telemetry", "Flux"),
    ("VESPERLINE", "customer portal and reporting front end", "Flux"),
    ("ORRIDGE", "HR information system and org registry", "Flux"),
    ("BRAMBLECUT", "feature flag and progressive delivery service", "Flux"),
    ("NETTLEFOLD", "device fleet inventory and health tracking", "Terra"),
    ("CALDERWEIR", "billing, metering and invoice generation", "Flux"),
    ("HOLLOWAY", "metrics, tracing and alerting backbone", "Flux"),
    ("WRACKSPINDLE", "over-the-air firmware distribution", "Terra"),
    ("GANTRIDGE", "physical asset registry and serial tracking", "Terra"),
    ("FENWORTH", "procurement and supplier onboarding", "Verrin"),
    ("SABLEMERE", "model registry and training pipeline", "Kelder"),
    ("THISTLEBOURNE", "customer support desk and ticket routing", "Verrin"),
    ("KESTRELMARK", "public API gateway and rate limiting", "Flux"),
    ("VERMILLOW", "design system and component library", "Flux"),
    ("ASHDOWNE", "field survey capture on ruggedised tablets", "Verrin"),
    ("QUARRENDON", "long-range radio mesh coordination", "Terra"),
    ("LIMEHOUSE", "data quality gates and schema enforcement", "Kelder"),
    ("BROADWATER", "capacity forecasting and cost attribution", "Flux"),
]

TEAMS = [
    ("Tidewright", "Flux", "keeps the telemetry ingest path fast and lossless"),
    ("Sluicegate", "Flux", "owns the public API surface and its contracts"),
    ("Cormorant", "Flux", "builds the customer portal experience"),
    ("Dredgeline", "Flux", "runs storage, retention and archival"),
    ("Foghorn", "Flux", "owns alerting, paging and the on-call experience"),
    ("Anchorwatch", "Flux", "platform reliability and incident response"),
    ("Bilgepump", "Flux", "internal tooling and developer productivity"),
    ("Spindrift", "Flux", "billing correctness and revenue reporting"),
    ("Halyard", "Flux", "identity, access control and secrets"),
    ("Marlinspike", "Terra", "gateway firmware and radio stack"),
    ("Keelhaul", "Terra", "enclosure design and environmental hardening"),
    ("Crowsnest", "Terra", "sensor calibration and factory test rigs"),
    ("Bosun", "Terra", "fleet provisioning and OTA delivery"),
    ("Windlass", "Terra", "power management and battery lifetime"),
    ("Grapnel", "Verrin", "site surveys and installation planning"),
    ("Capstan", "Verrin", "customer onboarding and integration"),
    ("Fathomline", "Verrin", "support escalation and field response"),
    ("Bollard", "Verrin", "training, documentation and enablement"),
    ("Driftnet", "Kelder", "anomaly detection research"),
    ("Sextant", "Kelder", "failure-mode modelling for lock gates"),
    ("Astrolabe", "Kelder", "signal processing for vibration data"),
    ("Loadstar", "Kelder", "model deployment and evaluation"),
]

PRODUCTS = [
    ("Tidewatch", "Flux", "continuous monitoring for movable bridges and locks"),
    ("Quaystone", "Flux", "predictive maintenance for quay cranes and bollards"),
    ("Lockstep", "Flux", "waterway traffic coordination and lock scheduling"),
    ("Marlgate", "Terra", "the industrial sensor hardware line"),
    ("Corvane", "Terra", "the edge gateway appliance family"),
]

CUSTOMERS = [
    ("Kaldenhoek Port Authority", "NL", "Kaldenhoek"),
    ("Verwoude Waterwegbeheer", "NL", "Zwolle"),
    ("Scheldt Terminal Combine", "BE", "Antwerpen"),
    ("Douro Freight Collective", "PT", "Porto"),
    ("Narva Baltic Logistics", "EE", "Narva"),
    ("Fjordworks Bergen", "NO", "Bergen"),
    ("Rhine Corridor Consortium", "DE", "Duisburg"),
    ("Marsdiep Havenbedrijf", "NL", "Den Helder"),
    ("Grimsvik Terminal Group", "SE", "Goteborg"),
    ("Ostend Cargo Handling", "BE", "Oostende"),
    ("Vlietlanden Sluisbeheer", "NL", "Gouda"),
    ("Aalborg Kanalservice", "DK", "Aalborg"),
    ("Weserhafen Betrieb", "DE", "Bremerhaven"),
    ("Setubal Docks Authority", "PT", "Setubal"),
    ("Klaipeda Freight Gate", "LT", "Klaipeda"),
    ("Hoekwater Terminals", "NL", "Vlissingen"),
]

POLICIES = [
    ("OP-101", "Information Security Policy", "Ganzeveld"),
    ("OP-114", "Remote and Hybrid Work Policy", "Doornbosch"),
    ("OP-127", "Incident Severity Classification", "Ganzeveld"),
    ("OP-133", "Procurement Approval Thresholds", "Wendelaar"),
    ("OP-140", "Telemetry Data Retention Schedule", "Tenhaeff"),
    ("OP-156", "Travel and Expense Rules", "Wendelaar"),
    ("OP-162", "Vendor Risk Assessment Procedure", "Ganzeveld"),
    ("OP-171", "Access Review Cadence", "Ganzeveld"),
    ("OP-188", "Field Engineer Safety Protocol", "Haverkort"),
    ("OP-195", "Customer Data Handling Standard", "Tenhaeff"),
    ("OP-203", "Firmware Release Gating", "Nieuwstadt"),
    ("OP-210", "On-Call Compensation Scheme", "Doornbosch"),
    ("OP-224", "Open Source Contribution Policy", "Tenhaeff"),
    ("OP-238", "Customer Escalation Ladder", "Haverkort"),
    ("OP-245", "Hardware Return and RMA Handling", "Nieuwstadt"),
]

RITUALS = [
    ("Tideline", "quarterly planning summit", "quarterly"),
    ("Fathom", "weekly metrics and health review", "weekly"),
    ("The Sounding", "monthly company all-hands", "monthly"),
    ("Blackwater review", "blameless postmortem session", "per incident"),
    ("Green Card", "pre-deployment approval gate", "per release"),
    ("Driftwood", "biweekly cross-team architecture forum", "biweekly"),
    ("Slipway", "new-hire onboarding cohort week", "monthly"),
]

ROOT_CAUSES = [
    "a schema migration ran before its dependent consumer was redeployed",
    "an expired intermediate certificate in the device trust chain",
    "a retry storm from field gateways after a brief network partition",
    "an unbounded query plan after table statistics went stale",
    "a feature flag defaulted to on for a tenant it was never tested against",
    "disk exhaustion caused by an archival job that stopped pruning",
    "a clock skew of several minutes on a batch of freshly imaged gateways",
    "a connection pool sized for the old traffic profile",
    "a firmware build shipped with debug logging left enabled",
    "a null reading from a miscalibrated sensor that no validator rejected",
    "a deadlock between the billing rollup and the retention sweep",
    "a misapplied rate limit that throttled the customer's own polling",
    "an upstream vendor API changed a field type without notice",
    "a memory leak in the radio mesh coordinator under high packet loss",
    "a backup restore test that was never actually exercising the restore",
]

DETECTION = [
    "an automated alert from HOLLOWAY",
    "a customer report through THISTLEBOURNE",
    "a field engineer noticing stale readings on site",
    "the on-call engineer during a routine check",
    "a failed synthetic probe in the release pipeline",
    "an anomaly flagged by a Driftnet model",
]


def _rng(*parts: object) -> random.Random:
    """Stable per-entity RNG so entities do not shift when others are added."""
    key = "|".join(str(p) for p in parts)
    digest = hashlib.sha256(f"{SEED}:{key}".encode()).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))  # noqa: S311 - fixture data, not crypto


def stable_hash(text: str) -> int:
    """A hash that survives a restart.

    Python randomises str.__hash__ per process, so builtin hash() silently
    breaks reproducibility: the same seed produces a different corpus on every
    run. Anything that has to be stable across runs uses this instead.
    """
    return int.from_bytes(hashlib.sha256(text.encode()).digest()[:4], "big")


def opaque_name(*parts: object) -> str:
    """Filename with no semantic signal, the way scraped data actually looks."""
    key = "|".join(str(p) for p in parts)
    # sha1 is used as a short stable identifier, never as a security control.
    return hashlib.sha1(f"{SEED}:{key}".encode()).hexdigest()[:12]  # noqa: S324


@dataclass(frozen=True)
class Person:
    pid: str
    name: str
    email: str
    role: str
    division: str
    team: str
    office: str
    started: date

    @property
    def surname(self) -> str:
        return self.name.split(" ", 1)[1]


@dataclass
class Team:
    name: str
    division: str
    mission: str
    lead: Person
    members: list[Person]
    systems: list[str]
    ritual: str
    metric: str
    metric_target: str
    room: str


@dataclass
class System:
    name: str
    purpose: str
    division: str
    owner_team: str
    tier: int
    language: str
    repo: str


@dataclass
class Policy:
    code: str
    title: str
    owner: Person
    effective: date
    version: str
    rules: list[tuple[str, str]]


@dataclass
class Customer:
    name: str
    country: str
    city: str
    contract_id: str
    product: str
    since: date
    arr_eur: int
    sites: int
    devices: int
    csm: Person
    sla_minutes: int
    renewal: date


@dataclass
class Incident:
    iid: str
    when: date
    severity: int
    system: str
    team: str
    commander: Person
    duration_min: int
    root_cause: str
    detection: str
    customer_impact: str
    actions: list[str]


@dataclass
class Decision:
    aid: str
    title: str
    when: date
    status: str
    system: str
    author: Person
    context: str
    decision: str
    consequence: str


@dataclass
class Project:
    codename: str
    division: str
    sponsor: Person
    lead: Person
    budget_eur: int
    start: date
    target: date
    status: str
    teams: list[str]
    goal: str


@dataclass
class World:
    people: list[Person] = field(default_factory=list)
    teams: list[Team] = field(default_factory=list)
    systems: list[System] = field(default_factory=list)
    policies: list[Policy] = field(default_factory=list)
    customers: list[Customer] = field(default_factory=list)
    incidents: list[Incident] = field(default_factory=list)
    decisions: list[Decision] = field(default_factory=list)
    projects: list[Project] = field(default_factory=list)

    def team(self, name: str) -> Team:
        return next(t for t in self.teams if t.name == name)

    def system(self, name: str) -> System:
        return next(s for s in self.systems if s.name == name)


COMPANY = "Ostraveen Halbrecht B.V."
BRAND = "Ostraveen"
FOUNDED = date(2009, 3, 14)
KVK = "58221947"
HQ = "Kanaalweg 217, Utrecht"


def _person(idx: int, role: str, division: str, team: str) -> Person:
    r = _rng("person", idx)
    first = FIRST_NAMES[idx % len(FIRST_NAMES)]
    last = LAST_NAMES[(idx * 7 + 3) % len(LAST_NAMES)]
    name = f"{first} {last}"
    office = r.choice(OFFICES)[0]
    started = date(2009, 3, 14) + timedelta(days=r.randint(0, 6100))
    handle = f"{first[0].lower()}.{last.lower().replace('-', '').replace(' ', '')}"
    return Person(
        pid=f"OV-{4000 + idx}",
        name=name,
        email=f"{handle}@ostraveen.example",
        role=role,
        division=division,
        team=team,
        office=office,
        started=started,
    )


def build_world(scale: int = 1) -> World:
    """Build the world. `scale` multiplies the volume of episodic records
    (incidents, decisions, customer relationships) without changing the
    stable org structure, so questions about the org stay stable."""
    w = World()
    idx = 0

    # Executives ------------------------------------------------------------
    exec_roles = [
        ("Chief Executive Officer", "Executive"),
        ("Chief Technology Officer", "Executive"),
        ("Chief Operating Officer", "Executive"),
        ("Chief Financial Officer", "Executive"),
        ("Chief Product Officer", "Executive"),
        ("Chief People Officer", "Executive"),
        ("Chief Information Security Officer", "Executive"),
    ]
    for role, div in exec_roles:
        w.people.append(_person(idx, role, div, "Executive"))
        idx += 1

    # Teams and their members ----------------------------------------------
    for tname, division, mission in TEAMS:
        r = _rng("team", tname)
        lead = _person(idx, f"Team Lead, {tname}", division, tname)
        idx += 1
        members = []
        for _ in range(r.randint(4, 9)):
            role = r.choice([
                "Software Engineer", "Senior Software Engineer", "Firmware Engineer",
                "Site Reliability Engineer", "Data Engineer", "Product Designer",
                "Field Engineer", "Research Engineer", "Quality Engineer",
                "Technical Writer", "Product Manager",
            ])
            members.append(_person(idx, role, division, tname))
            idx += 1
        owned = [s[0] for s in SYSTEMS if s[2] == division]
        r.shuffle(owned)
        systems = owned[: r.randint(1, 2)]
        metric, target = r.choice([
            ("ingest lag at the 99th percentile", f"under {r.randint(2, 9)} seconds"),
            ("change failure rate", f"below {r.randint(3, 12)} percent"),
            ("mean time to restore", f"under {r.randint(20, 90)} minutes"),
            ("first response time on escalations", f"under {r.randint(10, 45)} minutes"),
            ("gateway provisioning success rate", f"above {r.randint(96, 99)} percent"),
            ("model precision on held-out faults", f"above {r.randint(82, 94)} percent"),
            ("documentation coverage of shipped endpoints", f"above {r.randint(80, 98)} percent"),
            ("battery lifetime on the reference profile", f"above {r.randint(18, 40)} months"),
        ])
        # Draw in this order and no other: the world is reproducible only if
        # the sequence of random draws is stable, so a refactor that reorders
        # these two lines silently regenerates a different company.
        ritual = r.choice(RITUALS)[0]
        room = (
            f"{r.choice(OFFICES)[0]} room "
            f"{r.choice('ABCDE')}{r.randint(1, 4)}.{r.randint(10, 39)}"
        )
        w.teams.append(Team(
            name=tname, division=division, mission=mission, lead=lead,
            members=members, systems=systems, ritual=ritual,
            metric=metric, metric_target=target, room=room,
        ))
    w.people.extend([p for t in w.teams for p in [t.lead, *t.members]])

    # Systems ---------------------------------------------------------------
    for sname, purpose, division in SYSTEMS:
        r = _rng("system", sname)
        candidates = [t.name for t in w.teams if t.division == division]
        w.systems.append(System(
            name=sname, purpose=purpose, division=division,
            owner_team=r.choice(candidates), tier=r.choice([1, 1, 2, 2, 3]),
            language=r.choice(["Go", "Rust", "Python", "TypeScript", "Elixir", "C"]),
            repo=f"ostraveen/{sname.lower()}",
        ))

    # Policies --------------------------------------------------------------
    by_surname = {p.surname: p for p in w.people}
    for code, title, owner_hint in POLICIES:
        r = _rng("policy", code)
        owner = by_surname.get(owner_hint) or r.choice(w.people)
        rules = []
        for _ in range(r.randint(4, 7)):
            label, value = r.choice([
                ("Approval threshold", f"EUR {r.randint(2, 40) * 500:,}".replace(",", ".")),
                ("Review interval", f"every {r.randint(30, 180)} days"),
                ("Retention period", f"{r.randint(6, 84)} months"),
                ("Escalation window", f"{r.randint(15, 240)} minutes"),
                ("Minimum approvers", f"{r.randint(1, 4)}"),
                ("Notification deadline", f"within {r.randint(2, 72)} hours"),
                ("Maximum exception duration", f"{r.randint(7, 90)} days"),
                ("Audit sample size", f"{r.randint(5, 40)} records per quarter"),
            ])
            rules.append((label, value))
        w.policies.append(Policy(
            code=code, title=title, owner=owner,
            effective=date(2023, 1, 1) + timedelta(days=r.randint(0, 1000)),
            version=f"{r.randint(1, 6)}.{r.randint(0, 9)}", rules=rules,
        ))

    # Customers -------------------------------------------------------------
    verrin = [t for t in w.teams if t.division == "Verrin"]
    csm_pool = [p for t in verrin for p in t.members]
    for i in range(len(CUSTOMERS) * scale):
        base = CUSTOMERS[i % len(CUSTOMERS)]
        r = _rng("customer", i)
        # The suffix must be unique per group, not drawn from a short cycling
        # list: two customers sharing a name would make every question about
        # that name ambiguous, and the golden answer would be indefensible.
        group = i // len(CUSTOMERS)
        name = base[0] if group == 0 else f"{base[0]} (Division {group})"
        w.customers.append(Customer(
            name=name, country=base[1], city=base[2],
            contract_id=f"CTR-{2000 + i * 7}",
            product=r.choice([p[0] for p in PRODUCTS]),
            since=date(2014, 1, 1) + timedelta(days=r.randint(0, 4200)),
            arr_eur=r.randint(40, 900) * 1000,
            sites=r.randint(1, 14), devices=r.randint(20, 2400),
            csm=r.choice(csm_pool), sla_minutes=r.choice([15, 30, 60, 120, 240]),
            renewal=date(2026, 1, 1) + timedelta(days=r.randint(0, 900)),
        ))

    # Incidents -------------------------------------------------------------
    for i in range(220 * scale):
        r = _rng("incident", i)
        sysname = r.choice([s.name for s in w.systems])
        sysobj = w.system(sysname)
        team = w.team(sysobj.owner_team)
        when = date(2024, 1, 1) + timedelta(days=r.randint(0, 940))
        sev = r.choice([1, 2, 2, 3, 3, 3, 4, 4])
        w.incidents.append(Incident(
            iid=f"INC-{when.year}-{1000 + i}",
            when=when, severity=sev, system=sysname, team=team.name,
            commander=r.choice([team.lead, *team.members]),
            duration_min=r.randint(8, 700),
            root_cause=r.choice(ROOT_CAUSES),
            detection=r.choice(DETECTION),
            customer_impact=r.choice([
                "no customer-visible impact",
                f"delayed readings for {r.randint(2, 40)} sites",
                f"portal unavailable for {r.randint(3, 90)} minutes",
                f"{r.randint(1, 9)} customers received duplicate alerts",
                "billing figures were restated the following day",
                f"firmware rollout paused for {r.randint(1, 14)} days",
            ]),
            actions=r.sample([
                "add a pre-deploy compatibility check to HARBINGER",
                "alert on certificate expiry 30 days ahead in HOLLOWAY",
                "introduce exponential backoff with jitter in the gateway client",
                "schedule a nightly statistics refresh",
                "require a tenant allowlist for every new flag in BRAMBLECUT",
                "add a disk headroom alert with a hard floor",
                "verify clock sync during factory imaging",
                "resize the pool and add saturation alerting",
                "strip debug logging in the release build profile",
                "reject physically impossible readings at the LIMEHOUSE gate",
                "serialise the rollup and sweep jobs",
                "exclude first-party polling from the rate limiter",
                "pin the vendor API version and add a contract test",
                "add a soak test under simulated packet loss",
                "run a quarterly restore drill against a real backup",
            ], k=r.randint(2, 4)),
        ))

    # Architecture decisions ------------------------------------------------
    for i in range(90 * scale):
        r = _rng("adr", i)
        sysobj = r.choice(w.systems)
        team = w.team(sysobj.owner_team)
        title, dec, cons = r.choice([
            ("Adopt columnar storage for raw telemetry",
             "store raw readings in a columnar format partitioned by day and site",
             "queries over long windows get cheaper, but small point lookups get slower"),
            ("Move gateway authentication to short-lived certificates",
             "issue 24-hour device certificates from TARNHELM instead of static keys",
             "key theft stops being permanent, at the cost of a renewal path that must never fail"),
            ("Split ingest from validation",
             "accept readings first and validate asynchronously",
             "ingest stays available during validator deploys, but bad data is visible briefly"),
            ("Standardise on a single time representation",
             "store every timestamp in UTC and render local time only in the portal",
             "removes a class of daylight-saving bugs, requires a migration of historic rows"),
            ("Introduce per-tenant rate limits at the edge",
             "enforce quotas in KESTRELMARK rather than in each service",
             "one place to reason about limits, but the gateway becomes a shared failure domain"),
            ("Replace polling with change notifications",
             "push updates to the portal over a persistent channel",
             "lower latency and load, at the cost of connection state to manage"),
            ("Retire the bespoke scheduler",
             "move batch work onto the platform scheduler and delete the custom one",
             "less code to own, but the migration touches every batch job"),
            ("Version the public API by header",
             "select the API version from a request header rather than the path",
             "cleaner URLs and easier deprecation, harder to inspect in logs"),
            ("Keep firmware rollbacks always available",
             "retain the previous firmware image on every device",
             "safe rollback anywhere, at the cost of flash budget on older hardware"),
            ("Separate the billing read model",
             "derive invoices from an append-only event log",
             "restatements become explainable, but the log becomes load-bearing"),
        ])
        w.decisions.append(Decision(
            aid=f"ADR-{100 + i}",
            title=title,
            when=date(2023, 6, 1) + timedelta(days=r.randint(0, 1100)),
            status=r.choice(["accepted", "accepted", "accepted", "superseded", "proposed"]),
            system=sysobj.name, author=r.choice([team.lead, *team.members]),
            context=f"{sysobj.name} handles {sysobj.purpose}, and the previous approach "
                    f"had started to show its limits as volume grew",
            decision=dec, consequence=cons,
        ))

    # Projects --------------------------------------------------------------
    project_names = [
        "SALTMARSH", "GLASSWING", "IRONBOUND", "PALEHORN", "COLDFURROW",
        "WATERSMEET", "DEEPKEEL", "STORMGLASS", "BRIGHTLINE", "OAKENFOLD",
        "TALLOWMERE", "GREYSTRAND", "NIGHTJAR", "FALLOWFIELD", "SPARROWGATE",
    ]
    execs = [p for p in w.people if p.division == "Executive"]
    for i, code in enumerate(project_names * scale):
        r = _rng("project", i)
        division = r.choice(list(DIVISIONS))
        cands = [t for t in w.teams if t.division == division]
        lead_team = r.choice(cands)
        start = date(2024, 1, 1) + timedelta(days=r.randint(0, 700))
        w.projects.append(Project(
            codename=code if i < len(project_names) else f"{code}-{i // len(project_names) + 1}",
            division=division, sponsor=r.choice(execs), lead=lead_team.lead,
            budget_eur=r.randint(60, 1800) * 1000, start=start,
            target=start + timedelta(days=r.randint(90, 620)),
            status=r.choice(["on track", "at risk", "delivered", "paused", "on track"]),
            teams=[t.name for t in r.sample(cands, k=min(len(cands), r.randint(1, 3)))],
            goal=r.choice([
                "cut telemetry storage cost per site by half",
                "bring a new sensor family to production readiness",
                "reduce field installation time to under a single shift",
                "replace the legacy portal with the new component library",
                "reach sub-second alerting for severity one conditions",
                "certify the gateway for a colder operating range",
                "consolidate three billing paths into one",
                "make every model prediction traceable to its training run",
            ]),
        ))

    return w

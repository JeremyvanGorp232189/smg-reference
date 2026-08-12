"""Query preprocessing, mirroring the original mcp.py/knowledge.py steps:

- k floor: retrieval always works on a candidate pool of at least 15
- tech-entity regex: identifiers in the query (camelCase, snake_case, dotted
  paths, version strings) drive the entity boost and the literal lane
- secondary query: conversational framing is stripped and a keyword-only
  variant is queued; both rankings are RRF-merged
"""

import re

K_FLOOR = 15
MAX_QUERY_CHARS = 2000  # bounds worst-case lane cost on adversarial input


def sanitize_query(query: str) -> str:
    """Shared query guard for every retrieval entrypoint (REST and MCP).
    Rejects a blank query (all-whitespace embeds to an arbitrary point in
    vector space and returns noise) and bounds the length (a multi-thousand-
    term query builds a pathological full-text query). Raising ValueError lets
    each caller surface the error in its own protocol."""
    cleaned = query.strip()
    if not cleaned:
        raise ValueError("query must not be blank")
    return cleaned[:MAX_QUERY_CHARS]

_TECH_ENTITY = re.compile(
    r"""
    [A-Za-z]+(?:[A-Z][a-z0-9]+)+        # camelCase / PascalCase
    | [a-z0-9]+(?:_[a-z0-9]+)+          # snake_case
    | [\w-]+\.(?:py|ts|js|sql|md|yml|yaml|json|sh|txt)\b   # filenames
    | [A-Za-z][\w-]*(?:\.[A-Za-z][\w-]*)+                  # dotted.paths
    | v?\d+\.\d+(?:\.\d+)?              # version strings
    """,
    re.VERBOSE,
)

_GREETING = re.compile(
    r"^\s*(?:hi|hey|hello|hoi|yo|dear)\b[^,.!?]*[,.!?]\s*", re.IGNORECASE
)
_FILLER = re.compile(
    r"\b(?:please|can you|could you|would you|show me|tell me|i want to know|"
    r"what is|what are|how do i|how does|do we have|find|search for)\b",
    re.IGNORECASE,
)
_STOPWORDS = frozenset(
    "the a an of in on at for to with and or is are was were be been do does "
    "did about any some our your my their this that these those it its".split()
)


def extract_tech_entities(query: str) -> list[str]:
    """Identifier-shaped tokens in the query, longest first, deduplicated."""
    seen: dict[str, None] = {}
    for match in _TECH_ENTITY.findall(query):
        seen.setdefault(match, None)
    return sorted(seen, key=len, reverse=True)


def secondary_query(query: str) -> str | None:
    """Keyword-only variant of the query; None when it adds nothing new."""
    stripped = _GREETING.sub("", query)
    stripped = _FILLER.sub(" ", stripped)
    words = [
        w for w in re.findall(r"[\w./-]+", stripped) if w.lower() not in _STOPWORDS
    ]
    candidate = " ".join(words).strip()
    if not candidate or candidate.lower() == query.lower().strip():
        return None
    return candidate

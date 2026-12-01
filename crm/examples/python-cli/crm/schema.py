"""The reference schema of Appendix B: the header fields in canonical order, the person fields,
the enums, which fields hold dates or numbers, and the texts the operations write."""

FIELDS = (
    "company", "stage", "lost_reason", "priority", "next_action", "next_date", "owner",
    "value", "value_eur", "start_date", "renewal_date", "industry", "origin", "source",
    "scale", "hq", "ownership", "tools", "trajectory", "people",
)
PERSON_FIELDS = (
    "name", "title", "role", "thread", "priority", "profile", "email", "requested",
    "connected", "in_role_since", "note",
)

STAGES = ("prospect", "contact", "referred", "discovery", "demo", "proposal", "parked", "won",
          "lost")
OPEN_STAGES = ("contact", "referred", "discovery", "demo", "proposal")
LOST_REASONS = ("no-budget", "no-need", "competitor", "timing", "ghosted", "other")

ENUMS = {
    "stage": STAGES,
    "lost_reason": LOST_REASONS,
    "priority": ("1", "2", "3"),
    "value": ("pilot", "paid", "unknown"),
    "origin": ("network", "list", "inbound"),
}
PERSON_ENUMS = {
    "role": ("buyer", "champion", "user", "other", "unknown"),
    "thread": ("primary", "bench"),
    "priority": ("1", "2", "3"),
}

REQUIRED = ("company", "stage", "source")
DATE_FIELDS = ("next_date", "start_date", "renewal_date")
PERSON_DATE_FIELDS = ("requested", "connected", "in_role_since")
NUMBER_FIELDS = ("value_eur",)

# Field changes that count as activity in a deal (Appendix F, last activity).
DEAL_FIELDS = ("stage", "lost_reason", "next_action", "next_date", "value", "value_eur", "owner",
               "start_date", "renewal_date")

DEFAULT_VALUE = "pilot"
SLUG_RE = r"^[a-z0-9]+(-[a-z0-9]+)*$"

# Texts the operations write; part of the command contract.
REVISIT = "Revisit"
REVISIT_MONTHS = 3
INVITE_NEXT = "Send the first message once {first} accepts"
ACCEPTED_NEXT = "Send the first message to {first}"
ACCEPTED_NOTE = "{name} accepted the connection request"
LOST_NOTE = "marked lost: {reason}"
SENT_NOTE = "sent: {label}"
SENT_NOTE_UNLABELLED = "sent: message {index}"
CONNECTION_LABELS = ("connection note", "connection request")

# Reference defaults (Appendix J) and channel limits (section 7).
SOON_DAYS = 7
NOTES_SHOWN = 6
CONNECTION_NOTE_CAP = 300

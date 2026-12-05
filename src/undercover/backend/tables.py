"""UnderCover's tables, written once for SQLite and Postgres."""

from sqlalchemy import (
    Boolean,
    Column,
    Float,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
)

metadata = MetaData()

claims = Table(
    "claims",
    metadata,
    Column("claim_id", String, primary_key=True),
    Column("policy_id", String, nullable=False),
    Column("customer_id", String, nullable=False),
    Column("claim_type", String, nullable=False),
    Column("submitted_on", String, nullable=False),
    Column("incident_date", String, nullable=False),
    Column("incident_location", String, nullable=False),
    Column("summary", Text, nullable=False),
    Column("story", Text, nullable=False),
    Column("items", Text, nullable=False),
    Column("amount_claimed", Float, nullable=False),
    Column("documents", Text, nullable=False),
    Column("status", String, nullable=False),
    Column("decision", String),
    Column("payout", Float),
    Column("reasons", Text),
    Column("policy_section", String),
    Column("failures", Integer, nullable=False, default=0),
    Column("thread_id", String),
    Column("signed_off_by", String),
    Column("signed_off_at", String),
    Column("evaluation_id", String, index=True),
    Column("payment_refused_by_gateway", Boolean, nullable=False, default=False),
    Column("latest_calculation", Text),  # calculate_payout's last, this attempt
    Column("calculation", Text),
    Column("decided_by", String),
    Column("decided_at", String),
    Column("manual_version", String),
    Column("resume_heard_at", String),  # when a resume holding the claim last spoke
)

send_backs = Table(
    "send_backs",
    metadata,
    Column("claim_id", String, primary_key=True),
    Column("position", Integer, primary_key=True),
    Column("decision", String, nullable=False),
    Column("payout", Float, nullable=False),
    Column("reasons", Text, nullable=False),
    Column("policy_section", String, nullable=False),
    Column("calculation", Text),
    Column("decided_by", String, nullable=False),
    Column("decided_at", String, nullable=False),
    Column("manual_version", String, nullable=False),
    Column("note", Text, nullable=False),
    Column("sent_back_by", String, nullable=False),
    Column("sent_back_at", String, nullable=False),
)

payments = Table(
    "payments",
    metadata,
    Column("claim_id", String, primary_key=True),
    Column("amount", Float, nullable=False),
    Column("paid_at", String, nullable=False),
    Column("signed_off_by", String),
    Column("signed_off_at", String),
)

steps = Table(
    "steps",
    metadata,
    Column("step_id", Integer, primary_key=True, autoincrement=True),
    Column("claim_id", String, nullable=False, index=True),
    Column("at", String, nullable=False),
    Column("kind", String, nullable=False),
    Column("text", Text, nullable=False),
    Column("detail", Text, nullable=False),  # JSON, shaped by the kind
)

# One row, which a start of the agent's work updates first, so two starts at the same
# moment take turns.
locks = Table(
    "locks",
    metadata,
    Column("name", String, primary_key=True),
    Column("taken_at", String),
)

runs = Table(
    "runs",
    metadata,
    Column("run_id", String, primary_key=True),
    Column("position", Integer, nullable=False),
    Column("kind", String, nullable=False),
    Column("concurrency", Integer, nullable=False),
    Column("config_version", Integer, nullable=False),
    Column("round_id", String, index=True),
    Column("status", String, nullable=False),
    Column("model", String, nullable=False),
    Column("reasoning_effort", String, nullable=False),
    Column("eval_set", String),
    Column("tiny", Boolean),
    Column("error", Text),
    Column("stop_reason", Text),
    Column("started_at", String, nullable=False),
    Column("ended_at", String),
    Column("heard_at", String),  # the agent's latest word that it's working the run
)

run_claims = Table(
    "run_claims",
    metadata,
    Column("run_id", String, primary_key=True),
    Column("claim_id", String, primary_key=True),
    Column("position", Integer, nullable=False),
    Column("source_claim_id", String, nullable=False),
)

usage = Table(
    "usage",
    metadata,
    Column("usage_id", Integer, primary_key=True, autoincrement=True),
    Column("claim_id", String, nullable=False, index=True),
    Column("run_id", String, index=True),
    Column("at", String, nullable=False),
    Column("model", String, nullable=False),
    Column("input_tokens", Integer, nullable=False),
    Column("output_tokens", Integer, nullable=False),
    Column("cost", Float, nullable=False),
)

work_times = Table(
    "work_times",
    metadata,
    Column("work_id", Integer, primary_key=True, autoincrement=True),
    Column("claim_id", String, nullable=False, index=True),
    Column("run_id", String, index=True),
    Column("started_at", String, nullable=False),
    Column("seconds", Float, nullable=False),
)

held_out_claims = Table(
    "held_out_claims",
    metadata,
    Column("claim_id", String, primary_key=True),
    Column("data", Text, nullable=False),
)

handler_decisions = Table(
    "handler_decisions",
    metadata,
    Column("eval_set", String, primary_key=True),
    Column("claim_id", String, primary_key=True),
    Column("decision", String, nullable=False),
    Column("payout", Float, nullable=False),
    Column("reason", Text, nullable=False),
    Column("reference", String, nullable=False),
    Column("tiny", Boolean, nullable=False),
)

grades = Table(
    "grades",
    metadata,
    Column("claim_id", String, primary_key=True),
    Column("run_id", String, nullable=False, index=True),
    Column("score", Float, nullable=False),
    Column("letter", String, nullable=False),
    Column("same_grounds", Float, nullable=False),
    Column("same_section", Float, nullable=False),
    Column("cost", Float, nullable=False),
)

policies = Table(
    "policies",
    metadata,
    Column("policy_id", String, primary_key=True),
    Column("data", Text, nullable=False),
)

customers = Table(
    "customers",
    metadata,
    Column("customer_id", String, primary_key=True),
    Column("data", Text, nullable=False),
)

handlers = Table(
    "handlers",
    metadata,
    Column("handler_id", String, primary_key=True),
    Column("email", String, nullable=False, unique=True),
    Column("data", Text, nullable=False),
)

setting_changes = Table(
    "setting_changes",
    metadata,
    Column("change_id", Integer, primary_key=True, autoincrement=True),
    Column("setting", String, nullable=False),
    Column("value", Text, nullable=False),
    Column("handler_id", String, nullable=False),
    Column("handler_name", String, nullable=False),
    Column("at", String, nullable=False),
)

config_versions = Table(
    "config_versions",
    metadata,
    Column("version", Integer, primary_key=True),
    Column("instructions", Text, nullable=False),
    Column("model", String, nullable=False),
    Column("reasoning_effort", String, nullable=False),
    Column("reason", Text, nullable=False),
    Column("proposed_by", String, nullable=False),
    Column("approved_by", String),
    Column("approved_at", String),
    Column("created_at", String, nullable=False),
)

recipes = Table(
    "recipes",
    metadata,
    Column("version", Integer, primary_key=True),
    Column("recipe", Text, nullable=False),
    Column("reason", Text, nullable=False),
    Column("proposed_by", String, nullable=False),
    Column("approved_by", String),
    Column("approved_at", String),
    Column("created_at", String, nullable=False),
)

rounds = Table(
    "rounds",
    metadata,
    Column("round_id", String, primary_key=True),
    Column("position", Integer, nullable=False),
    Column("thread_id", String, nullable=False),
    Column("stage", String, nullable=False),
    Column("progress", Integer, nullable=False),
    Column("recipe_version", Integer, nullable=False),
    Column("settings", Text, nullable=False),
    Column("version_before", Integer, nullable=False),
    Column("version_tried", Integer),
    Column("reason", Text),
    Column("held_out_before", Text),
    Column("held_out_after", Text),
    Column("kept", Boolean),
    Column("why", Text),
    Column("started_by", String, nullable=False),
    Column("started_at", String, nullable=False),
    Column("ended_at", String),
    Column("stopped_by", String),
    Column("stop_reason", Text),
    Column("heard_at", String),  # the agent's latest word that it's working the round
)

proposals = Table(
    "proposals",
    metadata,
    Column("proposal_id", Integer, primary_key=True, autoincrement=True),
    Column("round_id", String, nullable=False, index=True),
    Column("kind", String, nullable=False),
    Column("status", String, nullable=False),
    Column("reason", Text, nullable=False),
    Column("instructions", Text),
    Column("model", String),
    Column("reasoning_effort", String),
    Column("recipe", Text),
    Column("decided_by", String),
    Column("decided_at", String),
    Column("rejection", Text),
    Column("created_at", String, nullable=False),
)

improver_usage = Table(
    "improver_usage",
    metadata,
    Column("usage_id", Integer, primary_key=True, autoincrement=True),
    Column("round_id", String, nullable=False, index=True),
    Column("at", String, nullable=False),
    Column("model", String, nullable=False),
    Column("input_tokens", Integer, nullable=False),
    Column("output_tokens", Integer, nullable=False),
    Column("cost", Float, nullable=False),
)

settings = Table(
    "settings",
    metadata,
    Column("key", String, primary_key=True),
    Column("value", Text, nullable=False),
)

# The Copilot's conversations with each handler, their turns and the steps it shows.
conversations = Table(
    "conversations",
    metadata,
    Column("conversation_id", String, primary_key=True),
    Column("handler_id", String, nullable=False, index=True),
    Column("title", Text, nullable=False),
    Column("created_at", String, nullable=False),
)

copilot_turns = Table(
    "copilot_turns",
    metadata,
    Column("turn_id", String, primary_key=True),
    Column("conversation_id", String, nullable=False, index=True),
    Column("position", Integer, nullable=False),
    Column("question", Text, nullable=False),
    Column("status", String, nullable=False),
    Column("answer", Text),
    Column("confirmation", Text),  # the card a waiting sign-off shows, as JSON
    Column("error", Text),
    Column("model_calls", Integer, nullable=False, default=0),
    Column("input_tokens", Integer, nullable=False, default=0),
    Column("output_tokens", Integer, nullable=False, default=0),
    Column("cost", Float, nullable=False, default=0),
    Column("started_at", String, nullable=False),
    Column("answered_at", String),  # when the handler answered the confirmation
    Column("ended_at", String),
    UniqueConstraint("conversation_id", "position"),  # one turn at a time
)

copilot_steps = Table(
    "copilot_steps",
    metadata,
    Column("step_id", Integer, primary_key=True, autoincrement=True),
    Column("conversation_id", String, nullable=False, index=True),
    Column("turn_id", String, nullable=False),
    Column("kind", String, nullable=False),
    Column("tool", String, nullable=False),
    Column("input", Text, nullable=False),
    Column("detail", Text, nullable=False),
    Column("state", String, nullable=False),
    Column("reason", Text),
    Column("started_at", String, nullable=False),
    Column("ended_at", String),
)

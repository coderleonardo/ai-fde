"""The shapes of the backend's requests and responses."""

from typing import Literal

from pydantic import BaseModel, Field

Status = Literal["waiting", "in_progress", "awaiting_signoff", "sent_back", "decided"]
Decision = Literal["approve", "decline", "refer"]
RunStatus = Literal["running", "finished", "stopped", "failed"]
RunKind = Literal["dispatch", "evaluation"]
EvalSet = Literal["evaluation", "held_out"]


class Item(BaseModel):
    description: str
    category: str
    amount: float


class Document(BaseModel):
    name: str
    type: str
    content: str


class Payment(BaseModel):
    amount: float
    paid_at: str
    signed_off_by: str | None
    signed_off_at: str | None


class PayoutStep(BaseModel):
    step: str
    amount: float


class Calculation(BaseModel):
    """How an approval's payout was worked out, as calculate_payout gave it."""

    lines: list[PayoutStep]
    payout: float


class ClaimSummary(BaseModel):
    claim_id: str
    customer_id: str
    customer_name: str
    claim_type: str
    submitted_on: str
    amount_claimed: float
    status: Status
    decision: Decision | None
    failures: int
    held_by_resume: bool


class SendBack(BaseModel):
    """A decision a handler sent back to the agent, with their note."""

    decision: Decision
    payout: float
    reasons: str
    policy_section: str
    calculation: Calculation | None
    decided_by: str
    decided_at: str
    manual_version: str
    note: str
    sent_back_by: str
    sent_back_at: str


class Claim(BaseModel):
    claim_id: str
    policy_id: str
    customer_id: str
    claim_type: str
    submitted_on: str
    incident_date: str
    incident_location: str
    summary: str
    story: str
    items: list[Item]
    amount_claimed: float
    documents: list[Document]
    status: Status
    decision: Decision | None
    payout: float | None
    reasons: str | None
    policy_section: str | None
    failures: int
    thread_id: str | None
    signed_off_by: str | None
    signed_off_at: str | None
    evaluation_id: str | None
    payment_refused_by_gateway: bool
    calculation: Calculation | None
    decided_by: str | None
    decided_at: str | None
    manual_version: str | None
    payment: Payment | None
    sent_back: list[SendBack]


class Plan(BaseModel):
    plan: str
    name: str
    trip_cancellation_max: float
    trip_delay_waiting_hours: int
    trip_delay_max: float
    baggage_delay_waiting_hours: int
    baggage_delay_max: float
    baggage_max: float
    per_item_limit: float
    passport_max: float
    emergency_medical_max: float
    deductible: float


class AddOn(BaseModel):
    add_on: str
    name: str
    effect: str


class Trip(BaseModel):
    destination: str
    departs_on: str
    returns_on: str
    trip_cost: float


class Policy(BaseModel):
    policy_id: str
    customer_id: str
    plan: Plan
    add_ons: list[AddOn]
    deductible_applies_to: list[str]
    purchased_on: str
    sold_through: str
    trip: Trip
    travelers: list[str]
    status: str


class Address(BaseModel):
    street: str
    city: str
    state: str
    zip: str


class PreviousClaim(BaseModel):
    claim_id: str
    filed_on: str
    incident_date: str
    claim_type: str
    summary: str
    outcome: str
    amount_paid: float


class Customer(BaseModel):
    customer_id: str
    name: str
    email: str
    phone: str
    date_of_birth: str
    address: Address
    customer_since: str
    previous_claims: list[PreviousClaim]


class Handler(BaseModel):
    handler_id: str
    name: str
    role: str
    email: str
    can_approve_over_limit: bool


# A note is any step without a kind of its own, such as the check's result or a
# payment; a lookup is one in the context layer.
StepKind = Literal[
    "note", "tool_call", "lookup", "memory_search", "memory_save", "refusal"
]


class StepIn(BaseModel):
    kind: StepKind
    text: str
    detail: dict


class Step(StepIn):
    step_id: int
    at: str


class DecisionIn(BaseModel):
    decision: Decision
    payout: float
    reasons: str
    policy_section: str
    decided_by: str


class PaymentIn(BaseModel):
    amount: float


class StartIn(BaseModel):
    thread_id: str


class ReleaseIn(BaseModel):
    error: str


class SendBackIn(BaseModel):
    note: str = Field(min_length=1, max_length=1000)


class TakeIn(BaseModel):
    resuming: bool  # a resume holds the claim; a dispatch works it in its run


class UsageIn(BaseModel):
    run_id: str | None
    model: str
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)


class WorkIn(BaseModel):
    run_id: str | None
    started_at: str
    seconds: float = Field(ge=0)


class Totals(BaseModel):
    cost: float
    input_tokens: int
    output_tokens: int
    agent_seconds: float
    wall_seconds: float


MAX_CONCURRENCY = 25


class StartDispatchIn(BaseModel):
    concurrency: int = Field(ge=1, le=MAX_CONCURRENCY)


class DispatchIn(BaseModel):
    concurrency: int = Field(ge=1, le=MAX_CONCURRENCY)
    config_version: int
    model: str
    reasoning_effort: str


class StartEvaluationIn(BaseModel):
    concurrency: int = Field(ge=1, le=MAX_CONCURRENCY)
    eval_set: EvalSet
    tiny: bool


class EvaluationIn(DispatchIn):
    eval_set: EvalSet
    tiny: bool


class FailIn(BaseModel):
    error: str


class RunModelIn(BaseModel):
    model: str
    reasoning_effort: str


class RunClaim(BaseModel):
    """One of a run's claims, and where it stands."""

    claim_id: str
    source_claim_id: str
    claim_type: str
    status: Status
    decision: Decision | None
    payout: float | None
    failures: int


class RunSummary(BaseModel):
    """What a run did, counted from the records."""

    approved: int
    declined: int
    referred: int
    awaiting_signoff: list[RunClaim]
    left_for_handler: list[RunClaim]
    in_progress: list[RunClaim]


class Run(BaseModel):
    run_id: str
    kind: RunKind
    concurrency: int
    config_version: int
    round_id: str | None
    status: RunStatus
    model: str
    reasoning_effort: str
    eval_set: EvalSet | None
    tiny: bool | None
    error: str | None
    stop_reason: str | None
    started_at: str
    ended_at: str | None
    heard_at: str | None
    claims: list[RunClaim]
    summary: RunSummary
    totals: Totals


Benefit = Literal[
    "trip_cancellation",
    "trip_interruption",
    "trip_delay",
    "baggage_delay",
    "baggage",
    "passport",
    "emergency_medical",
]
LineKind = Literal[
    "item", "electronics", "cash", "expense", "hotel", "meals_without_receipts"
]


class Line(BaseModel):
    description: str
    amount: float
    quantity: int = Field(ge=1)
    kind: LineKind
    nights: int
    hours: float


class PayoutIn(BaseModel):
    benefit: Benefit
    lines: list[Line]
    paid_by_others: float


class Payout(BaseModel):
    calculation: list[PayoutStep]
    payout: float
    needs_sign_off: bool


class Measures(BaseModel):
    decision_accuracy: float
    accuracy: float
    grade: float | None
    cost_of_mistakes: float
    straight_through: float
    cost_per_claim: float
    seconds_per_claim: float
    run_seconds: float


class EvaluationSummary(BaseModel):
    run_id: str
    status: RunStatus
    eval_set: EvalSet
    tiny: bool
    concurrency: int
    model: str
    reasoning_effort: str
    started_at: str
    ended_at: str | None
    stop_reason: str | None
    claims: int
    measures: Measures
    judge_cost: float


class EvaluationClaim(BaseModel):
    claim_id: str
    source_claim_id: str
    status: Status
    handler_decision: Decision
    handler_payout: float
    agent_decision: Decision | None
    agent_payout: float | None
    reasons: str | None
    right: bool
    mistake_cost: float
    cost: float
    seconds: float
    grade: float | None
    letter: str | None
    same_grounds: bool | None
    same_section: bool | None


class Evaluation(EvaluationSummary):
    rows: list[EvaluationClaim]


class Objectives(BaseModel):
    accuracy: float = Field(ge=0, le=1)
    grade: float = Field(ge=0, le=3)


class Margins(BaseModel):
    """How far each measure may move: accuracy and the grade as differences, cost
    and time as fractions of the old value."""

    accuracy: float = Field(ge=0)
    grade: float = Field(ge=0)
    cost_per_claim: float = Field(ge=0)
    seconds_per_claim: float = Field(ge=0)


class Settings(BaseModel):
    approval_limit: float = Field(gt=0)
    objectives: Objectives
    noise: Margins
    tolerance: Margins
    round_spending_limit: float = Field(gt=0)
    round_concurrency: int = Field(ge=1, le=MAX_CONCURRENCY)


class SettingsIn(Settings):
    pass


class SettingChange(BaseModel):
    setting: str
    value: str
    handler_id: str
    handler_name: str
    at: str


class AllowedModel(BaseModel):
    model: str
    reasoning_efforts: list[str]
    input_price: float
    output_price: float


class ConfigVersion(BaseModel):
    """What the claim agent works from: its instructions, model and effort."""

    version: int
    instructions: str
    model: str
    reasoning_effort: str


class VersionRecord(ConfigVersion):
    reason: str
    proposed_by: str
    approved_by: str | None
    approved_at: str | None
    created_at: str
    current: bool


class Recipe(BaseModel):
    version: int
    recipe: str
    reason: str
    proposed_by: str
    approved_by: str | None
    approved_at: str | None
    created_at: str
    current: bool


DiffKind = Literal["same", "added", "removed", "gap"]


class DiffLine(BaseModel):
    kind: DiffKind
    text: str


class ConfigDiff(BaseModel):
    """What a version changed from the one before it."""

    version: int
    before: ConfigVersion | None
    after: ConfigVersion
    lines: list[DiffLine]


class RecipeDiff(BaseModel):
    version: int
    lines: list[DiffLine]


class ProposalDiff(BaseModel):
    """What a waiting proposal would change from the current version or recipe."""

    kind: Literal["change", "recipe"]
    before_model: str | None
    before_effort: str | None
    after_model: str | None
    after_effort: str | None
    lines: list[DiffLine]


class VersionScores(Measures):
    """A version's averages over the whole-set evaluations that rounds ran on it."""

    runs: int


RoundStage = Literal[
    "first_evaluations",
    "improving",
    "awaiting_change",
    "evaluating",
    "verdict",
    "awaiting_recipe",
    "finished",
    "stopped",
]
WAITING_STAGES = ("awaiting_change", "awaiting_recipe")
ENDED_STAGES = ("finished", "stopped")
ProposalKind = Literal["change", "recipe"]
ProposalStatus = Literal["waiting", "approved", "rejected", "adopted"]
Answer = Literal["approve", "reject"]


class Proposal(BaseModel):
    proposal_id: int
    kind: ProposalKind
    status: ProposalStatus
    reason: str
    instructions: str | None
    model: str | None
    reasoning_effort: str | None
    recipe: str | None
    decided_by: str | None
    decided_at: str | None
    rejection: str | None
    created_at: str


class Round(BaseModel):
    round_id: str
    number: int
    thread_id: str
    stage: RoundStage
    progress: int
    recipe_version: int
    settings: Settings
    version_before: int
    version_tried: int | None
    reason: str | None
    held_out_before: VersionScores | None
    held_out_after: VersionScores | None
    kept: bool | None
    why: str | None
    started_by: str
    started_at: str
    ended_at: str | None
    stopped_by: str | None
    stop_reason: str | None
    heard_at: str | None
    cost: float
    spending_left: float
    proposals: list[Proposal]


class StageIn(BaseModel):
    stage: RoundStage
    progress: int = Field(ge=0, le=3)


class ChangeIn(BaseModel):
    instructions: str
    model: str
    reasoning_effort: str
    reason: str


class RecipeIn(BaseModel):
    recipe: str
    reason: str


class AnswerIn(BaseModel):
    decision: Answer
    reason: str


class RoundEvaluationIn(BaseModel):
    eval_set: EvalSet
    config_version: int
    model: str
    reasoning_effort: str


class ImproverUsageIn(BaseModel):
    model: str
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)


class VersionWithScores(VersionRecord):
    """A version for the Configuration page, with its scores from the rounds."""

    held_out: VersionScores | None
    evaluation: VersionScores | None


class FoundCustomer(BaseModel):
    """A customer found by name, with the ids of their policies."""

    customer: Customer
    policy_ids: list[str]


class PayoutsOverLimit(BaseModel):
    """The claims in the queue paid more than the approval limit, and how many of
    them carry a handler's sign-off on their payment."""

    approval_limit: float
    paid_over_limit: int
    signed_off: int


TurnStatus = Literal["working", "waiting", "done", "failed", "stopped"]
CopilotStepKind = Literal["memory", "claims", "customers", "context", "work", "action"]
StepState = Literal["working", "done", "refused", "failed"]
ConfirmationAnswer = Literal["sign_off", "cancel"]


class Confirmation(BaseModel):
    """What the card waiting for a handler's go-ahead shows, read from the records."""

    claim_id: str
    customer: str
    amount: float
    reason: str


class CopilotStepIn(BaseModel):
    kind: CopilotStepKind
    tool: str
    input: str
    detail: str


class CopilotStepEnd(BaseModel):
    state: StepState
    detail: str
    reason: str | None


class CopilotStep(BaseModel):
    step_id: int
    turn_id: str
    kind: CopilotStepKind
    tool: str
    input: str
    detail: str
    state: StepState
    reason: str | None
    started_at: str
    ended_at: str | None


class CopilotUsageIn(BaseModel):
    model: str
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)


class TurnAnswer(BaseModel):
    answer: str


class TurnFailure(BaseModel):
    error: str


class Turn(BaseModel):
    turn_id: str
    position: int
    question: str
    status: TurnStatus
    answer: str | None
    confirmation: Confirmation | None
    error: str | None
    model_calls: int
    cost: float
    started_at: str
    answered_at: str | None
    ended_at: str | None


class ConversationSummary(BaseModel):
    conversation_id: str
    title: str
    created_at: str


class Conversation(ConversationSummary):
    turns: list[Turn]
    steps: list[CopilotStep]


class MessageIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class ConfirmationIn(BaseModel):
    answer: ConfirmationAnswer

from datetime import datetime
from typing import Optional

from sqlmodel import Field, SQLModel


class MentorRun(SQLModel, table=True):
    """One pipeline run. Anchors ideas, signals, and citations for traceability."""
    id: Optional[int] = Field(default=None, primary_key=True)
    started_at: datetime
    finished_at: Optional[datetime] = None
    intel_window_start: datetime
    intel_window_end: datetime
    items_ingested: int = 0
    themes_extracted: int = 0
    ideas_generated: int = 0
    ideas_passed_saturation: int = 0
    ideas_passed_deathtest: int = 0
    ideas_delivered: int = 0
    status: str = "running"  # running | completed | failed
    error: Optional[str] = None


class Signal(SQLModel, table=True):
    """A theme extracted from the Intel Pipeline's items in a given run."""
    id: Optional[int] = Field(default=None, primary_key=True)
    run_id: int = Field(foreign_key="mentorrun.id", index=True)
    theme: str  # human-readable cluster name
    entities_json: str  # JSON list of companies/people/products in this theme
    item_count: int
    item_ids_json: str  # JSON list of intel-pipeline item.id values
    sample_titles_json: str  # JSON list of top 5 titles for prompt context


class Idea(SQLModel, table=True):
    """A candidate startup hypothesis."""
    id: Optional[int] = Field(default=None, primary_key=True)
    run_id: int = Field(foreign_key="mentorrun.id", index=True)
    signal_id: Optional[int] = Field(default=None, foreign_key="signal.id")
    problem: str
    icp: str  # who has this problem (job title + company shape)
    current_solutions: str  # what people use today and why it sucks
    why_now: str  # why this is solvable in 2026 but wasn't in 2022
    framework_lens: str  # which of the 9 mentors most informed this
    wedge: str  # the specific entry point
    # Gate results (populated as pipeline progresses)
    saturation_tier: Optional[str] = None  # SATURATED | CROWDED | GREEN | TOO_EARLY
    funded_competitor_count: Optional[int] = None
    saturation_killed: bool = False
    frontier_lab_risk: Optional[str] = None  # HIGH | MEDIUM | LOW
    deathtest_killed: bool = False
    b2b_qualified: Optional[bool] = None
    b2b_killed: bool = False
    demand_tier: Optional[str] = None  # S | A | B | C | D
    survived_all_gates: bool = False
    kill_reason: Optional[str] = None
    raw_llm_json: Optional[str] = None
    created_at: datetime


class Competitor(SQLModel, table=True):
    """A competitor surfaced by Tavily for an idea. Real URL, no hallucination."""
    id: Optional[int] = Field(default=None, primary_key=True)
    idea_id: int = Field(foreign_key="idea.id", index=True)
    citation_id: str  # stable handle the LLM can reference (e.g. "C42")
    name: str
    url: str
    snippet: Optional[str] = None
    funding_stage: Optional[str] = None  # parsed from snippet if possible — null if unknown
    funding_amount: Optional[str] = None  # null if unknown — NEVER guessed
    source_query: str  # which Tavily query surfaced this


class DemandSignal(SQLModel, table=True):
    """A piece of demand evidence (job post, RFP, complaint, alternative-to query)."""
    id: Optional[int] = Field(default=None, primary_key=True)
    idea_id: int = Field(foreign_key="idea.id", index=True)
    citation_id: str  # e.g. "D17"
    signal_type: str  # job_post | rfp | complaint | alternative_query | review
    url: str
    snippet: Optional[str] = None
    tier: str  # S | A | B | C | D — quality of this single piece of evidence
    source_query: str


class Strategy(SQLModel, table=True):
    """GTM playbook for an idea that survived all gates."""
    id: Optional[int] = Field(default=None, primary_key=True)
    idea_id: int = Field(foreign_key="idea.id", unique=True, index=True)
    positioning: str
    icp_detail: str  # job titles + company size/shape
    distribution_wedge: str
    first_ten_customers: str
    pricing_hypothesis: str
    six_month_milestones: str
    what_would_have_to_be_true: str  # risks framed as falsifiable assumptions
    raw_llm_json: Optional[str] = None
    created_at: datetime


class PatternMemory(SQLModel, table=True):
    """Long-lived memory of what's been tried and killed, used by Stage 2 to avoid repeats."""
    id: Optional[int] = Field(default=None, primary_key=True)
    pattern_summary: str  # short description of the idea pattern
    killed_at_gate: str  # saturation | frontier_lab | b2b
    kill_reason: str
    first_seen_run_id: int
    last_seen_run_id: int
    occurrence_count: int = 1
    created_at: datetime
    updated_at: datetime

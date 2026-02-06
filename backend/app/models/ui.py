from __future__ import annotations

from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Literal

Severity = Literal["critical", "warn", "info"]

class LogSlot(BaseModel):
    slot: str                 # "09:00" | "12:00" | "15:00"
    log_file: str            # "log_1200.json"
    timestamp: str           # ISO string（ログのtimestamp）
    available: bool = True

class SelectedLog(BaseModel):
    slot: str
    log_file: str
    timestamp: str

class StagnationSummary(BaseModel):
    stagnant_count: int
    median_response_minutes: float
    mad_minutes: float
    sample_size: int

class StagnationItem(BaseModel):
    thread_id: str
    topic: str
    channel: str
    severity: Severity
    preview_text: str
    ball_holder_name: str
    holding_minutes: float
    robust_z: float

class StagnationPanel(BaseModel):
    summary: StagnationSummary
    items: List[StagnationItem] = Field(default_factory=list)

class TopicBadge(BaseModel):
    topic: str
    color: str               # "blue" | "red" | "green" | "purple" | "yellow"
    score: float
    helps: int

class ExpertiseRankItem(BaseModel):
    rank: int
    user_id: str
    display_name: str
    pagerank: float
    total_helps: int
    top_topics: List[TopicBadge] = Field(default_factory=list)

class ExpertisePanel(BaseModel):
    topics: List[str] = Field(default_factory=list)  # UI表示用トピック
    selected_topic: str = "All"
    ranking: List[ExpertiseRankItem] = Field(default_factory=list)

class AgentPanel(BaseModel):
    last_rescue: Optional[dict] = None

class DashboardView(BaseModel):
    selected_log: SelectedLog
    log_slots: List[LogSlot]
    stagnation_panel: StagnationPanel
    expertise_panel: ExpertisePanel
    agent_panel: AgentPanel

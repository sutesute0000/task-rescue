from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any


class SlackMessage(BaseModel):
    id: str
    timestamp: str
    user: str
    text: str
    thread_id: str
    mentions: List[str] = Field(default_factory=list)
    reactions: List[str] = Field(default_factory=list)
    intent: Optional[str] = None  # ✅ normalize/learning が付与するため追加


class SlackMember(BaseModel):
    id: str
    name: str = ""
    display_name: str = ""
    email: str = ""


class SlackThread(BaseModel):
    id: str
    channel: str = ""
    topic: str = ""
    created_at: str = ""
    messages: List[SlackMessage] = Field(default_factory=list)


class SlackLogData(BaseModel):
    timestamp: str = ""
    threads: List[SlackThread] = Field(default_factory=list)
    members: List[SlackMember] = Field(default_factory=list)


class AnalyzeRequest(BaseModel):
    log_file: str


class RescueRequest(BaseModel):
    thread_id: str
    log_data: SlackLogData


class InterveneRequest(BaseModel):
    thread_id: str


class TraceItem(BaseModel):
    step: int
    action: str
    agent: str
    tool: Optional[str] = None
    duration_ms: Optional[int] = None
    timestamp: str


class BatchRunRequest(BaseModel):
    log_file: Optional[str] = None


class SlackRawMessage(BaseModel):
    type: str = "message"
    user: str = ""
    text: str = ""
    ts: str = ""
    thread_ts: str = ""
    parent_user_id: Optional[str] = None


class SlackRawData(BaseModel):
    ok: bool = True
    messages: List[SlackRawMessage] = Field(default_factory=list)
    has_more: bool = False
"""Public read models. Optional fields reflect versions of previously saved boards."""
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..schemas import Timestamp
from .schemas import ChartKind
from .statistics_schemas import Dimension, StatisticalMethod, StatisticsRequest


class ChartTemplate(BaseModel):
    type: ChartKind
    label: str
    description: str


class MethodTemplate(BaseModel):
    method: StatisticalMethod
    label: str
    description: str


class AssistantCapabilities(BaseModel):
    enabled: bool
    provider: str
    model: str
    reason: str | None
    today: str
    timezone: str
    available_ponds: list[str]
    earliest_date: str | None
    latest_date: str | None
    templates: list[ChartTemplate]
    statistical_methods: list[MethodTemplate]


class AnalysisPeriod(BaseModel):
    id: str
    label: str
    start_date: str
    end_date: str


class AnalysisQuery(BaseModel):
    periods: list[AnalysisPeriod]
    ponds: list[str]
    aggregation: str = Field(default_factory=str)
    statistics: list[StatisticsRequest] = Field(default_factory=list)


class AnalysisSeries(BaseModel):
    key: str
    label: str
    unit: str


class AnalysisChart(BaseModel):
    id: str = Field(default_factory=str)
    type: ChartKind
    title: str
    description: str = Field(default_factory=str)
    x_key: str = Field(default_factory=lambda: "label")
    series: list[AnalysisSeries] = Field(default_factory=list)
    data: list[dict[str, str | int | float | None]]
    note: str = Field(default_factory=str)
    sample_count: int


class LegacyChartDescription(BaseModel):
    """Early conversation snapshots retained a description without plotting data."""
    model_config = ConfigDict(extra="forbid")
    description: str
    series: list[AnalysisSeries] = Field(default_factory=list)


class AnalysisKpi(BaseModel):
    label: str
    value: float | None
    unit: str
    previous_value: float | None
    delta_pct: float | None


class AnalysisSource(BaseModel):
    id: str
    filename: str
    pond: str
    recorded_at: Timestamp


class SummaryValues(BaseModel):
    min: float | None
    max: float | None
    mean: float | None
    median: float | None = None
    std_dev: float | None = None
    q1: float | None = None
    q3: float | None = None


class StatisticalSummary(SummaryValues):
    count: int


class StatisticalGroup(SummaryValues):
    label: str
    n: int


class StatisticalValue(BaseModel):
    label: str
    value: float | None
    unit: str


class StatisticalResult(BaseModel):
    id: str
    method: StatisticalMethod
    title: str = Field(default_factory=str)
    status: Literal["completed", "not_applicable"]
    metric: Dimension | None = None
    secondary_metric: Dimension | None = None
    unit: Literal["mm", "g"] | None = None
    sample_unit: Literal["track", "video_mean"] | None = None
    groups: list[StatisticalGroup] = Field(default_factory=list)
    values: list[StatisticalValue] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    reason: str | None = None


class PeriodStatistics(BaseModel):
    period_id: str
    label: str
    metrics: dict[Dimension, StatisticalSummary]


class ObservedPonds(BaseModel):
    count: int
    labels: list[str]
    labels_truncated: bool


class PeriodSummary(BaseModel):
    id: str
    label: str
    days: int
    videos: int
    tracks: int
    valid_length: int
    valid_width: int
    valid_weight: int
    observed_ponds: ObservedPonds | None = None


class BoardMetadata(BaseModel):
    earliest_date: str | None
    latest_date: str | None
    timezone: str
    query_earliest_date: str | None
    query_latest_date: str | None
    covered_days: dict[str, int]
    source_count: int
    sources_shown: int
    sampling_limit: int


class AnalysisBoard(BaseModel):
    id: str
    title: str
    generated_at: Timestamp | None = None
    demo: bool
    timezone: str = Field(default_factory=lambda: "Asia/Taipei")
    query: AnalysisQuery
    kpis: list[AnalysisKpi] = Field(default_factory=list)
    charts: list[AnalysisChart | LegacyChartDescription]
    statistics: list[StatisticalResult] = Field(default_factory=list)
    descriptive_summary: list[PeriodStatistics] = Field(default_factory=list)
    warnings: list[str]
    sources: list[AnalysisSource]
    total_jobs: int
    total_tracks: int
    period_summaries: list[PeriodSummary] = Field(default_factory=list)
    observed_ponds: ObservedPonds | None = None
    metadata: BoardMetadata | None = None

    @field_validator("sources", mode="before")
    @classmethod
    def public_sources(cls, sources):
        # Older snapshots can contain internal references without a public recording.
        return [source for source in sources
                if isinstance(source, AnalysisSource) or (isinstance(source, dict) and source.get("id"))]


class AssistantActivity(BaseModel):
    id: str
    kind: Literal["context", "plan", "query", "charts", "answer", "complete"]
    label: str
    status: Literal["running", "completed", "failed", "cancelled"]
    started_at: Timestamp
    finished_at: Timestamp | None
    detail: str
    metadata: dict[str, Any]


class AssistantMessage(BaseModel):
    id: str
    role: Literal["user", "assistant"]
    content: str
    status: Literal["planning", "querying", "answering", "completed", "failed", "cancelled"]
    response_kind: Literal["pending", "answer", "analysis"]
    created_at: Timestamp
    board: AnalysisBoard | None
    followups: list[str]
    error: str | None
    activity: list[AssistantActivity]


class AssistantConversation(BaseModel):
    id: str
    title: str
    demo: bool
    created_at: Timestamp
    updated_at: Timestamp


class AssistantDetail(AssistantConversation):
    messages: list[AssistantMessage]


class ConversationList(BaseModel):
    items: list[AssistantConversation]

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class _CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class PropAudit(_CamelModel):
    player_resolved: bool
    match_linked: bool
    stats_fresh: Optional[bool] = None
    sample_size: Optional[int] = None
    opponent_stats_found: bool
    prediction_found: bool
    projection_found: bool
    match_link_method: Optional[str] = None


class PropsAuditSummary(_CamelModel):
    total_props: int
    unresolved_player_count: int
    unlinked_match_count: int
    missing_stats_count: int
    stale_stats_count: int
    unsupported_stat_count: int
    missing_prediction_count: int
    small_sample_count: int
    top_flagged_examples: list[str]


class AdoptedPick(_CamelModel):
    """A line whose slice 48e's forward check adopted, so it may be ranked (48g)."""

    side: str                  # "over" | "under"
    probability: float         # push-excluded P(side)
    break_even: float
    margin: float              # probability - break_even, the ranking key
    rule: str
    projection_version: str


class PropLine(_CamelModel):
    id: int
    player_id: Optional[int]
    player_name: Optional[str] = None
    match_id: Optional[int]
    source: str
    stat_type: str
    line: Optional[Decimal] = None
    odds_type: Optional[str]
    fetched_at: datetime
    start_time: Optional[datetime]
    match_status: Optional[str] = None
    match_finished: bool = False
    match_link_invalid: bool = False
    p1_odds: Optional[int] = None
    p2_odds: Optional[int] = None
    p_over: Optional[float] = None
    p_under: Optional[float] = None
    p_push: Optional[float] = None
    confidence: Optional[str] = None
    recommendation: Optional[str] = None   # "OVER" | "UNDER"
    stat_avg: Optional[float] = None       # projected per-match average from rolling stats
    edge_pct: Optional[float] = None       # (stat_avg - line) / line * 100 — projection delta, NOT a betting edge
    ev_pct: Optional[float] = None         # expected return %: hit_probability * decimal_odds - 1
    hit_probability: Optional[float] = None  # model probability for the playable side
    break_even_pct: Optional[float] = None   # hit rate this price needs to break even
    matches_count: Optional[int] = None    # rolling stats sample size
    surface: Optional[str] = None          # match surface (Hard / Clay / Grass)
    # The linked match's stored format; null when unlinked, never the projection's fallback of 3.
    best_of: Optional[int] = None
    market_total_games: Optional[float] = None      # market total used for match-length context
    expected_service_points: Optional[float] = None # service-point volume used for serve props
    projection_source: Optional[str] = None         # market_total | model_total
    projection_inputs: dict[str, float | str] = Field(default_factory=dict)
    opponent_stat_avg: Optional[float] = None       # derived per-match figure opponent typically gives up
    opponent_matches_count: Optional[int] = None    # opponent rolling stats sample size
    stats_computed_at: Optional[datetime] = None    # when rolling stats were last refreshed
    stats_stale: Optional[bool] = None              # True if stats older than freshness threshold
    data_quality_flags: list[str] = Field(default_factory=list)
    projection_status: str = "ok"
    audit: Optional[PropAudit] = None
    adopted_pick: Optional[AdoptedPick] = None  # null unless 48e adopted the line's slice; never snapshotted


class PropsResponse(_CamelModel):
    source: Optional[str]
    count: int
    props: list[PropLine]


class TennisBoardMatch(_CamelModel):
    """The match a prop line belongs to: who plays, where and when."""

    match_id: int
    p1_id: int
    p1_name: str
    p2_id: int
    p2_name: str
    tour: str
    tour_label: str
    tournament: Optional[str]
    surface: Optional[str]
    best_of: int
    start_utc: Optional[datetime]


class TennisPropBoardResponse(_CamelModel):
    props: list[PropLine]
    matches: list[TennisBoardMatch]   # only the matches `props` name


class PropsAuditResponse(PropsResponse):
    summary: PropsAuditSummary


class PropReasonSchema(_CamelModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)
    key: str
    text: str


class RecentValueSchema(_CamelModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)
    match_date: date
    opponent_name: str
    surface: Optional[str] = None
    best_of: int
    value: int


class RecentSummarySchema(_CamelModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)
    matches: int
    over: int
    under: int
    push: int
    average: float
    median: float


class EvidenceItemSchema(_CamelModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)
    key: str
    label: str
    text: str
    group: Literal["summary", "detail"]


class PropEvidenceSchema(_CamelModel):
    """Where a line's projection came from (81), worked out when it was asked for."""

    source: str
    line_seen_at: datetime            # the last pull that still had the line
    calculated_at: datetime
    match_started: bool               # play may have begun by calculated_at
    projection: Optional[float]
    status: str
    matches: Optional[int]
    stats_surface: Optional[str]      # null when the sample covers every court
    stats_computed_at: Optional[datetime]
    length_source: Optional[Literal["book", "model"]]
    match_length: Optional[float]
    formula: Optional[str]
    inputs: list[EvidenceItemSchema]
    notes: list[PropReasonSchema]


class TennisPropReasonsResponse(_CamelModel):
    """Why a line could go over or under (63): reference, never a pick."""

    prop_id: int
    player_id: Optional[int]
    stat_type: str
    line: float
    version: str
    recent: list[RecentValueSchema]   # oldest first, the chart's order
    summary: Optional[RecentSummarySchema]
    over: list[PropReasonSchema]
    under: list[PropReasonSchema]
    caveats: list[PropReasonSchema]
    evidence: PropEvidenceSchema

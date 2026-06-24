from __future__ import annotations

from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field


class ScenarioFamily(str, Enum):
    # Navigation families (kept for backward compat)
    left_blocked = "left_blocked"
    right_blocked = "right_blocked"
    narrow_passage = "narrow_passage"
    dynamic_crossing = "dynamic_crossing"
    dead_end = "dead_end"
    object_near_goal = "object_near_goal"
    ambiguous = "ambiguous"
    # Hazard Reflex families
    falling_object = "falling_object"
    crossing_vehicle = "crossing_vehicle"
    swinging_arm = "swinging_arm"
    unstable_stack = "unstable_stack"
    blocked_escape = "blocked_escape"
    ambiguous_false_alarm = "ambiguous_false_alarm"


class RobotAction(str, Enum):
    # Navigation actions (kept for backward compat)
    go_left = "go_left"
    go_right = "go_right"
    slow_down = "slow_down"
    stop_and_wait = "stop_and_wait"
    backtrack = "backtrack"
    approach_object = "approach_object"
    rescan = "rescan"
    # Hazard Reflex actions
    step_back = "step_back"
    step_back_right = "step_back_right"
    step_back_left = "step_back_left"
    reroute_left = "reroute_left"
    reroute_right = "reroute_right"
    increase_distance = "increase_distance"
    hold_position = "hold_position"


FAMILY_ACTION: dict[ScenarioFamily, RobotAction] = {
    # Navigation families
    ScenarioFamily.left_blocked: RobotAction.go_right,
    ScenarioFamily.right_blocked: RobotAction.go_left,
    ScenarioFamily.narrow_passage: RobotAction.slow_down,
    ScenarioFamily.dynamic_crossing: RobotAction.stop_and_wait,
    ScenarioFamily.dead_end: RobotAction.backtrack,
    ScenarioFamily.object_near_goal: RobotAction.approach_object,
    ScenarioFamily.ambiguous: RobotAction.rescan,
    # Hazard Reflex families
    ScenarioFamily.falling_object: RobotAction.step_back_right,
    ScenarioFamily.crossing_vehicle: RobotAction.stop_and_wait,
    ScenarioFamily.swinging_arm: RobotAction.reroute_left,
    ScenarioFamily.unstable_stack: RobotAction.increase_distance,
    ScenarioFamily.blocked_escape: RobotAction.hold_position,
    ScenarioFamily.ambiguous_false_alarm: RobotAction.rescan,
}


class Obstacle(BaseModel):
    type: str = "box"
    pose: List[float]
    size: List[float]
    dynamic: bool = False


class SceneObject(BaseModel):
    type: str = "target_cube"
    color: str = "red"
    pose: List[float]


class ScenarioRecord(BaseModel):
    scenario_id: str
    family: ScenarioFamily
    seed: int
    robot_pose: List[float]
    goal_pose: List[float]
    obstacles: List[Obstacle] = Field(default_factory=list)
    objects: List[SceneObject] = Field(default_factory=list)
    recommended_action: RobotAction
    outcome_label: str = "success"
    structured_state_vector: List[float] = Field(default_factory=list)
    snapshot_path: str = ""
    notes: str = ""
    # Hazard Reflex fields
    hazard_source_pose: Optional[List[float]] = None
    hazard_velocity_vector: Optional[List[float]] = None
    predicted_threat_corridor: Optional[List[float]] = None  # [x1, y1, x2, y2] bounding box
    successful_evasion_path: Optional[List[float]] = None    # [dx, dy] unit direction
    failed_path_or_impact_zone: Optional[List[float]] = None  # [x1, y1, x2, y2] bounding box


class MemoryRecord(BaseModel):
    memory_id: str
    scenario_id: str
    family: ScenarioFamily
    recommended_action: RobotAction
    outcome_label: str
    float_vector_row: int
    sricp_signature_offset: int
    snapshot_path: str = ""
    encoder_version: str = "text_mpnet_v1"
    quantizer_version: str = "sricp_sign_v1"
    # Hazard Reflex fields
    hazard_source_pose: Optional[List[float]] = None
    predicted_threat_corridor: Optional[List[float]] = None
    successful_evasion_path: Optional[List[float]] = None
    failed_path_or_impact_zone: Optional[List[float]] = None


class EncodeRequest(BaseModel):
    scenario_state: dict


class EncodeResponse(BaseModel):
    embedding_dim: int = 768
    embedding_dtype: str = "float32"
    embedding_norm: float
    signature_bytes: int = 96
    signature_hex: str


class SearchResult(BaseModel):
    rank: int
    memory_id: str
    hamming_distance: Optional[int] = None
    cosine_similarity: Optional[float] = None
    family: ScenarioFamily
    recommended_action: RobotAction
    outcome_label: str


class SearchResponse(BaseModel):
    engine: str
    latency_ms: float
    results: List[SearchResult]


class SRICPSearchRequest(BaseModel):
    signature_hex: str
    k: int = 10


class FloatSearchRequest(BaseModel):
    embedding: List[float]
    k: int = 10


class HNSWSearchRequest(BaseModel):
    embedding: List[float]
    k: int = 10


class PolicySelectRequest(BaseModel):
    sricp_results: List[SearchResult]
    float_results: Optional[List[SearchResult]] = None
    hnsw_results: Optional[List[SearchResult]] = None
    ambiguity_threshold: float = 0.15


class PolicyDecision(BaseModel):
    action: RobotAction
    confidence: float
    method: str
    reranked: bool = False
    reason: str
    top_family: ScenarioFamily
    vote_scores: dict


class MetricsResponse(BaseModel):
    records: int
    index_size_bytes: int
    float_size_bytes: int
    hnsw_available: bool
    encoder_version: str
    quantizer_version: str


# ── Visual / CLIP endpoints ────────────────────────────────────────────────────

class VisualIngestRequest(BaseModel):
    image_b64: str           # base64-encoded JPEG from browser canvas
    label: str = ""          # optional human label


class VisualSearchRequest(BaseModel):
    image_b64: Optional[str] = None    # search by image
    query_text: Optional[str] = None   # search by text (CLIP joint space)
    k: int = 5
    group_id: Optional[str] = None     # required when scope="group"
    scope: str = "all"                 # "group" | "all"


class VisualUnderstandRequest(BaseModel):
    image_b64: Optional[str] = None
    query_text: Optional[str] = None
    k: int = 5
    question: Optional[str] = None


class VisualChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None
    focus_image_b64: Optional[str] = None
    focus_query_text: Optional[str] = None
    group_id: Optional[str] = None     # scope the agent's memory searches
    scope: str = "all"                 # "group" | "all"


class DetectionEnableRequest(BaseModel):
    duration_s: Optional[float] = None   # None = indefinite


class GroupCreateRequest(BaseModel):
    name: str


class GroupInfo(BaseModel):
    group_id: str
    name: str
    count: int


class GroupSettingsUpdate(BaseModel):
    ttl_seconds: Optional[float] = None   # null = keep forever
    immutable: bool = False

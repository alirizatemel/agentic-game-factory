"""Pure, bounded DAG validation and deterministic readiness calculation."""
from dataclasses import asdict, dataclass
import hashlib
import heapq
import json
import re

from ..domain import JobStatus, ValidationError, validate_submission

MAX_TASKS = 512
MAX_AGENTS = 64
MAX_DEPENDENCIES = 64
KEY = re.compile(r"[a-z][a-z0-9_-]{0,63}")


@dataclass(frozen=True)
class AgentSpec:
    key: str
    role: str
    capabilities: tuple[str, ...]


@dataclass(frozen=True)
class TaskSpec:
    key: str
    agent: str
    brief: str
    fixture: str
    depends_on: tuple[str, ...]


@dataclass(frozen=True)
class ProjectPlan:
    key: str
    name: str
    agents: tuple[AgentSpec, ...]
    tasks: tuple[TaskSpec, ...]

    @property
    def sha256(self) -> str:
        canonical = json.dumps(asdict(self), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _fields(value, required, optional=()):
    if not isinstance(value, dict) or not set(required) <= value.keys() or value.keys() - set(required) - set(optional):
        raise ValidationError("invalid plan fields")
    return value


def validate_key(value) -> str:
    if not isinstance(value, str) or not KEY.fullmatch(value):
        raise ValidationError("keys must be 1–64 lowercase ASCII letters, digits, underscores or hyphens, beginning with a letter")
    return value


def _text(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit or "\x00" in value:
        raise ValidationError("invalid plan text")
    try:
        value.encode("utf-8")
    except UnicodeError:
        raise ValidationError("invalid UTF-8 plan text") from None
    return value


def _items(value, limit, *, nonempty=False):
    if not isinstance(value, list) or len(value) > limit or (nonempty and not value):
        raise ValidationError("invalid plan list length or type")
    return value


def _keys(value, limit) -> tuple[str, ...]:
    keys = [validate_key(item) for item in _items(value, limit)]
    if len(set(keys)) != len(keys):
        raise ValidationError("duplicate list entry")
    return tuple(sorted(keys))


def topological_order(dependencies: dict[str, tuple[str, ...]]) -> tuple[str, ...]:
    """Kahn's algorithm: no recursion; sorted ties, reject unknown edges/cycles."""
    remaining = {key: len(parents) for key, parents in dependencies.items()}
    children = {key: [] for key in dependencies}
    for key, parents in dependencies.items():
        for parent in parents:
            if parent not in dependencies:
                raise ValidationError("task dependency is missing from this project")
            children[parent].append(key)
    ready = [key for key, count in remaining.items() if count == 0]
    heapq.heapify(ready)
    ordered = []
    while ready:
        key = heapq.heappop(ready)
        ordered.append(key)
        for child in children[key]:
            remaining[child] -= 1
            if remaining[child] == 0:
                heapq.heappush(ready, child)
    if len(ordered) != len(dependencies):
        raise ValidationError("task dependency graph contains a cycle")
    return tuple(ordered)


def parse_plan(raw) -> ProjectPlan:
    raw = _fields(raw, ("key", "name", "agents", "tasks"))
    agents = []
    for item in _items(raw["agents"], MAX_AGENTS, nonempty=True):
        item = _fields(item, ("key", "role", "capabilities"))
        agents.append(AgentSpec(validate_key(item["key"]), _text(item["role"], 128),
                                _keys(item["capabilities"], 32)))
    agent_keys = {agent.key for agent in agents}
    if len(agent_keys) != len(agents):
        raise ValidationError("duplicate agent key")
    tasks = []
    for item in _items(raw["tasks"], MAX_TASKS, nonempty=True):
        item = _fields(item, ("key", "agent", "brief"), ("fixture", "depends_on"))
        key, agent = validate_key(item["key"]), validate_key(item["agent"])
        if agent not in agent_keys:
            raise ValidationError("task agent is missing from this project")
        brief = _text(item["brief"], 4096)
        fixture = _text(item.get("fixture", "success"), 32)
        validate_submission(key, brief, fixture)
        tasks.append(TaskSpec(key, agent, brief, fixture, _keys(item.get("depends_on", []), MAX_DEPENDENCIES)))
    graph = {task.key: task.depends_on for task in tasks}
    if len(graph) != len(tasks):
        raise ValidationError("duplicate task key")
    topological_order(graph)
    return ProjectPlan(validate_key(raw["key"]), _text(raw["name"], 128),
                       tuple(sorted(agents, key=lambda a: a.key)),
                       tuple(sorted(tasks, key=lambda t: t.key)))


def readiness(tasks: list[dict], *, paused: bool = False) -> list[dict]:
    """One consistent project snapshot; only COMPLETE releases dependencies."""
    states = {task["key"]: JobStatus(task["status"]) for task in tasks}
    result = []
    for task in tasks:
        unmet = [key for key in task["depends_on"] if states[key] != JobStatus.COMPLETE]
        result.append({**task, "unmet_dependencies": unmet,
                       "ready": states[task["key"]] == JobStatus.QUEUED and not unmet
                                and not paused and not task.get("retry_waiting", False)})
    return result

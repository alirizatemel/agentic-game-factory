"""Atomic project-plan registration and consistent readiness queries."""
from uuid import uuid4

from ..domain import ConflictError, JobNotFoundError, ValidationError
from .domain import parse_plan, readiness, validate_key
from .ports import ProjectRepository


class ProjectService:
    def __init__(self, repository: ProjectRepository):
        self.repo = repository

    def _snapshot(self, project: dict) -> dict:
        return {**project, "agents": self.repo.list_agents(project["id"]),
                "control_audit": self.repo.list_project_controls(project["id"]),
                "tasks": readiness(self.repo.list_tasks(project["id"]), paused=project["paused"])}

    def apply(self, raw) -> dict:
        plan = parse_plan(raw)
        digest = plan.sha256
        repo = self.repo
        with repo.transaction():
            existing = repo.find_project(plan.key)
            if existing:
                if existing["plan_sha256"] != digest:
                    raise ConflictError("project key already registered with a different immutable plan")
                return {**self._snapshot(existing), "replayed": True}
            project_id = repo.create_project(plan.key, plan.name, digest)
            for agent in plan.agents:
                repo.create_agent(project_id, agent)
            for task in plan.tasks:
                # Foundation owns job state/review. No parallel task status.
                job_id = repo.create_job("dag:" + uuid4().hex, task.brief, task.fixture)
                repo.append_audit(job_id, "submitted")
                repo.create_task(project_id, task.key, task.agent, job_id)
            for task in plan.tasks:
                for parent in task.depends_on:
                    repo.create_dependency(project_id, task.key, parent)
            return {**self._snapshot(repo.find_project(plan.key)), "replayed": False}

    def show(self, key: str) -> dict:
        key = validate_key(key)
        with self.repo.transaction(write=False):
            project = self.repo.find_project(key)
            if project is None:
                raise JobNotFoundError("project not found")
            return self._snapshot(project)

    def ready(self, key: str, agent: str | None = None) -> list[dict]:
        if agent is not None:
            validate_key(agent)
        snapshot = self.show(key)
        if agent is not None and agent not in {a["key"] for a in snapshot["agents"]}:
            raise ValidationError("agent not found in project")
        return [t for t in snapshot["tasks"] if t["ready"] and (agent is None or t["agent"] == agent)]

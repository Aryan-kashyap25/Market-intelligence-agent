from threading import Condition
from uuid import uuid4


class TopicChanged(Exception):
    pass


class ResearchJob:
    def __init__(self, topic: str, inputs: dict | None = None):
        self.id = str(uuid4())
        self.topic = topic
        self.status = "running"
        self.stage = "queued"
        self.revision = 0
        self.result = None
        self.error = None
        self.inputs = inputs or {"topic": topic}
        self.pending = None
        self.condition = Condition()

    def snapshot(self) -> dict:
        with self.condition:
            return {
                "id": self.id, "topic": self.topic, "status": self.status,
                "stage": self.stage, "report": self.result, "error": self.error, "pending": self.pending,
            }

    def current_topic(self) -> tuple[str, int]:
        with self.condition:
            return self.topic, self.revision

    def pause(self) -> bool:
        with self.condition:
            if self.status != "running":
                return False
            self.status = "paused"
            return True

    def resume(self, topic: str | None) -> bool:
        with self.condition:
            if self.status != "paused":
                return False
            if topic is not None and topic != self.topic:
                self.topic = topic
                self.inputs = dict(self.inputs, topic=topic)
                self.revision += 1
                self.stage = "queued"
            self.status = "running"
            self.condition.notify_all()
            return True

    def wait_for_input(self, revision: int, pending: dict) -> None:
        with self.condition:
            self.checkpoint(revision)
            self.pending = pending
            self.status = "waiting"

    def accept_input(self, kind: str) -> bool:
        with self.condition:
            if self.status != "waiting" or self.pending is None or self.pending["kind"] != kind:
                return False
            self.pending = None
            self.status = "running"
            return True

    def checkpoint(self, revision: int, stage: str | None = None) -> None:
        with self.condition:
            self.condition.wait_for(lambda: self.status != "paused")
            if revision != self.revision:
                raise TopicChanged()
            if stage is not None:
                self.stage = stage
            if stage == "saving":
                self.status = "saving"

    def complete(self, report: dict) -> None:
        with self.condition:
            self.result = report
            self.status = self.stage = "completed"

    def fail(self, revision: int, error: str) -> None:
        with self.condition:
            self.checkpoint(revision)
            self.error = error
            self.status = "failed"

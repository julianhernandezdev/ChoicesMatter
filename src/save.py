from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path


_SAFE_STORY_ID = re.compile(r"^[A-Za-z0-9_.-]+$")


@dataclass
class SaveState:
    story_id: str
    current_node: str
    history: list[str] = field(default_factory=list)
    state: dict[str, bool | int | str] = field(default_factory=dict)
    timestamp: str = ""

    def to_dict(self) -> dict:
        return {
            "story_id": self.story_id,
            "current_node": self.current_node,
            "history": self.history,
            "state": self.state,
            "timestamp": self.timestamp,
        }

    @classmethod
    def from_dict(cls, data: dict) -> SaveState:
        """Build a save from its JSON record. Raises TypeError when a field has the wrong shape.

        A wrongly typed history or state would load here and crash the engine later,
        outside any handler, so it is rejected up front like an unreadable file.
        """
        if not isinstance(data, dict):
            raise TypeError("save record is not an object")
        story_id = data["story_id"]
        current_node = data["current_node"]
        history = data.get("history", [])
        state = data.get("state", {})
        timestamp = data.get("timestamp", "")
        if not isinstance(story_id, str) or not isinstance(current_node, str):
            raise TypeError("story_id and current_node must be strings")
        if not isinstance(history, list) or not all(isinstance(n, str) for n in history):
            raise TypeError("history must be a list of node ids")
        if not isinstance(state, dict) or not all(
            isinstance(k, str) and isinstance(v, (bool, int, str)) for k, v in state.items()
        ):
            raise TypeError("state must map flag names to bool, int or str")
        return cls(
            story_id=story_id,
            current_node=current_node,
            history=list(history),
            state=dict(state),
            timestamp=timestamp if isinstance(timestamp, str) else "",  # only display uses it
        )


@dataclass
class HandoffRecord:
    """A chapter's persisted starting state: exported flags plus player_name."""

    story_id: str
    from_story: str
    state: dict[str, bool | int | str] = field(default_factory=dict)
    timestamp: str = ""

    def to_dict(self) -> dict:
        return {
            "story_id": self.story_id,
            "from_story": self.from_story,
            "state": self.state,
            "timestamp": self.timestamp,
        }

    @classmethod
    def from_dict(cls, data: dict) -> HandoffRecord:
        return cls(
            story_id=data["story_id"],
            from_story=data["from_story"],
            state=dict(data.get("state", {})),
            timestamp=data.get("timestamp", ""),
        )


class SaveManager:
    def __init__(self, saves_dir: Path) -> None:
        self.saves_dir = saves_dir
        saves_dir.mkdir(parents=True, exist_ok=True)

    def save_path(self, story_id: str) -> Path:
        self._validate_story_id(story_id)
        return self.saves_dir / f"{story_id}.save.json"

    def has_save(self, story_id: str) -> bool:
        """True only for a save that can be resumed. A damaged file counts as no save (#32)."""
        return self.load(story_id) is not None

    def load(self, story_id: str) -> SaveState | None:
        """Return the save for a story, or None when missing, unreadable or another story's."""
        path = self.save_path(story_id)
        if not path.exists():
            return None
        # A power cut can leave a save empty or cut off half way. That is bad luck, not a
        # reason to crash. Same deal as the seed files below: cannot read it, no save.
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            save = SaveState.from_dict(data)
            # The file name comes from the id, and Windows and macOS disks ignore letter case, so
            # asking for 'Forest' can open forest.save.json. That save is another story's progress.
            return save if save.story_id == story_id else None
        except (ValueError, KeyError, TypeError, OSError):
            return None

    def write(self, state: SaveState) -> None:
        state.timestamp = datetime.now(timezone.utc).isoformat()
        self.save_path(state.story_id).write_text(
            json.dumps(state.to_dict(), indent=2), encoding="utf-8"
        )

    def delete(self, story_id: str) -> None:
        path = self.save_path(story_id)
        if path.exists():
            path.unlink()

    def handoff_path(self, story_id: str) -> Path:
        self._validate_story_id(story_id)
        return self.saves_dir / f"{story_id}.handoff.json"

    def has_handoff(self, story_id: str) -> bool:
        return self.load_handoff(story_id) is not None

    def load_handoff(self, story_id: str) -> HandoffRecord | None:
        """Return the seed for a chapter, or None when missing, unreadable or another chapter's."""
        path = self.handoff_path(story_id)
        if not path.exists():
            return None
        try:
            record = HandoffRecord.from_dict(json.loads(path.read_text(encoding="utf-8")))
            return record if record.story_id == story_id else None  # same rule as load()
        except (ValueError, KeyError, TypeError, OSError):
            return None

    def write_handoff(self, record: HandoffRecord) -> None:
        record.timestamp = datetime.now(timezone.utc).isoformat()
        self.handoff_path(record.story_id).write_text(
            json.dumps(record.to_dict(), indent=2), encoding="utf-8"
        )

    def delete_handoff(self, story_id: str) -> None:
        path = self.handoff_path(story_id)
        if path.exists():
            path.unlink()

    def clear_all(self) -> None:
        for pattern in ("*.save.json", "*.handoff.json"):
            for p in self.saves_dir.glob(pattern):
                p.unlink()

    def _validate_story_id(self, story_id: str) -> None:
        if not isinstance(story_id, str) or not _SAFE_STORY_ID.fullmatch(story_id):
            raise ValueError(
                "story_id may only contain letters, numbers, dots, underscores, and hyphens"
            )

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path


class StoryValidationError(Exception):
    pass


_SAFE_STORY_ID = re.compile(r"^[A-Za-z0-9_.-]+$")
_ENDING_TYPES = {"good", "bad", "neutral"}
_OVERLAY_POSITIONS = {"before", "after"}
_DELTA_RE = re.compile(r"^[+-]\d+$")
# Characters a terminal acts on instead of printing: C0 controls other than tab and newline,
# DEL, and C1 controls. rich drops only a few of them, so one ESC in a story file could
# clear the player's screen or retitle the window.
_CONTROL_CHAR = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
_ITEM_NAMES = {"choices": "choice", "insets": "inset", "overlays": "overlay"}

StateValue = bool | int | str
RequiresValue = bool | int | str | list[str]

# A choice colour is one colour: a name, #rrggbb, color(N) or rgb(R,G,B), optionally after "dim".
# One word, so there is no room for brackets, a link or a second colour.
_COLOR_RE = re.compile(
    r"(?:dim\s+)?(?:[a-z][a-z0-9_]*|#[0-9a-f]{6}|color\([0-9]{1,3}\)|rgb\([0-9]{1,3},[0-9]{1,3},[0-9]{1,3}\))",
    re.IGNORECASE | re.ASCII,
)


@dataclass
class Choice:
    label: str
    next: str
    requires: dict[str, RequiresValue] = field(default_factory=dict)
    sets: dict[str, StateValue] = field(default_factory=dict)
    color: str | None = None
    obfuscated: bool = False


@dataclass
class Overlay:
    text: str
    requires: dict[str, RequiresValue] = field(default_factory=dict)
    position: str = "after"  # "before" | "after"
    style: str | None = None           # named style key; "" = default overlay config; None = key absent


@dataclass
class Inset:
    text: str
    position: str = "before"  # "before" | "after" relative to node text
    style: str | None = None            # named style key; "" = dim italic default; None = key absent
    requires: dict[str, RequiresValue] = field(default_factory=dict)


@dataclass
class Node:
    text: str
    choices: list[Choice]
    is_ending: bool = False
    ending_type: str = "neutral"
    overlays: list[Overlay] = field(default_factory=list)
    insets: list[Inset] = field(default_factory=list)
    scene: str | None = None
    choice_number_color: str | None = None
    corruption: float | dict | None = None
    next_story: str | None = None
    exports: list[str] = field(default_factory=list)
    chapter_transition: bool = False
    saga_end: bool = False


@dataclass
class Story:
    id: str
    title: str
    version: str
    author: str
    start_node: str
    nodes: dict[str, Node]
    source_path: Path
    node_count: int = 0
    ending_count: int = 0
    est_time: str = ""
    warnings: list[str] = field(default_factory=list)
    auto_visited_flags: bool = True
    name_prompt: str | None = None
    name_default: str | None = None
    saga_id: str | None = None
    saga_title: str | None = None
    chapter_label: str | None = None

    def get_node(self, node_id: str) -> Node:
        return self.nodes[node_id]


class StoryLoader:
    @staticmethod
    def _reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict:
        # Plain JSON loading keeps the last copy and drops the rest without a word,
        # so a pasted node would silently replace the one the author wrote first.
        result: dict = {}
        for key, value in pairs:
            if key in result:
                # This runs inside json.loads, before _reject_control_chars, and quotes the
                # key back, so escape any control character in it the same way.
                shown = _CONTROL_CHAR.sub(lambda m: f"\\u{ord(m.group()):04x}", key)
                raise StoryValidationError(f"duplicate key '{shown}'")
            result[key] = value
        return result

    @staticmethod
    def _reject_control_chars(raw: object, file_name: str) -> None:
        # Every string in the file, keys included, whether the loader reads it or not. This runs
        # before any other check, so no later error message can quote one of these characters.
        # A loop, not recursion: JSON nested deeper than Python's recursion limit still parses.
        pending: list[tuple[object, tuple | None]] = [(raw, None)]
        while pending:
            value, at = pending.pop()
            if isinstance(value, dict):
                for key in value:
                    if _CONTROL_CHAR.search(key):
                        raise StoryLoader._control_char_error(key, (key, at), file_name)
                pending.extend((item, (key, at)) for key, item in reversed(value.items()))
            elif isinstance(value, list):
                pending.extend((value[i], (i, at)) for i in reversed(range(len(value))))
            elif isinstance(value, str) and _CONTROL_CHAR.search(value):
                raise StoryLoader._control_char_error(value, at, file_name)

    @staticmethod
    def _control_char_error(text: str, at: tuple | None, file_name: str) -> StoryValidationError:
        # Name the spot the way the other load errors do (meta field 'title', node 'start'
        # choice #1 field 'label'), with a JSON-style path for anything deeper. The character
        # is written as its \uXXXX escape, never as itself.
        path: list[str | int] = []
        while at is not None:
            step, at = at
            path.append(step)
        path.reverse()
        words = ["top level"]
        if len(path) > 1 and path[0] == "meta":
            words, path = ["meta"], path[1:]
        elif len(path) > 1 and path[0] == "nodes":
            words, path = [f"node '{path[1]}'"], path[2:]
            if len(path) > 1 and path[0] in _ITEM_NAMES and isinstance(path[1], int):
                words.append(f"{_ITEM_NAMES[path[0]]} #{path[1] + 1}")
                path = path[2:]
        if path:
            field = "".join(f"[{step}]" if isinstance(step, int) else f".{step}" for step in path)
            words.append(f"field '{field.removeprefix('.')}'")
        where = _CONTROL_CHAR.sub(lambda m: f"\\u{ord(m.group()):04x}", " ".join(words))
        code = f"\\u{ord(_CONTROL_CHAR.search(text).group()):04x}"
        return StoryValidationError(
            f"'{file_name}': {where} contains control character {code} "
            "(only tab and newline are allowed)"
        )

    @staticmethod
    def discover(stories_dir: Path) -> list[Path]:
        if not stories_dir.exists():
            return []
        return sorted(stories_dir.glob("*.json"))

    @staticmethod
    def discover_with_folders(
        stories_dir: Path,
    ) -> tuple[list[Path], dict[str, list[Path]]]:
        """Return (root_paths, {folder_name: sorted_paths}) for stories_dir."""
        if not stories_dir.exists():
            return [], {}
        # Only files are stories. A folder that happens to be called "x.json" is not one.
        root = sorted(p for p in stories_dir.glob("*.json") if p.is_file())
        folders: dict[str, list[Path]] = {}
        for d in sorted(p for p in stories_dir.iterdir() if p.is_dir() and not p.name.startswith(".")):
            paths = sorted(p for p in d.glob("*.json") if p.is_file())
            if paths:
                folders[d.name] = paths
        return root, folders

    @staticmethod
    def load(path: Path) -> Story:
        try:
            # "utf-8-sig" reads normal UTF-8 and also forgives the invisible marker Notepad
            # likes to put at the start of a file.
            raw = json.loads(
                path.read_text(encoding="utf-8-sig"),
                object_pairs_hook=StoryLoader._reject_duplicate_keys,
            )
        except StoryValidationError as e:
            raise StoryValidationError(f"'{path.name}': {e}") from e
        except UnicodeDecodeError as e:
            # Saved as something other than UTF-8. That is one broken story, not a reason
            # for the whole game to fall over.
            raise StoryValidationError(
                f"'{path.name}': file is not saved as UTF-8; save it again with UTF-8 encoding"
            ) from e
        except json.JSONDecodeError as e:
            raise StoryValidationError(f"Invalid JSON in '{path.name}': {e}") from e
        except ValueError as e:
            # json also gives up on a number longer than the 4,300 digits Python will
            # convert. Still one broken story.
            raise StoryValidationError(f"'{path.name}': {e}") from e
        except RecursionError as e:
            # Lists or objects nested deeper than Python is willing to follow.
            raise StoryValidationError(f"'{path.name}': JSON is nested too deeply to read") from e
        except OSError as e:
            # A folder named like a story, or a file we are not allowed to open.
            raise StoryValidationError(f"'{path.name}': file could not be read ({e.strerror})") from e

        StoryLoader._reject_control_chars(raw, path.name)

        if not isinstance(raw, dict):
            raise StoryValidationError(f"'{path.name}': root must be a JSON object")

        meta = raw.get("meta")
        if not isinstance(meta, dict):
            raise StoryValidationError(f"'{path.name}': missing 'meta' block")

        story_id = StoryLoader._required_string(meta, "id", path.name, "meta")
        if not _SAFE_STORY_ID.fullmatch(story_id):
            raise StoryValidationError(
                f"'{path.name}': meta field 'id' may only contain letters, numbers, "
                "dots, underscores, and hyphens"
            )

        title = StoryLoader._required_string(meta, "title", path.name, "meta")
        version = StoryLoader._required_string(meta, "version", path.name, "meta")
        author = StoryLoader._required_string(meta, "author", path.name, "meta")
        start = StoryLoader._required_string(meta, "start_node", path.name, "meta")
        saga_id, saga_title, chapter_label = StoryLoader._parse_saga_meta(meta, path.name)

        raw_nodes = raw.get("nodes")
        if not isinstance(raw_nodes, dict):
            raise StoryValidationError(f"'{path.name}': missing 'nodes' block")

        if start not in raw_nodes:
            raise StoryValidationError(
                f"'{path.name}': start_node '{start}' not found in nodes"
            )

        nodes: dict[str, Node] = {}
        for node_id, node_data in raw_nodes.items():
            if not isinstance(node_data, dict):
                raise StoryValidationError(
                    f"'{path.name}': node '{node_id}' must be an object"
                )

            text = StoryLoader._required_string(node_data, "text", path.name, f"node '{node_id}'")
            choices = StoryLoader._parse_choices(node_data, node_id, path.name)
            overlays = StoryLoader._parse_overlays(node_data, node_id, path.name)
            insets = StoryLoader._parse_insets(node_data, node_id, path.name)

            is_ending = node_data.get("is_ending", False)
            if not isinstance(is_ending, bool):
                raise StoryValidationError(
                    f"'{path.name}': node '{node_id}' field 'is_ending' must be true or false"
                )

            ending_type = node_data.get("ending_type", "neutral")
            if not isinstance(ending_type, str) or ending_type not in _ENDING_TYPES:
                raise StoryValidationError(
                    f"'{path.name}': node '{node_id}' field 'ending_type' must be one of: bad, good, neutral"
                )

            scene_raw = node_data.get("scene")
            scene: str | None = None
            if scene_raw is not None:
                if not isinstance(scene_raw, str) or not scene_raw.strip():
                    raise StoryValidationError(
                        f"'{path.name}': node '{node_id}' field 'scene' must be a non-empty string if provided"
                    )
                scene = scene_raw.strip()

            cnc_raw = node_data.get("choice_number_color")
            choice_number_color: str | None = None
            if cnc_raw is not None:
                if not isinstance(cnc_raw, str) or not cnc_raw.strip():
                    raise StoryValidationError(
                        f"'{path.name}': node '{node_id}' field 'choice_number_color' must be a non-empty string if provided"
                    )
                choice_number_color = cnc_raw.strip()
                if not _COLOR_RE.fullmatch(choice_number_color):
                    raise StoryValidationError(
                        f"'{path.name}': node '{node_id}' field 'choice_number_color' must be one color: "
                        "a name, '#rrggbb', 'color(N)' or 'rgb(R,G,B)', optionally after 'dim'"
                    )

            corruption_raw = node_data.get("corruption")
            corruption: float | dict | None = None
            if corruption_raw is not None:
                corruption = StoryLoader._parse_corruption(corruption_raw, node_id, path.name)

            is_terminal = is_ending or not choices
            next_story, exports, chapter_transition, saga_end = StoryLoader._parse_chain_fields(
                node_data, node_id, path.name, story_id, saga_id, is_terminal
            )

            nodes[node_id] = Node(
                text=text,
                choices=choices,
                is_ending=is_ending,
                ending_type=ending_type,
                overlays=overlays,
                insets=insets,
                scene=scene,
                choice_number_color=choice_number_color,
                corruption=corruption,
                next_story=next_story,
                exports=exports,
                chapter_transition=chapter_transition,
                saga_end=saga_end,
            )

        for node_id, node in nodes.items():
            for choice in node.choices:
                if choice.next not in nodes:
                    raise StoryValidationError(
                        f"'{path.name}': node '{node_id}' choice '{choice.label}' "
                        f"references nonexistent node '{choice.next}'"
                    )

        for node_id, node in nodes.items():
            StoryLoader._validate_corruption_spans(node.text, f"node '{node_id}' text", path.name)
            for idx, inset in enumerate(node.insets):
                StoryLoader._validate_corruption_spans(inset.text, f"node '{node_id}' inset[{idx}]", path.name)
            for idx, overlay in enumerate(node.overlays):
                StoryLoader._validate_corruption_spans(overlay.text, f"node '{node_id}' overlay[{idx}]", path.name)

        node_count = len(nodes)
        ending_count = sum(1 for n in nodes.values() if n.is_ending or not n.choices)

        est_time_raw = meta.get("est_time")
        if est_time_raw is not None:
            if not isinstance(est_time_raw, str) or not est_time_raw.strip():
                raise StoryValidationError(
                    f"'{path.name}': meta field 'est_time' must be a non-empty string if provided"
                )
            est_time = est_time_raw.strip()
        else:
            est_time = StoryLoader._compute_est_time(nodes)

        raw_warnings = meta.get("warnings")
        warnings: list[str] = []
        if raw_warnings is not None:
            if not isinstance(raw_warnings, list) or not all(
                isinstance(w, str) and w.strip() for w in raw_warnings
            ):
                raise StoryValidationError(
                    f"'{path.name}': meta field 'warnings' must be a list of non-empty strings"
                )
            warnings = [w.strip() for w in raw_warnings]

        auto_visited_raw = meta.get("auto_visited_flags")
        auto_visited_flags = True
        if auto_visited_raw is not None:
            if not isinstance(auto_visited_raw, bool):
                raise StoryValidationError(
                    f"'{path.name}': meta field 'auto_visited_flags' must be true or false"
                )
            auto_visited_flags = auto_visited_raw

        if auto_visited_flags:
            for node_id, node in nodes.items():
                for choice in node.choices:
                    for key in choice.sets:
                        if key.startswith("visited_"):
                            raise StoryValidationError(
                                f"'{path.name}': node '{node_id}' choice sets '{key}' — "
                                f"'visited_' is reserved for auto-generated revisit flags; "
                                f"set 'auto_visited_flags: false' in meta to manage these manually"
                            )

        StoryLoader._validate_visited_exports(nodes, auto_visited_flags, path.name)

        name_prompt_raw = meta.get("name_prompt")
        name_prompt: str | None = None
        if name_prompt_raw is not None:
            if not isinstance(name_prompt_raw, str) or not name_prompt_raw.strip():
                raise StoryValidationError(
                    f"'{path.name}': meta field 'name_prompt' must be a non-empty string if provided"
                )
            name_prompt = name_prompt_raw.strip()

        name_default_raw = meta.get("name_default")
        name_default: str | None = None
        if name_default_raw is not None:
            if name_prompt is None:
                raise StoryValidationError(
                    f"'{path.name}': meta field 'name_default' requires 'name_prompt' to also be set"
                )
            if not isinstance(name_default_raw, str) or not name_default_raw.strip():
                raise StoryValidationError(
                    f"'{path.name}': meta field 'name_default' must be a non-empty string if provided"
                )
            name_default = name_default_raw.strip()

        return Story(
            id=story_id,
            title=title,
            version=version,
            author=author,
            start_node=start,
            nodes=nodes,
            source_path=path,
            node_count=node_count,
            ending_count=ending_count,
            est_time=est_time,
            warnings=warnings,
            auto_visited_flags=auto_visited_flags,
            name_prompt=name_prompt,
            name_default=name_default,
            saga_id=saga_id,
            saga_title=saga_title,
            chapter_label=chapter_label,
        )

    @staticmethod
    def _compute_est_time(nodes: dict[str, "Node"]) -> str:
        total_words = sum(len(n.text.split()) for n in nodes.values())
        raw_minutes = total_words / 130 * 1.3
        minutes = max(5, round(raw_minutes / 5) * 5)
        return f"~{minutes} min"

    @staticmethod
    def _required_string(data: dict, field_name: str, file_name: str, location: str) -> str:
        if field_name not in data:
            raise StoryValidationError(
                f"'{file_name}': {location} missing required field '{field_name}'"
            )
        value = data[field_name]
        if not isinstance(value, str) or not value.strip():
            raise StoryValidationError(
                f"'{file_name}': {location} field '{field_name}' must be a non-empty string"
            )
        return value

    @staticmethod
    def _parse_saga_meta(meta: dict, file_name: str) -> tuple[str | None, str | None, str | None]:
        saga_id: str | None = None
        saga_id_raw = meta.get("saga_id")
        if saga_id_raw is not None:
            if not isinstance(saga_id_raw, str) or not saga_id_raw.strip():
                raise StoryValidationError(
                    f"'{file_name}': meta field 'saga_id' must be a non-empty string if provided"
                )
            saga_id = saga_id_raw.strip()
            if not _SAFE_STORY_ID.fullmatch(saga_id):
                raise StoryValidationError(
                    f"'{file_name}': meta field 'saga_id' may only contain letters, numbers, "
                    "dots, underscores, and hyphens"
                )
        values: dict[str, str | None] = {"saga_title": None, "chapter_label": None}
        for key in values:
            raw = meta.get(key)
            if raw is None:
                continue
            if saga_id is None:
                raise StoryValidationError(
                    f"'{file_name}': meta field '{key}' requires 'saga_id' to also be set"
                )
            if not isinstance(raw, str) or not raw.strip():
                raise StoryValidationError(
                    f"'{file_name}': meta field '{key}' must be a non-empty string if provided"
                )
            values[key] = raw.strip()
        return saga_id, values["saga_title"], values["chapter_label"]

    @staticmethod
    def _parse_chain_fields(
        node_data: dict,
        node_id: str,
        file_name: str,
        story_id: str,
        saga_id: str | None,
        is_terminal: bool,
    ) -> tuple[str | None, list[str], bool, bool]:
        where = f"'{file_name}': node '{node_id}'"

        next_story = node_data.get("next_story")
        if next_story is not None:
            if not isinstance(next_story, str) or not next_story.strip():
                raise StoryValidationError(
                    f"{where} field 'next_story' must be a non-empty string if provided"
                )
            next_story = next_story.strip()

        exports: list[str] = []
        if "exports" in node_data:
            raw_exports = node_data["exports"]
            if not isinstance(raw_exports, list) or not all(
                isinstance(e, str) and e.strip() for e in raw_exports
            ):
                raise StoryValidationError(
                    f"{where} field 'exports' must be a list of non-empty strings"
                )
            exports = [e.strip() for e in raw_exports]

        chapter_transition = node_data.get("chapter_transition", False)
        if not isinstance(chapter_transition, bool):
            raise StoryValidationError(f"{where} field 'chapter_transition' must be true or false")
        saga_end = node_data.get("saga_end", False)
        if not isinstance(saga_end, bool):
            raise StoryValidationError(f"{where} field 'saga_end' must be true or false")

        if next_story is None:
            for key in ("exports", "chapter_transition"):
                if key in node_data:
                    raise StoryValidationError(
                        f"{where} field '{key}' requires 'next_story' to also be set"
                    )
        else:
            if saga_id is None:
                raise StoryValidationError(
                    f"{where} field 'next_story' requires meta field 'saga_id' to be set"
                )
            if not is_terminal:
                raise StoryValidationError(
                    f"{where} field 'next_story' is only valid on an ending node "
                    "(is_ending or empty choices)"
                )
            if next_story == story_id:
                raise StoryValidationError(
                    f"{where} field 'next_story' must not name the story's own id"
                )
            seen: set[str] = set()
            for name in exports:
                if "*" in name:
                    raise StoryValidationError(
                        f"{where} export '{name}' is not allowed: wildcards are not supported"
                    )
                if name == "player_name":
                    raise StoryValidationError(
                        f"{where} export 'player_name' is not allowed: it always carries automatically"
                    )
                if name in seen:
                    raise StoryValidationError(f"{where} duplicate export '{name}'")
                seen.add(name)

        if saga_end:
            if saga_id is None:
                raise StoryValidationError(
                    f"{where} field 'saga_end' requires meta field 'saga_id' to be set"
                )
            if not is_terminal:
                raise StoryValidationError(
                    f"{where} field 'saga_end' is only valid on an ending node "
                    "(is_ending or empty choices)"
                )
            if next_story is not None or "exports" in node_data or chapter_transition:
                raise StoryValidationError(
                    f"{where} 'saga_end' cannot be combined with 'next_story', "
                    "'exports' or 'chapter_transition'"
                )
        return next_story, exports, chapter_transition, saga_end

    @staticmethod
    def _validate_visited_exports(
        nodes: dict[str, "Node"], auto_visited_flags: bool, file_name: str
    ) -> None:
        for node_id, node in nodes.items():
            for name in node.exports:
                if not name.startswith("visited_"):
                    continue
                if not auto_visited_flags:
                    raise StoryValidationError(
                        f"'{file_name}': node '{node_id}' export '{name}' requires "
                        "'auto_visited_flags' to be enabled"
                    )
                target = name[len("visited_"):]
                if target not in nodes:
                    raise StoryValidationError(
                        f"'{file_name}': node '{node_id}' export '{name}' names no node "
                        f"in this story ('{target}' not found)"
                    )

    @staticmethod
    def _parse_choices(node_data: dict, node_id: str, file_name: str) -> list[Choice]:
        if "choices" not in node_data:
            raise StoryValidationError(
                f"'{file_name}': node '{node_id}' missing 'choices'"
            )
        raw_choices = node_data["choices"]
        if not isinstance(raw_choices, list):
            raise StoryValidationError(
                f"'{file_name}': node '{node_id}' field 'choices' must be a list"
            )

        choices = []
        for idx, choice_data in enumerate(raw_choices, start=1):
            location = f"node '{node_id}' choice #{idx}"
            if not isinstance(choice_data, dict):
                raise StoryValidationError(f"'{file_name}': {location} must be an object")
            color_raw = choice_data.get("color")
            choice_color: str | None = None
            if color_raw is not None:
                if not isinstance(color_raw, str) or not color_raw.strip():
                    raise StoryValidationError(
                        f"'{file_name}': {location} field 'color' must be a non-empty string if provided"
                    )
                choice_color = color_raw.strip()
                if not _COLOR_RE.fullmatch(choice_color):
                    raise StoryValidationError(
                        f"'{file_name}': {location} field 'color' must be one color: "
                        "a name, '#rrggbb', 'color(N)' or 'rgb(R,G,B)', optionally after 'dim'"
                    )
            obfuscated_raw = choice_data.get("obfuscated", False)
            if not isinstance(obfuscated_raw, bool):
                raise StoryValidationError(
                    f"'{file_name}': {location} field 'obfuscated' must be true or false"
                )
            choices.append(
                Choice(
                    label=StoryLoader._required_string(choice_data, "label", file_name, location),
                    next=StoryLoader._required_string(choice_data, "next", file_name, location),
                    requires=StoryLoader._parse_requires(choice_data.get("requires", {}), file_name, f"{location} field 'requires'"),
                    sets=StoryLoader._parse_sets(choice_data.get("sets", {}), file_name, f"{location} field 'sets'"),
                    color=choice_color,
                    obfuscated=obfuscated_raw,
                )
            )
        return choices

    @staticmethod
    def _parse_overlays(node_data: dict, node_id: str, file_name: str) -> list[Overlay]:
        raw_overlays = node_data.get("overlays", [])
        if not isinstance(raw_overlays, list):
            raise StoryValidationError(
                f"'{file_name}': node '{node_id}' field 'overlays' must be a list"
            )

        overlays = []
        for idx, overlay_data in enumerate(raw_overlays, start=1):
            location = f"node '{node_id}' overlay #{idx}"
            if not isinstance(overlay_data, dict):
                raise StoryValidationError(f"'{file_name}': {location} must be an object")
            position = overlay_data.get("position", "after")
            if not isinstance(position, str) or position not in _OVERLAY_POSITIONS:
                raise StoryValidationError(
                    f"'{file_name}': {location} field 'position' must be 'before' or 'after'"
                )
            overlays.append(
                Overlay(
                    text=StoryLoader._required_string(overlay_data, "text", file_name, location),
                    requires=StoryLoader._parse_requires(overlay_data.get("requires", {}), file_name, f"{location} field 'requires'"),
                    position=position,
                    style=overlay_data.get("style") if "style" in overlay_data else None,
                )
            )
        return overlays

    @staticmethod
    def _parse_insets(node_data: dict, node_id: str, file_name: str) -> list[Inset]:
        raw_insets = node_data.get("insets", [])
        if not isinstance(raw_insets, list):
            raise StoryValidationError(
                f"'{file_name}': node '{node_id}' field 'insets' must be a list"
            )

        insets = []
        for idx, inset_data in enumerate(raw_insets, start=1):
            location = f"node '{node_id}' inset #{idx}"
            if not isinstance(inset_data, dict):
                raise StoryValidationError(f"'{file_name}': {location} must be an object")
            position = inset_data.get("position", "before")
            if not isinstance(position, str) or position not in _OVERLAY_POSITIONS:
                raise StoryValidationError(
                    f"'{file_name}': {location} field 'position' must be 'before' or 'after'"
                )
            insets.append(
                Inset(
                    text=StoryLoader._required_string(inset_data, "text", file_name, location),
                    position=position,
                    style=inset_data.get("style") if "style" in inset_data else None,
                    requires=StoryLoader._parse_requires(inset_data.get("requires", {}), file_name, f"{location} field 'requires'"),
                )
            )
        return insets

    @staticmethod
    def _parse_requires(value: object, file_name: str, location: str) -> dict[str, RequiresValue]:
        if not isinstance(value, dict):
            raise StoryValidationError(f"'{file_name}': {location} must be an object")
        result: dict[str, RequiresValue] = {}
        for k, v in value.items():
            if not isinstance(k, str):
                raise StoryValidationError(
                    f"'{file_name}': {location} keys must be strings"
                )
            if isinstance(v, bool):
                result[k] = v
            elif isinstance(v, int):
                result[k] = v
            elif isinstance(v, str):
                result[k] = v
            elif isinstance(v, list):
                if not v or not all(isinstance(item, str) for item in v):
                    raise StoryValidationError(
                        f"'{file_name}': {location} list values must be non-empty lists of strings"
                    )
                result[k] = list(v)
            else:
                raise StoryValidationError(
                    f"'{file_name}': {location} values must be bool, int, str, or list of strings"
                )
        return result

    @staticmethod
    def _parse_corruption(value: object, node_id: str, filename: str) -> float | dict:
        _CORRUPTION_MODES = {"consistent", "random"}
        _RESOLVE_STYLES = {"decay", "cascade"}
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            try:
                v = float(value)
            except OverflowError:
                # json.loads keeps whole numbers of any length, and float() gives up past
                # about 1e308. Too big is still out of range: report it the way 1e400 is.
                v = float("inf") if value > 0 else float("-inf")
            if not (0.0 <= v <= 1.0):
                raise StoryValidationError(
                    f"'{filename}': node '{node_id}' corruption intensity must be 0.0–1.0, got {v}"
                )
            return v
        if isinstance(value, dict):
            unknown = set(value.keys()) - {"intensity", "mode", "resolve_style"}
            if unknown:
                raise StoryValidationError(
                    f"'{filename}': node '{node_id}' corruption dict has unknown keys: {sorted(unknown)}"
                )
            if "intensity" in value:
                i = value["intensity"]
                if not isinstance(i, (int, float)) or isinstance(i, bool) or not (0.0 <= i <= 1.0):
                    raise StoryValidationError(
                        f"'{filename}': node '{node_id}' corruption intensity must be 0.0–1.0"
                    )
            if "mode" in value:
                m = value["mode"]
                if not isinstance(m, str) or m not in _CORRUPTION_MODES:
                    raise StoryValidationError(
                        f"'{filename}': node '{node_id}' corruption mode must be 'consistent' or 'random', got '{m}'"
                    )
            if "resolve_style" in value:
                r = value["resolve_style"]
                if not isinstance(r, str) or r not in _RESOLVE_STYLES:
                    raise StoryValidationError(
                        f"'{filename}': node '{node_id}' corruption resolve_style must be 'decay' or 'cascade', got '{r}'"
                    )
            return value
        raise StoryValidationError(
            f"'{filename}': node '{node_id}' corruption must be a float or dict, got {type(value).__name__}"
        )

    @staticmethod
    def _validate_corruption_spans(text: str, location: str, filename: str) -> None:
        tokens = []
        for m in re.finditer(r"\{corrupt(?::[^}]*)?\}|\{/corrupt\}", text):
            tokens.append(("open" if not m.group().startswith("{/") else "close", m.start(), m.group()))

        depth = 0
        for kind, pos, raw in tokens:
            if kind == "open":
                if depth > 0:
                    raise StoryValidationError(
                        f"'{filename}': {location}: nested {{corrupt}} spans are not allowed"
                    )
                depth += 1
                # Validate params inside the open tag
                inner = raw[len("{corrupt"):-1].lstrip(":")
                if inner:
                    parts = inner.split(":")
                    for part in parts:
                        if part in ("consistent", "random", "decay", "cascade"):
                            continue
                        try:
                            v = float(part)
                            if not (0.0 <= v <= 1.0):
                                raise StoryValidationError(
                                    f"'{filename}': {location}: {{corrupt}} intensity must be 0.0–1.0, got {v}"
                                )
                        except ValueError:
                            raise StoryValidationError(
                                f"'{filename}': {location}: unknown {{corrupt}} param '{part}' — use a float 0.0–1.0, "
                                f"'consistent'/'random', or 'decay'/'cascade'"
                            )
            else:
                if depth == 0:
                    raise StoryValidationError(
                        f"'{filename}': {location}: unmatched {{/corrupt}} tag"
                    )
                depth -= 1

        if depth > 0:
            raise StoryValidationError(
                f"'{filename}': {location}: unclosed {{corrupt}} span"
            )

    @staticmethod
    def _parse_sets(value: object, file_name: str, location: str) -> dict[str, StateValue]:
        if not isinstance(value, dict):
            raise StoryValidationError(f"'{file_name}': {location} must be an object")
        result: dict[str, StateValue] = {}
        for k, v in value.items():
            if not isinstance(k, str):
                raise StoryValidationError(
                    f"'{file_name}': {location} keys must be strings"
                )
            if isinstance(v, bool):
                result[k] = v
            elif isinstance(v, int):
                result[k] = v
            elif isinstance(v, str):
                # At most 9 digits: the engine runs int() on it, and int() refuses more than 4300.
                if (v.startswith("+") or v.startswith("-")) and not (_DELTA_RE.fullmatch(v) and len(v) <= 10):
                    # Quote only the start of a very long value, so the error fits on screen.
                    shown = v if len(v) <= 20 else f"{v[:10]}... ({len(v)} characters)"
                    raise StoryValidationError(
                        f"'{file_name}': {location} delta string '{shown}' must be '+N' or '-N' with at most 9 digits (e.g. '+1', '-3')"
                    )
                result[k] = v
            else:
                raise StoryValidationError(
                    f"'{file_name}': {location} values must be bool, int, or str"
                )
        return result

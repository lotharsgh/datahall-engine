"""Save an edited schedule or catalog without disturbing what people typed in it.

A schedule file is a list (doors:, windows:) and a catalog a set of named sizes (sizes:).
Only the lines of entries that changed are rewritten, so comments and spacing stay, and
git shows just the change. The new text is read back and compared before it is used.
"""
from pathlib import Path

import yaml

LENGTHS = ("width", "height", "offset", "sill")


def written(v):
    """A length as a table shows it: the file's own text; a bare number is metres."""
    return "" if v is None else v if isinstance(v, str) else f"{v:g} m"


def as_written(item):
    """An entry's fields with lengths as text, so 2 (metres) in the file equals "2 m" in the table."""
    return item.model_dump() | {f: written(getattr(item, f)) for f in LENGTHS if hasattr(item, f)}


def entry_key(item):
    """What makes an entry of a list the same one after an edit: its name, or the two places it joins."""
    return item.name or item.between


def _entry(item):
    """One entry as the files write it, on one line."""
    entry = item.model_dump(exclude_defaults=True)
    if "between" in entry:
        entry["between"] = list(item.between)
    return yaml.safe_dump(entry, default_flow_style=True, sort_keys=False, allow_unicode=True, width=float("inf")).strip()


def _end(node):
    """Where an entry's own text ends: a block entry's end mark runs on into the blank lines and comments after it."""
    if isinstance(node, yaml.ScalarNode) or node.flow_style:
        return node.end_mark.index
    parts = [n for pair in node.value for n in pair] if isinstance(node, yaml.MappingNode) else node.value
    return max(_end(n) for n in parts)


def _comments(text, start, end):
    """The comments inside an entry. YAML's own tokens say what is text and what isn't, so a # in quotes is safe."""
    marks = [(t.start_mark.index, t.end_mark.index) for t in yaml.scan(text, Loader=yaml.SafeLoader)]
    found = []
    for (_, a), (b, _) in zip(marks, marks[1:]):
        if start <= a <= b <= end:
            found += [line[line.index("#"):].rstrip() for line in text[a:b].split("\n") if "#" in line]
    return found


def update_entries(text, name, items, model, renamed=None):
    """A file's text with one of its lists brought up to date, and everything else left as it is.

    Entries that didn't change keep their lines to the character. An edited entry is
    rewritten on one line and keeps its comments. A deleted entry's lines go, with a
    comment on them; comments on lines of their own stay. New entries go at the end.

    Args:
        text: The file's text.
        name: The list's name, such as "doors"; or a set of named entries, such as "sizes".
        items: What it should hold: a list of entries, or {name: entry} for named ones.
        model: The entries' class, such as doors.Door.
        renamed: {key now: key in the file} for entries whose key changed (a door given
            another room or name), so they keep their place and their comments.

    Returns:
        The new text.

    Raises:
        ValueError: If the text has no such list, or the result doesn't read back as
            these entries (nothing should be saved then).
    """
    named = isinstance(items, dict)
    text = text.replace("\r\n", "\n")

    def read(source):
        """The list's entries in a text: [(key, entry), ...]."""
        data = yaml.safe_load(source)[name] or {}
        pairs = data.items() if named else ((None, e) for e in data)
        made = [(k, model.model_validate(e)) for k, e in pairs]
        return made if named else [(entry_key(e), e) for _, e in made]

    def line(key, item):
        """One entry's text, after its indentation."""
        return f"{key}: {_entry(item)}" if named else f"- {_entry(item)}"

    root = yaml.compose(text, Loader=yaml.SafeLoader)
    pairs = root.value if isinstance(root, yaml.MappingNode) else []
    title, block = next(((k, v) for k, v in pairs if k.value == name), (None, None))
    if not isinstance(block, yaml.MappingNode if named else yaml.SequenceNode):
        raise ValueError(f"the file has no {name}: list")
    wanted = dict(items) if named else {entry_key(i): i for i in items}
    old = read(text)
    known = {k for k, _ in old}
    # A renamed entry takes over its old line, unless another entry has that key now.
    follows = {was: now for now, was in (renamed or {}).items() if was in known and was not in wanted and now in wanted and now not in known}
    known |= set(follows.values())
    margin = "  "                                    # new lines start where the file's own do
    if not block.flow_style and block.value:
        at = (block.value[-1][0] if named else block.value[-1]).start_mark.index
        margin = text[text.rfind("\n", 0, at) + 1:at].split("-")[0]

    def lines_for(some):
        """Whole lines for these entries."""
        return "".join(f"{margin}{line(k, i)}\n" for k, i in some)

    new = lines_for((k, i) for k, i in wanted.items() if k not in known)
    edits = []                                       # (start, end, new text)
    if block.flow_style:                             # doors: [] or doors: [{..}, {..}]
        empty = "{}" if named else "[]"
        edits.append((block.start_mark.index, block.end_mark.index, "\n" + lines_for(wanted.items()).rstrip("\n") if wanted else empty))
    else:
        nodes = [(k.start_mark.index, v) for k, v in block.value] if named else [(v.start_mark.index, v) for v in block.value]
        for (start, node), (key, was) in zip(nodes, old):
            end, now = _end(node), wanted.get(follows.get(key, key))
            first = text.rfind("\n", 0, start) + 1     # the line it starts on, and the end of its last line
            last = text.find("\n", end) + 1 or len(text)
            if now is None:
                edits.append((first, last, ""))
            elif as_written(now) != as_written(was):
                inside = "".join(f"  {c}\n" for c in _comments(text, start, end))
                indent = text[first:start]            # "  " for a named entry, "  - " for one in a list
                edits.append((first, end, inside + indent + (line(key, now) if named else _entry(now))))
        if new:                                      # after the last entry's line
            stop = text.find("\n", _end(nodes[-1][1])) + 1
            edits.append((stop or len(text), stop or len(text), new if stop else "\n" + new))
        if not wanted:                               # an empty list has to say so
            colon = title.end_mark.index + 1
            edits.append((colon, colon, " {}" if named else " []"))
    for start, end, words in sorted(edits, key=lambda e: e[:2], reverse=True):
        text = text[:start] + words + text[end:]
    try:
        back = {k: as_written(i) for k, i in read(text)}
    except (yaml.YAMLError, KeyError) as e:
        raise ValueError("the updated file can't be read back, so nothing was changed") from e
    if back != {k: as_written(i) for k, i in wanted.items()} or len(wanted) != len(items):
        raise ValueError("the updated file doesn't read back the same, so nothing was changed")
    return text


def new_text(text, *change):
    """A file's text after one change: by a function (function, its arguments ...), or as update_entries() takes it."""
    return change[0](text, *change[1:]) if callable(change[0]) else update_entries(text, *change)


def save_files(changes):
    """Bring several files up to date together: every new text is worked out before any file is written.

    Args:
        changes: [(path, name, items, model, renamed), ...], as update_entries() takes
            them; renamed may be left out. Or [(path, function, its arguments ...), ...].

    Raises:
        ValueError: As update_entries(); no file has been touched then.
    """
    ready = []
    for path, *change in changes:
        was = Path(path).read_bytes().decode("utf-8")
        text = new_text(was, *change)
        ready.append((Path(path), text.replace("\n", "\r\n") if "\r\n" in was else text))
    for path, text in ready:
        path.write_bytes(text.encode("utf-8"))


def saving_allowed(setting, host):
    """Whether this studio may write to the project's files: only when it is asked to, and only on this computer.

    Args:
        setting: The STUDIO_CAN_SAVE secret.
        host: The address in the visitor's browser, such as "localhost:8501".
    """
    return setting is True and (host or "").rsplit(":", 1)[0] in ("localhost", "127.0.0.1")

"""Explicit upstream synchronization of reviewed, data-only repository paths."""

import re
from hashlib import sha1, sha256
from urllib.parse import quote
from xml.etree import ElementTree

from file_learning.records import canonical, parse_object, validate_path
from file_learning.sync_identity import kind_for, review

SOURCE = "learner-config/source.json"
UPSTREAM = "khanhpn308/just-ielts-template"
LEGACY_UPSTREAM = "khanhpn308/just_ielts_learning"
DATA_PATH = re.compile(
    r"(?:knowledge/|curriculum/|indexes/(?!request_router\.json$)|principles/|"
    r"library/private/knowledge/|library/private/staging/(?:normalized|reading_reconstruction)/)"
    r".+\.(?:jsonl?|md|png|jpe?g|webp)"
)
COMMIT = re.compile(r"[a-f0-9]{40}")
DIAGRAM = re.compile(r"knowledge/writing/assets/(WR-AUTH-T1-[0-9]{3})-[a-z0-9]+(?:-[a-z0-9]+)*\.svg")
TASK = re.compile(r"knowledge/writing/tasks/(WR-AUTH-T1-[0-9]{3})\.json")
TRAINING = re.compile(r"knowledge/speaking/audio_training/(SP-AUTH-[0-9]{3})\.mp3")
TTS_MANIFEST = "knowledge/speaking/audio_training/manifest.json"
SVG_NS = "{http://www.w3.org/2000/svg}"
SVG_ELEMENTS = {SVG_NS + name for name in
                "svg title desc defs marker path rect g text ellipse circle line polyline".split()}
SVG_ATTRIBUTES = frozenset(
    "width height viewBox role aria-labelledby id markerWidth markerHeight refX refY orient d fill "
    "font-family font-size text-anchor stroke stroke-width x y rx ry cx cy r marker-end "
    "stroke-dasharray font-weight transform x1 x2 y1 y2 points stroke-linecap stroke-linejoin".split()
)


def permitted(path):
    validate_path(path)
    return any(pattern.fullmatch(path) for pattern in (DATA_PATH, DIAGRAM, TRAINING))


def _validate_diagram(raw):
    """Allow static authored graphics only. No DTDs, CSS, active content or external resources."""
    if len(raw) > 128 * 1024 or b"\0" in raw or b"<!" in raw or b"<?" in raw:
        raise ValueError("UNSAFE_WRITING_DIAGRAM")
    try:
        root = ElementTree.fromstring(raw.decode("utf-8"))
    except (UnicodeError, ElementTree.ParseError):
        raise ValueError("UNSAFE_WRITING_DIAGRAM") from None
    if root.tag != SVG_NS + "svg":
        raise ValueError("UNSAFE_WRITING_DIAGRAM")
    for node in root.iter():
        if node.tag not in SVG_ELEMENTS or not SVG_ATTRIBUTES.issuperset(node.attrib):
            raise ValueError("UNSAFE_WRITING_DIAGRAM")
        for key, value in node.attrib.items():
            if key in ("fill", "stroke") and not re.fullmatch(r"none|#[0-9a-fA-F]{6}", value):
                raise ValueError("UNSAFE_WRITING_DIAGRAM")
            if key == "marker-end" and not re.fullmatch(r"url\(#[a-zA-Z0-9_-]+\)", value):
                raise ValueError("UNSAFE_WRITING_DIAGRAM")


def _review_assets(changed, proposed, read_result):
    """Check affected task–asset pairs and the complete training manifest before publication."""
    affected = {match[1] for path in changed if (match := DIAGRAM.fullmatch(path) or TASK.fullmatch(path))}
    diagrams = {path for path in proposed if (match := DIAGRAM.fullmatch(path)) and match[1] in affected}
    referenced = set()
    for task_id in sorted(affected):
        task_path = f"knowledge/writing/tasks/{task_id}.json"
        if task_path not in proposed:
            continue
        task = parse_object(read_result(task_path), max_bytes=128 * 1024)
        for key in ("map", "diagram", "line_graph", "bar_chart"):
            visual = task.get(key)
            if not isinstance(visual, dict) or "asset_path" not in visual:
                continue
            path = visual["asset_path"]
            if (not isinstance(path, str) or path not in diagrams or DIAGRAM.fullmatch(path)[1] != task_id
                    or task.get("task_id") != task_id or task.get("publication_permission") != "authorized_original"
                    or visual.get("asset_type") != "original_rendered_svg"):
                raise ValueError("WRITING_DIAGRAM_BINDING")
            _validate_diagram(read_result(path))
            referenced.add(path)
    if diagrams != referenced:
        raise ValueError("WRITING_DIAGRAM_BINDING")

    if TTS_MANIFEST not in changed and not any(TRAINING.fullmatch(path) for path in changed):
        return
    audio = {path for path in proposed if TRAINING.fullmatch(path)}
    if not audio and TTS_MANIFEST not in proposed:
        return
    if TTS_MANIFEST not in proposed:
        raise ValueError("INVALID_TTS_MANIFEST")
    manifest = parse_object(read_result(TTS_MANIFEST), max_bytes=128 * 1024)
    if (manifest.get("schema") != "speaking-tts-training-manifest-v1"
            or manifest.get("purpose") != "shadowing_and_timing_only"
            or manifest.get("official_result") is not False or manifest.get("pronunciation_scoring_allowed") is not False
            or not isinstance(manifest.get("assets"), list)):
        raise ValueError("INVALID_TTS_MANIFEST")
    for entry in manifest["assets"]:
        path = entry.get("path") if isinstance(entry, dict) else None
        if (not isinstance(path, str) or path not in audio or TRAINING.fullmatch(path)[1] != entry.get("speaking_set_id")
                or entry.get("asset_role") != "training_only" or entry.get("pronunciation_scoring_allowed") is not False):
            raise ValueError("INVALID_TTS_MANIFEST")
        audio.remove(path)
        body = read_result(path)
        if (len(body) != entry.get("byte_count") or sha256(body).hexdigest() != entry.get("sha256")
                or not (body.startswith(b"ID3") or len(body) > 3 and body[0] == 0xff and body[1] & 0xe0 == 0xe0)):
            raise ValueError("TRAINING_AUDIO_INTEGRITY")
    if audio:
        raise ValueError("INVALID_TTS_MANIFEST")


def plan_changes(old_tree, new_tree):
    changed = {}
    excluded = 0
    for path in sorted(old_tree.keys() | new_tree.keys()):
        validate_path(path)
        old, new = old_tree.get(path), new_tree.get(path)
        if old == new:
            continue
        if not permitted(path):
            excluded += 1
            continue
        if new is not None and new["mode"] != "100644":
            raise ValueError("UPSTREAM_FILE_MODE_DENIED")
        changed[path] = new
    return changed, excluded


def _remote_tree(store, repository, commit):
    raw = store.api_json(f"repos/{repository}/git/trees/{commit}?recursive=1")
    if raw["truncated"] is not False:
        raise ValueError("UPSTREAM_TREE_INCOMPLETE")
    return {entry["path"]: {"mode": entry["mode"], "sha": entry["sha"], "size": entry.get("size")}
            for entry in raw["tree"] if entry["type"] != "tree"}


def sync(store, branch, operation, payload, installation_id, *, upstream=None, template_repository_id=None):
    if branch != "learning-content":
        raise ValueError("CONTENT_BRANCH_REQUIRED")
    if operation not in ("sync_preview", "sync"):
        raise ValueError("UNSUPPORTED_OPERATION")
    expected_upstream = upstream or UPSTREAM
    if getattr(store, "repository", "").lower() == expected_upstream.lower():
        raise ValueError("TEMPLATE_WRITE_DENIED")
    if template_repository_id is not None:
        upstream_meta = store.api_json(f"repos/{expected_upstream}")
        if (upstream_meta.get("id") != template_repository_id
                or upstream_meta.get("private") is not False
                or upstream_meta.get("full_name", "").lower() != expected_upstream.lower()):
            raise ValueError("UPSTREAM_IDENTITY_MISMATCH")
    head = store.ref(branch)["object"]["sha"]
    config = parse_object(store.read(head, SOURCE), max_bytes=4096)
    if config["installation_id"] != installation_id or config["upstream"].lower() != expected_upstream.lower():
        raise ValueError("UPSTREAM_INSTALLATION_SCOPE")
    if (template_repository_id is not None and "template_repository_id" in config
            and config["template_repository_id"] != template_repository_id):
        raise ValueError("UPSTREAM_INSTALLATION_SCOPE")
    old = config["commit"]
    if operation == "sync_preview":
        candidate = store.api_json(f"repos/{expected_upstream}/commits/main")["sha"]
    else:
        candidate = payload["upstream_commit"]
        if payload["content_head"] != head:
            raise ValueError("STALE_CONTENT_HEAD")
    if not (COMMIT.fullmatch(old) and COMMIT.fullmatch(candidate)):
        raise ValueError("INVALID_UPSTREAM_REF")
    if old == candidate:
        return {"status": "UP_TO_DATE", "commit": head, "installed_upstream": old}
    previous = _remote_tree(store, expected_upstream, old)
    proposed = _remote_tree(store, expected_upstream, candidate)
    changed, excluded = plan_changes(previous, proposed)
    report = {"content_head": head, "upstream_commit": candidate,
              "changed": len(changed), "excluded": excluded, "sample_paths": list(changed)[:20]}
    sizes = [item["size"] for item in changed.values() if item]
    if (len(changed) > 500 or any(type(size) is not int or size < 0 for size in sizes)
            or sum(sizes) > 4_000_000):
        raise ValueError("UPSTREAM_BATCH_REVIEW_REQUIRED")
    cache = {}
    def read_new(path):
        if path not in cache:
            blob = changed[path]
            route = f"repos/{expected_upstream}/contents/{quote(path, safe='/')}?ref={candidate}"
            actual = store.api(route, "-H", "Accept: application/vnd.github.raw+json")
            if (len(actual) != blob["size"]
                    or sha1(f"blob {len(actual)}\0".encode() + actual).hexdigest() != blob["sha"]):
                raise ValueError("UPSTREAM_BLOB_INTEGRITY")
            cache[path] = actual
        return cache[path]
    def read_old(path):
        raw = store.read(head, path, optional=True)
        if raw is None and path in previous and kind_for(path):
            raise ValueError("INSTALLED_IDENTITY_SOURCE_MISSING")
        return raw
    report["identity_review"] = review(changed, read_old, read_new)
    _review_assets(changed, proposed, lambda path: read_new(path) if path in changed else store.read(head, path))
    if operation == "sync_preview":
        return {"status": "PREVIEW", **report}
    if report["identity_review"]["review_required"]:
        return {"status": "NOT_SAVED", "code": "KNOWLEDGE_IDENTITY_REVIEW_REQUIRED", **report}
    additions = {path: read_new(path) for path, blob in changed.items() if blob is not None}
    deletions = [path for path, blob in changed.items() if blob is None]
    additions[SOURCE] = canonical({**config, "commit": candidate})
    published = store._publish(branch, head, additions, deletions, "Install reviewed IELTS learning materials")
    try:
        if (store.ref(branch)["object"]["sha"] != published
                or any(store.read(published, path, optional=True) != body for path, body in additions.items())
                or any(store.read(published, path, optional=True) is not None for path in deletions)):
            raise ValueError("PUBLICATION_UNCERTAIN")
    except (ValueError, KeyError, TypeError):
        raise ValueError("PUBLICATION_UNCERTAIN") from None
    return {"status": "SYNCED", "commit": published, **report}

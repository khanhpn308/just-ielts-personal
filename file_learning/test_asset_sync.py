"""Exercise the shipped assets through initialization, preview and an atomic content upgrade."""

import base64
import json
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from file_learning.github_worker import GitHub
from file_learning.install import CONTENT_BRANCH, initialize_fork
from file_learning.records import canonical
from file_learning.storage import ACTIVE, process
from file_learning.sync import SOURCE, TTS_MANIFEST, permitted, plan_changes
from file_learning.test_public_fork import (
    ForkMemoryStore, TEMPLATE_SHA, TEMPLATE_SHA_V2, make_init_request, make_repo_meta, make_request,
)
from file_learning.test_storage import NOW, SESSION

ROOT = Path(__file__).resolve().parents[1]
DIAGRAM = "knowledge/writing/assets/WR-AUTH-T1-003-glass-recycling.svg"
TASK = "knowledge/writing/tasks/WR-AUTH-T1-003.json"
MP3 = "knowledge/speaking/audio_training/SP-AUTH-001.mp3"


def installation(old, new):
    meta = make_repo_meta("alice/personal", 1001, owner_login="alice", owner_id=501)
    store = ForkMemoryStore(meta, template_commits={TEMPLATE_SHA: old, TEMPLATE_SHA_V2: new})
    result = initialize_fork(store, make_init_request(1001)["payload"])
    store.upstream_main = TEMPLATE_SHA_V2
    return store, result["installation_id"]


def request(store, iid, operation, **payload):
    return process(store, make_request(operation, {"installation_id": iid, **payload}), iid, NOW)


def apply_update(store, iid):
    return request(store, iid, "sync", content_head=store.branches[CONTENT_BRANCH],
                   upstream_commit=TEMPLATE_SHA_V2)


class AssetSyncTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.materials = {path.relative_to(ROOT).as_posix(): path.read_bytes()
                         for skill in ("reading", "writing", "speaking", "assessment")
                         for path in (ROOT / "knowledge" / skill).rglob("*") if path.is_file()}
        cls.audio = {p: raw for p, raw in cls.materials.items() if "/audio_training/" in p}
        cls.visual = {p: cls.materials[p] for p in (TASK, DIAGRAM)}

    def test_fresh_and_upgraded_installations_have_identical_materials_with_live_session(self):
        fresh, _ = installation(self.materials, self.materials)
        fresh_head = fresh.branches[CONTENT_BRANCH]
        runtime = "agent-runtime/router.json"
        old = {runtime: b"previous runtime", "knowledge/obsolete.md": b"old"}
        new = self.materials | {runtime: b"new runtime", "rules/new.md": b"policy",
                                ".github/workflows/evil.yml": b"workflow", "progress/manifest.json": b"invalid"}
        store, iid = installation(old, new)
        locked = request(store, iid, "start", session_id=SESSION, base_revision=0, purpose="Writing")
        self.assertEqual(locked["status"], "LOCKED")
        state_head = store.head()
        active = store.read(state_head, ACTIVE)
        content_head = store.branches[CONTENT_BRANCH]
        source = json.loads(store.read(content_head, SOURCE))
        before = dict(store.branches)
        preview = request(store, iid, "sync_preview")
        self.assertEqual(store.branches, before)
        self.assertEqual(preview["status"], "PREVIEW")
        self.assertEqual(preview["changed"], len(self.materials) + 1)
        self.assertEqual(preview["excluded"], 4)
        self.assertFalse(preview["identity_review"]["review_required"])
        result = apply_update(store, iid)
        self.assertEqual(result["status"], "SYNCED")
        installed = result["commit"]
        self.assertEqual(store.branches, before | {CONTENT_BRANCH: installed})
        self.assertEqual(store.read(state_head, ACTIVE), active)
        self.assertEqual(json.loads(store.read(installed, SOURCE)), source | {"commit": TEMPLATE_SHA_V2})
        self.assertEqual(store.read(installed, runtime), old[runtime])
        self.assertEqual(set(store.snapshots[installed]), set(self.materials) | {SOURCE, runtime})
        for path, raw in self.materials.items():
            with self.subTest(path=path):
                self.assertEqual(fresh.read(fresh_head, path), raw)
                self.assertEqual(store.read(installed, path), raw)
        self.assertEqual(request(store, iid, "sync_preview")["status"], "UP_TO_DATE")
        with self.assertRaisesRegex(ValueError, "STALE_CONTENT_HEAD"):
            request(store, iid, "sync", content_head=content_head, upstream_commit=TEMPLATE_SHA_V2)

    def test_asset_scope_and_file_modes(self):
        for path in (MP3, DIAGRAM):
            self.assertTrue(permitted(path))
            with self.assertRaisesRegex(ValueError, "UPSTREAM_FILE_MODE_DENIED"):
                plan_changes({}, {path: {"mode": "120000"}})
        for path in ("knowledge/test.mp3", "knowledge/writing/assets/script.svg",
                     "knowledge/speaking/audio_training/candidate.mp3", "rules/figure.svg",
                     "knowledge/writing/assets/WR-AUTH-T1-123-extra.svg.js"):
            self.assertFalse(permitted(path))

    def test_only_static_task_bound_svg_can_be_installed(self):
        template = b'<svg xmlns="http://www.w3.org/2000/svg">%s</svg>'
        for markup in (b'<script/>', b'<g onclick="x"/>', b'<use href="#x"/>', b'<style/>',
                       b'<rect fill="url(https://example.invalid/x)"/>', b'<foreignObject/>',
                       b'<path marker-end="url(//example.invalid/)"/>', b'<?xml-stylesheet href="x"?>'):
            with self.subTest(markup=markup):
                store, iid = installation({}, self.visual | {DIAGRAM: template % markup})
                before = dict(store.branches)
                for operation in (lambda: request(store, iid, "sync_preview"), lambda: apply_update(store, iid)):
                    with self.assertRaisesRegex(ValueError, "UNSAFE_WRITING_DIAGRAM"):
                        operation()
                self.assertEqual(store.branches, before)
        for missing in (TASK, DIAGRAM):
            store, iid = installation(self.visual, {k: v for k, v in self.visual.items() if k != missing})
            with self.assertRaisesRegex(ValueError, "WRITING_DIAGRAM_BINDING"):
                apply_update(store, iid)

    def test_static_chart_can_be_updated_without_replacing_its_task(self):
        for key, task_id in (("line_graph", "WR-AUTH-T1-006"), ("bar_chart", "WR-AUTH-T1-007")):
            with self.subTest(key=key):
                visual = f"knowledge/writing/assets/{task_id}-example.svg"
                path = f"knowledge/writing/tasks/{task_id}.json"
                task = {"task_id": task_id, "publication_permission": "authorized_original",
                        key: {"asset_path": visual, "asset_type": "original_rendered_svg"}}
                old = {path: canonical(task), visual: b'<svg xmlns="http://www.w3.org/2000/svg"/>'}
                chart = (b'<svg xmlns="http://www.w3.org/2000/svg"><line x1="0" x2="12" y1="2" y2="2"/>'
                         b'<polyline points="1,2 3,4" fill="none" stroke="#224488"/></svg>')
                store, iid = installation(old, old | {visual: chart})
                result = apply_update(store, iid)
                self.assertEqual(result["changed"], 1)
                self.assertEqual(store.read(result["commit"], visual), chart)

    def test_manifest_training_scope_and_binary_integrity(self):
        manifest = json.loads(self.audio[TTS_MANIFEST])
        first, *rest = manifest["assets"]
        for change in ({"pronunciation_scoring_allowed": True}, {"official_result": True},
                       {"assets": [first | {"asset_role": "learner_recording"}, *rest]},
                       {"assets": [first | {"speaking_set_id": "SP-AUTH-002"}, *rest]},
                       {"assets": [first, first, *rest]}, {"assets": rest}):
            with self.subTest(fields=list(change)):
                store, iid = installation(self.audio, self.audio | {TTS_MANIFEST: canonical(manifest | change)})
                with self.assertRaisesRegex(ValueError, "INVALID_TTS_MANIFEST"):
                    apply_update(store, iid)
        store, iid = installation(self.audio, self.audio | {MP3: self.audio[MP3][:-1] + b"!"})
        with self.assertRaisesRegex(ValueError, "TRAINING_AUDIO_INTEGRITY"):
            request(store, iid, "sync_preview")
        store, iid = installation({}, self.audio)
        with patch.object(store, "api", return_value=b"wrong upstream bytes"):
            with self.assertRaisesRegex(ValueError, "UPSTREAM_BLOB_INTEGRITY"):
                apply_update(store, iid)

    def test_readback_failure_is_uncertain_even_when_source_was_published(self):
        store, iid = installation({}, self.audio)
        publish = store._publish

        def incomplete(*args):
            commit = publish(*args)
            del store.snapshots[commit][MP3]
            return commit

        with patch.object(store, "_publish", side_effect=incomplete):
            with self.assertRaisesRegex(ValueError, "PUBLICATION_UNCERTAIN"):
                apply_update(store, iid)

    def test_worker_graphql_encodes_binary_without_transcoding(self):
        worker = Mock(repository="alice/personal")
        worker.ref.return_value = {"node_id": "branch", "object": {"sha": TEMPLATE_SHA}}
        worker.api_json.side_effect = [{}, {"data": {"createCommitOnBranch": {"commit": {"oid": TEMPLATE_SHA_V2}}}}]
        commit = GitHub._publish(worker, CONTENT_BRANCH, TEMPLATE_SHA, self.audio, [], "Install assets")
        self.assertEqual(commit, TEMPLATE_SHA_V2)
        payload = worker.api_json.call_args.kwargs["data"]["variables"]["input"]
        self.assertEqual(payload["expectedHeadOid"], TEMPLATE_SHA)
        additions = payload["fileChanges"]["additions"]
        self.assertEqual({row["path"]: base64.b64decode(row["contents"], validate=True)
                          for row in additions}, self.audio)


if __name__ == "__main__":
    unittest.main()

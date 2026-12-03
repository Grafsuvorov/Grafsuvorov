import unittest
from types import SimpleNamespace

import test_prototype_review as fixtures
from api.services.prototype_review_workflow import build_prototype_review_result, PrototypeReviewWorkflowDependencies


class ReviewProgressTests(unittest.TestCase):
    def run_review(self, selected=None):
        events = []
        files = [{"path": f"dm/{name}.sql", "sql": f"insert into dm.{name} select 1;",
                  "statements": [f"insert into dm.{name} select 1"]} for name in ("a", "b")]
        def execute(**kwargs):
            rows = []
            for i, target in enumerate(kwargs["review_targets"], 1):
                event = {"item_id": target["item_id"], "target_fqn": target["target_fqn"],
                         "path": target["path"], "current": i, "total": len(kwargs["review_targets"])}
                kwargs["progress_callback"]({**event, "stage": "running_file"})
                status = "error" if target["target_fqn"] == "dm.a" else "ok"
                rows.append({**event, "status": status})
                kwargs["progress_callback"]({**event, "stage": "file_done", "status": status})
            return [], rows
        def resolve(**kwargs):
            # The live snapshot already identifies checking before a slow DB check starts.
            self.assertEqual(events[-1]["item_statuses"][f'{kwargs["target_fqn"]}::TABLE']["status"], "checking")
            return {"target_fqn": kwargs["target_fqn"], "warnings": [], "execution": kwargs["execution_row"],
                    "checks": {"duplicate_groups": 0}}
        deps = PrototypeReviewWorkflowDependencies(load_bundle=lambda **kw: {"files": files, "mr": {}},
            get_meta_and_index=lambda: ([], {}), resolve_item=resolve, execute_review=execute,
            gitlab_api_url="", gitlab_project="", gitlab_token="", gitlab_ssl_verify=True,
            analyst_gitlab_project="", dev_database_url="dev")
        payload = SimpleNamespace(mode="ohd", mr_input="1", task_text="", issue_summary="", entity_name="",
            dependent_views=[], linked_issues=[], release_date="", direction="", business_key_changed=None,
            selected_item_ids=selected)
        result = build_prototype_review_result(payload, None, progress_callback=events.append, dependencies=deps)
        return result, events

    def test_all_objects_have_snapshots_and_sql_done_is_not_object_done(self):
        _, events = self.run_review()
        first = events[0]["item_statuses"]
        self.assertEqual([v["status"] for v in first.values()], ["queued", "queued"])
        after_sql = next(e for e in events if e.get("stage") == "file_done" and e.get("target_fqn") == "dm.b")
        self.assertEqual(after_sql["item_statuses"]["dm.b::TABLE"]["status"], "sql_done")
        self.assertEqual(events[-1]["item_statuses"]["dm.a::TABLE"]["status"], "error")
        self.assertEqual(events[-1]["item_statuses"]["dm.b::TABLE"]["status"], "ok")
        # Later progress must not mutate a snapshot a client has already received.
        self.assertEqual(first["dm.a::TABLE"]["status"], "queued")

    def test_selected_retry_tracks_only_selected_objects(self):
        _, events = self.run_review(["dm.b::TABLE"])
        self.assertTrue(all(set(e["item_statuses"]) == {"dm.b::TABLE"} for e in events))
        self.assertEqual(events[-1]["item_statuses"]["dm.b::TABLE"]["status"], "ok")

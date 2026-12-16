import test from "node:test";
import assert from "node:assert/strict";
import { mergeReviewRetry, reviewItemNeedsRetry, reviewResultWithItems } from "../src/utils/prototypeReviewRetry.js";

const build = (item) => ({ ...item, key_attributes_text: (item.key_attributes || []).join(", ") });
const previous = [
  { item_id: "good", sql_fingerprint: "good1", checks: { row_count: 100 }, execution: { status: "ok" }, comment: "Keep this", key_attributes_text: "id" },
  { item_id: "bad", sql_fingerprint: "bad1", execution: { status: "error" }, checks: {}, key_attributes_text: "new_key", filter_text: "active is true" },
];
const fresh = {
  source_manifest: [{ item_id: "good", sql_fingerprint: "good1" }, { item_id: "bad", sql_fingerprint: "bad2" }],
  review_items: [{ item_id: "bad", sql_fingerprint: "bad2", execution: { status: "ok" }, checks: { row_count: 200 }, key_attributes: ["new_key"], warnings: [] }],
  execution: [{ item_id: "bad", status: "ok" }], status: "ok",
};

test("retry preserves successful results and analyst edits, replacing failed execution", () => {
  const merged = mergeReviewRetry(previous, fresh, build);
  assert.deepEqual(merged[0].checks, { row_count: 100 });
  assert.equal(merged[0].comment, "Keep this");
  assert.equal(merged[1].filter_text, "active is true");
  assert.equal(merged[1].checks.row_count, 200);
  assert.equal(merged[1].execution.status, "ok");
  assert.equal(merged[1].last_checked_key_attributes_text, "new_key");
  assert.equal(merged[1].checks_stale, false);
});

test("changed SQL in an unselected object becomes stale without executing it", () => {
  const changed = { ...fresh, source_manifest: [{ item_id: "good", sql_fingerprint: "changed" }, fresh.source_manifest[1]] };
  const merged = mergeReviewRetry(previous, changed, build);
  assert.equal(merged[0].source_stale, true);
  assert.equal(merged[0].checks.row_count, 100);
  assert.equal(reviewItemNeedsRetry(merged[0]), true);
});

test("summary removes old failed execution and keeps successful neighbours", () => {
  const merged = mergeReviewRetry(previous, fresh, build);
  const result = reviewResultWithItems({ execution: [{ item_id: "good", status: "ok" }, { item_id: "bad", status: "error" }] }, fresh, merged, ["bad"]);
  assert.equal(result.status, "ok");
  assert.deepEqual(result.execution, [{ item_id: "good", status: "ok" }, { item_id: "bad", status: "ok" }]);
  assert.equal(result.composition_stale, false);
});

test("new objects in MR require a full review", () => {
  const changed = { ...fresh, source_manifest: [...fresh.source_manifest, { item_id: "new", sql_fingerprint: "new1" }] };
  assert.equal(reviewResultWithItems({}, changed, mergeReviewRetry(previous, changed, build), ["bad"]).composition_stale, true);
});

test("dependent results become stale after upstream rerun without losing their data", () => {
  const merged = mergeReviewRetry(previous, { ...fresh, invalidated_item_ids: ["good"] }, build);
  assert.equal(merged[0].source_stale, true);
  assert.equal(merged[0].checks.row_count, 100);
});

test("key edits made while retry is running remain visible and require rechecking", () => {
  const edited = [previous[0], { ...previous[1], key_attributes_text: "another_key", comment: "Typed during retry" }];
  const merged = mergeReviewRetry(edited, fresh, build);
  assert.equal(merged[1].comment, "Typed during retry");
  assert.equal(merged[1].key_attributes_text, "another_key");
  assert.equal(merged[1].checks_stale, true);
});

test("corrected object ID and name replace the old result without losing form edits", () => {
  const fixed = { ...fresh,
    item_id_aliases: { bad: "corrected" },
    review_items: [{ ...fresh.review_items[0], item_id: "corrected", target_fqn: "dm.corrected", object_type: "TABLE" }],
    source_manifest: [fresh.source_manifest[0], { item_id: "corrected", sql_fingerprint: "bad2" }],
    execution: [{ item_id: "corrected", status: "ok" }],
  };
  const drafts = mergeReviewRetry(previous, fixed, build);
  assert.equal(drafts[1].item_id, "corrected");
  assert.equal(drafts[1].target_fqn, "dm.corrected");
  assert.equal(drafts[1].filter_text, "active is true");
  const result = reviewResultWithItems({ execution: [{ item_id: "good", status: "ok" }, { item_id: "bad", status: "error" }] }, fixed, drafts, ["bad"]);
  assert.equal(result.composition_stale, false);
  assert.equal(result.status, "ok");
  assert.deepEqual(result.execution.map((i) => i.item_id), ["good", "corrected"]);
});

test("failed preparation and validation errors are retryable, duplicates alone are not", () => {
  assert.equal(reviewItemNeedsRetry({ preparation: { status: "error" } }), true);
  assert.equal(reviewItemNeedsRetry({ checks: { duplicate_groups: 2 } }), false);
  assert.equal(reviewItemNeedsRetry({ validation_errors: ["invalid SQL"] }), true);
  assert.equal(reviewItemNeedsRetry(previous[0]), false);
});

test("duplicate counts do not turn a completed retry into an error", () => {
  const item = { item_id: "table", checks: { duplicate_groups: 3 }, warnings: ["Обнаружены дубли по ключу: 3"] };
  const result = reviewResultWithItems({}, { status: "warning", source_manifest: [{ item_id: "table" }] }, [item], ["table"]);
  assert.equal(result.status, "warning");
  assert.equal(reviewItemNeedsRetry(item), false);
});

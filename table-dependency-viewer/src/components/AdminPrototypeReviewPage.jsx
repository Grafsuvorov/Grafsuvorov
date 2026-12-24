import { Link } from "react-router-dom";
import { useEffect, useMemo, useRef, useState } from "react";
import { adminApi } from "../api/admin.js";
import { apiClient } from "../api/client.js";
import { accountApi } from "../api/account.js";
import PrototypeSqlVariantMapping, { variantMappingPayload } from "./PrototypeSqlVariantMapping.jsx";
import { mergeReviewRetry, reviewItemNeedsRetry, reviewResultWithItems } from "../utils/prototypeReviewRetry.js";
import { reviewItemProgress, reviewProgressSummary } from "../utils/prototypeReviewProgress.js";
import BusinessDqPanel from "./BusinessDqPanel.jsx";
import PrototypeSourceLoadPanel from "./PrototypeSourceLoadPanel.jsx";
import PrototypeEntityMove from './PrototypeEntityMove.jsx';
import {entityText,entityMoveError} from '../utils/prototypeEntityMove.js';
import { sourceTaskWarning, combinedTaskLabel, taskCreationBlockReason, lookupPrototypeParentIssue } from "../utils/prototypeSourceBatch.js";

const DEFAULT_FORM = {
  summary: "",
  git_reference: "",
  script_runtime: "",
  release_date: "",
  direction: "",
  parent_issue: "",
  diff_comment: "",
};

function sleep(ms) {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

function splitItems(value) {
  return String(value || "")
    .split(/[\n,;]+/)
    .map((item) => item.trim())
    .filter(Boolean);
}

function joinItems(value) {
  return Array.isArray(value) ? value.join(", ") : String(value || "");
}

function formatDuration(value) {
  const numeric = Number(value || 0);
  if (!Number.isFinite(numeric)) return "—";
  if (numeric >= 60) return `${(numeric / 60).toFixed(numeric >= 600 ? 1 : 2)} мин`;
  return `${numeric.toFixed(3)} сек`;
}

function formatCount(value) {
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) return value ?? "—";
  return new Intl.NumberFormat("ru-RU").format(numeric);
}

function formatStatus(status) {
  if (status === "ok") return "OK";
  if (status === "warning") return "WARNING";
  return "ERROR";
}

function formatIssueStatus(issue) {
  if (issue?.status === "created") {
    return issue?.link ? <a href={issue.link} target="_blank" rel="noreferrer">{issue.issue_id}</a> : issue.issue_id;
  }
  if (issue?.status === "not_configured") return "YTrack не настроен";
  return issue?.status || "skipped";
}

function getIssueLink(issue) {
  if (!issue || issue.status !== "created") return "";
  return String(issue.link || issue.url || "").trim();
}

function compactList(value, fallback = "—") {
  const items = splitItems(value);
  return items.length ? items.join(", ") : fallback;
}

function buildTaskText(form, linkedIssues) {
  const lines = [];
  const pushLine = (label, value) => {
    const text = String(value || "").trim();
    if (text) lines.push(`${label}: ${text}`);
  };

  if (String(form.summary || "").trim()) {
    lines.push(String(form.summary).trim(), "");
  }
  pushLine("Ссылка на гит", form.git_reference);
  pushLine("Дата релиза", form.release_date);
  pushLine("Время работы скрипта", form.script_runtime);
  if (splitItems(linkedIssues).length) {
    lines.push(`Связанные тикеты: ${splitItems(linkedIssues).join(", ")}`);
  }
  return lines.join("\n");
}

function buildDraftItem(item) {
  const keyAttributesText = joinItems(item.key_attributes || []);
  const entityNames = Array.isArray(item.entity_names) ? item.entity_names.map(entityText) : splitItems(item.entity_name).map(entityText);
  const entitiesText = entityText(entityNames.length ? entityNames.join(", ") : (item.entity_name || ""));
  return {
    ...item,
    entity_name: entitiesText,
    entity_names: entityNames,
    entity_names_label: entitiesText,
    original_entity_names: item.original_entity_names || entityNames,
    key_attributes_text: keyAttributesText,
    scd_type: item.scd_type || "scd1",
    version_key_text: joinItems(item.version_key || []),
    filter_text: item.filter || (Array.isArray(item.filters) ? item.filters[0] : "") || "",
    null_conditions_text: joinItems(item.null_conditions || []),
    clickhouse_keys_text: joinItems(item.clickhouse_keys || []),
    stand_dev: item.stand_dev !== false,
    stand_prod: item.stand_prod !== false,
    copy_to_clickhouse: Boolean(item.copy_to_clickhouse),
    checks: item.checks || { row_count: null, duplicate_groups: null },
    rechecking: false,
    last_checked_key_attributes_text: keyAttributesText,
    checks_stale: false,
    dependent_views_text: joinItems(item.impact?.tables?.map((row) => row.fqn) || []),
    comment: item.comment || "",
    manual_script_name: item.manual_script_name || "",
    manual_scripts: Array.isArray(item.manual_scripts) ? item.manual_scripts : [],
  };
}

export default function AdminPrototypeReviewPage() {
  const [reviewMode, setReviewMode] = useState("khd");
  const isOhd = reviewMode === "ohd";
  const [mrInput, setMrInput] = useState("");
  const [form, setForm] = useState(DEFAULT_FORM);
  const [linkedIssues, setLinkedIssues] = useState("");
  const [loading, setLoading] = useState(false);
  const [creatingIssue, setCreatingIssue] = useState(false);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);
  const [currentUser, setCurrentUser] = useState(null);
  const [reviewItemsDraft, setReviewItemsDraft] = useState([]);
  const reviewItemsRef = useRef(reviewItemsDraft);
  reviewItemsRef.current = reviewItemsDraft;
  const [runProgress, setRunProgress] = useState(null);
  const [runNotice, setRunNotice] = useState(null);
  useEffect(() => {
    if (!runNotice || runNotice.running) return;
    const timer = window.setTimeout(() => setRunNotice(null), 10000);
    return () => window.clearTimeout(timer);
  }, [runNotice]);
  const progressSummary = reviewProgressSummary(runProgress);
  const [parentLoading, setParentLoading] = useState(false);
  const [releaseSlots, setReleaseSlots] = useState([]);
  const [releaseSlotsLoading, setReleaseSlotsLoading] = useState(false);
  const [releaseSlotsError, setReleaseSlotsError] = useState("");
  const [selectedReleaseSlot, setSelectedReleaseSlot] = useState("");
  const sourcePanelRef = useRef(null);
  const [sourceBatch, setSourceBatch] = useState({ loads: [], valid: true, selected: 0 });
  const [mappingGroups, setMappingGroups] = useState([]);
  const [mappingChoices, setMappingChoices] = useState({});
  useEffect(() => { setMappingGroups([]); setMappingChoices({}); setResult(null); setReviewItemsDraft([]); setRunProgress(null); setRunNotice(null); }, [mrInput]);

  useEffect(() => {
    accountApi.me().then(setCurrentUser).catch(() => {});
  }, []);

  useEffect(() => {
    const mrValue = String(mrInput || "").trim();
    if (!mrValue) return;
    setForm((prev) => {
      if (String(prev.git_reference || "").trim()) return prev;
      return { ...prev, git_reference: mrValue };
    });
  }, [mrInput]);

  useEffect(() => {
    const releaseDate = String(result?.task_context?.release_date || "").trim();
    if (!releaseDate) return;
    setForm((prev) => (String(prev.release_date || "").trim() ? prev : { ...prev, release_date: releaseDate }));
  }, [result?.task_context?.release_date]);

  useEffect(() => {
    const releaseDate = String(form.release_date || "").trim();
    let cancelled = false;
    setSelectedReleaseSlot("");
    setReleaseSlotsError("");
    if (!releaseDate || isOhd) {
      setReleaseSlots([]);
      setReleaseSlotsLoading(false);
      return () => { cancelled = true; };
    }
    setReleaseSlotsLoading(true);
    adminApi.prototypeReviewReleaseSlots(releaseDate)
      .then((payload) => {
        if (!cancelled) setReleaseSlots(Array.isArray(payload?.items) ? payload.items : []);
      })
      .catch((err) => {
        if (!cancelled) {
          setReleaseSlots([]);
          setReleaseSlotsError(err?.message || "Не удалось загрузить Release Slot");
        }
      })
      .finally(() => {
        if (!cancelled) setReleaseSlotsLoading(false);
      });
    return () => { cancelled = true; };
  }, [form.release_date, isOhd]);

  const normalizedTaskText = useMemo(
    () => buildTaskText(form, linkedIssues),
    [form, linkedIssues],
  );

  const totalExecutionSec = useMemo(
    () => (Array.isArray(result?.execution) ? result.execution.reduce((acc, item) => acc + Number(item?.duration_sec || 0), 0) : 0),
    [result],
  );

  const hasDashboardDirection = Boolean(String(form.direction || "").trim());
  const retryItemIds = reviewItemsDraft.filter(reviewItemNeedsRetry).filter((item) => !item.is_clickhouse_view).map((item) => item.item_id);

  const unresolvedItemsCount = useMemo(
    () => reviewItemsDraft.filter((item) => (
      (!String(item.entity_name || "").trim())
      || Boolean(entityMoveError(item))
      || (
        String(item.object_type || "TABLE").toUpperCase() === "TABLE"
        && (
          !splitItems(item.key_attributes_text).length
          || (String(item.scd_type || "scd1").toLowerCase() === "scd2" && !splitItems(item.version_key_text).length)
        )
      )
    )).length,
    [reviewItemsDraft],
  );

  const creationBlockReason = taskCreationBlockReason({ mrInput, result, sources: sourceBatch,
    items: reviewItemsDraft, hasDirection: hasDashboardDirection, unresolvedItemsCount });

  const progressText = useMemo(() => {
    if (!runProgress) return "";
    if (runProgress.status === "completed") return "Проверка завершена";
    const summary = reviewProgressSummary(runProgress);
    const current = summary.total ? summary.done : Number(runProgress.current || 0);
    const total = summary.total || Number(runProgress.total || 0);
    const remaining = total > 0 ? Math.max(total - current, 0) : null;
    const stage = runProgress?.last_event?.stage;
    const stageLabel = stage === "checking_object" ? "Проверяем объект, строки и дубли"
        : stage === "object_done" ? "Объект проверен"
        : stage === "running_file"
        ? "Проверяем SQL-файл в DEV"
        : stage === "file_done"
          ? "SQL выполнен, проверка объектов продолжается"
          : runProgress.status === "queued" ? "Подготавливаем review" : "Выполняем проверку";
    const parts = [stageLabel];
    if (total > 0) {
      parts.push(`Проверено: ${current}/${total}`);
      parts.push(`Осталось: ${remaining}`);
    }
    if (runProgress.current_target) {
      parts.push(`Текущий объект: ${runProgress.current_target}`);
    }
    return parts.join(" · ");
  }, [runProgress]);

  const handleParentIssueLookup = async () => {
    const issueId = String(form.parent_issue || "").trim().toUpperCase();
    if (!issueId || parentLoading) return;
    setParentLoading(true);
    setError(null);
    try {
      const payload = await lookupPrototypeParentIssue(adminApi, issueId, reviewMode);
      setForm((prev) => ({ ...prev, parent_issue: payload?.issue_id || issueId, direction: payload?.direction || prev.direction }));
    } catch (err) {
      setError(err?.message || "Не удалось загрузить родительскую задачу");
    } finally {
      setParentLoading(false);
    }
  };

  const handleManualScriptFiles = async (itemId, selectedFiles) => {
    const files = Array.from(selectedFiles || []);
    if (!files.length) return;
    const oversizedFiles = files.filter((file) => file.size > 2 * 1024 * 1024);
    const acceptedFiles = files.filter((file) => file.size <= 2 * 1024 * 1024);
    if (oversizedFiles.length) {
      setError(`Не добавлены файлы больше 2 МБ: ${oversizedFiles.map((file) => file.name).join(", ")}`);
    } else {
      setError(null);
    }
    const scriptsToAdd = await Promise.all(acceptedFiles.map(async (file) => ({
      filename: file.name,
      content: await file.text(),
      mime_type: file.type || "text/plain",
    })));
    if (!scriptsToAdd.length) return;
    setReviewItemsDraft((prev) => prev.map((item) => {
      if (item.item_id !== itemId) return item;
      return {
        ...item,
        manual_scripts: [...(item.manual_scripts || []), ...scriptsToAdd],
        manual_script_name: item.manual_script_name || scriptsToAdd[0].filename,
      };
    }));
  };

  const handleRemoveManualScript = (itemId, scriptIndex) => {
    setReviewItemsDraft((prev) => prev.map((item) => (
      item.item_id !== itemId
        ? item
        : { ...item, manual_scripts: (item.manual_scripts || []).filter((_, index) => index !== scriptIndex) }
    )));
  };

  const handleFieldChange = (field, value) => {
    setForm((prev) => ({ ...prev, [field]: value }));
  };

  const handleReleaseSlotChange = (issueId) => {
    const nextIssueId = String(issueId || "").trim();
    const previousIssueId = String(selectedReleaseSlot || "").trim().toUpperCase();
    setSelectedReleaseSlot(nextIssueId);
    setLinkedIssues((previous) => {
      const values = splitItems(previous).filter((value) => String(value).toUpperCase() !== previousIssueId);
      if (nextIssueId && !values.some((value) => String(value).toUpperCase() === nextIssueId.toUpperCase())) {
        values.push(nextIssueId);
      }
      return values.join(", ");
    });
  };

  const handleReviewItemChange = (itemId, field, value) => {
    setReviewItemsDraft((prev) => prev.map((item) => {
      if (item.item_id !== itemId) return item;
      if (field === "entity_name") {
        const normalized=entityText(value);
        return { ...item, entity_name: normalized, entity_names: splitItems(normalized), entity_names_label: normalized };
      }
      if (field === "key_attributes_text") {
        const nextValue = String(value || "");
        return {
          ...item,
          [field]: nextValue,
          checks_stale: joinItems(splitItems(nextValue)) !== joinItems(splitItems(item.last_checked_key_attributes_text || "")),
        };
      }
      return { ...item, [field]: value };
    }));
  };

  const handleReviewItemToggle = (itemId, field, checked) => {
    setReviewItemsDraft((prev) => prev.map((item) => (
      item.item_id !== itemId
        ? item
        : {
            ...item,
            [field]: checked,
            ...(field === "copy_to_clickhouse" && !checked ? { clickhouse_keys_text: "" } : {}),
          }
    )));
  };

  const handleRun = async (selection = null) => {
    const selectedIds = Array.isArray(selection) ? selection : null;
    const trimmedMr = String(mrInput || "").trim();
    if (!trimmedMr || loading || creatingIssue) return;
    setLoading(true);
    setError(null);
    setRunNotice({ running: true, tone: "pending", message: selectedIds
      ? `Повторное review началось · объектов: ${selectedIds.length}` : "Prototype Review началось" });
    setRunProgress({ status: "queued", current: 0, total: 0, current_target: null, current_file: null,
      item_statuses: Object.fromEntries(reviewItemsDraft.filter(item => !selectedIds || selectedIds.includes(item.item_id))
        .map(item => [item.item_id, { status: "queued", target_fqn: item.target_fqn }])) });
    try {
      const sqlMappings = mappingGroups.length ? variantMappingPayload(mappingGroups, mappingChoices) : null;
      for (const mapping of sqlMappings || []) {
        for (const variant of mapping.variants || []) {
          const draft = reviewItemsDraft.find((item) => item.sql_variant_mode === "separate"
            && String(item.entity_name || "").toLowerCase() === variant.entity_name.toLowerCase()
            && variant.paths.every((path) => (item.paths || []).includes(path)));
          if (draft) variant.key_attributes = splitItems(draft.key_attributes_text);
        }
      }
      if (sqlMappings?.some((m) => m.mode === "shared" && !m.entity_name.trim())) throw new Error("Укажите сущности общего алгоритма");
      const startPayload = await adminApi.prototypeReviewRunStart({
        mode: reviewMode,
        selected_item_ids: selectedIds,
        item_overrides: selectedIds ? reviewItemsDraft.filter((item) => selectedIds.includes(item.item_id)).map((item) => ({
          item_id: item.item_id, entity_name: item.entity_name, key_attributes: splitItems(item.key_attributes_text),
          target_fqn: item.target_fqn, object_type: item.object_type, paths: item.paths || [item.path],
          sql_variant_mode: item.sql_variant_mode || null,
        })) : null,
        sql_variant_mappings: sqlMappings,
        mr_input: trimmedMr,
        task_text: normalizedTaskText,
        issue_summary: form.summary.trim(),
        linked_issues: splitItems(linkedIssues),
        release_date: String(form.release_date || "").trim() || null,
        direction: String(form.direction || "").trim(),
        parent_issue: String(form.parent_issue || "").trim() || null,
        diff_comment: String(form.diff_comment || "").trim() || null,
        create_issue: false,
      });
      const jobId = String(startPayload?.job_id || "").trim();
      if (!jobId) throw new Error("Backend не вернул job_id для prototype review");

      let statusPayload = null;
      for (;;) {
        statusPayload = await adminApi.prototypeReviewRunStatus(jobId);
        setRunProgress(previous => ({ ...statusPayload,
          item_statuses: statusPayload?.item_statuses || previous?.item_statuses || {} }));
        if (statusPayload?.status === "completed") break;
        if (statusPayload?.status === "error") {
          throw new Error(statusPayload?.error || "Prototype review завершился с ошибкой");
        }
        await sleep(1000);
      }

      const payload = statusPayload?.result || null;
      if (payload?.mapping_required) {
        setResult(payload);
        setReviewItemsDraft([]);
        setMappingGroups(payload.mapping_groups || []);
        setRunProgress(null);
        setRunNotice({ tone: "warning", message: "Перед проверкой сопоставьте SQL-алгоритмы сущностям" });
        return;
      }
      if (selectedIds) {
        const drafts = mergeReviewRetry(reviewItemsRef.current, payload, buildDraftItem);
        setReviewItemsDraft(drafts);
        setResult(reviewResultWithItems(result, payload, drafts, selectedIds));
      } else {
        setResult(payload);
        setReviewItemsDraft((payload?.review_items || []).map(buildDraftItem));
      }
      const checked = payload?.review_items || [];
      const withIssues = checked.filter(item => reviewItemNeedsRetry(item) || item.requires_user_input || item.warnings?.length).length;
      setRunNotice({ tone: withIssues || payload?.status === "error" ? "warning" : "success",
        message: `Review завершено · объектов: ${checked.length}${withIssues ? ` · с замечаниями: ${withIssues}` : ""}` });
      const totalSec = Array.isArray(payload?.execution)
        ? payload.execution.reduce((acc, item) => acc + Number(item?.duration_sec || 0), 0)
        : 0;
      setForm((prev) => ({
        ...prev,
        git_reference: prev.git_reference || trimmedMr,
        script_runtime: totalSec >= 60 ? `${(totalSec / 60).toFixed(2)} мин` : totalSec > 0 ? `${totalSec.toFixed(3)} сек` : prev.script_runtime,
      }));
      if (!String(linkedIssues || "").trim() && Array.isArray(payload?.task_context?.linked_issues)) {
        setLinkedIssues(payload.task_context.linked_issues.join(", "));
      }
    } catch (err) {
      setError(err?.message || "Не удалось выполнить prototype review");
      setReviewItemsDraft(previous => previous.map(item => !selectedIds || selectedIds.includes(item.item_id)
        ? { ...item, source_stale: true } : item));
      setRunProgress(previous => ({ ...previous, local_error: true }));
      setRunNotice({ tone: "error", message: err?.message || "Не удалось выполнить Prototype Review" });
    } finally {
      setLoading(false);
    }
  };

  const handleRecheckTable = async (itemId) => {
    const current = reviewItemsDraft.find((item) => item.item_id === itemId);
    if (!current || current.rechecking) return;
    const keyAttributes = splitItems(current.key_attributes_text);
    if (!keyAttributes.length) {
      setError("Сначала укажите ключевые поля для проверки дублей");
      return;
    }
    setError(null);
    setReviewItemsDraft((prev) => prev.map((item) => (
      item.item_id !== itemId ? item : { ...item, rechecking: true, recheck_error: null }
    )));
    try {
      const payload = await adminApi.prototypeReviewCheckTable({
        mode: reviewMode,
        mr_input: String(mrInput || "").trim(),
        item_id: current.item_id,
        target_fqn: current.target_fqn,
        entity_name: String(current.entity_name || "").trim(),
        key_attributes: keyAttributes,
      });
      setReviewItemsDraft((prev) => prev.map((item) => (
        item.item_id !== itemId
          ? item
          : (() => {
              const checks = payload?.checks || item.checks || { row_count: null, duplicate_groups: null };
              const warnings = (item.warnings || []).filter((warning) => (
                !String(warning).startsWith("Обнаружены дубли по ключу:")
                && !String(warning).startsWith("Не удалось посчитать строки/дубли в DEV:")
              ));
              if (Number(checks.duplicate_groups || 0) > 0) {
                warnings.push(`Обнаружены дубли по ключу: ${checks.duplicate_groups}`);
              }
              return {
                ...item,
                checks,
                warnings,
                checks_stale: false,
                last_checked_key_attributes_text: joinItems(keyAttributes),
                rechecking: false,
                recheck_error: null,
              };
            })()
      )));
    } catch (err) {
      setError(err?.message || "Не удалось перепроверить таблицу");
      setReviewItemsDraft((prev) => prev.map((item) => (
        item.item_id !== itemId ? item : { ...item, rechecking: false, recheck_error: err?.message || "Не удалось перепроверить таблицу" }
      )));
    }
  };

  const handleCreateIssue = async () => {
    if (sourcePanelRef.current && typeof sourcePanelRef.current.getSelection !== "function") {
      setError("Обновите src/components/PrototypeSourceLoadPanel.jsx вместе со страницей Prototype Review и пересоберите frontend");
      return;
    }
    const selectedSources = sourcePanelRef.current?.getSelection() || sourceBatch;
    const trimmedMr = String(mrInput || "").trim();
    const reviewItems = trimmedMr ? reviewItemsRef.current : [];
    const combined = Boolean(trimmedMr && selectedSources.selected > 0);
    if (creatingIssue || loading) return;
    const reason = taskCreationBlockReason({ mrInput: trimmedMr, result, sources: selectedSources,
      items: reviewItems, hasDirection: hasDashboardDirection, unresolvedItemsCount });
    if (reason) { setError(reason); return; }
    setCreatingIssue(true);
    setError(null);
    try {
      // Use the stable transport directly: manual deployments may retain an
      // older adminApi module without the combined-issue convenience method.
      const endpoint = combined ? "/api/admin/prototype-review/create-combined-issue" : "/api/admin/prototype-review/create-issue";
      const payload = await apiClient.post(endpoint, {
        mode: reviewMode,
        mr_input: trimmedMr,
        task_text: normalizedTaskText,
        issue_summary: form.summary.trim(),
        linked_issues: splitItems(linkedIssues),
        release_date: String(form.release_date || "").trim() || null,
        direction: String(form.direction || "").trim(),
        parent_issue: String(form.parent_issue || "").trim() || null,
        diff_comment: String(form.diff_comment || "").trim() || null,
        source_loads: selectedSources.loads,
        expected_source_load_count: selectedSources.loads.length,
        review_items: reviewItems.map((item) => ({
          item_id: item.item_id,
          sql_variant_mode: item.sql_variant_mode || null,
          sql_fingerprint: item.sql_fingerprint || null,
          variant_key: item.variant_key || null,
          path: item.path,
          paths: item.paths || [],
          target_fqn: item.target_fqn,
          table_id: item.table_id ?? null,
          entity_name: String(item.entity_name || "").trim(),
          move_from_entity: item.move_from_entity || null,
          move_to_entity: item.move_to_entity || null,
          key_attributes: splitItems(item.key_attributes_text),
          scd_type: String(item.scd_type || "scd1").toLowerCase(),
          version_key: splitItems(item.version_key_text),
          filter: String(item.filter_text || "").trim() || null,
          null_conditions: splitItems(item.null_conditions_text),
          clickhouse_keys: splitItems(item.clickhouse_keys_text),
          dependent_views: splitItems(item.dependent_views_text),
          is_new: item.is_new,
          object_type: item.object_type,
          duration_sec: item.duration_sec,
          row_count: item.checks?.row_count ?? null,
          duplicate_groups: item.checks?.duplicate_groups ?? null,
          dependencies: item.dependencies || [],
          impact_tables: item.impact?.tables || [],
          yaml_content: "",
          stand_dev: Boolean(item.stand_dev),
          stand_prod: Boolean(item.stand_prod),
          copy_to_clickhouse: !isOhd && Boolean(item.copy_to_clickhouse),
          comment: String(item.comment || "").trim() || null,
          manual_script_name: String(item.manual_script_name || "").trim() || null,
          manual_scripts: item.manual_scripts || [],
        })),
      });
      setResult((prev) => (
        prev
          ? {
              ...prev,
              issue: payload?.issue || null,
              task_contents: payload?.task_contents || null,
              source_task_warning: sourceTaskWarning(payload, selectedSources.loads),
              meta_branch: payload?.meta_branch || null,
              meta_files: payload?.meta_files || [],
              meta_error: payload?.meta_error || null,
              meta_mr: payload?.meta_mr || null,
              meta_mr_error: payload?.meta_mr_error || null,
              dbt_registry: payload?.dbt_registry || null,
              dbt_registry_error: payload?.dbt_registry_error || null,
              issue_links: payload?.issue_links || null,
              parent_link: payload?.parent_link || null,
              attachments: payload?.attachments || [],
              attachment_error: payload?.attachment_error || null,
            }
          : prev
      ));
      return payload;
    } catch (err) {
      setError(combined && [404, 405].includes(err?.status)
        ? "API не поддерживает общую задачу. Обновите API вместе с интерфейсом: задача не создана."
        : err?.message || "Не удалось создать задачу");
    } finally {
      setCreatingIssue(false);
    }
  };

  return (
    <div className="container cc-page slow-page prototype-review-page">
      {runNotice && <aside className={`prototype-run-notice ${runNotice.tone}`} role="status" aria-live="polite" aria-atomic="true">
        <button type="button" className="prototype-run-notice-close" aria-label="Скрыть уведомление о review" onClick={() => setRunNotice(null)}>×</button>
        <strong>{runNotice.message}</strong>
        {runNotice.running && <><span>{progressSummary.total ? `Проверено объектов: ${progressSummary.done} / ${progressSummary.total}` : "Подготавливаем объекты diff…"}</span>
          {progressSummary.active && <span className="mono">{progressSummary.active}</span>}</>}
      </aside>}
      <section className="cc-header-zone">
        <h1>Prototype Review</h1>
        <div className="cc-subtitle">
          Укажите ссылку на diff, запустите проверку и заполните только то, что не определилось автоматически.
        </div>
      </section>

      <section aria-label="Режим Prototype Review" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 16, marginBottom: 20 }}>
        {[
          { value: "khd", title: "КХД", description: "ETL metadata, dbt и инженерный MR" },
          { value: "ohd", title: "ОХД · dbt", description: "Объекты, SQL, registry и DQ · dbt MR в main" },
        ].map((mode) => <button key={mode.value} type="button" aria-pressed={reviewMode === mode.value}
          className="cc-surface" disabled={loading || creatingIssue || parentLoading || sourceBatch.busy}
          style={{ margin: 0, textAlign: "left", cursor: "pointer", borderColor: reviewMode === mode.value ? "var(--accent, #4f7cff)" : undefined }}
          onClick={() => {
            if (reviewMode === mode.value) return;
            setReviewMode(mode.value); setMrInput(""); setForm(DEFAULT_FORM); setLinkedIssues("");
            setResult(null); setReviewItemsDraft([]); setMappingGroups([]); setMappingChoices({});
            setSourceBatch({ loads: [], valid: true, selected: 0 }); setRunProgress(null); setError(null);
          }}>
          <div className="section-title">{mode.title}</div><div className="muted">{mode.description}</div>
        </button>)}
      </section>

      <section className="cc-surface">
        <div className="prototype-top-grid">
          <div className="prototype-step-field" style={{ margin: 0 }}>
            <span className="slow-select-label">Ссылка на diff</span>
            <input
              className="slow-entity-select"
              value={mrInput}
              disabled={loading || creatingIssue}
              onChange={(event) => setMrInput(event.target.value)}
              placeholder="https://gitlab.../-/merge_requests/123/diffs"
            />
          </div>
          <div className="prototype-step-field" style={{ margin: 0 }}>
            <span className="slow-select-label">Инициатор</span>
            <div className="muted" style={{ marginTop: 10 }}>
              <span className="mono">{currentUser?.username || currentUser?.email || "текущий пользователь"}</span>
            </div>
          </div>
        </div>

        <div className="prototype-import-actions">
          <div className="muted">После запуска появятся все целевые объекты из diff и результаты их проверки.</div>
          <button className="btn btn-primary" onClick={handleRun} disabled={loading || !mrInput.trim()}>
            {loading ? "Идет review..." : "Запустить review"}
          </button>
        </div>

        {loading || runProgress ? (
          <div className="card" style={{ marginTop: 14 }}>
            <div className="section-title">{progressText || "Подготовка проверки..."}</div>
            <div className="muted">Объект: <span className="mono">{runProgress?.current_target || "определяется"}</span></div>
            <div className="muted">Файл: <span className="mono">{runProgress?.current_file || "подготавливается"}</span></div>
            {loading && !reviewItemsDraft.length && Object.entries(runProgress?.item_statuses || {}).map(([id, state]) => {
              const status = reviewItemProgress({ item_id: id }, runProgress, true);
              return <div key={id} className={`prototype-object-progress ${status.tone}`}><span className="mono">{state.target_fqn}</span><strong>{status.label}</strong></div>;
            })}
            <div style={{ height: 8, borderRadius: 999, overflow: "hidden", background: "var(--surface-muted, rgba(128,128,128,.18))", marginTop: 12 }}>
              <div style={{ height: "100%", width: `${runProgress?.total ? Math.max(6, Math.min(100, ((progressSummary.total ? progressSummary.done : Number(runProgress.current || 0)) / (progressSummary.total || Number(runProgress.total))) * 100)) : 12}%`, background: "var(--accent, #4f7cff)", transition: "width .3s ease" }} />
            </div>
          </div>
        ) : null}
      </section>

      {!isOhd && <BusinessDqPanel />}

      <p className="muted">Нужно поменять только ключ? <Link to="/key-changes">Изменить ключ без SQL diff</Link></p>
      <PrototypeSourceLoadPanel ref={sourcePanelRef} key={reviewMode} mode={reviewMode} onSourceLoadsChange={setSourceBatch}
        hasDiff={Boolean(mrInput.trim())} disabled={loading || creatingIssue}
        onTaskDefaults={(name, value) => setForm((prev) => ({ ...prev, [name]: value }))}
        combinedAction={{ diffTargets: reviewItemsDraft.map((item) => item.target_fqn),
          reviewReady: Boolean(result && !result.mapping_required), createdIssue: result?.issue?.issue_id,
          canCreate: !creationBlockReason, blockReason: creationBlockReason, error,
          creating: creatingIssue, onCreate: handleCreateIssue }} />

      {error ? <div className="page-error">{error}</div> : null}

      {mappingGroups.length > 0 && <PrototypeSqlVariantMapping groups={mappingGroups} choices={mappingChoices} disabled={loading} onChange={(value) => { setMappingChoices(value); setResult(null); setReviewItemsDraft([]); }} />}

      {result && !result.mapping_required ? (
        <>
          <section className="cc-surface">
            <div className="section-title">Повторная проверка</div>
            <p className="muted">Исправьте SQL в исходном MR, затем перезапустите нужный объект. Приложение загрузит свежую версию SQL и сохранит успешные результаты остальных объектов.</p>
            {reviewItemsDraft.some((i) => i.source_stale) && <p className="muted">{isOhd ? "У отмеченных объектов изменился SQL." : "У отмеченных объектов изменился SQL или данные зависимостей."} Их результаты сохранены, но перед созданием задачи нужна повторная проверка.</p>}
            <button type="button" className="btn btn-primary" disabled={loading || creatingIssue || !retryItemIds.length}
              onClick={() => handleRun(retryItemIds)}>Перезапустить объекты с ошибками{retryItemIds.length ? ` (${retryItemIds.length})` : ""}</button>
            {result.composition_stale && <p className="page-error">Состав объектов MR изменился. Нужен полный запуск review.</p>}
          </section>
          <section className="slow-summary">
            <div className={`slow-summary-card ${result.status === "ok" ? "success" : result.status === "warning" ? "warn" : "danger"}`}>
              <div className="label">Статус</div>
              <div className="value">{formatStatus(result.status)}</div>
              <div className="hint">{result.status_reason || "—"}</div>
            </div>
            <div className="slow-summary-card">
              <div className="label">Объекты diff</div>
              <div className="value">{reviewItemsDraft.length}</div>
              <div className="hint">
                {unresolvedItemsCount > 0 ? `Нужно заполнить: ${unresolvedItemsCount}` : "Все обязательные поля заполнены"}
              </div>
            </div>
            <div className="slow-summary-card">
              <div className="label">YTrack</div>
              <div className="value">{formatIssueStatus(result.issue)}</div>
              {result?.issue?.issue_id ? <div className="hint">Номер задачи: {result.issue.issue_id}</div> : null}
            </div>
          </section>

          <section className="cc-surface" id="prototype-task-parameters">
            <div className="section-title">Общие параметры задачи</div>
            <div className="prototype-step-grid">
              <div className="prototype-step-field" style={{ margin: 0 }}>
                <span className="slow-select-label">Название задачи</span>
                <input
                  className="slow-entity-select"
                  value={form.summary}
                  onChange={(event) => handleFieldChange("summary", event.target.value)}
                  placeholder="Настроить обновление витрины ..."
                />
              </div>
            <div className="prototype-step-field" style={{ margin: 0 }}>
              <span className="slow-select-label">Связанные тикеты</span>
              <input
                className="slow-entity-select"
                value={linkedIssues}
                onChange={(event) => setLinkedIssues(event.target.value)}
                placeholder="DWH-15089, DWH-15539"
              />
            </div>
            <div className="prototype-step-field" style={{ margin: 0 }}>
              <span className="slow-select-label">Дата релиза</span>
              <input
                className="slow-entity-select"
                type="date"
                value={form.release_date}
                onChange={(event) => handleFieldChange("release_date", event.target.value)}
              />
            </div>
            {form.release_date && !isOhd ? <div className="prototype-step-field" style={{ margin: 0 }}>
              <span className="slow-select-label">Release Slot</span>
              <select
                className="slow-entity-select"
                value={selectedReleaseSlot}
                onChange={(event) => handleReleaseSlotChange(event.target.value)}
                disabled={releaseSlotsLoading || !releaseSlots.length}
              >
                <option value="">
                  {releaseSlotsLoading ? "Загружаем слоты…" : releaseSlots.length ? "Выберите слот" : "На эту дату слотов нет"}
                </option>
                {releaseSlots.map((slot) => (
                  <option key={slot.issue_id} value={slot.issue_id}>
                    {slot.issue_id}{slot.summary ? ` — ${slot.summary}` : ""}
                  </option>
                ))}
              </select>
              {releaseSlotsError ? <div className="muted">{releaseSlotsError}</div> : null}
              {!releaseSlotsError && !releaseSlotsLoading && releaseSlots.length ? <div className="muted">Выбранный слот будет добавлен в связанные тикеты.</div> : null}
            </div> : null}
            <div className="prototype-step-field" style={{ margin: 0 }}>
              <span className="slow-select-label">Дашборд КХД/Направление <span aria-hidden="true">*</span></span>
              <input
                className="slow-entity-select"
                value={form.direction}
                onChange={(event) => handleFieldChange("direction", event.target.value)}
                placeholder="Например, Финансы / Оборотный капитал"
                required
              />
            </div>
            <div className="prototype-step-field" style={{ margin: 0 }}>
              <span className="slow-select-label">Родительская задача</span>
              <div style={{ display: "flex", gap: 8 }}>
                <input
                  className="slow-entity-select"
                  value={form.parent_issue}
                  onChange={(event) => handleFieldChange("parent_issue", event.target.value.toUpperCase())}
                  onBlur={handleParentIssueLookup}
                  placeholder="DWH-12345"
                />
                <button type="button" className="btn btn-ghost" onClick={handleParentIssueLookup} disabled={parentLoading || !form.parent_issue.trim()}>
                  {parentLoading ? "Загружаем…" : "Подтянуть"}
                </button>
              </div>
              <div className="muted">Из родительской задачи автоматически подставится «Дашборд КХД/Направление».</div>
            </div>
            <div className="prototype-step-field" style={{ margin: 0, gridColumn: "1 / -1" }}>
              <span className="slow-select-label">Комментарий ко всему diff</span>
              <textarea
                className="slow-entity-select"
                value={form.diff_comment}
                onChange={(event) => handleFieldChange("diff_comment", event.target.value)}
                placeholder="Общие особенности проверки всех объектов diff"
                style={{ minHeight: 130, resize: "vertical" }}
              />
            </div>
          </div>
          </section>

          <section className="cc-surface">
            <div className="section-title">Статусы файлов</div>
            <div className="table-wrapper">
              <table className="incidents-table slow-table">
                <thead>
                  <tr>
                    <th>Файл</th>
                    <th>Таблица</th>
                    <th>Проверка</th>
                    <th>Время</th>
                    <th>Ошибка</th>
                  </tr>
                </thead>
                <tbody>
                  {(result.execution || []).map((row) => (
                    <tr key={row.path}>
                      <td className="mono" style={{ overflowWrap: "anywhere", wordBreak: "break-word" }}>{row.path || "—"}</td>
                      <td className="mono">{row.target_fqn || "—"}</td>
                      <td>{row.status || "—"}</td>
                      <td>{row.duration_sec ? formatDuration(row.duration_sec) : "—"}</td>
                      <td style={{ maxWidth: 520, overflowWrap: "anywhere", wordBreak: "break-word" }}>{row.error_message || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="cc-surface">
            <div className="section-title">Объекты diff</div>
            <div style={{ display: "grid", gap: 16 }}>
              {reviewItemsDraft.map((item) => {
                const needsEntity = !String(item.entity_name || "").trim();
                const isTableObject = String(item.object_type || "TABLE").toUpperCase() === "TABLE";
                const needsKeys = isTableObject && !splitItems(item.key_attributes_text).length;
                const needsVersionKey = isTableObject
                  && String(item.scd_type || "scd1").toLowerCase() === "scd2"
                  && !splitItems(item.version_key_text).length;
                const needsAttention = Boolean(needsEntity || needsKeys || needsVersionKey);
                const objectProgress = reviewItemProgress(item, runProgress, loading);
                return (
                  <div
                    key={item.item_id || `${item.target_fqn}:${item.object_type || "TABLE"}`}
                    className="cc-surface"
                    style={{
                      margin: 0,
                      border: needsAttention ? "1px solid rgba(214, 86, 46, 0.45)" : undefined,
                      boxShadow: needsAttention ? "0 0 0 1px rgba(214, 86, 46, 0.08) inset" : undefined,
                    }}
                  >
                    <div className="prototype-object-header">
                      <div>
                        <div className="prototype-object-title mono">{item.target_fqn || "—"}</div>
                        <div className="prototype-object-subtitle">{item.path || "—"}</div>
                      </div>
                      <div className="prototype-chip-row">
                        <span className="prototype-badge">{item.object_type || "TABLE"}</span>{item.sql_variant_mode === "separate" && <span className="prototype-badge">Отдельный алгоритм</span>}
                        {item.is_new ? <span className="prototype-badge">Новый объект</span> : null}
                        {needsAttention ? <span className="prototype-badge warning">Нужно заполнить</span> : null}
                        {item.source_stale && <span className="prototype-badge warning">Результат устарел</span>}
                        {!item.is_clickhouse_view && <button type="button" className="btn btn-ghost" disabled={loading || creatingIssue}
                          onClick={() => handleRun([item.item_id])}>{loading && runProgress?.item_statuses?.[runProgress?.item_id_aliases?.[item.item_id] || item.item_id] ? "Проверка запущена…" : "Перезапустить SQL и проверки"}</button>}
                      </div>
                    </div>

                    <div className={`prototype-object-progress ${objectProgress.tone}`} role="status" aria-live="polite">
                      {item.recheck_error && <span>{item.recheck_error}</span>}
                      <strong>{objectProgress.tone === "pending" ? "◷ " : objectProgress.tone === "success" ? "✓ " : "! "}{objectProgress.label}</strong>
                      {loading && runProgress?.item_statuses?.[runProgress?.item_id_aliases?.[item.item_id] || item.item_id]
                        && <span>Показатели ниже — из предыдущей проверки, обновятся после завершения review.</span>}
                    </div>
                    <div className="prototype-object-stats">
                      <div className="prototype-stat-card">
                        <div className="prototype-stat-label">Сущность</div>
                        <div className="prototype-stat-value">{item.entity_names_label || item.entity_name || "—"}</div>
                      </div>
                      {isTableObject ? (
                        <div className="prototype-stat-card">
                          <div className="prototype-stat-label">Ключевые поля</div>
                          <div className="prototype-stat-value">{compactList(item.key_attributes_text)}</div>
                        </div>
                      ) : null}
                      <div className="prototype-stat-card">
                        <div className="prototype-stat-label">Количество строк</div>
                        <div className="prototype-stat-value">
                          {item.checks?.row_count !== undefined && item.checks?.row_count !== null ? formatCount(item.checks.row_count) : "—"}
                        </div>
                      </div>
                      {isTableObject ? (
                        <div className="prototype-stat-card">
                          <div className="prototype-stat-label">Кол-во дублей</div>
                          <div className="prototype-stat-value">
                            {item.checks?.duplicate_groups !== undefined && item.checks?.duplicate_groups !== null ? formatCount(item.checks.duplicate_groups) : "—"}
                          </div>
                        </div>
                      ) : null}
                      <div className="prototype-stat-card">
                        <div className="prototype-stat-label">Время SQL</div>
                        <div className="prototype-stat-value">{item.duration_sec ? formatDuration(item.duration_sec) : "—"}</div>
                      </div>
                    </div>

                    <div className="prototype-object-layout">
                      <div className="prototype-object-main">
                        <div className="prototype-step-field" style={{ margin: 0 }}>
                        <span className="slow-select-label">Сущность загрузки * (несколько — через запятую)</span>
                        <input
                          className="slow-entity-select"
                          value={item.entity_name || ""}
                          readOnly={item.sql_variant_mode === "separate" || Boolean(item.move_from_entity)}
                          onChange={(event) => handleReviewItemChange(item.item_id, "entity_name", event.target.value)}
                          placeholder="MANAGEMENT_REPORTING_1, MANAGEMENT_REPORTING_2"
                        />
                        {item.sql_variant_mode === "separate" && <span className="muted">Сущности этого алгоритма задаются в сопоставлении SQL выше. После изменения запустите review заново.</span>}
                        <PrototypeEntityMove item={item} disabled={loading || creatingIssue || item.rechecking} onChange={changes=>setReviewItemsDraft(previous=>previous.map(row=>row.item_id===item.item_id?{...row,...changes}:row))}/>
                        </div>
                        {isTableObject ? (
                          <div className="prototype-step-field" style={{ margin: 0 }}>
                          <span className="slow-select-label">Ключевые поля / unique_key</span>
                          <textarea
                            className="slow-entity-select"
                            value={item.key_attributes_text || ""}
                            onChange={(event) => handleReviewItemChange(item.item_id, "key_attributes_text", event.target.value)}
                            placeholder="warehouse_code, dt_report"
                            style={{ minHeight: 100, resize: "vertical" }}
                          />
                          <div style={{ display: "flex", justifyContent: "flex-end", marginTop: 10 }}>
                            <button
                              type="button"
                              className="btn btn-ghost"
                              onClick={() => item.sql_variant_mode === "separate" ? handleRun([item.item_id]) : handleRecheckTable(item.item_id)}
                              disabled={loading || item.rechecking || !splitItems(item.key_attributes_text).length}
                            >
                              {item.sql_variant_mode === "separate" ? "Перепроверить этот алгоритм" : item.rechecking ? "Проверяем дубли..." : item.checks_stale ? "Перепроверить по новым ключам" : "Проверить дубль/строки"}
                            </button>
                          </div>
                          </div>
                        ) : null}
                        {isTableObject ? (
                          <>
                            <div className="prototype-step-field" style={{ margin: 0 }}>
                              <span className="slow-select-label">Тип хранения истории</span>
                              <select
                                className="slow-entity-select"
                                value={item.scd_type || "scd1"}
                                onChange={(event) => handleReviewItemChange(item.item_id, "scd_type", event.target.value)}
                              >
                                <option value="scd1">SCD1 — хранится актуальное состояние</option>
                                <option value="scd2">SCD2 — хранится история версий</option>
                              </select>
                            </div>
                            <div className="prototype-step-field" style={{ margin: 0 }}>
                              <span className="slow-select-label">DQ nulls <span className="muted">(необязательно)</span></span>
                              <textarea
                                className="slow-entity-select mono"
                                value={item.null_conditions_text || ""}
                                onChange={(event) => handleReviewItemChange(item.item_id, "null_conditions_text", event.target.value)}
                                placeholder="supplier_code is not null and supplier_name is null"
                                style={{ minHeight: 90, resize: "vertical" }}
                              />
                              <div className="muted" style={{ marginTop: 6 }}>
                                Каждую проверку укажите с новой строки. Все строки попадут в одну DQ nulls-модель как отдельные условия. Существующие условия из dbt подгружаются автоматически — их можно удалить, изменить или дополнить.
                              </div>
                            </div>
                            {String(item.scd_type || "scd1").toLowerCase() === "scd2" ? (
                              <div className="prototype-step-field" style={{ margin: 0 }}>
                                <span className="slow-select-label">Version key</span>
                                <textarea
                                  className="slow-entity-select"
                                  value={item.version_key_text || ""}
                                  onChange={(event) => handleReviewItemChange(item.item_id, "version_key_text", event.target.value)}
                                  placeholder="dttm_from, dttm_to"
                                  style={{ minHeight: 86, resize: "vertical" }}
                                />
                                <div className="muted" style={{ marginTop: 6 }}>
                                  Обязателен только для SCD2; для SCD1 блок в YAML не создаётся.
                                </div>
                              </div>
                            ) : null}
                            <div className="prototype-step-field" style={{ margin: 0 }}>
                              <span className="slow-select-label">DQ filter <span className="muted">(необязательно)</span></span>
                              <input
                                className="slow-entity-select mono"
                                value={item.filter_text || ""}
                                onChange={(event) => handleReviewItemChange(item.item_id, "filter_text", event.target.value)}
                                placeholder="is_active is true"
                              />
                              <div className="muted" style={{ marginTop: 6 }}>
                                Одно SQL-условие. Если поле пустое, параметр filter не попадёт в dbt YAML.
                              </div>
                            </div>
                          </>
                        ) : null}
                        {item.copy_to_clickhouse ? (
                          <div className="prototype-step-field" style={{ margin: 0 }}>
                            <span className="slow-select-label">Поля сортировки ClickHouse</span>
                            <textarea
                              className="slow-entity-select"
                              value={item.clickhouse_keys_text || ""}
                              onChange={(event) => handleReviewItemChange(item.item_id, "clickhouse_keys_text", event.target.value)}
                              placeholder="warehouse_code, dt_report"
                              style={{ minHeight: 100, resize: "vertical" }}
                            />
                          </div>
                        ) : null}
                      </div>
                      <div className="prototype-object-side">
                        <div className="prototype-control-card">
                          <div className="prototype-control-title">Параметры объекта</div>
                          <div className="prototype-control-list">
                            <label className="prototype-toggle-card">
                            <input
                              type="checkbox"
                              checked={Boolean(item.stand_dev)}
                              onChange={(event) => handleReviewItemToggle(item.item_id, "stand_dev", event.target.checked)}
                            />
                            <span>DEV</span>
                          </label>
                            <label className="prototype-toggle-card">
                            <input
                              type="checkbox"
                              checked={Boolean(item.stand_prod)}
                              onChange={(event) => handleReviewItemToggle(item.item_id, "stand_prod", event.target.checked)}
                            />
                            <span>PROD</span>
                          </label>
                            {!isOhd && <label className="prototype-toggle-card wide">
                            <input
                              type="checkbox"
                              checked={Boolean(item.copy_to_clickhouse)}
                              onChange={(event) => handleReviewItemToggle(item.item_id, "copy_to_clickhouse", event.target.checked)}
                            />
                            <span>Требуется ClickHouse</span>
                          </label>}
                          </div>
                        </div>

                        {(item.warnings || []).length ? (
                          <div className="prototype-warning-card">
                            <div className="prototype-control-title">Что требует внимания</div>
                            {(item.warnings || []).map((warning) => <div key={warning} className="prototype-warning-item">{warning}</div>)}
                          </div>
                        ) : null}
                      </div>
                    </div>

                    <div className="prototype-step-grid" style={{ marginTop: 16 }}>
                      <label className="prototype-step-field" style={{ margin: 0, gridColumn: "1 / -1" }}>
                        <span className="slow-select-label">Комментарий по объекту</span>
                        <textarea
                          className="slow-entity-select"
                          value={item.comment || ""}
                          onChange={(event) => handleReviewItemChange(item.item_id, "comment", event.target.value)}
                          placeholder="Особенности объекта, что проверить инженеру, ограничения и ожидаемый результат"
                          style={{ minHeight: 150, resize: "vertical" }}
                        />
                      </label>
                      <label className="prototype-step-field" style={{ margin: 0 }}>
                        <span className="slow-select-label">Что сделать ручным скриптом</span>
                        <textarea
                          className="slow-entity-select"
                          value={item.manual_script_name || ""}
                          onChange={(event) => handleReviewItemChange(item.item_id, "manual_script_name", event.target.value)}
                          placeholder="Например: один раз заполнить исторические данные перед запуском DAG"
                          style={{ minHeight: 110, resize: "vertical" }}
                        />
                      </label>
                      <div className="prototype-step-field" style={{ margin: 0 }}>
                        <span className="slow-select-label">Файлы ручных скриптов</span>
                        <label className="prototype-upload-card prototype-upload-card-wide">
                          <input
                            type="file"
                            multiple
                            accept=".sql,.txt,.py,.sh,.yaml,.yml"
                            onChange={(event) => {
                              handleManualScriptFiles(item.item_id, event.target.files);
                              event.target.value = "";
                            }}
                          />
                          <span className="prototype-upload-icon">+</span>
                          <span className="prototype-upload-title">Выбрать файлы</span>
                          <span className="muted">Можно выбрать несколько сразу или добавить ещё позже · до 2 МБ каждый</span>
                        </label>
                        {(item.manual_scripts || []).length > 0 ? (
                          <div className="prototype-upload-list">
                            {(item.manual_scripts || []).map((script, scriptIndex) => (
                              <div className="prototype-upload-file" key={`${script.filename}-${scriptIndex}`}>
                                <span className="prototype-upload-file-icon">✓</span>
                                <span className="prototype-upload-file-name">{script.filename}</span>
                                <button
                                  type="button"
                                  className="prototype-upload-remove"
                                  onClick={() => handleRemoveManualScript(item.item_id, scriptIndex)}
                                  aria-label={`Удалить файл ${script.filename}`}
                                >
                                  Удалить
                                </button>
                              </div>
                            ))}
                          </div>
                        ) : null}
                        <div className="muted">Все выбранные файлы будут приложены к создаваемой задаче YouTrack.</div>
                      </div>
                    </div>

                    <div className="prototype-step-grid" style={{ marginTop: 14 }}>
                      <div className="cc-surface prototype-detail-card" style={{ margin: 0 }}>
                        <div className="section-title">Downstream-влияние</div>
                        {Array.isArray(item.impact?.tables) && item.impact.tables.length > 0 ? (
                          <div className="prototype-detail-list">
                            {item.impact.tables.map((row) => (
                              <div key={row.fqn} className="prototype-impact-item">
                                <div className="prototype-impact-title">{row.fqn || "—"}</div>
                                <div className="muted">{row.entity_name || "—"}</div>
                              </div>
                            ))}
                          </div>
                        ) : <div className="muted">Downstream-объекты не найдены.</div>}
                      </div>
                    </div>

                  </div>
                );
              })}
            </div>
            {Array.isArray(result.validation_errors) && result.validation_errors.length > 0 ? (
              <div className="card muted" style={{ marginTop: 16 }}>
                {result.validation_errors.map((item) => <div key={item}>• {item}</div>)}
              </div>
            ) : null}
            {Array.isArray(result.validation_warnings) && result.validation_warnings.length > 0 ? (
              <div className="card muted" style={{ marginTop: 16 }}>
                {result.validation_warnings.map((item) => <div key={item}>• {item}</div>)}
              </div>
            ) : null}
          </section>

          <section className="cc-surface">
            <div className="section-title">{sourceBatch.selected ? "Общая задача: объекты и diff" : "Задача по diff"}</div>
            <div className="prototype-import-actions">
              <div className="muted">
                {isOhd ? "Одна задача для diff и выбранных объектов будет создана в проекте ОХД. SQL, registry и DQ-модели попадут в dbt MR с целевой веткой main." : "Одна задача будет создана на весь diff. ETL YAML, SQL объектов, dbt registry и DQ-модели будут синхронизированы в одноимённых ветках задачи."}
              </div>
              <button
                type="button"
                className="btn btn-primary prototype-combined-task-button"
                onClick={() => handleCreateIssue()}
                disabled={loading || creatingIssue || Boolean(result.issue?.issue_id)}
                aria-busy={creatingIssue}
              >
                {creatingIssue ? (isOhd ? "Создаём задачу и dbt MR…" : "Ищем зависимости и создаём задачу…") : result.issue?.issue_id ? `Задача ${result.issue.issue_id} создана` : sourceBatch.selected ? combinedTaskLabel(sourceBatch.selected, reviewItemsDraft.length) : `Создать задачу только по diff (${reviewItemsDraft.length})`}
              </button>
            </div>
            {error && <p className="page-error" role="alert">{error}</p>}
            {!creatingIssue && creationBlockReason && !result.issue?.issue_id && <p className="muted">{creationBlockReason}</p>}
            <div className="card" style={{ marginTop: 16 }}>
              <div className="section-title">Состав общей задачи и MR</div>
              <div>Объекты diff: {reviewItemsDraft.length} · Объекты: {sourceBatch.ready || 0} из {sourceBatch.selected} готовы</div>
              {reviewItemsDraft.map((item) => <div className="mono" key={item.item_id || item.target_fqn}>diff · {item.target_fqn}</div>)}
              {sourceBatch.loads.map((load) => <div className="mono" key={`${load.target_schema}.${load.target_table}`}>Объект · {load.target_schema}.{load.target_table}</div>)}
              {!!sourceBatch.selected && <p className="muted">Все выбранные объекты будут добавлены автоматически. Для исключения объекта снимите выбор в её карточке выше.</p>}
            </div>
            {result.source_task_warning && <p className="page-error">{result.source_task_warning}</p>}
            {creatingIssue ? (
              <div className="card" style={{ marginTop: 14 }} role="status" aria-live="polite">
                <div className="section-title">Подготавливаем задачу</div>
                <div className="muted">{isOhd ? "1. Проверяем SQL и параметры dbt registry." : "1. Повторно ищем зависимости по файлам каждого объекта."}</div>
                <div className="muted">2. Формируем описание, комментарии и ручные скрипты.</div>
                <div className="muted">3. Создаём YouTrack-задачу и MR.</div>
              </div>
            ) : null}
            {unresolvedItemsCount > 0 ? (
              <div className="muted" style={{ marginTop: 12 }}>
                Сначала заполните обязательные поля у {unresolvedItemsCount} объектов.
              </div>
            ) : null}
            {!hasDashboardDirection ? (
              <div className="muted" style={{ marginTop: 12 }}>
                Для создания задачи заполните поле «Дашборд КХД/Направление».
              </div>
            ) : null}
            {result?.issue?.issue_id ? (
              <div className="muted" style={{ marginTop: 12 }}>
                Задача создана:
                {" "}
                {getIssueLink(result.issue) ? (
                  <a href={getIssueLink(result.issue)} target="_blank" rel="noreferrer">
                    {result.issue.issue_id}
                  </a>
                ) : (
                  <strong>{result.issue.issue_id}</strong>
                )}
              </div>
            ) : null}
            {Array.isArray(result?.issue_links?.linked) && result.issue_links.linked.length > 0 ? (
              <div className="muted" style={{ marginTop: 12 }}>
                Связанные задачи: {result.issue_links.linked.join(", ")}
              </div>
            ) : null}
            {result?.parent_link?.status === "linked" ? (
              <div className="muted" style={{ marginTop: 12 }}>Родительская задача: {result.parent_link.parent_issue}</div>
            ) : null}
            {Array.isArray(result?.issue_links?.errors) && result.issue_links.errors.length > 0 ? (
              <div className="page-error" style={{ marginTop: 12 }}>
                Не удалось создать часть связей YouTrack: {result.issue_links.errors.join("; ")}
              </div>
            ) : null}
            {result?.attachment_error ? (
              <div className="page-error" style={{ marginTop: 12 }}>Не удалось приложить ручной скрипт: {result.attachment_error}</div>
            ) : null}
            {Array.isArray(result?.attachments) && result.attachments.length > 0 ? (
              <div className="muted" style={{ marginTop: 12 }}>Приложено файлов: {result.attachments.length}</div>
            ) : null}
            <div className="muted" style={{ marginTop: 12 }}>
              Общее время выполнения SQL:
              {" "}
              <strong>{totalExecutionSec > 0 ? formatDuration(totalExecutionSec) : "—"}</strong>
            </div>
            {result?.meta_branch ? (
              <div className="muted" style={{ marginTop: 12 }}>
                Ветка инженеров:
                {" "}
                <span className="mono">{result.meta_branch}</span>
              </div>
            ) : null}
            {Array.isArray(result?.meta_files) && result.meta_files.length > 0 ? (
              <div className="muted" style={{ marginTop: 12 }}>
                ETL-файлы синхронизированы:
                {" "}
                {result.meta_files.map((item) => item.file_path).join(", ")}
              </div>
            ) : null}
            {result?.meta_mr?.mr_url ? (
              <div className="muted" style={{ marginTop: 12 }}>
                Инженерный ETL MR в develop:
                {" "}
                <a href={result.meta_mr.mr_url} target="_blank" rel="noreferrer">{result.meta_mr.mr_url}</a>
              </div>
            ) : null}
            {result?.dbt_registry?.branch_name ? (
              <div className="muted" style={{ marginTop: 12 }}>
                Ветка dbt:
                {" "}
                <span className="mono">{result.dbt_registry.branch_name}</span>
              </div>
            ) : null}
            {Array.isArray(result?.dbt_registry?.files) && result.dbt_registry.files.length > 0 ? (
              <div className="muted" style={{ marginTop: 12 }}>
                SQL объектов, dbt registry и DQ-модели:
                {" "}
                {result.dbt_registry.files.map((item) => item.file_path).join(", ")}
              </div>
            ) : null}
            {result?.dbt_registry?.mr_url ? (
              <div className="muted" style={{ marginTop: 12 }}>
                MR в dbt-проекте:
                {" "}
                <a href={result.dbt_registry.mr_url} target="_blank" rel="noreferrer">
                  {result.dbt_registry.mr_url}
                </a>
              </div>
            ) : null}
            {result?.meta_error ? (
              <div className="page-error" style={{ marginTop: 12 }}>
                YAML в инженерный репозиторий не записан: {result.meta_error}
              </div>
            ) : null}
            {result?.meta_mr_error ? (
              <div className="page-error" style={{ marginTop: 12 }}>
                MR в main не создан: {result.meta_mr_error}
              </div>
            ) : null}
            {result?.dbt_registry_error ? (
              <div className="page-error" style={{ marginTop: 12 }}>
                SQL/Registry/DQ-файлы в dbt-проект не записаны: {result.dbt_registry_error}
              </div>
            ) : null}
          </section>

          {(result?.issue?.issue_id || getIssueLink(result.issue)) ? (
            <section className="cc-surface" style={{ marginTop: 16 }}>
              <div className="section-title">Созданная задача</div>
              <div className="muted" style={{ marginBottom: 12 }}>
                Пользователь видит и номер, и ссылку на задачу после создания.
              </div>
              <div className="muted" style={{ marginBottom: 12 }}>
                GP номер задачи:
                {" "}
                <strong>{result.issue.issue_id || "—"}</strong>
              </div>
              {getIssueLink(result.issue) ? (
                <a
                  className="btn btn-primary"
                  href={getIssueLink(result.issue)}
                  target="_blank"
                  rel="noreferrer"
                >
                  Открыть {result.issue.issue_id || "задачу"}
                </a>
              ) : null}
            </section>
          ) : null}
        </>
      ) : null}
    </div>
  );
}

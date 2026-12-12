"use client";

import * as React from "react";
import { api } from "@/lib/api";
import { indexTree, type Catalog, type Entry } from "@/lib/knowledge";
import type { KnowledgePoint } from "@/lib/types";
import { Button, Input, Select, cx } from "@/components/ui";

const PAGE_SIZE = 24;
const GRADE_LABELS: Record<number, string> = { 7: "七年级", 8: "八年级", 9: "九年级" };

interface SelectionGroup {
  label: string;
  ids: number[];
}

interface Props {
  tree?: KnowledgePoint[];
  onLoaded?: (entries: Entry[]) => void;
  groups: [SelectionGroup, ...SelectionGroup[]];
  onChange: (groups: number[][]) => void;
  single?: boolean;
  collapsible?: boolean;
  description?: string;
  renderSelectedAction?: (id: number, path: string) => React.ReactNode;
}

export function KnowledgePicker({
  tree,
  onLoaded,
  groups,
  onChange,
  single = false,
  collapsible = false,
  description,
  renderSelectedAction,
}: Props) {
  const optionsId = React.useId();
  const toggleRef = React.useRef<HTMLButtonElement>(null);
  const [open, setOpen] = React.useState(!collapsible);
  const [fetchedCatalog, setFetchedCatalog] = React.useState<Catalog | null>(null);
  const [fetchError, setFetchError] = React.useState("");
  const [attempt, setAttempt] = React.useState(0);
  const [query, setQuery] = React.useState("");
  const [grade, setGrade] = React.useState("");
  const [page, setPage] = React.useState(0);
  const [activeIndex, setActiveIndex] = React.useState(0);
  const activeGroup = groups[activeIndex];
  const loadRemotely = tree === undefined;
  const suppliedCatalog = React.useMemo(() => tree ? indexTree(tree) : null, [tree]);
  const catalog = suppliedCatalog ?? fetchedCatalog;
  const loadError = loadRemotely ? fetchError : "";

  React.useEffect(() => {
    if (!loadRemotely) return;
    const controller = new AbortController();
    api<KnowledgePoint[]>("/api/v1/knowledge/tree", { signal: controller.signal })
      .then((nodes) => {
        if (controller.signal.aborted) return;
        const result = indexTree(nodes);
        setFetchedCatalog(result);
        onLoaded?.(result.entries);
      })
      .catch(() => {
        if (!controller.signal.aborted) setFetchError("知识点目录加载失败");
      });
    return () => controller.abort();
  }, [attempt, loadRemotely, onLoaded]);

  const matches = React.useMemo(() => {
    if (!catalog) return [];
    const terms = query.normalize("NFKC").toLowerCase().split(/[\s/›>→]+/).filter(Boolean);
    if (!grade && !terms.length) return catalog.entries;
    const selectedGrade = grade ? Number(grade) : null;
    return catalog.entries.filter((entry) =>
      (selectedGrade === null || entry.grade === selectedGrade) &&
      terms.every((term) => entry.searchableText.includes(term)),
    );
  }, [catalog, query, grade]);
  const pageCount = Math.ceil(matches.length / PAGE_SIZE);
  const currentPage = Math.min(page, Math.max(0, pageCount - 1));
  const selectedGroups = new Map<number, number>();
  groups.forEach(({ ids }, index) => {
    for (const id of ids) selectedGroups.set(id, index);
  });

  function togglePoint(id: number) {
    const previousIndex = selectedGroups.get(id);
    onChange(groups.map(({ ids }, index) => {
      if (index === previousIndex) return ids.filter((selected) => selected !== id);
      if (index === activeIndex) return single ? [id] : [...ids, id];
      return ids;
    }));
    if (single && collapsible) {
      setOpen(false);
      toggleRef.current?.focus();
    }
  }

  function removePoint(groupIndex: number, id: number) {
    onChange(groups.map(({ ids }, index) =>
      index === groupIndex ? ids.filter((selected) => selected !== id) : ids,
    ));
  }

  return (
    <div className="min-w-0 space-y-3">
      {collapsible && (
        <button
          ref={toggleRef}
          type="button"
          aria-expanded={open}
          aria-controls={optionsId}
          className="min-h-9 rounded-md border border-border px-3 text-sm font-medium hover:bg-accent"
          onClick={() => setOpen(!open)}
        >
          {open ? "收起知识点筛选" : "按知识点筛选"}
        </button>
      )}

      {groups.map(({ label, ids }, groupIndex) => ids.length > 0 && (
        <div key={label} className="space-y-1.5">
          <div className="flex items-center justify-between gap-2 text-sm font-medium">
            <span>{label}（{ids.length}）</span>
            {ids.length > 1 && (
              <Button
                type="button"
                size="sm"
                variant="ghost"
                aria-label={`清空${label}`}
                onClick={() => onChange(groups.map((group, index) => index === groupIndex ? [] : group.ids))}
              >
                清空
              </Button>
            )}
          </div>
          <ul className="max-h-48 space-y-1.5 overflow-y-auto overscroll-contain">
            {ids.map((id) => {
              const entry = catalog?.byId.get(id);
              const path = entry?.path ?? `知识点 #${id}`;
              return (
                <li key={id} className="flex flex-wrap items-center justify-between gap-x-2 rounded-md bg-teal-50 px-2.5 py-1 text-teal-950 dark:bg-teal-950 dark:text-teal-100">
                  <span className="min-w-0 flex-1 basis-32 break-words text-sm">
                    {path}{catalog && !entry && "（不可用）"}
                  </span>
                  <div className="flex flex-wrap items-center gap-1">
                    {renderSelectedAction?.(id, path)}
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      className="min-h-9 px-2"
                      aria-label={`移除${path}`}
                      onClick={() => removePoint(groupIndex, id)}
                    >
                      移除
                    </Button>
                  </div>
                </li>
              );
            })}
          </ul>
        </div>
      ))}

      <div id={optionsId} hidden={!open} className="space-y-2.5">
        {description && <p className="text-xs text-muted-foreground">{description}</p>}
        {groups.length > 1 && (
          <div role="group" aria-label="知识点选择模式" className="flex flex-wrap gap-2">
            {groups.map(({ label }, index) => (
              <button
                key={label}
                type="button"
                aria-pressed={activeIndex === index}
                className={cx(
                  "min-h-9 rounded-md border border-border px-3 text-sm font-medium motion-safe:transition-colors motion-safe:duration-150",
                  activeIndex === index
                    ? "border-teal-700 bg-teal-50 text-teal-900 dark:bg-teal-950 dark:text-teal-100"
                    : "hover:bg-accent",
                )}
                onClick={() => setActiveIndex(index)}
              >
                {label}
              </button>
            ))}
          </div>
        )}

        {loadError ? (
          <div className="flex flex-wrap items-center gap-2 rounded-md border border-border px-3 py-2 text-sm">
            <span role="alert">{loadError}</span>
            <Button type="button" size="sm" variant="outline" onClick={() => {
              setFetchError("");
              setAttempt(attempt + 1);
            }}>
              重试
            </Button>
          </div>
        ) : !catalog ? (
          <p role="status" className="px-3 py-2 text-sm text-muted-foreground">正在加载知识点…</p>
        ) : catalog.entries.length === 0 ? (
          <p role="status" className="px-3 py-2 text-sm text-muted-foreground">知识点目录为空</p>
        ) : (
          <>
            <div className="grid gap-2 sm:grid-cols-[minmax(0,1fr)_7rem]">
              <Input
                type="search"
                aria-label="搜索知识点"
                placeholder="搜索名称、编码或路径"
                value={query}
                onChange={(event) => {
                  setQuery(event.target.value);
                  setPage(0);
                }}
              />
              <Select aria-label="知识点年级" value={grade} onChange={(event) => {
                setGrade(event.target.value);
                setPage(0);
              }}>
                <option value="">全部年级</option>
                {catalog.grades.map((value) => (
                  <option key={value} value={value}>{GRADE_LABELS[value] ?? `${value} 年级`}</option>
                ))}
              </Select>
            </div>
            <div className="flex items-center justify-between gap-2 text-xs text-muted-foreground">
              <p role="status">{matches.length ? `找到 ${matches.length} 个知识点` : "未找到匹配的知识点"}</p>
              {(query || grade) && (
                <Button type="button" size="sm" variant="ghost" onClick={() => {
                  setQuery("");
                  setGrade("");
                  setPage(0);
                }}>
                  清除搜索条件
                </Button>
              )}
            </div>
            {matches.length > 0 && (
              <ul key={currentPage} aria-label="可选知识点" className="max-h-64 divide-y divide-border overflow-y-auto overscroll-contain rounded-md border border-border">
                {matches.slice(currentPage * PAGE_SIZE, (currentPage + 1) * PAGE_SIZE).map((entry) => {
                  const selectedIndex = selectedGroups.get(entry.id);
                  const selected = selectedIndex === activeIndex;
                  const action = selectedIndex === undefined || selected
                    ? undefined
                    : `${groups[selectedIndex].label} · 改为${activeGroup.label}`;
                  return (
                    <li key={entry.id}>
                      <button
                        type="button"
                        aria-pressed={selected}
                        className={cx(
                          "flex min-h-10 w-full flex-wrap items-center justify-between gap-x-3 gap-y-1 px-3 py-2 text-left focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary motion-safe:transition-colors motion-safe:duration-150",
                          selected ? "bg-teal-50 text-teal-950 dark:bg-teal-950 dark:text-teal-100" : "hover:bg-accent",
                        )}
                        onClick={() => togglePoint(entry.id)}
                      >
                        <span className="min-w-0 flex-1 basis-32 break-words">
                          <span className="block text-sm font-medium">{entry.name}</span>
                          {(entry.parentPath || entry.code) && (
                            <span className="block text-xs leading-relaxed text-muted-foreground">
                              {[entry.parentPath, entry.code].filter(Boolean).join(" · ")}
                            </span>
                          )}
                        </span>
                        {(selected || action) && (
                          <span className="text-xs font-medium text-teal-800 dark:text-teal-300">
                            {selected ? "已选" : action}
                          </span>
                        )}
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
            {pageCount > 1 && (
              <div className="flex flex-wrap items-center justify-between gap-1 text-xs text-muted-foreground">
                <Button type="button" size="sm" variant="outline" disabled={currentPage === 0} onClick={() => setPage(currentPage - 1)}>
                  上一页
                </Button>
                <span aria-live="polite">第 {currentPage + 1} / {pageCount} 页</span>
                <Button type="button" size="sm" variant="outline" disabled={currentPage + 1 === pageCount} onClick={() => setPage(currentPage + 1)}>
                  下一页
                </Button>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}

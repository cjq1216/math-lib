"use client";

import * as React from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { indexTree } from "@/lib/knowledge";
import { Badge, Button, Card, ErrorBox, Input, Loading, Select, cx, useToast } from "@/components/ui";
import { api, http } from "@/lib/api";
import type { KnowledgePoint } from "@/lib/types";
import { CatalogDialog, type Action } from "./CatalogDialog";

const grades = ["全部年级", "七年级", "八年级", "九年级"];

export default function KnowledgePage() {
  return <React.Suspense fallback={<Loading />}><Catalog /></React.Suspense>;
}

function Catalog() {
  const params = useSearchParams();
  const grade = [7, 8, 9].includes(Number(params.get("grade"))) ? Number(params.get("grade")) : 0;
  const initialId = Number(params.get("node"));
  const [tree, setTree] = React.useState<KnowledgePoint[]>([]);
  const [keyword, setKeyword] = React.useState("");
  const [term, setTerm] = React.useState("");
  const [inactive, setInactive] = React.useState(false);
  const [selected, setSelected] = React.useState<number | undefined>(initialId || undefined);
  const [expanded, setExpanded] = React.useState<Set<number>>(new Set());
  const [action, setAction] = React.useState<Action>();
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState("");
  const [version, setVersion] = React.useState(0);
  const { show, node } = useToast();
  const detail = React.useRef<HTMLDivElement>(null);

  React.useEffect(() => {
    const request = new AbortController();
    setLoading(true);
    setError("");
    api<KnowledgePoint[]>("/api/v1/knowledge/tree?include_inactive=true", { signal: request.signal })
      .then((data) => {
        if (request.signal.aborted) return;
        setTree(data);
        if (!version) setExpanded(new Set(data.map((root) => root.id)));
      })
      .catch((e) => { if (!request.signal.aborted) setError(e.message); })
      .finally(() => { if (!request.signal.aborted) setLoading(false); });
    return () => request.abort();
  }, [version]);

  const { entries: rows, byId } = React.useMemo(() => indexTree(tree), [tree]);
  React.useEffect(() => {
    if (initialId) setSelected(initialId);
  }, [initialId]);
  React.useEffect(() => {
    if (!selected) return;
    const target = byId.get(selected);
    if (!target) return;
    setExpanded((prev) => new Set([...prev, ...target.parents.map((p) => p.id)]));
  }, [byId, selected]);
  const query = keyword.trim().toLowerCase();
  const matches = React.useMemo(() => rows.filter(({ point }) =>
    (point.is_active === false) === inactive && (!grade || point.grade === grade) &&
    (!term || point.semester === term) &&
    (!query || point.name.toLowerCase().includes(query) || point.code?.toLowerCase().includes(query)),
  ), [rows, grade, term, query, inactive]);
  const visibleIds = React.useMemo(() => new Set(matches.map(({ point }) => point.id)), [matches]);
  const current = matches.find(({ point }) => point.id === selected) ?? matches[0];
  const point = current?.point;
  const flat = inactive || !!query;
  const children = point?.children?.filter((child) => child.is_active) ?? [];
  // 深链接的目标行在祖先展开后才挂载。仅需滚动目录，不移动整页。
  const reveal = React.useCallback((row: HTMLDivElement | null) => {
    if (!row) return;
    const container = row.parentElement!;
    const offset = row.getBoundingClientRect().top - container.getBoundingClientRect().top;
    if (offset < 0 || offset + row.offsetHeight > container.clientHeight) {
      container.scrollTop += offset - container.clientHeight / 3;
    }
  }, []);

  function chooseGrade(value: number) {
    const url = new URL(window.location.href);
    if (value) url.searchParams.set("grade", String(value));
    else url.searchParams.delete("grade");
    window.history.replaceState(null, "", url);
  }

  function locate(target: KnowledgePoint) {
    const row = byId.get(target.id);
    if (!row) return;
    setKeyword("");
    setInactive(!target.is_active);
    if (grade && grade !== target.grade) chooseGrade(0);
    if (term && term !== target.semester) setTerm("");
    setExpanded((prev) => new Set([...prev, ...row.parents.map((p) => p.id)]));
    setSelected(target.id);
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">知识点管理</h1>
          <p className="mt-1 text-sm text-muted-foreground">按册次浏览章节，选择具体考点维护题目标签。</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link className="work-action" href="/knowledge/map">知识图谱</Link>
          <Button variant="outline" onClick={() => http.download("/api/v1/knowledge/export", "数学知识点.json").catch((e) => show(e.message, "error"))}>导出 JSON</Button>
          <Button variant="outline" onClick={() => setAction("import")}>批量导入</Button>
          <Button onClick={() => setAction("create")}>新增知识点</Button>
        </div>
      </div>
      {error && <ErrorBox message={error} />}
      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1.6fr)_minmax(340px,1fr)]">
        <Card className="min-w-0 overflow-hidden">
          <div className="space-y-3 border-b p-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex rounded-lg bg-muted p-1">
                {grades.map((label, i) => {
                  const value = i ? i + 6 : 0;
                  return <button key={label} aria-pressed={grade === value} onClick={() => chooseGrade(value)}
                    className={cx("rounded-md px-2 py-1.5 text-xs font-medium sm:px-3 sm:text-sm", grade === value ? "bg-background text-primary shadow-sm" : "text-muted-foreground hover:text-foreground")}>
                    {label}
                  </button>;
                })}
              </div>
              <button className="text-sm text-primary hover:underline" aria-pressed={inactive} onClick={() => setInactive(!inactive)}>
                {inactive ? "返回使用中" : `已停用 (${rows.filter(({ point }) => !point.is_active).length})`}
              </button>
            </div>
            <div className="flex gap-2">
              <Input type="search" aria-label="搜索知识点" placeholder="搜索名称或编码" value={keyword} onChange={(e) => setKeyword(e.target.value)} />
              <Select className="max-w-28" aria-label="册次" value={term} onChange={(e) => setTerm(e.target.value)}>
                <option value="">全部册次</option><option value="上">上册</option><option value="下">下册</option>
              </Select>
            </div>
          </div>
          <div className="flex items-center justify-between bg-muted/40 px-4 py-2 text-xs text-muted-foreground">
            <span role="status">{inactive ? "已停用" : query ? "检索结果" : "使用中"} · {matches.length} 个节点</span>
            <div className="flex gap-4">
              {!flat && <button className="hover:text-primary" onClick={() => setExpanded(expanded.size ? new Set() : new Set(visibleIds))}>{expanded.size ? "全部收起" : "全部展开"}</button>}
              <button className="hover:text-primary" disabled={loading} onClick={() => setVersion(version + 1)}>刷新</button>
            </div>
          </div>
          <div className="max-h-[52vh] overflow-y-auto p-2 lg:max-h-[max(360px,calc(100vh-350px))]">
            {loading ? <Loading /> : !matches.length ? (
              <div className="py-12 text-center text-sm text-muted-foreground">
                <p>{error ? "目录加载失败，请刷新重试" : inactive ? "当前筛选下没有停用的知识点" : "没有匹配的知识点"}</p>
                {(query || grade || term) ? <Button variant="ghost" onClick={() => { setKeyword(""); chooseGrade(0); setTerm(""); }}>清空筛选</Button> : null}
              </div>
            ) : matches.map(({ point: item, parents }) => {
              const path = flat ? [] : parents.filter((parent) => visibleIds.has(parent.id));
              if (path.some((parent) => !expanded.has(parent.id))) return null;
              const branch = !flat && item.children?.some((child) => visibleIds.has(child.id));
              const open = expanded.has(item.id);
              const active = item.id === point.id;
              return (
                <div key={item.id} ref={active ? reveal : undefined} style={{ paddingLeft: path.length * 16 }}
                  className={cx("flex items-center rounded-lg text-sm hover:bg-muted/60", active && "bg-accent text-primary", !path.length && !flat && "font-semibold")}>
                  {branch ? <button className="size-9 shrink-0 text-muted-foreground" aria-label={`${open ? "收起" : "展开"}${item.name}`} aria-expanded={open}
                    onClick={() => {
                      const next = new Set(expanded);
                      if (open) next.delete(item.id); else next.add(item.id);
                      setExpanded(next);
                    }}>
                    <svg viewBox="0 0 16 16" className={cx("mx-auto size-4", open && "rotate-90")} aria-hidden fill="none" stroke="currentColor" strokeWidth="1.6"><path d="m6 3 5 5-5 5" /></svg>
                  </button> : !flat && <span className="mx-4 size-1 shrink-0 rounded-full bg-slate-300" />}
                  <button aria-pressed={active} onClick={() => {
                    setSelected(item.id);
                    if (window.innerWidth < 1024) requestAnimationFrame(() => detail.current?.scrollIntoView({ block: "start" }));
                  }} className={cx("flex min-w-0 flex-1 items-center justify-between gap-2 py-2.5 pr-3 text-left", flat && "pl-3")}>
                    <span className="break-words">{item.name}{flat && <span className="mt-0.5 block text-xs text-muted-foreground">{parents.map((p) => p.name).join(" / ")}</span>}</span>
                    <span className="hidden font-mono text-xs font-normal text-muted-foreground sm:block">{item.code}</span>
                  </button>
                </div>
              );
            })}
          </div>
        </Card>
        {point && <div ref={detail} className="min-w-0 scroll-mt-32">
          <Card key={point.id} className="workspace-enter overflow-hidden">
            <div className="space-y-3 border-b p-5">
              <div className="flex items-center justify-between gap-3"><Badge tone={point.is_active ? "success" : "danger"}>{point.is_active ? "使用中" : "已停用"}</Badge><code className="break-all text-xs text-muted-foreground">{point.code}</code></div>
              <h2 className="break-words text-xl font-semibold">{point.name}</h2>
              <nav aria-label="上级目录" className="flex flex-wrap gap-2 text-xs text-muted-foreground">
                {current.parents.length ? current.parents.map((p) => <button key={p.id} className="hover:text-primary" onClick={() => locate(p)}>{p.name} /</button>) : "顶级目录"}
              </nav>
              {point.description && <p className="whitespace-pre-wrap break-words text-sm">{point.description}</p>}
              <div className="flex flex-wrap gap-2">
                <Button size="sm" onClick={() => setAction("edit")}>编辑</Button>
                {point.is_active ? <>
                  <Button size="sm" variant="outline" onClick={() => setAction("child")}>添加下级</Button>
                  <Link className="self-center text-sm text-primary hover:underline" href={`/knowledge/map?node=${point.id}`}>图谱定位</Link>
                  <Button size="sm" variant="ghost" className="text-destructive" onClick={() => setAction("disable")}>停用</Button>
                </> : <Button size="sm" variant="outline" onClick={() => setAction("restore")}>恢复</Button>}
              </div>
            </div>
            <dl className="grid grid-cols-[5rem_1fr] gap-y-3 break-words p-5 text-sm">
              <dt className="text-muted-foreground">所属册次</dt><dd>{point.grade ? grades[point.grade - 6] : "未分年级"}{point.semester && `${point.semester}册`}</dd>
              <dt className="text-muted-foreground">章</dt><dd>{point.chapter || "—"}</dd>
              <dt className="text-muted-foreground">节</dt><dd>{point.section || "—"}</dd>
              <dt className="text-muted-foreground">建议难度</dt><dd>{point.difficulty_hint ? `${point.difficulty_hint} / 5` : "未设置"}</dd>
            </dl>
            {!!children.length && <div className="border-t p-5">
              <h3 className="mb-2 text-sm font-semibold">下级目录 · {children.length}</h3>
              {children.map((child) => <button key={child.id} className="flex w-full justify-between gap-2 rounded-md py-2 text-left text-sm text-muted-foreground hover:text-primary" onClick={() => locate(child)}>{child.name}<span aria-hidden>›</span></button>)}
            </div>}
          </Card>
        </div>}
      </div>
      {action && <CatalogDialog action={action} point={point} rows={rows} grade={grade} term={term} close={() => setAction(undefined)}
        saved={(message, id) => {
          setAction(undefined);
          show(message, "success");
          if (action === "restore" || action === "create" || action === "child") setInactive(false);
          if (action === "child") setExpanded(new Set([...expanded, point.id]));
          if (id) {
            setSelected(id);
            setKeyword("");
            if (action === "create" || action === "edit") { chooseGrade(0); setTerm(""); }
          }
          setVersion((v) => v + 1);
        }} />}
      {node}
    </div>
  );
}

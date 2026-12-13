"use client";

import * as React from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { api, getStudentTree } from "@/lib/api";
import { indexTree, type Catalog } from "@/lib/knowledge";
import type { KnowledgePoint } from "@/lib/types";
import { Button, ErrorBox, Input, Loading, WorkspaceIcon } from "@/components/ui";
import { BranchMap } from "./BranchMap";
import { PositionMap } from "./PositionMap";
import { PracticePanel } from "./PracticePanel";
import styles from "./map.module.css";

function ShareLink({ code, student }: { code?: string | null; student: boolean }) {
  const dialog = React.useRef<HTMLDialogElement>(null);
  const input = React.useRef<HTMLInputElement>(null);
  const [status, setStatus] = React.useState("");
  const [url, setUrl] = React.useState<URL>();
  const standard = code && /^CN-M[789][AB](-\d{2}){0,3}$/.test(code);

  function share() {
    const target = new URL("/learn", window.location.origin);
    if (code && standard) target.searchParams.set("code", code);
    setUrl(target);
    setStatus("");
    dialog.current?.showModal();
  }

  async function copy() {
    if (!url) return;
    try {
      await navigator.clipboard.writeText(url.href);
      setStatus("已复制学生版链接");
    } catch {
      input.current?.select();
      setStatus("浏览器未允许自动复制，请手动复制上方链接。");
    }
  }

  return <>
    <Button className="shrink-0" onClick={share}>{student ? "分享" : "分享给学生"}</Button>
    <dialog ref={dialog} aria-labelledby="share-heading" className="workspace-enter w-[min(92vw,28rem)] rounded-2xl bg-white p-6 text-foreground shadow-2xl backdrop:bg-slate-950/35 backdrop:backdrop-blur-sm">
      <h2 className="text-lg font-semibold" id="share-heading">分享学生版图谱</h2>
      <p className="my-3 text-sm leading-6 text-muted-foreground">任何获得链接的人都可免登录查看六册标准目录和练习。
        {standard ? "链接会按编码定位当前主题。" : code ? "自建节点仅教师可见，链接将打开全景。" : "链接将打开全景。"}
      </p>
      <Input ref={input} value={url?.href ?? ""} readOnly aria-label="学生版链接" onFocus={(e) => e.target.select()} />
      {url && (url.hostname.endsWith(".localhost") || ["localhost", "127.0.0.1", "0.0.0.0", "[::1]"].includes(url.hostname)) &&
        <p className="mt-3 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">当前地址仅本机可用。请通过学生能访问的局域网地址或学校域名打开本站，再复制链接。</p>}
      <p className="mt-3 text-sm text-primary" role="status">{status}</p>
      <div className="mt-4 flex flex-wrap items-center justify-end gap-2">
        {!student && url && <a className="mr-auto text-sm text-primary hover:underline" href={url.href} target="_blank" rel="noreferrer">预览学生版</a>}
        <Button variant="outline" onClick={() => dialog.current?.close()}>关闭</Button>
        <Button onClick={copy}>复制链接</Button>
      </div>
    </dialog>
  </>;
}

export function KnowledgeMap({ student = false }: { student?: boolean }) {
  const params = useSearchParams();
  const [catalog, setCatalog] = React.useState<Catalog>();
  const [error, setError] = React.useState("");
  const [attempt, setAttempt] = React.useState(0);
  const [query, setQuery] = React.useState("");
  const [open, setOpen] = React.useState(false);
  const field = React.useRef<HTMLInputElement>(null);
  React.useEffect(() => {
    const request = new AbortController();
    const source = student ? getStudentTree(request.signal) : api<KnowledgePoint[]>("/api/v1/knowledge/tree", { signal: request.signal });
    source.then((tree) => { if (!request.signal.aborted) setCatalog(indexTree(tree)); })
      .catch((err) => { if (!request.signal.aborted) setError(err.message); });
    return () => request.abort();
  }, [attempt, student]);

  const key = query.normalize("NFKC").toLowerCase().trim();
  const matches = React.useMemo(() => {
    if (!catalog || !key) return [];
    const tokens = key.split(/[\s/]+/);
    return catalog.entries.filter((row) => tokens.every((token) => row.searchableText.includes(token)))
      .sort((a, b) => Number(b.name.includes(key)) - Number(a.name.includes(key)) || a.name.length - b.name.length);
  }, [catalog, key]);

  const code = params.get("code");
  const selected = student ? (code ? catalog?.entries.find((row) => row.code === code) : undefined)
    : catalog?.byId.get(Number(params.get("node")));
  const id = selected?.id;
  function navigate(target?: KnowledgePoint) {
    setOpen(false);
    setQuery("");
    const url = new URL(student ? "/learn" : "/knowledge/map", window.location.origin);
    if (target) url.searchParams.set(student ? "code" : "node", student ? target.code! : String(target.id));
    if (url.href !== window.location.href) window.history.pushState(null, "", url);
  }

  if (error) return <div className="space-y-3"><ErrorBox message={error} /><Button onClick={() => { setError(""); setAttempt(attempt + 1); }}>重新加载图谱</Button></div>;
  if (!catalog) return <Loading text="正在整理知识图谱…" />;
  const leaf = selected && !selected.point.children?.length;
  const center = leaf ? selected.parents.at(-1) : selected?.point;
  const path = selected ? [...selected.parents, selected.point] : [];
  const nodes = center?.children ?? catalog.roots;

  return <div className="space-y-4">
    <header className="flex flex-wrap items-center justify-between gap-4">
      <div>
        <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">数学知识图谱</h1>
        <p className="mt-1.5 text-sm text-muted-foreground">{catalog.entries.length} 个节点 · {catalog.leaves} 个末级考点</p>
      </div>
      <div className="flex w-full flex-wrap items-center gap-2 md:w-auto">
        <div className="relative min-w-0 flex-1 basis-48 sm:w-64 sm:basis-auto" onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false); }}
          onKeyDown={(e) => { if (e.key === "Escape") { field.current?.focus(); setOpen(false); } }}>
          <Input ref={field} type="search" value={query} onFocus={() => setOpen(true)} aria-label="搜索图谱" placeholder="搜索考点、路径或编码"
            onChange={(e) => { setOpen(true); setQuery(e.target.value); }}
            onKeyDown={(e) => {
              if (e.nativeEvent.isComposing) return;
              if (e.key === "Enter" && matches[0]) navigate(matches[0].point);
              if (e.key === "ArrowDown") { e.preventDefault(); document.getElementById("map-suggestions")?.querySelector("button")?.focus(); }
            }} />
          {open && key && <div id="map-suggestions" className="workspace-enter absolute left-0 top-full z-30 mt-2 max-h-72 w-[min(85vw,27rem)] overflow-auto rounded-xl border bg-white p-2 shadow-xl sm:left-auto sm:right-0">
            <p className="px-3 py-2 text-xs text-muted-foreground" role="status">{matches.length ? `找到 ${matches.length} 个节点${matches.length > 30 ? "，显示前 30 项，请细化关键词" : ""}` : "没有匹配结果，请试试其他关键词"}</p>
            {matches.slice(0, 30).map((row) => <button key={row.id} onClick={() => navigate(row.point)} className="block w-full rounded-lg px-3 py-2 text-left hover:bg-accent">
              <span className="block text-sm font-semibold">{row.name}</span>
              <span className="text-xs text-muted-foreground">{row.parentPath || row.code}</span>
            </button>)}
          </div>}
        </div>
        {!student && <Link className="work-action shrink-0" href={selected ? `/knowledge?node=${id}` : "/knowledge"}>目录管理</Link>}
        <ShareLink code={selected?.code} student={student} />
      </div>
    </header>
    <section className={`${styles.stage} overflow-hidden rounded-2xl border bg-white shadow-sm`} aria-label="交互式知识图谱">
      <nav className="flex min-h-14 flex-wrap items-center gap-x-2 gap-y-1 border-b px-4 py-2 text-sm sm:px-6" aria-label="知识路径">
        <button className="flex items-center gap-2 font-semibold text-primary" onClick={() => navigate()}><WorkspaceIcon name="graph" className="size-5" />全景</button>
        {path.map((p) => <React.Fragment key={p.id}>
          <WorkspaceIcon name="chevron" className="size-3 text-slate-400" />
          <button className="break-all text-muted-foreground hover:text-primary last:font-semibold last:text-foreground" onClick={() => navigate(p)}>{p.name}</button>
        </React.Fragment>)}
        {selected && <button className="ml-auto rounded-lg bg-muted px-3 py-1.5 text-xs font-medium hover:bg-accent" onClick={() => navigate(selected.parents.at(-1))}>返回上级</button>}
      </nav>
      {student && leaf && selected.code && <PracticePanel key={selected.code} code={selected.code} name={selected.name} />}
      <div className={selected ? styles.explorer : undefined}>
        {selected && <PositionMap roots={catalog.roots} path={path} navigate={navigate} />}
        {nodes.length ? <BranchMap path={path} center={center} nodes={nodes} catalog={catalog} selected={leaf ? id : undefined} navigate={navigate} />
          : <p className="p-16 text-center text-sm text-muted-foreground">暂无可展示的知识点。</p>}
      </div>
      {!(student && leaf) && <div className="flex min-h-20 flex-wrap items-center justify-between gap-3 border-t px-5 py-4" aria-live="polite">
        {selected ? <>
          <div className="min-w-0 flex-1 basis-48" key={id}>
            <h2 className="workspace-enter break-words font-semibold">{selected.name}</h2>
            <p className="mt-1 break-words text-xs text-muted-foreground">{selected.code} · {leaf ? "末级考点" : `${selected.leaves} 个考点`}{selected.point.description && ` · ${selected.point.description}`}</p>
          </div>
          {student ? <Button variant="outline" onClick={() => navigate()}>回到全景</Button>
            : <Link className="work-action work-action-primary" href={`/questions?kp=${id}`}>查看直接关联题目</Link>}
        </> : <p className="text-sm text-muted-foreground">{(student ? code : params.has("node")) ? "此节点已停用或不存在，已显示全景。" : "选择册次展开章节，再选择小节查看考点。可拖动画布或使用方向键平移。"}</p>}
      </div>}
    </section>
  </div>;
}

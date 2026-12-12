"use client";

import * as React from "react";
import Link from "next/link";
import { Button, ErrorBox, Loading, WorkspaceIcon, cx } from "@/components/ui";
import { api } from "@/lib/api";
import type { KnowledgePoint } from "@/lib/types";

const grades = [
  { value: 7, label: "七年级", accent: "bg-teal-50 text-teal-800" },
  { value: 8, label: "八年级", accent: "bg-blue-50 text-blue-800" },
  { value: 9, label: "九年级", accent: "bg-violet-50 text-violet-800" },
];

function GradeCard({ grade, books, visible }: {
  grade: typeof grades[number];
  books: KnowledgePoint[];
  visible: boolean;
}) {
  const [semester, setSemester] = React.useState(books[0]?.semester);
  const chapters = books.filter((book) => book.semester === semester).flatMap((book) => book.children ?? []);
  return (
    <article className={cx("min-w-0 rounded-xl border bg-white shadow-sm xl:block", !visible && "hidden")}>
      <div className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-3 2xl:px-6 2xl:py-5">
        <h3>
          <Link href={`/knowledge?grade=${grade.value}`} className="group flex items-center gap-2 font-semibold hover:text-teal-700 2xl:text-lg">
            <span className={cx("grid size-9 place-items-center rounded-xl 2xl:size-11", grade.accent)}><WorkspaceIcon name="knowledge" /></span>
            {grade.label}
            <WorkspaceIcon name="chevron" className="size-4 text-slate-400 group-hover:text-teal-700" />
          </Link>
        </h3>
        <div role="group" aria-label={`${grade.label}册次`} className="flex rounded-lg bg-muted p-1">
          {["上", "下"].map((term) => (
            <button key={term} aria-pressed={semester === term} disabled={!books.some((book) => book.semester === term)}
              onClick={() => setSemester(term)} className="rounded-md px-3 py-1.5 text-sm font-medium text-muted-foreground hover:text-primary disabled:opacity-50 aria-pressed:bg-white aria-pressed:text-primary aria-pressed:shadow-sm">
              {term}册
            </button>
          ))}
        </div>
      </div>
      <ol key={semester} className="workspace-enter divide-y divide-slate-100 px-3 py-2 2xl:px-5" aria-label={`${grade.label}${semester ?? ""}册章节`}>
        {chapters.map((chapter, i) => (
          <li key={chapter.id}>
            <Link href={`/knowledge/map?node=${chapter.id}`} prefetch={false} className="group flex min-h-11 items-center gap-3 rounded-lg px-2 py-2 text-sm hover:bg-teal-50 hover:text-teal-800 motion-safe:transition-colors 2xl:min-h-14 2xl:text-base">
              <span className="font-mono text-xs tabular-nums text-slate-500 2xl:text-sm">{String(i + 1).padStart(2, "0")}</span>
              <span className="min-w-0 flex-1 break-words">{chapter.name}</span>
              {!!chapter.children?.length && <span className="shrink-0 text-xs text-muted-foreground 2xl:text-sm">{chapter.children.length} 节</span>}
              <WorkspaceIcon name="graph" className="size-4 shrink-0 text-slate-400 group-hover:text-teal-700 2xl:size-5" />
            </Link>
          </li>
        ))}
      </ol>
      {!chapters.length && <p className="p-5 text-sm text-muted-foreground">暂无可浏览的章节</p>}
    </article>
  );
}

export function GradeDirectory() {
  const [roots, setRoots] = React.useState<KnowledgePoint[]>();
  const [error, setError] = React.useState("");
  const [attempt, setAttempt] = React.useState(0);
  const [activeGrade, setActiveGrade] = React.useState(grades[0].value);
  React.useEffect(() => {
    const request = new AbortController();
    api<KnowledgePoint[]>("/api/v1/knowledge/tree", { signal: request.signal })
      .then((tree) => { if (!request.signal.aborted) setRoots(tree); })
      .catch((err) => { if (!request.signal.aborted) setError(err.message); });
    return () => request.abort();
  }, [attempt]);

  return (
    <section aria-labelledby="knowledge-title">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2 2xl:mb-4">
        <h2 id="knowledge-title" className="text-lg font-semibold 2xl:text-xl">年级知识点</h2>
        <Link href="/knowledge" className="text-sm font-medium text-teal-700 underline-offset-4 hover:underline">全部知识点</Link>
      </div>
      {error ? <div className="space-y-3"><ErrorBox message={error} /><Button variant="outline" onClick={() => { setError(""); setAttempt(attempt + 1); }}>重新加载目录</Button></div>
        : !roots ? <Loading text="正在加载章节…" /> : <>
          <div className="mb-3 flex gap-1 rounded-xl bg-muted p-1 xl:hidden" role="group" aria-label="选择年级">
            {grades.map(({ value, label }) => <button key={value} onClick={() => setActiveGrade(value)} aria-pressed={value === activeGrade}
              className="min-h-10 flex-1 rounded-lg text-sm font-medium aria-pressed:bg-white aria-pressed:text-primary aria-pressed:shadow-sm">{label}</button>)}
          </div>
          <div className="grid items-start gap-4 xl:grid-cols-3 2xl:gap-5">
            {grades.map((grade) => <GradeCard key={grade.value} grade={grade} visible={grade.value === activeGrade}
              books={roots.filter((book) => book.grade === grade.value && (book.semester === "上" || book.semester === "下"))} />)}
          </div>
        </>}
    </section>
  );
}

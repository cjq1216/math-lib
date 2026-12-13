"use client";

import * as React from "react";
import { MathText } from "@/components/MathText";
import { QuestionDiagram } from "@/components/QuestionDiagram";
import { Button, ErrorBox, Loading } from "@/components/ui";
import { getStudentPractice, type StudentPractice } from "@/lib/api";

const REVEALS = [["hint", "提示"], ["analysis", "解题过程"], ["answer", "参考答案"]] as const;

export function PracticePanel({ code, name }: { code: string; name: string }) {
  const [items, setItems] = React.useState<StudentPractice[]>();
  const [error, setError] = React.useState("");
  const [attempt, retry] = React.useReducer((n: number) => n + 1, 0);
  const [selected, select] = React.useState(0);
  const [revealed, reveal] = React.useState(0);
  const titleId = React.useId();
  const detailsId = React.useId();
  const panel = React.useRef<HTMLElement>(null);

  React.useEffect(() => {
    panel.current?.scrollIntoView({ block: "nearest" });
  }, []);

  React.useEffect(() => {
    const request = new AbortController();
    getStudentPractice(code, request.signal)
      .then((rows) => { if (!request.signal.aborted) setItems(rows); })
      .catch((err) => { if (!request.signal.aborted) setError(err.message); });
    return () => request.abort();
  }, [code, attempt]);

  const current = items?.[selected];
  return (
    <section ref={panel} className="border-b bg-gradient-to-b from-teal-50/80 to-white p-4 sm:p-6" aria-labelledby={titleId}>
      <div className="mx-auto max-w-4xl space-y-4">
        <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
          <h2 id={titleId} className="text-lg font-semibold tracking-tight text-slate-900 sm:text-xl">{name}</h2>
          <span className="text-sm font-medium text-teal-800">例题与练习</span>
        </div>
        {error ? (
          <div className="space-y-3">
            <ErrorBox message={error} />
            <Button variant="outline" onClick={() => { setError(""); retry(); }}>重新加载练习</Button>
          </div>
        ) : !current ? <Loading text="正在加载练习…" /> : (
          <>
            <div role="group" aria-label="练习层次" className="grid grid-cols-4 gap-1.5 rounded-xl border border-teal-100 bg-white p-1.5 sm:flex">
              {items?.map((item, i) => (
                <button key={item.level} type="button" aria-pressed={i === selected}
                  onClick={() => { if (selected !== i) { select(i); reveal(0); } }}
                  className="rounded-lg px-2 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-teal-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-teal-800 aria-pressed:bg-teal-700 aria-pressed:text-white sm:px-6">
                  {item.level}
                </button>
              ))}
            </div>
            <div key={current.level} className="workspace-enter space-y-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
              <div className="overflow-x-auto text-base leading-8 text-slate-900" aria-live="polite">
                <MathText>{current.stem}</MathText>
                {current.options.length > 0 && <ul className="mt-2 grid gap-1 text-sm sm:grid-cols-2">
                  {current.options.map((option) => <li key={option} className="rounded-lg bg-slate-50 px-3 py-1"><MathText>{option}</MathText></li>)}
                </ul>}
                {current.diagram && <QuestionDiagram src={current.diagram} />}
              </div>
              <div id={detailsId} className="space-y-2" aria-live="polite">
                {REVEALS.slice(0, revealed).map(([field, label]) => (
                  <div key={field} className="workspace-enter rounded-lg bg-teal-50 px-3 py-2.5">
                    <h3 className="text-sm font-semibold text-teal-900">{label}</h3>
                    <MathText className="mt-1 overflow-x-auto text-sm leading-7 text-slate-800">{current[field]}</MathText>
                  </div>
                ))}
              </div>
              <div className="flex flex-wrap gap-2">
                <Button aria-controls={detailsId} type="button"
                  onClick={() => reveal(revealed < REVEALS.length ? revealed + 1 : 0)}>
                  {revealed < REVEALS.length ? `查看${REVEALS[revealed][1]}` : "收起解答"}
                </Button>
              </div>
            </div>
          </>
        )}
      </div>
    </section>
  );
}

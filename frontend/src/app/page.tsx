import Link from "next/link";
import { GeometryArtwork, WorkspaceIcon } from "@/components/ui";

const QUICK_ACTIONS = [
  { href: "/questions", label: "浏览题库", description: "按题型、难度或关键词查找题目", icon: "questions" },
  { href: "/homework/new", label: "下发作业", description: "选择试卷和接收作业的班级", icon: "homework" },
  { href: "/homework", label: "录入成绩", description: "在作业详情中登记各题得分", icon: "pencil" },
  { href: "/analytics", label: "查看学情", description: "查看班级表现和薄弱知识点", icon: "analytics" },
] as const;

const GRADES = [
  { value: 7, label: "七年级" },
  { value: 8, label: "八年级" },
  { value: 9, label: "九年级" },
];

export default function Home() {
  return (
    <div className="space-y-8">
      <section aria-labelledby="workspace-title" className="relative isolate overflow-hidden rounded-2xl bg-gradient-to-br from-teal-950 to-slate-800 text-white">
        <GeometryArtwork className="workspace-geometry pointer-events-none absolute -right-32 top-0 -z-10 h-full w-auto select-none opacity-[0.35] sm:-right-16 sm:opacity-60 xl:right-0 xl:opacity-100" />
        <div className="workspace-enter px-5 py-8 sm:px-9 sm:py-11">
          <h1 id="workspace-title" className="text-3xl font-bold tracking-tight sm:text-4xl">教研工作台</h1>
          <div className="mt-6 flex flex-wrap gap-3">
            <Link href="/papers/generate" className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-teal-700 px-4 py-2.5 text-sm font-semibold transition-colors hover:bg-teal-800 focus-visible:outline-white motion-safe:transition motion-safe:active:scale-[0.98]">
              <WorkspaceIcon name="papers" className="h-[18px] w-[18px]" />
              智能组卷
            </Link>
            <Link href="/questions/new" className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-teal-200/40 bg-white/5 px-4 py-2.5 text-sm font-semibold transition-colors hover:bg-white/10 focus-visible:outline-white motion-safe:transition motion-safe:active:scale-[0.98]">
              <WorkspaceIcon name="pencil" className="h-[18px] w-[18px]" />
              录入题目
            </Link>
            <Link href="/knowledge/map" className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-teal-200/40 bg-teal-200/10 px-4 py-2.5 text-sm font-semibold text-teal-50 transition-colors hover:bg-teal-200/20 focus-visible:outline-white motion-safe:transition motion-safe:active:scale-[0.98]">
              <WorkspaceIcon name="graph" className="h-[18px] w-[18px]" />
              知识图谱
            </Link>
          </div>
        </div>
      </section>

      <div className="grid gap-8 xl:grid-cols-[minmax(0,2fr)_minmax(15rem,1fr)]">
        <section aria-labelledby="quick-actions-title">
          <h2 id="quick-actions-title" className="mb-3 text-lg font-semibold">常用操作</h2>
          <ul className="grid gap-3 sm:grid-cols-2">
            {QUICK_ACTIONS.map((action) => (
              <li key={action.href}>
                <Link href={action.href} className="group flex h-full items-center gap-3 rounded-xl border border-border bg-white p-4 shadow-sm transition-colors hover:border-teal-400 hover:bg-teal-50/40 hover:shadow-md sm:items-start motion-safe:transition motion-safe:duration-200 motion-safe:hover:-translate-y-0.5">
                  <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-teal-50 text-teal-700">
                    <WorkspaceIcon name={action.icon} />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block text-sm font-semibold group-hover:text-teal-800">{action.label}</span>
                    <span className="mt-1 block text-xs leading-5 text-muted-foreground">{action.description}</span>
                  </span>
                  <WorkspaceIcon name="chevron" className="h-4 w-4 shrink-0 self-center text-slate-400 group-hover:text-teal-700 motion-safe:transition-transform motion-safe:group-hover:translate-x-0.5" />
                </Link>
              </li>
            ))}
          </ul>
        </section>

        <section aria-labelledby="knowledge-title">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
            <h2 id="knowledge-title" className="text-lg font-semibold">年级知识点</h2>
            <Link href="/knowledge" className="rounded-sm text-sm font-medium text-teal-700 underline-offset-4 hover:text-teal-900 hover:underline">
              全部知识点
            </Link>
          </div>
          <ul className="divide-y divide-slate-200 rounded-xl border border-border bg-white px-2 py-1 shadow-sm">
            {GRADES.map((grade) => (
              <li key={grade.value} className="px-1 py-0.5">
                <Link href={`/knowledge?grade=${grade.value}`} className="group flex min-h-12 items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors hover:bg-teal-50">
                  <WorkspaceIcon name="knowledge" className="h-[18px] w-[18px] shrink-0 text-teal-700" />
                  <span className="font-medium group-hover:text-teal-800">{grade.label}</span>
                  <span className="ml-auto text-xs text-muted-foreground">上册、下册</span>
                  <WorkspaceIcon name="chevron" className="h-4 w-4 shrink-0 text-slate-400 group-hover:text-teal-700 motion-safe:transition-transform motion-safe:group-hover:translate-x-0.5" />
                </Link>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  );
}

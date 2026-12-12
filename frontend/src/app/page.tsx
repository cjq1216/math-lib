import Link from "next/link";
import { GeometryArtwork, WorkspaceIcon } from "@/components/ui";
import { GradeDirectory } from "./GradeDirectory";

const QUICK_ACTIONS = [
  { href: "/questions", label: "浏览题库", description: "按题型、难度或关键词查找题目", icon: "questions" },
  { href: "/homework/new", label: "下发作业", description: "选择试卷和接收作业的班级", icon: "homework" },
  { href: "/homework", label: "录入成绩", description: "在作业详情中登记各题得分", icon: "pencil" },
  { href: "/analytics", label: "查看学情", description: "查看班级表现和薄弱知识点", icon: "analytics" },
] as const;

export default function Home() {
  return (
    <div className="space-y-6 2xl:space-y-9">
      <section aria-labelledby="workspace-title" className="relative isolate overflow-hidden rounded-2xl bg-gradient-to-br from-teal-950 to-slate-800 text-white">
        <GeometryArtwork className="workspace-geometry pointer-events-none absolute -right-32 top-0 -z-10 h-full w-auto select-none opacity-[0.35] sm:-right-16 sm:opacity-60 xl:right-0 xl:opacity-100" />
        <div className="workspace-enter px-5 py-8 sm:px-9 sm:py-11 2xl:px-12 2xl:py-14">
          <h1 id="workspace-title" className="text-3xl font-bold tracking-tight sm:text-4xl 2xl:text-[2.625rem] 2xl:leading-tight">教研工作台</h1>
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

      <section aria-labelledby="quick-actions-title">
        <h2 id="quick-actions-title" className="mb-3 text-lg font-semibold 2xl:mb-4 2xl:text-xl">常用操作</h2>
        <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4 2xl:gap-5">
          {QUICK_ACTIONS.map((action) => (
            <li key={action.href}>
              <Link href={action.href} className="group flex h-full items-center gap-3 rounded-xl border bg-white p-4 shadow-sm hover:border-teal-400 hover:bg-teal-50/40 hover:shadow-md motion-safe:transition motion-safe:duration-200 motion-safe:hover:-translate-y-0.5 2xl:gap-4 2xl:p-6">
                <span className="grid size-10 shrink-0 place-items-center rounded-lg bg-teal-50 text-teal-700 2xl:size-12">
                  <WorkspaceIcon name={action.icon} className="size-5 2xl:size-6" />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block text-sm font-semibold group-hover:text-teal-800 2xl:text-base">{action.label}</span>
                  <span className="mt-1 block text-xs leading-5 text-muted-foreground 2xl:text-sm">{action.description}</span>
                </span>
                <WorkspaceIcon name="chevron" className="size-4 shrink-0 text-slate-400 group-hover:text-teal-700 motion-safe:transition-transform motion-safe:group-hover:translate-x-0.5" />
              </Link>
            </li>
          ))}
        </ul>
      </section>

      <GradeDirectory />
    </div>
  );
}

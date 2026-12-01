import Link from "next/link";

const MODULES = [
  { href: "/questions", title: "题库", desc: "查找、筛选和校对题目，维护题干、答案与解析。" },
  { href: "/knowledge", title: "知识点", desc: "维护知识点层级，为组卷与学情分析提供依据。" },
  { href: "/papers", title: "试卷", desc: "查看已生成试卷，调整题目或导出 Word。" },
  { href: "/classes", title: "班级与学生", desc: "管理班级、任课教师和在班学生。" },
  { href: "/homework", title: "作业与成绩", desc: "查看班级作业，按题录分或从 Excel 导入。" },
  { href: "/analytics", title: "学情分析", desc: "查看知识点掌握情况，生成薄弱点练习。" },
];

const FLOW = [
  { title: "建立知识点体系", href: "/knowledge", desc: "创建或导入知识点，供题目录入时关联。" },
  { title: "录入题目", href: "/questions/new", desc: "填写题干、答案和分值，关联知识点。" },
  { title: "智能组卷", href: "/papers/generate", desc: "选择题型、难度和知识点要求。" },
  { title: "准备班级名单", href: "/classes", desc: "创建班级并添加学生。" },
  { title: "下发作业", href: "/homework/new", desc: "选择班级和试卷，为班级布置作业。" },
  { title: "录入成绩", href: "/homework", desc: "选择对应作业，录入每位学生的每题得分。" },
  { title: "查看学情", href: "/analytics", desc: "找出薄弱知识点，生成针对性练习。" },
];

export default function Home() {
  return (
    <div className="space-y-8">
      <section className="relative overflow-hidden rounded-2xl border border-teal-100 bg-gradient-to-br from-white via-white to-teal-50 px-5 py-8 sm:px-9 sm:py-10">
        <div className="relative z-10 max-w-xl">
          <p className="text-sm font-semibold tracking-wider text-primary">初中数学 · 教研工作台</p>
          <h1 className="mt-3 text-3xl font-bold tracking-tight sm:text-4xl">数学题库与学情分析</h1>
          <p className="mt-3 text-sm leading-7 text-muted-foreground sm:text-base">
            从题目录入、组卷到成绩分析，把课堂练习和薄弱点训练放在同一个工作台。
          </p>
          <div className="mt-6 flex flex-wrap gap-2">
            <Link href="/questions/new" className="work-action work-action-primary">录入题目</Link>
            <Link href="/papers/generate" className="work-action">智能组卷</Link>
            <Link href="/homework/new" className="work-action">下发作业</Link>
          </div>
        </div>
        <svg aria-hidden="true" viewBox="0 0 280 190" className="pointer-events-none absolute -right-5 bottom-0 hidden w-64 text-teal-600/20 xl:block" fill="none" stroke="currentColor">
          <path d="M20 142h238M131 168V10M35 168l113-88 90 88M55 165c28-113 65-164 110-147 36 13 57 62 67 146" strokeWidth="1.5" />
          <circle cx="148" cy="80" r="4" fill="currentColor" />
          <circle cx="131" cy="142" r="4" fill="currentColor" />
        </svg>
      </section>

      <section aria-labelledby="modules-title">
        <h2 id="modules-title" className="mb-3 text-lg font-semibold">常用模块</h2>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {MODULES.map((module) => (
            <Link
              key={module.href}
              href={module.href}
              className="rounded-lg border border-border bg-background p-4 transition-colors hover:border-primary"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold">{module.title}</span>
                <span aria-hidden="true" className="text-primary">→</span>
              </div>
              <p className="mt-1 text-sm leading-6 text-muted-foreground">{module.desc}</p>
            </Link>
          ))}
        </div>
      </section>

      <section aria-labelledby="guide-title" className="rounded-xl border border-border bg-background p-5 sm:p-6">
        <h2 id="guide-title" className="text-lg font-semibold">首次使用指南</h2>
        <ol className="mt-4 grid gap-x-6 gap-y-4 sm:grid-cols-2 xl:grid-cols-3">
          {FLOW.map((step, index) => (
            <li key={step.title} className="flex items-start gap-3">
              <span aria-hidden="true" className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-accent text-xs font-semibold text-accent-foreground">{index + 1}</span>
              <div>
                <Link href={step.href} className="rounded-sm font-medium hover:text-primary hover:underline">{step.title}</Link>
                <p className="mt-0.5 text-sm leading-6 text-muted-foreground">{step.desc}</p>
              </div>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}

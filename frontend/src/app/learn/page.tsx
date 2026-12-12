import { Suspense } from "react";
import { KnowledgeMap } from "@/components/knowledge/KnowledgeMap";
import { Loading, WorkspaceIcon } from "@/components/ui";

export const metadata = { title: "初中数学知识图谱 · 学生版" };

export default function StudentMapPage() {
  return (
    <main className="workspace-frame px-3 pb-8 sm:px-6 2xl:px-[clamp(2rem,3vw,5rem)]">
      <div className="mb-5 flex items-center gap-2 border-b py-4 text-sm font-semibold text-teal-800">
        <WorkspaceIcon name="brand" className="size-6" />初中数学
        <span className="ml-auto rounded-full bg-teal-100 px-3 py-1 text-xs">学生版 · 只读</span>
      </div>
      <Suspense fallback={<Loading />}><KnowledgeMap student /></Suspense>
    </main>
  );
}

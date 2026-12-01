"use client";

import * as React from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { api, http, qs } from "@/lib/api";
import {
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  ErrorBox,
  Input,
  Label,
  Loading,
  Select,
  useToast,
} from "@/components/ui";
import { usePagedList } from "@/lib/usePagedList";
import type { ClassItem, PaperSummary } from "@/lib/types";

/** useSearchParams 必须在 Suspense 边界内，否则 Next 构建会报错 */
export default function NewHomeworkPage() {
  return (
    <React.Suspense fallback={<Loading />}>
      <NewHomeworkWithPreset />
    </React.Suspense>
  );
}

function NewHomeworkWithPreset() {
  const preset = useSearchParams()?.get("paper_id") ?? "";
  return <NewHomeworkForm key={preset} preset={preset} />;
}

function NewHomeworkForm({ preset }: { preset: string }) {
  const router = useRouter();
  const { show, node } = useToast();

  const [paperKeyword, setPaperKeyword] = React.useState("");
  const [paperPage, setPaperPage] = React.useState(1);
  const { items: papers, total: paperTotal, lastPage, loading: papersLoading, error: papersError, refresh: refreshPapers } =
    usePagedList<PaperSummary>("/api/v1/papers/", { keyword: paperKeyword.trim() }, paperPage, setPaperPage);
  const [selectedPaper, setSelectedPaper] = React.useState<PaperSummary | null>(null);
  const [presetLoading, setPresetLoading] = React.useState(Boolean(preset));
  const [presetError, setPresetError] = React.useState("");
  const [classes, setClasses] = React.useState<ClassItem[]>([]);
  const [classLoading, setClassLoading] = React.useState(true);
  const [classError, setClassError] = React.useState("");

  const [title, setTitle] = React.useState("");
  const [hwType, setHwType] = React.useState("homework");
  const [dueAt, setDueAt] = React.useState("");
  const [selectedClasses, setSelectedClasses] = React.useState<number[]>([]);
  const [saving, setSaving] = React.useState(false);

  React.useEffect(() => {
    const request = new AbortController();
    api<ClassItem[]>("/api/v1/classes/", { signal: request.signal })
      .then((items) => { if (!request.signal.aborted) setClasses(items); })
      .catch((e) => {
        if (!request.signal.aborted) setClassError(e instanceof Error ? e.message : "加载班级失败");
      })
      .finally(() => { if (!request.signal.aborted) setClassLoading(false); });
    return () => request.abort();
  }, []);

  React.useEffect(() => {
    if (!preset) return;
    const id = Number(preset);
    if (!/^\d+$/.test(preset) || !Number.isSafeInteger(id) || id <= 0) {
      setPresetError("预选试卷编号无效，请重新选择试卷");
      setPresetLoading(false);
      return;
    }
    const request = new AbortController();
    api<PaperSummary[]>(`/api/v1/papers/${qs({ paper_id: id, limit: 1 })}`, { signal: request.signal })
      .then(([paper]) => {
        if (request.signal.aborted) return;
        if (!paper) {
          setPresetError("预选试卷不存在，请重新选择试卷");
          return;
        }
        setSelectedPaper(paper);
        setTitle((current) => current || `${paper.title} · 作业`);
      })
      .catch((e) => {
        if (!request.signal.aborted) setPresetError(e instanceof Error ? e.message : "加载预选试卷失败");
      })
      .finally(() => { if (!request.signal.aborted) setPresetLoading(false); });
    return () => request.abort();
  }, [preset]);

  const pinnedPaper = selectedPaper && !papers.some((paper) => paper.id === selectedPaper.id) ? selectedPaper : null;

  async function submit() {
    if (!title.trim()) return show("请填写作业标题", "error");
    if (!selectedPaper) return show("请选择试卷", "error");
    if (selectedClasses.length === 0) return show("请至少选择一个班级", "error");

    setSaving(true);
    try {
      const r = await http.post<{ id: number }>("/api/v1/homework/", {
        title: title.trim(),
        type: hwType,
        paper_id: selectedPaper.id,
        class_ids: selectedClasses,
        due_at: dueAt ? new Date(dueAt).toISOString() : null,
      });
      show("作业已下发", "success");
      router.push(`/homework/${r.id}`);
    } catch (e) {
      show(e instanceof Error ? e.message : "下发失败", "error");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <h1 className="text-2xl font-bold">下发作业</h1>

      <Card>
        <CardHeader>
          <CardTitle>作业信息</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div>
            <Label>标题</Label>
            <Input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="如：第九周有理数练习" />
          </div>

          <div>
            <div className="space-y-2">
              <Label htmlFor="homework-paper-search">搜索试卷</Label>
              <Input
                id="homework-paper-search"
                type="search"
                placeholder="按试卷标题搜索"
                value={paperKeyword}
                onChange={(e) => { setPaperKeyword(e.target.value); setPaperPage(1); }}
              />
              <Label htmlFor="homework-paper">选择试卷</Label>
              <Select
                id="homework-paper"
                disabled={presetLoading}
                value={selectedPaper?.id ?? ""}
                onChange={(e) => {
                  const id = Number(e.target.value);
                  setSelectedPaper(papers.find((paper) => paper.id === id) ?? (pinnedPaper?.id === id ? pinnedPaper : null));
                  setPresetError("");
                }}
              >
                <option value="">{presetLoading ? "正在加载预选试卷…" : "请选择"}</option>
                {pinnedPaper && (
                  <option value={pinnedPaper.id}>{pinnedPaper.title}（已选，不在本页）</option>
                )}
                {papers.map((paper) => (
                  <option key={paper.id} value={paper.id}>
                    {paper.title}（{paper.question_count ?? 0} 题 / {paper.total_score} 分）
                  </option>
                ))}
              </Select>
              {presetError && <div role="alert"><ErrorBox message={presetError} /></div>}
              {papersError ? (
                <div className="space-y-2">
                  <div role="alert"><ErrorBox message={papersError} /></div>
                  <Button type="button" size="sm" variant="outline" onClick={refreshPapers}>重试加载试卷</Button>
                </div>
              ) : (
                <p role="status" className="text-sm text-muted-foreground">
                  {papersLoading ? "正在加载试卷…" : paperTotal > 0
                    ? `共 ${paperTotal} 份试卷 · 第 ${paperPage} / ${lastPage} 页`
                    : paperKeyword.trim() ? "没有符合条件的试卷" : "还没有试卷，请先到「组卷」生成"}
                </p>
              )}
              {(lastPage > 1 || (papersLoading && paperPage > 1)) && !papersError && (
                <nav aria-label="试卷分页" className="flex gap-2">
                  <Button type="button" size="sm" variant="outline" disabled={papersLoading || paperPage <= 1} onClick={() => setPaperPage(paperPage - 1)}>上一页</Button>
                  <Button type="button" size="sm" variant="outline" disabled={papersLoading || paperPage >= lastPage} onClick={() => setPaperPage(paperPage + 1)}>下一页</Button>
                </nav>
              )}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <Label>类型</Label>
              <select
                className="w-full rounded-md border border-border bg-background px-3 py-2 text-sm"
                value={hwType}
                onChange={(e) => setHwType(e.target.value)}
              >
                <option value="homework">课后作业</option>
                <option value="quiz">测验</option>
              </select>
            </div>
            <div>
              <Label>截止时间（可选）</Label>
              <Input type="datetime-local" value={dueAt} onChange={(e) => setDueAt(e.target.value)} />
            </div>
          </div>

          <div>
            <Label>下发班级</Label>
            <div className="space-y-1 rounded-md border border-border p-3">
              {classLoading ? <Loading /> : classError ? (
                <div role="alert"><ErrorBox message={classError} /></div>
              ) : classes.length === 0 ? (
                <p className="text-sm text-muted-foreground">还没有班级，请先到「班级」页创建</p>
              ) : null}
              {classes.map((c) => (
                <label key={c.id} className="flex cursor-pointer items-center gap-2 py-1 text-sm">
                  <input
                    type="checkbox"
                    className="h-4 w-4"
                    checked={selectedClasses.includes(c.id)}
                    onChange={(e) =>
                      setSelectedClasses((prev) =>
                        e.target.checked ? [...prev, c.id] : prev.filter((x) => x !== c.id),
                      )
                    }
                  />
                  {c.name}
                  <span className="text-xs text-muted-foreground">
                    （{c.grade} 年级 {c.semester}册）
                  </span>
                </label>
              ))}
            </div>
          </div>

          <Button className="w-full" size="lg" onClick={submit} disabled={saving || presetLoading || classLoading}>
            {saving ? "下发中..." : "确认下发"}
          </Button>
        </CardContent>
      </Card>

      {node}
    </div>
  );
}

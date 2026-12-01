"use client";

import * as React from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { http } from "@/lib/api";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Empty,
  ErrorBox,
  Input,
  Label,
  Loading,
  useToast,
} from "@/components/ui";
import type {
  HomeworkDetail,
  HomeworkResultItem,
  ImportErrorItem,
  PaperDetail,
} from "@/lib/types";

interface StudentScoreState {
  totalScore: string;
  timeSpent: string;
  questionScores: Record<number, string>; // paper_question_id -> score
  dirty: boolean;
}

function scoreDraftFromResult(result?: HomeworkResultItem): StudentScoreState {
  const questionScores: Record<number, string> = {};
  for (const detail of result?.question_results ?? []) {
    questionScores[detail.paper_question_id] = String(detail.score);
  }
  return {
    totalScore: result?.question_results?.length || result?.total_score == null ? "" : String(result.total_score),
    timeSpent: result?.time_spent_minutes == null ? "" : String(result.time_spent_minutes),
    questionScores,
    dirty: false,
  };
}

export default function HomeworkDetailPage() {
  const params = useParams<{ id: string }>();
  const id = params?.id;
  const { show, node } = useToast();

  const [hw, setHw] = React.useState<HomeworkDetail | null>(null);
  const [paper, setPaper] = React.useState<PaperDetail | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState("");

  // student_id -> scoring state
  const [scoreMap, setScoreMap] = React.useState<Record<number, StudentScoreState>>({});
  const [expandedStudentId, setExpandedStudentId] = React.useState<number | null>(null);
  const [savingId, setSavingId] = React.useState<number | null>(null);
  const [importing, setImporting] = React.useState(false);
  const [scoreErrors, setScoreErrors] = React.useState<Record<number, string>>({});
  const hasDrafts = Object.values(scoreMap).some((draft) => draft.dirty);
  const busy = savingId !== null || importing;
  const [importErrors, setImportErrors] = React.useState<ImportErrorItem[]>([]);

  const reload = React.useCallback(() => {
    if (!id) return;
    setLoading(true);
    http
      .get<HomeworkDetail>(`/api/v1/homework/${id}`)
      .then(async (h) => {
        setHw(h);
        const p = await http.get<PaperDetail>(`/api/v1/papers/${h.paper_id}`).catch(() => null);
        setPaper(p);

        const resultsByStudent = new Map(h.results.map((result) => [result.student_id, result]));
        const initialMap: Record<number, StudentScoreState> = {};
        for (const student of h.target_students) {
          initialMap[student.student_id] = scoreDraftFromResult(resultsByStudent.get(student.student_id));
        }
        setScoreErrors({});
        setScoreMap(initialMap);
        setError("");
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, [id]);

  React.useEffect(reload, [reload]);

  function changeQuestionScore(studentId: number, paperQuestionId: number, value: string) {
    setScoreMap((previous) => {
      const current = previous[studentId];
      const questionScores = { ...current.questionScores };
      if (value === "") delete questionScores[paperQuestionId];
      else questionScores[paperQuestionId] = value;
      return { ...previous, [studentId]: { ...current, questionScores, dirty: true } };
    });
  }

  async function saveScores(studentIds: number[], batch = false) {
    if (!hw || busy || studentIds.length === 0) return;
    setSavingId(batch ? -1 : studentIds[0]);
    const saved: HomeworkResultItem[] = [];
    const failures: Record<number, string> = {};
    const previousResults = new Map(hw.results.map((result) => [result.student_id, result]));

    try {
      for (const studentId of studentIds) {
        const draft = scoreMap[studentId];
        const old = previousResults.get(studentId);
        const previousDetails = new Map(old?.question_results?.map((result) => [result.paper_question_id, result]));
        const details = Object.entries(draft.questionScores).map(([id, value]) => {
          const paperQuestionId = Number(id);
          const score = Number(value);
          const previous = previousDetails.get(paperQuestionId);
          return {
            paper_question_id: paperQuestionId,
            score,
            answer_text: previous?.answer_text,
            time_spent_seconds: previous?.time_spent_seconds,
            is_correct: previous?.score === score ? previous.is_correct : undefined,
          };
        });
        try {
          if (!details.length && draft.totalScore === "") throw new Error("请填写总分或至少一道小题得分。");
          const result = await http.post<HomeworkResultItem>(`/api/v1/homework/${hw.id}/results`, {
            student_id: studentId,
            time_spent_minutes: draft.timeSpent === "" ? null : Number(draft.timeSpent),
            ...(details.length ? { question_results: details } : { total_score: Number(draft.totalScore) }),
          });
          saved.push(result);
          failures[studentId] = "";
        } catch (err) {
          failures[studentId] = err instanceof Error ? err.message : "保存失败";
        }
      }
      if (saved.length) {
        const savedIds = new Set(saved.map((result) => result.student_id));
        setHw((previous) => previous && {
          ...previous,
          results: [...previous.results.filter((result) => !savedIds.has(result.student_id)), ...saved],
        });
        setScoreMap((previous) => {
          const updated = { ...previous };
          for (const result of saved) updated[result.student_id] = scoreDraftFromResult(result);
          return updated;
        });
      }
      setScoreErrors((previous) => ({ ...previous, ...failures }));
      const failed = studentIds.length - saved.length;
      show(failed ? `已保存 ${saved.length} 人，${failed} 人未保存；请查看对应行。` : `已保存 ${saved.length} 人的成绩，学情已更新。`, failed ? "error" : "success");
    } finally {
      setSavingId(null);
    }
  }

  async function importResults(file: File) {
    if (hasDrafts && !confirm("导入将刷新成绩表并丢弃未保存的录分。确定继续？")) return;
    setImporting(true);
    try {
      setImportErrors([]);
      const r = await http.upload<{
        created: number;
        updated: number;
        errors: ImportErrorItem[];
      }>(`/api/v1/homework/${id}/import-results`, file);

      if (r.errors && r.errors.length > 0) {
        setImportErrors(r.errors);
        show(`导入完成：成功 ${r.created + r.updated} 条，${r.errors.length} 行有错`, "error");
      } else {
        show(`导入成功：新增 ${r.created}，更新 ${r.updated}，学情已自动重算`, "success");
      }
      if (r.created + r.updated > 0) reload();
    } catch (e) {
      show(e instanceof Error ? e.message : "导入失败", "error");
    } finally {
      setImporting(false);
    }
  }

  if (loading) return <Loading />;
  if (error) return <ErrorBox message={error} />;
  if (!hw) return null;

  const students = hw.target_students || [];
  const paperQuestions = hw.paper_questions || [];
  const resultsByStudent = new Map(hw.results.map((result) => [result.student_id, result]));
  const filledCount = hw.results.filter((result) => result.total_score != null).length;
  const maxScore = paperQuestions.length ? paperQuestions.reduce((total, item) => total + item.score, 0) : paper?.total_score;

  return (
    <div className="space-y-4">
      {/* 顶部标题与操作 */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-2xl font-bold">{hw.title}</h1>
            <Badge tone="info">名单快照</Badge>
          </div>
          <p className="text-sm text-muted-foreground mt-1">
            试卷：{paper?.title ?? `#${hw.paper_id}`} · 满分 {maxScore ?? "—"} 分 · 共{" "}
            {paperQuestions.length} 题 · 已录入 {filledCount}/{students.length} 人
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => void http.download(`/api/v1/homework/${id}/template`, `homework_${id}_template.xlsx`).catch((err) =>
              show(err instanceof Error ? err.message : "下载失败", "error"),
            )}
          >
            下载成绩录入模板 (带快照名单)
          </Button>
          <Button
            size="sm"
            onClick={() => void saveScores(students.filter((student) => scoreMap[student.student_id].dirty).map((student) => student.student_id), true)}
            disabled={busy || !hasDrafts}
          >
            {savingId === -1 ? "正在保存…" : "保存全部更改"}
          </Button>
        </div>
      </div>

      {/* Excel 导入卡片 */}
      <Card>
        <CardHeader className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <CardTitle>Excel 成绩导入</CardTitle>
            <p className="text-xs text-muted-foreground mt-0.5">
              支持按题填写分值或对错符号（如 √、×、对、错）。有效行保存后会更新学情。
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Label htmlFor="homework-results-file" className="mb-0 shrink-0 text-sm">{importing ? "正在导入…" : "选择文件："}</Label>
            <input
              id="homework-results-file"
              type="file"
              accept=".xlsx"
              disabled={busy}
              className="min-w-0 text-sm"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) importResults(f);
                e.target.value = "";
              }}
            />
          </div>
        </CardHeader>

        {importErrors.length > 0 && (
          <CardContent className="border-t border-destructive/20 bg-destructive/5 pt-4">
            <div className="text-sm font-medium text-destructive mb-2">
              导入错误提示（共 {importErrors.length} 处）：
            </div>
            <div className="max-h-40 overflow-y-auto space-y-1 text-xs text-destructive">
              {importErrors.map((err, i) => (
                <div key={i} className="flex gap-2">
                  <span className="font-semibold">第 {err.row} 行</span>
                  {err.column && <span>[{err.column}]</span>}
                  <span>{err.message}</span>
                </div>
              ))}
            </div>
          </CardContent>
        )}
      </Card>

      {/* 成绩录入主表格 */}
      <Card>
        <CardHeader>
          <CardTitle>学生成绩花名册（下发名单快照）</CardTitle>
          <p className="mt-1 text-sm text-muted-foreground">可填写总分，或按题录入后自动求和。尚未录分请留空，得 0 分请填写 0。</p>
        </CardHeader>
        <CardContent>
          {students.length === 0 ? (
            <Empty text="该作业下发名单中暂无学生" />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[44rem] text-sm">
                <thead>
                  <tr className="border-b border-border text-left text-xs text-muted-foreground">
                    <th className="py-2.5 px-2">学号</th>
                    <th className="py-2.5 px-2">姓名</th>
                    <th className="py-2.5 px-2">下发时班级</th>
                    <th className="w-32 py-2.5 px-2">总分 / 满分</th>
                    <th className="w-24 py-2.5 px-2">百分比</th>
                    <th className="w-28 py-2.5 px-2">用时(分)</th>
                    <th className="py-2.5 px-2 text-right">小题明细 / 操作</th>
                  </tr>
                </thead>
                <tbody>
                  {students.map((s) => {
                    const sid = s.student_id;
                    const st = scoreMap[sid];
                    const isExpanded = expandedStudentId === sid;
                    const res = resultsByStudent.get(sid);
                    const hasDetails = Object.keys(st.questionScores).length > 0;
                    const visibleTotal = hasDetails
                      ? String(Number(Object.values(st.questionScores).reduce((sum, value) => sum + Number(value), 0).toFixed(8)))
                      : st.totalScore;

                    return (
                      <React.Fragment key={sid}>
                        <tr className="border-b border-border hover:bg-muted/30">
                          <td className="py-2 px-2 font-mono text-xs">{s.student_no ?? "-"}</td>
                          <td className="py-2 px-2 font-medium">
                            <Link
                              href={`/analytics/students/${sid}`}
                              className="text-primary hover:underline"
                            >
                              {s.name}
                            </Link>
                          </td>
                          <td className="py-2 px-2 text-xs text-muted-foreground">
                            {s.class_name ?? "未指定"}
                          </td>
                          <td className="py-2 px-2">
                            <Input
                              type="number"
                              step="any"
                              min={0}
                              max={maxScore}
                              value={visibleTotal}
                              readOnly={hasDetails}
                              disabled={busy}
                              aria-label={`${s.name}总分${hasDetails ? "（按题汇总）" : ""}`}
                              className="h-8 text-sm read-only:bg-muted"
                              onChange={(e) =>
                                setScoreMap((prev) => ({
                                  ...prev,
                                  [sid]: { ...prev[sid], totalScore: e.target.value, dirty: true },
                                }))
                              }
                            />
                          </td>
                          <td className="py-2 px-2 text-xs font-semibold">
                            {res?.percentage != null ? `${Math.round(res.percentage)}%` : "-"}
                          </td>
                          <td className="py-2 px-2">
                            <Input
                              type="number"
                              min={0}
                              aria-label={`${s.name}用时（分钟）`}
                              disabled={busy}
                              value={st.timeSpent}
                              placeholder="可选"
                              className="h-8 text-sm"
                              onChange={(e) =>
                                setScoreMap((prev) => ({
                                  ...prev,
                                  [sid]: { ...prev[sid], timeSpent: e.target.value, dirty: true },
                                }))
                              }
                            />
                          </td>
                          <td className="py-2 px-2 text-right space-x-2">
                            {paperQuestions.length > 0 && (
                              <Button
                                variant="outline"
                                size="sm"
                                className="h-8 px-2 text-xs"
                                aria-expanded={isExpanded}
                                onClick={() => setExpandedStudentId(isExpanded ? null : sid)}
                              >
                                {isExpanded ? "收起小题" : "按题录入"}
                              </Button>
                            )}
                            <Button
                              size="sm"
                              className="h-8 px-3 text-xs"
                              disabled={busy || !st.dirty}
                              onClick={() => void saveScores([sid])}
                            >
                              {savingId === sid ? "保存中…" : "保存"}
                            </Button>
                            {st.dirty && (
                              <Button size="sm" variant="ghost" disabled={busy} onClick={() => {
                                setScoreMap((previous) => ({ ...previous, [sid]: scoreDraftFromResult(res) }));
                                setScoreErrors((previous) => ({ ...previous, [sid]: "" }));
                              }}>撤销</Button>
                            )}
                            {scoreErrors[sid] && <p role="alert" className="mt-1 text-xs text-destructive">{scoreErrors[sid]}</p>}
                          </td>
                        </tr>

                        {/* 展开的按题录入面板 */}
                        {isExpanded && paperQuestions.length > 0 && (
                          <tr className="bg-muted/20">
                            <td colSpan={7} className="p-3 border-b border-border">
                              <div className="space-y-2">
                                <div className="flex items-center justify-between text-xs font-medium">
                                  <span>{s.name} 的小题得分（已填写的小题自动计入总分）</span>
                                  <span className="text-muted-foreground">
                                    共 {paperQuestions.length} 道题
                                  </span>
                                </div>
                                <div className="grid grid-cols-2 sm:grid-cols-4 md:grid-cols-6 lg:grid-cols-8 gap-2 pt-1">
                                  {paperQuestions.map((pq) => {
                                    const val = st.questionScores[pq.id] ?? "";
                                    return (
                                      <div
                                        key={pq.id}
                                        className="rounded border border-border bg-background p-2 text-xs space-y-1"
                                      >
                                        <div className="flex justify-between text-muted-foreground">
                                          <span>第 {pq.display_order} 题</span>
                                          <span>{pq.score}分</span>
                                        </div>
                                        <Input
                                          type="number"
                                          step="any"
                                          min={0}
                                          max={pq.score}
                                          disabled={busy}
                                          aria-label={`${s.name}第 ${pq.display_order} 题得分`}
                                          placeholder={`0-${pq.score}`}
                                          className="h-7 text-xs px-1.5"
                                          value={val}
                                          onChange={(e) => changeQuestionScore(sid, pq.id, e.target.value)}
                                        />
                                      </div>
                                    );
                                  })}
                                </div>
                              </div>
                            </td>
                          </tr>
                        )}
                      </React.Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      {node}
    </div>
  );
}

"use client";

import * as React from "react";
import Link from "next/link";
import { api, qs } from "@/lib/api";
import {
  Badge,
  Button,
  Card,
  Empty,
  ErrorBox,
  Input,
  Label,
  Loading,
  Select,
} from "@/components/ui";
import { MathText } from "@/components/MathText";
import {
  DIFFICULTY_LABEL,
  QUESTION_TYPE_LABEL,
  type KnowledgePoint,
  type Question,
} from "@/lib/types";

const PAGE_SIZE = 20;
const EMPTY_FILTERS = { keyword: "", qtype: "", difficulty: "", kpId: "", isVerified: "" };

export default function QuestionsPage() {
  const [items, setItems] = React.useState<Question[]>([]);
  const [total, setTotal] = React.useState(0);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState("");
  const [page, setPage] = React.useState(1);
  const [filters, setFilters] = React.useState(EMPTY_FILTERS);
  const [revision, setRevision] = React.useState(0);
  const [kps, setKps] = React.useState<KnowledgePoint[] | null>(null);
  const [kpError, setKpError] = React.useState(false);
  const [kpRevision, setKpRevision] = React.useState(0);
  const hasFilters = Object.values(filters).some(Boolean);
  const { keyword, qtype, difficulty, kpId, isVerified } = filters;

  React.useEffect(() => {
    const request = new AbortController();
    setKpError(false);
    api<KnowledgePoint[]>("/api/v1/knowledge/", { signal: request.signal })
      .then((points) => { if (!request.signal.aborted) setKps(points); })
      .catch(() => { if (!request.signal.aborted) setKpError(true); });
    return () => request.abort();
  }, [kpRevision]);

  React.useEffect(() => {
    const request = new AbortController();
    setLoading(true);
    setError("");
    const timer = window.setTimeout(async () => {
      try {
        const result = await api<{ items: Question[]; total: number }>(
          `/api/v1/questions/${qs({
            keyword: keyword.trim(),
            question_type: qtype,
            difficulty,
            knowledge_point_id: kpId,
            is_verified: isVerified === "" ? undefined : isVerified === "true",
            skip: (page - 1) * PAGE_SIZE,
            limit: PAGE_SIZE,
          })}`,
          { signal: request.signal },
        );
        if (request.signal.aborted) return;
        const lastPage = Math.max(1, Math.ceil(result.total / PAGE_SIZE));
        if (page > lastPage) {
          setPage(lastPage);
          return;
        }
        setItems(result.items);
        setTotal(result.total);
        setLoading(false);
      } catch (err) {
        if (request.signal.aborted) return;
        setError(err instanceof Error ? err.message : "读取题目失败");
        setLoading(false);
      }
    }, 250);
    return () => {
      window.clearTimeout(timer);
      request.abort();
    };
  }, [keyword, qtype, difficulty, kpId, isVerified, page, revision]);

  function changeFilter(name: keyof typeof EMPTY_FILTERS, value: string) {
    setFilters((previous) => ({ ...previous, [name]: value }));
    setPage(1);
  }

  function clearFilters() {
    setFilters(EMPTY_FILTERS);
    setPage(1);
  }

  function goToPage(nextPage: number) {
    setPage(nextPage);
    document.getElementById("question-results")?.focus();
  }

  const lastPage = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const firstItem = (page - 1) * PAGE_SIZE + 1;

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">题库</h1>
          <p className="mt-1 text-sm text-muted-foreground">查找与校对题目，也可以录入或从试卷导入新题。</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link href="/questions/import" className="work-action">试卷切题导入</Link>
          <Link href="/questions/new" className="work-action work-action-primary">＋ 手动录题</Link>
        </div>
      </header>

      <Card className="p-4 sm:p-5">
        <div className="mb-3 flex items-center justify-between gap-2">
          <h2 className="text-base font-semibold">筛选题目</h2>
          {hasFilters && <Button type="button" size="sm" variant="ghost" onClick={clearFilters}>清空筛选</Button>}
        </div>
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-3 xl:grid-cols-6">
          <div className="col-span-2 min-w-0">
            <Label htmlFor="question-keyword">题干关键词</Label>
            <Input id="question-keyword" type="search" placeholder="搜索题干" value={keyword} onChange={(e) => changeFilter("keyword", e.target.value)} />
          </div>
          <div className="min-w-0">
            <Label htmlFor="question-type">题型</Label>
            <Select id="question-type" value={qtype} onChange={(e) => changeFilter("qtype", e.target.value)}>
              <option value="">全部题型</option>
              {Object.entries(QUESTION_TYPE_LABEL).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </Select>
          </div>
          <div className="min-w-0">
            <Label htmlFor="question-difficulty">难度</Label>
            <Select id="question-difficulty" value={difficulty} onChange={(e) => changeFilter("difficulty", e.target.value)}>
              <option value="">全部难度</option>
              {[1, 2, 3, 4, 5].map((value) => <option key={value} value={value}>{DIFFICULTY_LABEL[value]}</option>)}
            </Select>
          </div>
          <div className="min-w-0">
            <Label htmlFor="question-knowledge">知识点</Label>
            <Select id="question-knowledge" value={kpId} disabled={!kps} onChange={(e) => changeFilter("kpId", e.target.value)}>
              <option value="">{kpError ? "加载失败" : kps ? "全部知识点" : "加载中…"}</option>
              {kps?.map((point) => <option key={point.id} value={point.id}>{point.name}</option>)}
            </Select>
          </div>
          <div className="min-w-0">
            <Label htmlFor="question-verified">校对状态</Label>
            <Select id="question-verified" value={isVerified} onChange={(e) => changeFilter("isVerified", e.target.value)}>
              <option value="">全部状态</option>
              <option value="true">已校对</option>
              <option value="false">待校对</option>
            </Select>
          </div>
        </div>
        {kpError && (
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <p role="alert" className="text-sm text-destructive">无法加载知识点，其他筛选仍可使用。</p>
            <Button type="button" size="sm" variant="outline" onClick={() => setKpRevision((value) => value + 1)}>
              重试加载知识点
            </Button>
          </div>
        )}
      </Card>

      <section aria-labelledby="question-results">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 id="question-results" tabIndex={-1} className="text-base font-semibold">
            搜索结果
            {!error && !loading && <span className="ml-2 text-sm font-normal text-muted-foreground">共 {total} 题</span>}
          </h2>
          <Button type="button" size="sm" variant="outline" disabled={loading} onClick={() => setRevision((value) => value + 1)}>
            {error ? "重试加载" : "刷新结果"}
          </Button>
        </div>

        {error ? (
          <div role="alert"><ErrorBox message={error} /></div>
        ) : loading ? (
          <div role="status"><Loading /></div>
        ) : items.length === 0 ? (
          <Card>
            <Empty
              text={hasFilters ? "没有符合当前筛选条件的题目" : "题库里还没有题目"}
              action={hasFilters
                ? <Button type="button" variant="outline" onClick={clearFilters}>清空筛选</Button>
                : <Link href="/questions/new" className="work-action work-action-primary">录入第一道题</Link>}
            />
          </Card>
        ) : (
          <ul className="space-y-3">
            {items.map((question) => (
              <li key={question.id}>
                <Link href={`/questions/${question.id}/edit`} className="block rounded-lg border border-border bg-background p-4 transition-colors hover:border-primary">
                  <div className="mb-2 flex flex-wrap items-center gap-2 text-xs">
                    <span className="font-medium text-muted-foreground">#{question.id}</span>
                    <Badge>{QUESTION_TYPE_LABEL[question.question_type] ?? question.question_type}</Badge>
                    <Badge tone={question.difficulty >= 4 ? "danger" : question.difficulty <= 2 ? "success" : "warning"}>
                      难度 {question.difficulty}
                    </Badge>
                    <Badge tone="info">{question.total_score} 分</Badge>
                    <Badge tone={question.is_verified ? "success" : "warning"}>{question.is_verified ? "已校对" : "待校对"}</Badge>
                  </div>
                  <MathText className="line-clamp-3 break-words text-sm leading-relaxed">{question.stem}</MathText>
                </Link>
              </li>
            ))}
          </ul>
        )}

        {lastPage > 1 && !error && (
          <nav aria-label="题库分页" className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-background p-3">
            <span className="text-sm text-muted-foreground" role="status">
              {loading ? "正在加载题目…" : `第 ${page} / ${lastPage} 页 · 第 ${firstItem}–${firstItem + items.length - 1} 题`}
            </span>
            <div className="flex gap-2">
              <Button type="button" variant="outline" disabled={loading || page === 1} onClick={() => goToPage(page - 1)}>上一页</Button>
              <Button type="button" variant="outline" disabled={loading || page >= lastPage} onClick={() => goToPage(page + 1)}>下一页</Button>
            </div>
          </nav>
        )}
      </section>
    </div>
  );
}

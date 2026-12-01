"use client";

import * as React from "react";
import Link from "next/link";
import {
  Badge,
  Button,
  Card,
  Empty,
  ErrorBox,
  Input,
  Loading,
  Select,
} from "@/components/ui";
import { PAGE_SIZE, usePagedList } from "@/lib/usePagedList";
import type { Student } from "@/lib/types";

type StatusFilter = "all" | "active" | "disabled";

export default function StudentsPage() {
  const [page, setPage] = React.useState(1);

  const [keyword, setKeyword] = React.useState("");
  const [grade, setGrade] = React.useState<string>("");
  const [status, setStatus] = React.useState<StatusFilter>("active");

  const { items, total, lastPage, loading, error, refresh } = usePagedList<Student>(
    "/api/v1/students/",
    { keyword: keyword.trim(), grade, is_active: status === "all" ? "all" : status === "active" },
    page,
    setPage,
  );
  const firstItem = (page - 1) * PAGE_SIZE + 1;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">学生</h1>
        <div className="flex gap-2">
          <Link href="/students/import">
            <Button variant="outline">批量导入</Button>
          </Link>
          <Link href="/students/new">
            <Button>+ 新建学生</Button>
          </Link>
        </div>
      </div>

      <Card className="p-4">
        <div className="grid gap-3 md:grid-cols-4">
          <Input
            aria-label="搜索姓名或学号"
            type="search"
            placeholder="搜索姓名 / 学号"
            value={keyword}
            onChange={(e) => { setKeyword(e.target.value); setPage(1); }}
          />
          <Select aria-label="年级" value={grade} onChange={(e) => { setGrade(e.target.value); setPage(1); }}>
            <option value="">全部年级</option>
            {[7, 8, 9].map((g) => (
              <option key={g} value={g}>{g} 年级</option>
            ))}
          </Select>
          <Select aria-label="在用状态" value={status} onChange={(e) => { setStatus(e.target.value as StatusFilter); setPage(1); }}>
            <option value="active">在用</option>
            <option value="disabled">已停用</option>
            <option value="all">全部状态</option>
          </Select>
          <Button type="button" variant="outline" disabled={loading} onClick={refresh}>{error ? "重试加载" : "刷新"}</Button>
        </div>
      </Card>

      {!error && !loading && <p role="status" className="text-sm text-muted-foreground">共 {total} 名学生</p>}
      {error ? (
        <div role="alert"><ErrorBox message={error} /></div>
      ) : loading ? (
        <Loading />
      ) : items.length === 0 ? (
        <Empty
          text="没有符合条件的学生"
          action={
            <Link href="/students/new">
              <Button>新建学生</Button>
            </Link>
          }
        />
      ) : (
        <div className="space-y-3">
          {items.map((s) => (
            <Link key={s.id} href={`/students/${s.id}`}>
              <Card className="p-4 transition hover:border-primary">
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <span className="text-muted-foreground">#{s.id}</span>
                  <span className="font-medium">{s.name}</span>
                  <span className="text-muted-foreground">{s.student_no}</span>
                  <Badge>{s.grade} 年级</Badge>
                  {s.is_active ? (
                    <Badge tone="success">在用</Badge>
                  ) : (
                    <Badge tone="danger">已停用</Badge>
                  )}
                </div>
                <div className="mt-1 text-xs text-muted-foreground">
                  性别：{s.gender ?? "—"} · 联系电话：{s.phone ?? "—"} · 家长电话：{s.parent_phone ?? "—"}
                  {s.average_score != null && (
                    <span> · 平均分：{s.average_score.toFixed(1)}</span>
                  )}
                </div>
              </Card>
            </Link>
          ))}
        </div>
      )}
      {(lastPage > 1 || (loading && page > 1)) && !error && (
        <nav aria-label="学生分页" className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-background p-3">
          <span className="text-sm text-muted-foreground" role="status">
            {loading ? "正在加载学生…" : `第 ${page} / ${lastPage} 页 · 第 ${firstItem}–${firstItem + items.length - 1} 名`}
          </span>
          <div className="flex gap-2">
            <Button type="button" variant="outline" disabled={loading || page <= 1} onClick={() => setPage(page - 1)}>上一页</Button>
            <Button type="button" variant="outline" disabled={loading || page >= lastPage} onClick={() => setPage(page + 1)}>下一页</Button>
          </div>
        </nav>
      )}
    </div>
  );
}
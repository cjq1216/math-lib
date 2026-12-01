"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import type { ClassItem } from "@/lib/types";
import { Button, Label, Select } from "./ui";

/** 为新建和导入学生提供可访问的启用班级；值由提交表单持有。 */
export function StudentClassField({ id, value, onChange, required, disabled }: {
  id: string;
  value: string;
  onChange: (value: string) => void;
  required: boolean;
  disabled?: boolean;
}) {
  const [classes, setClasses] = useState<ClassItem[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const request = new AbortController();
    setFailed(false);
    void (async () => {
      try {
        const options: ClassItem[] = [];
        const limit = 100;
        for (let skip = 0; ; skip += limit) {
          const page = await api<ClassItem[]>(`/api/v1/classes/?is_active=true&limit=${limit}&skip=${skip}`, { signal: request.signal });
          if (request.signal.aborted) return;
          options.push(...page);
          if (page.length < limit) break;
        }
        setClasses(options);
      } catch {
        if (!request.signal.aborted) setFailed(true);
      }
    })();
    return () => request.abort();
  }, [attempt]);

  return (
    <div>
      <Label htmlFor={id}>加入班级{required ? "（必选）" : "（可选）"}</Label>
      <Select id={id} value={value} required={required} disabled={disabled || !classes} onChange={(event) => onChange(event.target.value)}>
        <option value="">{failed ? "加载失败" : !classes ? "正在加载班级…" : required ? "请选择班级" : "暂不加入班级"}</option>
        {classes?.map((item) => <option key={item.id} value={item.id}>{item.grade} 年级 · {item.name}（{item.semester}）</option>)}
      </Select>
      {failed && (
        <div className="mt-1 flex flex-wrap items-center gap-2">
          <p role="alert" className="text-xs text-destructive">无法加载班级。</p>
          <Button type="button" size="sm" variant="outline" onClick={() => setAttempt((value) => value + 1)}>重试</Button>
        </div>
      )}
      {classes?.length === 0 && (
        <p className="mt-1 text-xs text-muted-foreground">
          暂无可用班级。<Link href="/classes/new" className="font-medium text-primary underline">创建班级</Link>
        </p>
      )}
    </div>
  );
}

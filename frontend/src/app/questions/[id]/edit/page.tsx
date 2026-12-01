"use client";

import * as React from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { ErrorBox, Loading } from "@/components/ui";
import { QuestionEditor } from "@/components/QuestionEditor";
import type { QuestionDetail } from "@/lib/types";

export default function EditQuestionPage() {
  const params = useParams<{ id: string }>();
  const id = params?.id;

  const [data, setData] = React.useState<QuestionDetail | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState("");

  React.useEffect(() => {
    if (!id) return;
    const request = new AbortController();
    setError("");
    api<QuestionDetail>(`/api/v1/questions/${id}`, { signal: request.signal })
      .then(setData)
      .catch((e: unknown) => {
        if (!request.signal.aborted) setError(e instanceof Error ? e.message : "无法读取题目");
      })
      .finally(() => {
        if (!request.signal.aborted) setLoading(false);
      });
    return () => request.abort();
  }, [id]);

  if (loading || (!error && data?.id !== Number(id))) return <Loading />;
  if (error) return <ErrorBox message={error} />;

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">编辑题目 #{id}</h1>
      <QuestionEditor key={data?.id} initial={data} />
    </div>
  );
}

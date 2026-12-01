import { useEffect, useMemo, useState, type Dispatch, type SetStateAction } from "react";
import { api, qs } from "@/lib/api";

export const PAGE_SIZE = 20;
const EMPTY_ITEMS: never[] = [];

type Page<T> = { items: T[]; total: number };
type RequestKey = { url: string; revision: number };

export function usePagedList<T>(
  path: string,
  filters: Record<string, string | boolean>,
  page: number,
  setPage: Dispatch<SetStateAction<number>>,
) {
  const [revision, setRevision] = useState(0);
  const url = `${path}${qs({ ...filters, skip: (page - 1) * PAGE_SIZE, limit: PAGE_SIZE, include_total: true })}`;
  // 数据只属于发起请求时的条件；切换条件立即隐藏旧结果，不等 effect 执行。
  const key = useMemo(() => ({ url, revision }), [url, revision]);
  const [settled, setSettled] = useState<({ key: RequestKey } & ({ data: Page<T> } | { error: string })) | null>(null);

  useEffect(() => {
    const request = new AbortController();
    const timer = window.setTimeout(async () => {
      try {
        const data = await api<Page<T>>(key.url, { signal: request.signal });
        if (!request.signal.aborted) setSettled({ key, data });
      } catch (e) {
        if (!request.signal.aborted) {
          setSettled({ key, error: e instanceof Error ? e.message : "加载失败" });
        }
      }
    }, 250);
    return () => {
      window.clearTimeout(timer);
      request.abort();
    };
  }, [key]);

  const current = settled?.key === key ? settled : null;
  const data = current && "data" in current ? current.data : null;
  const lastPage = Math.max(1, Math.ceil((data?.total ?? 0) / PAGE_SIZE));
  const outOfRange = data !== null && page > lastPage;

  useEffect(() => {
    if (outOfRange) setPage((currentPage) => currentPage === page ? lastPage : currentPage);
  }, [lastPage, outOfRange, page, setPage]);

  return {
    items: data?.items ?? EMPTY_ITEMS,
    total: data?.total ?? 0,
    lastPage,
    loading: current === null || outOfRange,
    error: current && "error" in current ? current.error : "",
    refresh: () => setRevision((value) => value + 1),
  };
}

"use client";

import * as React from "react";
import { KnowledgePicker } from "@/components/KnowledgePicker";
import { Button, ErrorBox, Input, Label, Select, Textarea } from "@/components/ui";
import { http, qs } from "@/lib/api";
import type { KnowledgePoint } from "@/lib/types";

const titles = {
  create: "新增知识点", child: "添加下级", edit: "编辑知识点",
  import: "批量导入", disable: "停用知识点", restore: "恢复知识点",
};
export type Action = keyof typeof titles;

type Props = {
  action: Action;
  point?: KnowledgePoint;
  rows: { point: KnowledgePoint; parents: KnowledgePoint[] }[];
  grade: number;
  term: string;
  close: () => void;
  saved: (message: string, id?: number) => void;
};

function parseImport(raw: string) {
  let parsed;
  try { parsed = JSON.parse(raw); } catch { throw new Error("请检查 JSON 格式"); }
  const items = Array.isArray(parsed) ? parsed : [parsed];
  if (!items.length) throw new Error("请至少提供一个知识点");
  return items.map((item, index) => {
    if (typeof item?.code !== "string" || !item.code.trim() || typeof item.name !== "string" || !item.name.trim()) {
      throw new Error(`第 ${index + 1} 项需要填写编码和名称`);
    }
    const { code, name, grade, semester, chapter, section, description, difficulty_hint, display_order, parent_code, parent_id, subject } = item;
    return { code: code.trim(), name: name.trim(), grade, semester, chapter, section, description, difficulty_hint, display_order, parent_code, parent_id, subject };
  });
}

function available(nodes: KnowledgePoint[], excluded?: number): KnowledgePoint[] {
  return nodes.filter((p) => p.is_active && p.id !== excluded)
    .map((p) => p.children?.length ? { ...p, children: available(p.children, excluded) } : p);
}

export function CatalogDialog({ action, point, rows, grade, term, close, saved }: Props) {
  const dialog = React.useRef<HTMLDialogElement>(null);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState("");
  const editing = action === "edit" ? point : undefined;
  const source = action === "child" ? point : editing;
  const disabling = action === "disable";
  const [parent, setParent] = React.useState(action === "child" ? point?.id : editing?.parent_id);
  const [year, setYear] = React.useState(source ? source.grade ?? 0 : grade || 7);
  const options = React.useMemo(() => {
    const roots = rows.filter((row) => !row.parents.length).map((row) => row.point);
    return available(roots, disabling ? point?.id : editing?.id);
  }, [rows, disabling, point, editing]);
  React.useEffect(() => {
    const node = dialog.current!;
    node.showModal();
    return () => node.close();
  }, []);

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    const text = (field: string) => String(data.get(field) ?? "").trim();
    setBusy(true);
    setError("");
    try {
      if (action === "import") {
        const items = parseImport(text("json"));
        const result = await http.post<{ count: number }>("/api/v1/knowledge/import", { items });
        saved(`已导入 ${result.count} 个知识点`);
      } else if (disabling) {
        await http.del(`/api/v1/knowledge/${point!.id}${qs({ target_kp_id: parent })}`);
        saved(parent ? "已迁移题目关联并停用" : "已停用，可在已停用列表中恢复");
      } else if (action === "restore") {
        await http.post(`/api/v1/knowledge/${point!.id}/restore`);
        saved("已恢复知识点", point!.id);
      } else {
        if (!text("code") || !text("name")) throw new Error("请填写编码和名称");
        const body = {
          code: text("code"), name: text("name"), grade: year || null, semester: text("semester") || null,
          chapter: text("chapter") || null, section: text("section") || null, description: text("description") || null,
          difficulty_hint: Number(text("difficulty_hint")) || null, display_order: Number(text("display_order")), parent_id: parent ?? null,
        };
        const result = editing ? await http.patch<{ id: number }>(`/api/v1/knowledge/${editing.id}`, body)
          : await http.post<{ id: number }>("/api/v1/knowledge/", body);
        saved(editing ? "已保存修改" : "已创建知识点", result.id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "操作失败");
      setBusy(false);
    }
  }

  const picker = <KnowledgePicker tree={options} single collapsible
    groups={[{ label: disabling ? "迁移目标" : "上级知识点", ids: parent ? [parent] : [] }]}
    onChange={([ids]) => setParent(ids[0] ?? null)}
    description={disabling ? "有题目关联时必须指定迁移目标。" : "不选上级时保存为顶级目录。"} />;

  return (
    <dialog ref={dialog} onCancel={(e) => { e.preventDefault(); if (!busy) close(); }} aria-labelledby="action-title"
      className="workspace-enter w-[min(94vw,36rem)] rounded-2xl bg-background text-foreground shadow-2xl backdrop:bg-slate-950/35 backdrop:backdrop-blur-sm">
      <form onSubmit={submit}>
        <h2 id="action-title" className="border-b px-5 py-4 text-lg font-semibold">{titles[action]}</h2>
        <fieldset disabled={busy} className="min-w-0 space-y-4 p-5">
          {action === "import" ? <>
            <p className="text-sm text-muted-foreground">粘贴导出的 JSON 数组。相同编码会覆盖原有内容并重新启用。跨库导入请用 parent_code 指定上级。</p>
            <Label>知识点数据<Textarea className="mt-2 min-h-56" name="json" required placeholder={'[{"code":"ALG","name":"代数专题","grade":7}]'} /></Label>
          </> : disabling ? <>
            <p className="text-sm">确定停用「{point?.name}」？仍有使用中的下级时，请先移动或停用下级。恢复节点不会撤销题目迁移。</p>
            <p className="text-sm font-medium">迁移关联题目到其他知识点（可选）</p>
            {picker}
          </> : action === "restore" ? <p>确认恢复「{point?.name}」？请确保上级知识点已启用。</p> : <>
            <div className="grid grid-cols-2 gap-3">
              <Label>名称<Input className="mt-1" name="name" required maxLength={128} defaultValue={editing?.name} /></Label>
              <Label>编码<Input className="mt-1" name="code" required maxLength={32} defaultValue={editing?.code ?? ""} /></Label>
              <Label>年级<Select className="mt-1" value={year} onChange={(e) => setYear(Number(e.target.value))}>
                <option value={0}>未指定</option><option value={7}>七年级</option><option value={8}>八年级</option><option value={9}>九年级</option>
              </Select></Label>
              <Label>册次<Select className="mt-1" name="semester" defaultValue={source ? source.semester ?? "" : term}>
                <option value="">未指定</option><option value="上">上册</option><option value="下">下册</option>
                {source?.semester && !["上", "下"].includes(source.semester) && <option>{source.semester}</option>}
              </Select></Label>
              <Label>章<Input className="mt-1" name="chapter" maxLength={64} defaultValue={source?.chapter ?? ""} /></Label>
              <Label>节<Input className="mt-1" name="section" maxLength={64} defaultValue={source?.section ?? ""} /></Label>
              <Label>建议难度<Input className="mt-1" type="number" min={1} max={5} name="difficulty_hint" placeholder="1 至 5" defaultValue={editing?.difficulty_hint ?? ""} /></Label>
              <Label>排序<Input className="mt-1" type="number" name="display_order" defaultValue={editing?.display_order ?? 0} /></Label>
            </div>
            <Label>说明<Textarea className="mt-1" name="description" defaultValue={editing?.description ?? ""} /></Label>
            <p className="text-sm font-medium">上级知识点（留空为顶级）</p>
            {picker}
          </>}
        </fieldset>
        <div className="sticky bottom-0 space-y-3 border-t bg-background p-4">
          {error && <div role="alert" className="max-h-32 overflow-auto break-words"><ErrorBox message={error} /></div>}
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" disabled={busy} onClick={close}>取消</Button>
            <Button type="submit" disabled={busy} variant={disabling ? "destructive" : "default"}>
              {busy ? "正在提交…" : disabling && parent ? "迁移并停用" : action === "edit" ? "保存修改" : `确认${titles[action]}`}
            </Button>
          </div>
        </div>
      </form>
    </dialog>
  );
}

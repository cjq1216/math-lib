import type { KnowledgePoint } from "./types";

export interface Entry {
  id: number;
  name: string;
  code?: string | null;
  grade: number | null;
  point: KnowledgePoint;
  parents: KnowledgePoint[];
  parentPath: string;
  path: string;
  searchableText: string;
  leaves: number;
}

export interface Catalog {
  roots: KnowledgePoint[];
  entries: Entry[];
  byId: Map<number, Entry>;
  grades: number[];
  leaves: number;
}

export function indexTree(tree: KnowledgePoint[]): Catalog {
  const entries: Entry[] = [];
  const byId = new Map<number, Entry>();
  const grades = new Set<number>();

  function visit(point: KnowledgePoint, parents: KnowledgePoint[], parentPath: string, inheritedGrade: number | null) {
    const { id, name, code, children } = point;
    const grade = point.grade ?? inheritedGrade;
    const path = parentPath ? `${parentPath} / ${name}` : name;
    const entry = {
      id, name: name.trim(), code, point, parents, grade, parentPath, path,
      searchableText: `${path} ${code ?? ""}`.normalize("NFKC").toLowerCase(),
      leaves: children?.length ? 0 : 1,
    };
    entries.push(entry);
    byId.set(id, entry);
    if (grade !== null) grades.add(grade);
    if (children?.length) {
      const ancestors = [...parents, point];
      for (const child of children) entry.leaves += visit(child, ancestors, path, grade);
    }
    return entry.leaves;
  }

  let leaves = 0;
  for (const root of tree) leaves += visit(root, [], "", null);
  return { roots: tree, entries, byId, grades: [...grades].sort((a, b) => a - b), leaves };
}

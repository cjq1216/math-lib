import * as React from "react";
import type { KnowledgePoint } from "@/lib/types";
import styles from "./map.module.css";

const tiers = ["册次", "章", "节", "考点"];
const years = ["七", "八", "九"];
const windowSize = 7;

interface Props {
  roots: KnowledgePoint[];
  path: KnowledgePoint[];
  navigate: (point?: KnowledgePoint) => void;
}

export function PositionMap({ roots, path, navigate }: Props) {
  const [preview, setPreview] = React.useState<KnowledgePoint>();
  const [collapsed, setCollapsed] = React.useState(false);
  const standard = path[0].code?.startsWith("CN-M");
  const levels = path.map((point, depth) => {
    const peers = depth ? path[depth - 1].children! : roots;
    const index = peers.findIndex((item) => item.id === point.id);
    // 长目录只画选中项附近的兄弟节点，保留原始序号和总数。
    const start = Math.max(0, Math.min(index - 3, peers.length - windowSize));
    const visible = peers.slice(start, start + windowSize);
    const position = (index - start + 0.5) / visible.length * 100;
    return { point, peers, index, start, visible, position };
  });

  return (
    <aside className={styles.locator} aria-label="全局定位图">
      <div className="flex items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-sm font-semibold">
          <svg width="18" height="18" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" className="text-primary" aria-hidden>
            <circle cx="10" cy="10" r="7" /><circle cx="10" cy="10" r="2" />
            <path d="M10 0v5m0 10v5M0 10h5m10 0h5" />
          </svg>
          全局定位<span className="text-xs font-normal text-muted-foreground">第 {levels.length} 层</span>
        </h2>
        <button className={styles.fold} onClick={() => setCollapsed(!collapsed)} aria-expanded={!collapsed}>{collapsed ? "展开" : "收起"}</button>
      </div>
      <div className={styles.levels} data-folded={collapsed}>
        {levels.map(({ point, peers, index, start, visible, position }, depth) => {
          const parent = levels[depth - 1];
          const label = standard && tiers[depth] ? tiers[depth] : `第 ${depth + 1} 层`;
          const hovered = visible.find((p) => p.id === preview?.id);
          return (
            <div key={depth} className={styles.level}>
              {parent && <svg viewBox="0 0 100 32" preserveAspectRatio="none" aria-hidden className={styles.fan}>
                {visible.map((item, i) => {
                  const end = (i + 0.5) / visible.length * 100;
                  return <path key={item.id} d={`M${parent.position} 0 C${parent.position} 17 ${end} 12 ${end} 32`} vectorEffect="non-scaling-stroke" fill="none" stroke="#cbdcd9" />;
                })}
                <path key={point.id} className={styles.link} d={`M${parent.position} 0 C${parent.position} 17 ${position} 12 ${position} 32`} vectorEffect="non-scaling-stroke" fill="none" stroke="#0d9488" strokeWidth="2.5" pathLength={1} />
              </svg>}
              <div className={styles.levelCaption}>
                <span className="whitespace-nowrap text-xs text-muted-foreground">{label} · {index + 1}/{peers.length}</span>
                <button type="button" title={point.name} className="truncate text-left text-sm font-semibold hover:text-primary" onClick={() => navigate(point)}>{point.name}</button>
              </div>
              <div className={styles.peers} role="group" aria-label={`${label}导航`}>
                {visible.map((item, i) => {
                  const book = !depth && item.grade && item.semester && item.code?.startsWith("CN-M");
                  return <button type="button" key={item.id} aria-label={`定位到${item.name}`} aria-pressed={item.id === point.id}
                    onPointerEnter={(e) => { if (e.pointerType === "mouse") setPreview(item); }} onPointerLeave={() => setPreview(undefined)}
                    onFocus={() => setPreview(item)} onBlur={() => setPreview(undefined)}
                    onClick={() => { setPreview(undefined); navigate(item); }}>
                    <span>{book ? `${years[item.grade! - 7]}${item.semester}` : i + start + 1}</span>
                  </button>;
                })}
                {hovered && hovered.id !== point.id && <div className={styles.peek}>{hovered.name}</div>}
              </div>
            </div>
          );
        })}
      </div>
      <p className={styles.tip}>{levels.length > 1 ? "高亮连线标出当前位置，选择同排节点可切换主题。" : "选择其他册次切换目录。进入章节后，这里会显示各层之间的关系。"}</p>
    </aside>
  );
}

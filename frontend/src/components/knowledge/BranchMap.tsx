import * as React from "react";
import type { KnowledgePoint } from "@/lib/types";
import type { Catalog } from "@/lib/knowledge";
import { cx } from "@/components/ui";
import styles from "./map.module.css";
import { origin, useMapGestures } from "./useMapGestures";

const palette = ["#08786b", "#3b61b6", "#9250ac", "#b45319", "#087589", "#b64568"];
const symbols = ["ℤ", "√x", "△", "ƒ", "π", "∿"];
const pageSize = 10;

function layout(width: number, availableHeight: number, nodes: KnowledgePoint[], overview: boolean) {
  const mobile = width < 690;
  const rows = Math.ceil(nodes.length / 2);
  const minHeight = mobile ? 187 + rows * 105 : Math.max(436, 122 + rows * (width >= 1250 ? 116 : 103));
  const height = Math.max(minHeight, availableHeight);
  const cx = width / 2;
  const cy = mobile ? 84 : height / 2;
  const card = mobile ? (width - 50) / 2 : Math.min(width * 0.295, Math.max(264, width * 0.21), 400);
  const gap = mobile ? 105 : Math.min(height / 3, (height - 140) / Math.max(1, rows - 1));
  const branches = nodes.map((point, index) => {
    const side = index % 2 ? 1 : -1;
    const row = Math.floor(index / 2);
    const count = side < 0 ? rows : Math.floor(nodes.length / 2);
    const offset = (row - (count - 1) / 2) * gap;
    const spread = width * 0.43 - card / 2 + (offset === 0 ? width * 0.032 : 0);
    const x = mobile ? cx + side * (card / 2 + 14) : cx + side * spread;
    const y = mobile ? 202 + row * gap : cy + offset;
    const end = x - side * card / 2;
    const bend = Math.max(135, Math.abs(end - cx) * 0.5);
    const curve = mobile ? `M${cx} ${cy} V${y - 12} Q${cx} ${y} ${end} ${y}`
      : `M${cx} ${cy} C${cx + side * bend} ${cy} ${end - side * bend * 0.7} ${y} ${end} ${y}`;
    const color = palette[overview && point.grade ? point.grade - 7 : index % palette.length];
    return { point, x, y, end, curve, color, side };
  });
  return { minHeight, height, mobile, cx, cy, card, branches };
}

interface Props {
  center?: KnowledgePoint;
  path: KnowledgePoint[];
  selected?: number;
  nodes: KnowledgePoint[];
  catalog: Catalog;
  navigate: (point?: KnowledgePoint) => void;
}

export function BranchMap({ center, selected, nodes, catalog, path, navigate }: Props) {
  const drag = React.useRef<{ dx: number; dy: number } | null>(null);
  const [{ width, height: availableHeight }, setSize] = React.useState({ width: 0, height: 0 });
  const { area, view, setView, pinching } = useMapGestures(nodes, path, navigate);
  const [page, setPage] = React.useState(0);
  const [hover, setHover] = React.useState<number>();
  const [moving, setMoving] = React.useState(false);
  React.useEffect(() => {
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      setSize({ width, height });
      setView(origin);
    });
    observer.observe(area.current!);
    return () => observer.disconnect();
  }, [area, setView]);
  React.useLayoutEffect(() => {
    setPage(0);
    setHover(undefined);
    setView(origin);
  }, [nodes, setView]);
  React.useLayoutEffect(() => {
    const index = nodes.findIndex((node) => node.id === selected);
    if (index >= 0) { setPage(Math.floor(index / pageSize)); setView(origin); }
  }, [selected, nodes, setView]);
  const drawing = React.useMemo(() => layout(width, availableHeight, nodes.slice(page * pageSize, (page + 1) * pageSize), !center), [width, availableHeight, nodes, page, center]);
  const { minHeight, height, mobile, cx: x, cy: y, card, branches } = drawing;
  const count = center ? catalog.byId.get(center.id)!.leaves : catalog.leaves;
  const focus = hover ?? selected;

  function zoom(delta: number) {
    setView((old) => {
      const factor = Math.max(0.6, Math.min(2, old.zoom + delta));
      return { x: old.x * factor / old.zoom, y: old.y * factor / old.zoom, zoom: factor };
    });
  }

  return <div className={styles.canvas}>
    <div ref={area} className={cx(styles.plot, "relative overflow-hidden")} style={{ "--min-height": `${minHeight}px`, touchAction: view.zoom === 1 ? "pan-y" : "none", cursor: moving ? "grabbing" : "grab" } as React.CSSProperties}
      role="group" aria-label="知识关系画布，方向键平移，加减键缩放，0 键复位" tabIndex={0}
      onKeyDown={(e) => {
        if (e.key === "+" || e.key === "=") zoom(0.2);
        else if (e.key === "-") zoom(-0.2);
        else if (e.key === "0") setView(origin);
        else if (e.key.startsWith("Arrow")) {
          e.preventDefault();
          const dx = e.key === "ArrowRight" ? -36 : e.key === "ArrowLeft" ? 36 : 0;
          const dy = e.key === "ArrowDown" ? -36 : e.key === "ArrowUp" ? 36 : 0;
          setView({ ...view, x: view.x + dx, y: view.y + dy });
        }
      }}
      onPointerDown={(e) => {
        if (!e.isPrimary || e.button !== 0 || (e.target as Element).closest("button")) return;
        e.currentTarget.setPointerCapture(e.pointerId);
        drag.current = { dx: e.clientX - view.x, dy: e.clientY - view.y };
        setMoving(true);
      }}
      onPointerMove={(e) => {
        if (!pinching && drag.current && e.currentTarget.hasPointerCapture(e.pointerId)) {
          setView({ ...view, x: e.clientX - drag.current.dx, y: e.clientY - drag.current.dy });
        }
      }}
      onLostPointerCapture={() => { drag.current = null; setMoving(false); }}>
      {!!width && <div key={center?.id ?? "overview"} className={cx("absolute inset-0", !moving && !pinching && "motion-safe:transition-transform motion-safe:duration-200")}
        style={{ transform: `translate(${view.x}px,${view.y}px) scale(${view.zoom})` }}>
        <svg className="pointer-events-none absolute inset-0" width={width} height={height} aria-hidden>
          {!mobile && <g fill="none" stroke="#0f766e" opacity=".14">
            <circle cx={x} cy={y} r="105" strokeDasharray="2 6" />
            <ellipse cx={x} cy={y} rx="124" ry="156" transform={`rotate(35 ${x} ${y})`} strokeDasharray="5 8" />
          </g>}
          {branches.map(({ point, y, end, color, curve }) => <g key={point.id} opacity={focus && focus !== point.id ? 0.22 : 1} className="motion-safe:transition-opacity">
            <path className={styles.link} d={curve} pathLength={1} fill="none" stroke={color} strokeWidth={focus === point.id ? 3 : 1.7} opacity={focus === point.id ? 1 : 0.55} />
            <circle cx={end} cy={y} r="4.5" fill="white" stroke={color} strokeWidth="2" />
          </g>)}
        </svg>
        <div className={styles.hub} style={{ left: x, top: y }}>
          <span className="text-xs tracking-widest text-teal-100">{center ? "当前主题" : "七至九年级"}</span>
          <strong className={cx("line-clamp-2 break-all leading-tight", (center?.name.length ?? 0) > 6 ? "text-base" : "text-xl")} title={center?.name}>{center?.name ?? "初中数学"}</strong>
          <span className="text-xs text-teal-50">{count} 个考点</span>
        </div>
        {branches.map(({ point, x, y, color, side }, i) => {
          const group = !!point.children?.length;
          return <div key={point.id} className="absolute -translate-x-1/2 -translate-y-1/2" style={{ left: x, top: y, width: card, "--tone": color, "--delay": `${i * 36}ms` } as React.CSSProperties}>
            <button className={styles.branch} data-branch={point.id} aria-pressed={selected === point.id} title={point.name}
              onMouseEnter={() => setHover(point.id)} onMouseLeave={() => setHover(undefined)} onFocus={() => setHover(point.id)} onBlur={() => setHover(undefined)}
              onClick={() => { setHover(undefined); navigate(point); }}>
              {!mobile && <span className={styles.symbol} aria-hidden>{!center && i < symbols.length ? symbols[i] : String(page * pageSize + i + 1).padStart(2, "0")}</span>}
              <span className="min-w-0 flex-1">
                <strong className="line-clamp-2 break-all text-sm leading-5">{point.name}</strong>
                <span className="mt-1 block text-xs text-slate-500">{group
                  ? `${point.section ? "" : `${point.children!.length} ${point.chapter ? "节" : "章"} · `}${catalog.byId.get(point.id)!.leaves} 个考点`
                  : selected === point.id ? "已选考点" : "考点"}</span>
              </span>
              {!mobile && <span aria-hidden style={{ color }}>{group ? "›" : selected === point.id ? "✓" : ""}</span>}
              <span className={styles.port} style={side === 1 ? { left: -4 } : { right: -4 }} />
            </button>
          </div>;
        })}
      </div>}
    </div>
    <div className="flex flex-wrap items-center justify-between gap-2 px-3 pb-3 sm:px-5 sm:pb-5">
      {nodes.length > pageSize ? <div className={styles.tools}>
        <button disabled={!page} onClick={() => { setView(origin); setPage(page - 1); }}>上一组</button>
        <span>{page + 1}/{Math.ceil(nodes.length / pageSize)}</span>
        <button disabled={(page + 1) * pageSize >= nodes.length} onClick={() => { setView(origin); setPage(page + 1); }}>下一组</button>
      </div> : <span className="text-xs text-muted-foreground">{mobile ? "双指张开进入分支，捏合返回上级" : "对准分支向上滚动进入，向下滚动返回上级"}</span>}
      <div className={cx(styles.tools, "ml-auto")}>
        <button aria-label="缩小" disabled={view.zoom <= 0.61} onClick={() => zoom(-0.2)}>−</button>
        <span className="min-w-12 text-center tabular-nums">{Math.round(view.zoom * 100)}%</span>
        <button aria-label="放大" disabled={view.zoom >= 1.99} onClick={() => zoom(0.2)}>＋</button>
        <button className="border-l" onClick={() => setView(origin)}>复位</button>
      </div>
    </div>
  </div>;
}

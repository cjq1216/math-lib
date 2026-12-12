import * as React from "react";
import type { KnowledgePoint } from "@/lib/types";

export const origin = { x: 0, y: 0, zoom: 1 };
type View = typeof origin;

function scaleAt(view: View, factor: number, x: number, y: number) {
  const zoom = Math.max(0.6, Math.min(2, view.zoom * factor));
  const ratio = zoom / view.zoom;
  return { x: x + (view.x - x) * ratio, y: y + (view.y - y) * ratio, zoom };
}

interface Pinch {
  distance: number;
  x: number;
  y: number;
  initial: View;
  ratio: number;
  target?: KnowledgePoint;
}

export function useMapGestures(
  nodes: KnowledgePoint[],
  path: KnowledgePoint[],
  navigate: (point?: KnowledgePoint) => void,
) {
  const area = React.useRef<HTMLDivElement>(null);
  const [view, setView] = React.useState(origin);
  const [pinching, setPinching] = React.useState(false);
  const wheel = React.useRef({ time: 0, delta: 0, consumed: false, target: 0 });
  const pinch = React.useRef<Pinch | null>(null);
  const current = React.useRef({ view, nodes, path, navigate });
  React.useLayoutEffect(() => { current.current = { view, nodes, path, navigate }; });

  React.useEffect(() => {
    const canvas = area.current!;
    function at(x: number, y: number) {
      const button = document.elementFromPoint(x, y)?.closest<HTMLElement>("[data-branch]");
      if (!button || !canvas.contains(button)) return;
      return current.current.nodes.find((point) => point.id === Number(button.dataset.branch));
    }

    function moveLevel(direction: number, target?: KnowledgePoint) {
      const { path, navigate } = current.current;
      if (direction > 0 && target) navigate(target);
      else if (direction < 0 && path.length) navigate(path.at(-2));
      else return;
      setView(origin);
    }

    function onWheel(e: WheelEvent) {
      if (!e.deltaY || Math.abs(e.deltaX) > Math.abs(e.deltaY)) return;
      const { view, path } = current.current;
      const target = at(e.clientX, e.clientY);
      const state = wheel.current;
      // 触控板惯性滚动可能持续跨过多帧，停顿后才允许进入下一层。
      if (e.timeStamp - state.time > 220) {
        state.consumed = false;
        state.delta = 0;
      }
      state.time = e.timeStamp;
      if (state.consumed) { e.preventDefault(); return; }
      const delta = -e.deltaY * (e.deltaMode === 1 ? 32 : e.deltaMode === 2 ? 400 : 1);
      if (delta < 0 && !path.length && view.zoom <= 0.6) return;
      e.preventDefault();
      if (delta * state.delta < 0 || state.target !== (target?.id ?? 0)) state.delta = 0;
      state.target = target?.id ?? 0;
      const enter = delta > 0 && target && target.id !== path.at(-1)?.id && view.zoom >= 1;
      const exit = delta < 0 && path.length && view.zoom <= 1;
      if (enter || exit) {
        state.delta += delta;
        if (Math.abs(state.delta) >= 72) {
          state.consumed = true;
          moveLevel(delta, target);
        }
        return;
      }
      state.delta = 0;
      const rect = canvas.getBoundingClientRect();
      const x = e.clientX - rect.left - rect.width / 2;
      const y = e.clientY - rect.top - rect.height / 2;
      setView((old) => {
        const factor = Math.exp(Math.max(-0.35, Math.min(0.35, delta / 480)));
        if ((old.zoom - 1) * (old.zoom * factor - 1) <= 0 && old.zoom !== 1) return origin;
        return scaleAt(old, factor, x, y);
      });
    }

    function start(e: TouchEvent) {
      if (e.touches.length !== 2) return;
      const [a, b] = e.touches;
      const x = (a.clientX + b.clientX) / 2;
      const y = (a.clientY + b.clientY) / 2;
      const distance = Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY);
      if (!distance) return;
      e.preventDefault();
      pinch.current = { x, y, distance, initial: current.current.view, target: at(x, y), ratio: 1 };
      setPinching(true);
    }

    function move(e: TouchEvent) {
      const gesture = pinch.current;
      if (!gesture || e.touches.length !== 2) return;
      e.preventDefault();
      const [a, b] = e.touches;
      gesture.ratio = Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY) / gesture.distance;
      const rect = canvas.getBoundingClientRect();
      setView(scaleAt(gesture.initial, gesture.ratio, gesture.x - rect.left - rect.width / 2, gesture.y - rect.top - rect.height / 2));
    }

    function finish(e: TouchEvent) {
      const gesture = pinch.current;
      if (!gesture || e.touches.length >= 2) return;
      setPinching(false);
      pinch.current = null;
      if (e.type === "touchcancel") { setView(gesture.initial); return; }
      const { path } = current.current;
      if (gesture.ratio >= 1.32 && gesture.target && gesture.target.id !== path.at(-1)?.id) {
        moveLevel(1, gesture.target);
      } else if (gesture.ratio <= 0.76 && path.length && gesture.initial.zoom * gesture.ratio < 1) {
        moveLevel(-1);
      }
    }

    canvas.addEventListener("wheel", onWheel, { passive: false });
    canvas.addEventListener("touchstart", start, { passive: false });
    canvas.addEventListener("touchmove", move, { passive: false });
    canvas.addEventListener("touchend", finish);
    canvas.addEventListener("touchcancel", finish);
    return () => {
      canvas.removeEventListener("wheel", onWheel);
      canvas.removeEventListener("touchstart", start);
      canvas.removeEventListener("touchmove", move);
      canvas.removeEventListener("touchend", finish);
      canvas.removeEventListener("touchcancel", finish);
    };
  }, []);

  return { area, view, setView, pinching };
}

/**
 * 轻量 UI 组件（Tailwind 手写，不依赖 shadcn/radix，安装即跑）
 */
"use client";

import * as React from "react";

export function cx(...parts: (string | false | null | undefined)[]) {
  return parts.filter(Boolean).join(" ");
}

const ICON_PATHS = {
  analytics: "M4 4v16h16M9 16v-4m5 4V8m5 8V5",
  brand: "M12 2.75a9.25 9.25 0 1 1 0 18.5 9.25 9.25 0 0 1 0-18.5ZM5 17l9-11 5 11H5Z",
  chevron: "m9 6 6 6-6 6",
  classes: "M3 4h18v12H3zM12 16v4m-4 0h8M7 8h10m-10 4h6",
  close: "m6 6 12 12M18 6 6 18",
  graph: "M12 7v3m-2 3-4 3m8-3 4 3M14 5a2 2 0 1 1-4 0 2 2 0 0 1 4 0Zm0 7a2 2 0 1 1-4 0 2 2 0 0 1 4 0Zm-8 5a2 2 0 1 1-4 0 2 2 0 0 1 4 0Zm16 0a2 2 0 1 1-4 0 2 2 0 0 1 4 0Z",
  home: "M3 10.5 12 3l9 7.5V20H3zM9 20v-6h6v6",
  homework: "M8 5H6a2 2 0 0 0-2 2v13a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1V7a2 2 0 0 0-2-2h-2M8 3h8v4H8zM8 14l2.5 2.5L16 11",
  knowledge: "M12 6C9.5 3.5 5 4 3 4.5V19c3-.5 6.5 0 9 2 2.5-2 6-2.5 9-2V4.5c-2-.5-6.5-1-9 1.5Zm0 0v15",
  menu: "M4 6h16M4 12h16M4 18h16",
  papers: "M6 3h8l4 4v13a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Zm8 0v5h4M8.5 12h6m-6 4h6",
  pencil: "m14.5 6.5 3 3M4 20l4.5-1L20 7.5 16.5 4 5 15.5z",
  questions: "M5 4h14a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1Zm3 4h8m-8 4h8m-8 4h5",
  students: "m2 9 10-5 10 5-10 5L2 9Zm4 2v6c3.5 2.5 8.5 2.5 12 0v-6m4-2v7",
  users: "M15 20v-2a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v2m18 0v-2a4 4 0 0 0-3-3.9M13 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0Zm4-3.9a4 4 0 0 1 0 7.8",
};

export function WorkspaceIcon({ name, className = "h-5 w-5" }: { name: keyof typeof ICON_PATHS; className?: string }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" className={className}>
      <path d={ICON_PATHS[name]} />
    </svg>
  );
}

export function GeometryArtwork({ className }: { className?: string }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 480 252" fill="none" className={className}>
      <path d="M160 0v252M190 0v252M220 0v252M250 0v252M280 0v252M310 0v252M340 0v252M370 0v252M400 0v252M430 0v252M460 0v252M130 36h350M130 66h350M130 96h350M130 126h350M130 156h350M130 186h350M130 216h350" stroke="#99f6e4" strokeOpacity=".12" />
      <path d="M146 126h290m-6-5 6 5-6 5M306 228V23m-5 6 5-6 5 6" stroke="#99f6e4" strokeOpacity=".56" />
      <path d="M357 58v68m-51 0 51-68" stroke="#99f6e4" strokeOpacity=".81" strokeDasharray="4 5" />
      <circle cx="306" cy="126" r="85" stroke="#5eead4" strokeWidth="1.5" />
      <path d="m221 126 136-68 34 68H221Z" fill="#2dd4bf" fillOpacity=".12" stroke="#ccfbf1" strokeWidth="1.6" strokeLinejoin="round" />
      <path d="m348 62.5 4.5 9 9-4.5M350 126v-7h7" stroke="#ccfbf1" strokeOpacity=".8" />
      <path d="M221 126h.01M306 126h.01M357 58h.01M391 126h.01" stroke="#ccfbf1" strokeWidth="5" strokeLinecap="round" />
      <g fill="#99f6e4" fontFamily="Georgia, serif" fontSize="13" fontStyle="italic">
        <text x="210" y="145">A</text>
        <text x="394" y="145">B</text>
        <text x="361" y="51">C</text>
        <text x="294" y="145">O</text>
        <text x="442" y="130">x</text>
        <text x="315" y="25">y</text>
      </g>
    </svg>
  );
}

// ===== Button =====
type ButtonProps = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "default" | "outline" | "ghost" | "destructive" | "secondary";
  size?: "sm" | "md" | "lg";
};

export function Button({ variant = "default", size = "md", className, ...props }: ButtonProps) {
  const variants = {
    default: "bg-primary text-primary-foreground hover:bg-teal-800",
    secondary: "bg-muted text-foreground hover:bg-slate-200",
    outline: "border border-slate-300 bg-background text-foreground hover:border-teal-600 hover:bg-accent hover:text-accent-foreground",
    ghost: "hover:bg-accent hover:text-accent-foreground",
    destructive: "bg-destructive text-destructive-foreground hover:bg-red-800",
  };
  const sizes = {
    sm: "min-h-8 px-3 py-1 text-xs",
    md: "min-h-10 px-4 py-2 text-sm",
    lg: "min-h-11 px-6 py-2.5 text-sm",
  };
  return (
    <button
      {...props}
      className={cx(
        "inline-flex items-center justify-center gap-2 rounded-md font-semibold transition-colors disabled:pointer-events-none disabled:opacity-50 motion-safe:transition motion-safe:active:scale-[0.98]",
        variants[variant],
        sizes[size],
        className,
      )}
    />
  );
}

// ===== Card =====
export function Card({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div {...props} className={cx("rounded-lg border border-border bg-background shadow-sm", className)} />;
}
export function CardHeader({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div {...props} className={cx("p-4 border-b border-border", className)} />;
}
export function CardTitle({ className, ...props }: React.HTMLAttributes<HTMLHeadingElement>) {
  return <h3 {...props} className={cx("text-base font-semibold", className)} />;
}
export function CardContent({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div {...props} className={cx("p-4", className)} />;
}

// ===== Input / Textarea / Select =====
export const inputCls =
  "min-h-10 w-full rounded-md border border-[#8191a4] bg-background px-3 py-2 text-base text-foreground placeholder:text-slate-500 transition-colors focus:border-teal-700 disabled:cursor-not-allowed disabled:bg-muted disabled:opacity-70 sm:text-sm";

export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(
  function Input({ className, ...props }, ref) {
    return <input ref={ref} {...props} className={cx(inputCls, className)} />;
  },
);

export const Textarea = React.forwardRef<HTMLTextAreaElement, React.TextareaHTMLAttributes<HTMLTextAreaElement>>(
  function Textarea({ className, ...props }, ref) {
    return <textarea ref={ref} {...props} className={cx(inputCls, "min-h-[90px] font-mono", className)} />;
  },
);

export const Select = React.forwardRef<HTMLSelectElement, React.SelectHTMLAttributes<HTMLSelectElement>>(
  function Select({ className, ...props }, ref) {
    return <select ref={ref} {...props} className={cx(inputCls, "cursor-pointer", className)} />;
  },
);

export function Label({ className, ...props }: React.LabelHTMLAttributes<HTMLLabelElement>) {
  return <label {...props} className={cx("mb-1.5 block text-sm font-medium", className)} />;
}

// ===== Badge =====
export function Badge({
  children,
  tone = "default",
  className,
}: {
  children: React.ReactNode;
  tone?: "default" | "success" | "warning" | "danger" | "info";
  className?: string;
}) {
  const tones: Record<string, string> = {
    default: "bg-muted text-foreground",
    success: "bg-emerald-100 text-emerald-800",
    warning: "bg-amber-100 text-amber-900",
    danger: "bg-red-100 text-red-800",
    info: "bg-sky-100 text-sky-900",
  };
  return (
    <span
      className={cx(
        "inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium",
        tones[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}

// ===== 空态 / 加载 / 错误 =====
export function Loading({ text = "加载中…" }: { text?: string }) {
  return (
    <div role="status" className="flex items-center justify-center gap-2.5 py-12 text-center text-sm text-muted-foreground">
      <span aria-hidden="true" className="h-4 w-4 shrink-0 rounded-full border-2 border-teal-100 border-t-teal-700 motion-safe:animate-spin" />
      {text}
    </div>
  );
}

export function Empty({ text = "暂无数据", action }: { text?: string; action?: React.ReactNode }) {
  return (
    <div className="py-12 text-center">
      <p className="text-sm text-muted-foreground">{text}</p>
      {action && <div className="mt-3">{action}</div>}
    </div>
  );
}

export function ErrorBox({ message }: { message: string }) {
  return (
    <div role="alert" className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800 [overflow-wrap:anywhere]">
      {message}
    </div>
  );
}

// ===== Toast =====
type ToastTone = "info" | "success" | "error";

export function Toast({ message, tone = "info" }: { message: string; tone?: ToastTone }) {
  const tones = {
    info: "bg-slate-800",
    success: "bg-teal-800",
    error: "bg-red-800",
  };
  return (
    <div role={tone === "error" ? "alert" : "status"} className="pointer-events-none fixed inset-x-3 bottom-[max(1rem,env(safe-area-inset-bottom))] z-50 flex justify-center">
      <div className={cx("workspace-enter max-w-md rounded-lg px-4 py-3 text-sm leading-5 text-white shadow-lg [overflow-wrap:anywhere]", tones[tone])}>{message}</div>
    </div>
  );
}

export function useToast() {
  const [msg, setMsg] = React.useState<{ text: string; tone: ToastTone } | null>(null);
  const show = React.useCallback((text: string, tone: ToastTone = "info") => {
    setMsg({ text, tone });
  }, []);

  React.useEffect(() => {
    if (!msg) return;
    const timeout = window.setTimeout(() => {
      setMsg((current) => (current === msg ? null : current));
    }, 2800);
    return () => window.clearTimeout(timeout);
  }, [msg]);

  const node = msg ? <Toast message={msg.text} tone={msg.tone} /> : null;
  return { show, node };
}

// ===== 进度条 =====
export function Progress({ value }: { value: number }) {
  const progress = Math.max(0, Math.min(100, value));
  return (
    <div role="progressbar" aria-label="进度" aria-valuenow={progress} className="h-2 w-full overflow-hidden rounded-full bg-muted">
      <div className="h-full bg-teal-700 motion-safe:transition-[width]" style={{ width: `${progress}%` }} />
    </div>
  );
}

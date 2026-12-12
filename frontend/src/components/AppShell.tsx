"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { AuthProvider, useAuth } from "./AuthProvider";
import { Button, Loading, WorkspaceIcon, cx, useToast } from "./ui";

const NAV_GROUPS: {
  label: string;
  adminOnly?: boolean;
  links: { href: string; label: string; icon: React.ComponentProps<typeof WorkspaceIcon>["name"] }[];
}[] = [
  { label: "", links: [{ href: "/", label: "工作台", icon: "home" }] },
  {
    label: "备课",
    links: [
      { href: "/questions", label: "题库", icon: "questions" },
      { href: "/knowledge", label: "知识点", icon: "knowledge" },
      { href: "/papers", label: "试卷", icon: "papers" },
    ],
  },
  {
    label: "教学",
    links: [
      { href: "/classes", label: "班级", icon: "classes" },
      { href: "/students", label: "学生", icon: "students" },
      { href: "/homework", label: "作业", icon: "homework" },
      { href: "/analytics", label: "学情分析", icon: "analytics" },
    ],
  },
  {
    label: "管理",
    adminOnly: true,
    links: [{ href: "/users", label: "用户管理", icon: "users" }],
  },
];

type NavigationProps = { pathname: string; isAdmin: boolean };

function Navigation({ pathname, isAdmin, onNavigate }: NavigationProps & { onNavigate?: () => void }) {
  return (
    <nav aria-label="主要导航" className="grid grid-cols-2 gap-1 sm:grid-cols-3 lg:block lg:space-y-5">
      {NAV_GROUPS.filter((group) => !group.adminOnly || isAdmin).map((group) => (
        <div key={group.label} className="contents lg:block">
          {group.label && <p className="mb-1 hidden px-3 text-xs font-medium text-muted-foreground lg:block">{group.label}</p>}
          {group.links.map((item) => {
            const current = pathname === item.href;
            const active = current || (item.href !== "/" && pathname.startsWith(`${item.href}/`));
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={onNavigate}
                aria-current={current ? "page" : active ? "location" : undefined}
                className={cx(
                  "group flex min-h-11 items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition-colors lg:mb-0.5 2xl:min-h-12 2xl:gap-3 2xl:text-base",
                  active ? "bg-teal-50 font-semibold text-teal-800" : "font-medium text-slate-600 hover:bg-slate-100 hover:text-slate-900",
                )}
              >
                <WorkspaceIcon name={item.icon} className="h-[18px] w-[18px] shrink-0 motion-safe:transition-transform motion-safe:group-hover:translate-x-0.5" />
                {item.label}
              </Link>
            );
          })}
        </div>
      ))}
    </nav>
  );
}

function MobileNavigation(props: NavigationProps) {
  const [open, setOpen] = React.useState(false);
  const toggle = React.useRef<HTMLButtonElement>(null);

  return (
    <div
      className="lg:hidden"
      onKeyDown={(event) => {
        if (open && event.key === "Escape") {
          setOpen(false);
          toggle.current?.focus();
        }
      }}
    >
      <button
        ref={toggle}
        type="button"
        aria-expanded={open}
        aria-controls="mobile-navigation"
        className={cx("inline-flex min-h-11 items-center gap-1.5 rounded-lg px-2 text-sm font-medium hover:bg-slate-100 sm:px-3", open && "bg-teal-50 text-teal-800")}
        onClick={() => setOpen(!open)}
      >
        <WorkspaceIcon name={open ? "close" : "menu"} className="h-[18px] w-[18px]" />
        导航
      </button>
      <div id="mobile-navigation" hidden={!open} className="workspace-enter absolute inset-x-0 top-full max-h-[calc(100dvh-4rem)] overflow-auto border-y border-border bg-white p-3 shadow-lg sm:px-5">
        <Navigation {...props} onNavigate={() => setOpen(false)} />
      </div>
    </div>
  );
}

function loginDestination() {
  const requested = new URLSearchParams(window.location.search).get("next");
  if (!requested?.startsWith("/") || requested.startsWith("//") || /[\\\t\r\n]/.test(requested)) {
    return "/";
  }
  const target = new URL(requested, window.location.origin);
  if (target.pathname.startsWith("//") || target.pathname.replace(/\/+$/, "") === "/login") {
    return "/";
  }
  return `${target.pathname}${target.search}${target.hash}`;
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  if (pathname === "/learn" || pathname === "/learn/") return <>{children}</>;
  return <AuthProvider><TeacherShell pathname={pathname}>{children}</TeacherShell></AuthProvider>;
}

function TeacherShell({ children, pathname }: { children: React.ReactNode; pathname: string }) {
  const router = useRouter();
  const { user, loading, bootstrapLoading, isAdmin, logout } = useAuth();
  const [loggingOut, setLoggingOut] = React.useState(false);
  const { show, node } = useToast();
  const isLoginPage = pathname === "/login";

  React.useEffect(() => {
    if (loading || bootstrapLoading) return;
    if (!user && !isLoginPage) {
      const destination = `${pathname}${window.location.search}${window.location.hash}`;
      router.replace(loggingOut ? "/login" : `/login?next=${encodeURIComponent(destination)}`);
    } else if (isLoginPage) {
      if (loggingOut) setLoggingOut(false);
      if (user) router.replace(loginDestination());
    }
  }, [bootstrapLoading, isLoginPage, loading, loggingOut, pathname, router, user]);

  if (loading || bootstrapLoading || (!user && !isLoginPage) || (user && isLoginPage)) {
    return (
      <main className="grid min-h-dvh place-items-center p-4">
        <Loading text="正在验证登录状态…" />
      </main>
    );
  }

  if (isLoginPage) return <>{children}</>;

  async function handleLogout() {
    setLoggingOut(true);
    try {
      await logout();
    } catch {
      show("退出失败，请重试", "error");
      setLoggingOut(false);
    }
  }

  return (
    <div className="min-h-dvh">
      <a href="#main-content" className="sr-only z-50 rounded-lg bg-white px-4 py-2 text-sm font-medium text-teal-800 focus:not-sr-only focus:fixed focus:left-3 focus:top-3">
        跳转到主要内容
      </a>
      <header className="sticky top-0 z-40 border-b border-border bg-white">
        <div className="workspace-frame flex h-16 items-center gap-2 px-3 sm:gap-4 sm:px-5 2xl:px-7">
          <Link href="/" className="flex shrink-0 items-center gap-2.5 rounded-lg text-base font-bold tracking-tight">
            <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-teal-700 text-white">
              <WorkspaceIcon name="brand" className="h-6 w-6" />
            </span>
            数学题库
          </Link>
          <div className="ml-auto flex min-w-0 items-center gap-2 sm:gap-4">
            <MobileNavigation key={pathname} pathname={pathname} isAdmin={isAdmin} />
            <div className="hidden min-w-0 text-right sm:block">
              <div className="max-w-40 truncate text-sm font-medium">{user?.real_name}</div>
              <div className="text-xs text-muted-foreground">{isAdmin ? "管理员" : "教师"}</div>
            </div>
            <Button type="button" variant="ghost" className="h-11 shrink-0 px-2 sm:px-3" disabled={loggingOut} onClick={() => void handleLogout()}>
              {loggingOut ? "退出中…" : "退出"}
            </Button>
          </div>
        </div>
      </header>
      <div className="workspace-frame flex">
        <aside className="sticky top-16 hidden h-[calc(100dvh-4rem-1px)] w-48 shrink-0 overflow-auto self-start border-r border-border bg-white px-3 py-5 lg:block xl:w-[clamp(13rem,12vw,17rem)] 2xl:px-4 2xl:py-7">
          <Navigation pathname={pathname} isAdmin={isAdmin} />
        </aside>
        <main id="main-content" tabIndex={-1} className="min-w-0 flex-1 px-4 py-5 sm:px-6 sm:py-7 xl:px-8 2xl:p-[clamp(2rem,2vw,3rem)]">
          {children}
        </main>
      </div>
      {node}
    </div>
  );
}

"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useAuth } from "./AuthProvider";
import { Button, Loading, cx } from "./ui";

const NAV: { href: string; label: string; adminOnly?: boolean }[] = [
  { href: "/", label: "工作台" },
  { href: "/questions", label: "题库" },
  { href: "/knowledge", label: "知识点" },
  { href: "/papers", label: "组卷" },
  { href: "/classes", label: "班级" },
  { href: "/students", label: "学生" },
  { href: "/homework", label: "作业" },
  { href: "/analytics", label: "学情" },
  { href: "/users", label: "用户管理", adminOnly: true },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, loading, bootstrapLoading, isAdmin, logout } = useAuth();
  const [logoutFailed, setLogoutFailed] = React.useState(false);
  const [loggingOut, setLoggingOut] = React.useState(false);
  const isLoginPage = pathname === "/login";

  React.useEffect(() => {
    if (loading || bootstrapLoading) return;
    if (!user && !isLoginPage) {
      const { search, hash } = window.location;
      const next = encodeURIComponent(`${pathname}${search}${hash}`);
      router.replace(loggingOut ? "/login" : `/login?next=${next}`);
    } else if (isLoginPage) {
      if (loggingOut) setLoggingOut(false);
      if (!user) return;

      let destination = "/";
      const requested = new URLSearchParams(window.location.search).get("next");
      if (requested?.startsWith("/")) {
        try {
          const url = new URL(requested, window.location.origin);
          if (url.origin === window.location.origin && !url.pathname.startsWith("//") && !/^\/login\/?$/.test(url.pathname)) {
            destination = `${url.pathname}${url.search}${url.hash}`;
          }
        } catch {
          // 无法解析的返回地址回到工作台。
        }
      }
      router.replace(destination);
    }
  }, [bootstrapLoading, isLoginPage, loading, loggingOut, pathname, router, user]);

  if (
    loading ||
    bootstrapLoading ||
    (!user && !isLoginPage) ||
    (user && isLoginPage)
  ) {
    return (
      <main role="status" className="flex min-h-screen items-center justify-center bg-muted p-4">
        <Loading text="正在验证登录状态…" />
      </main>
    );
  }

  if (isLoginPage) return <>{children}</>;

  async function handleLogout() {
    setLogoutFailed(false);
    setLoggingOut(true);
    try {
      await logout();
    } catch {
      setLogoutFailed(true);
      setLoggingOut(false);
    }
  }

  return (
    <div className="min-h-screen bg-muted/70 lg:grid lg:grid-cols-[13.5rem_minmax(0,1fr)]">
      <a
        href="#workspace-content"
        className="sr-only z-50 rounded-md bg-background p-3 focus:not-sr-only focus:fixed focus:left-4 focus:top-4"
      >
        跳到主要内容
      </a>
      <header className="border-b border-border bg-background lg:sticky lg:top-0 lg:flex lg:h-screen lg:flex-col lg:overflow-y-auto lg:border-b-0 lg:border-r">
        <div className="flex items-center justify-between gap-3 px-4 py-3 lg:px-5 lg:pb-5 lg:pt-6">
          <Link href="/" className="flex min-w-0 items-center gap-3 rounded-md">
            <span aria-hidden="true" className="grid h-9 w-9 shrink-0 place-items-center rounded-md bg-primary text-lg font-semibold text-primary-foreground">∑</span>
            <span>
              <span className="block text-sm font-bold">数学教研</span>
              <span className="block text-xs text-muted-foreground">题库 · 组卷 · 学情</span>
            </span>
          </Link>
          <Button
            variant="outline"
            size="sm"
            className="shrink-0 lg:hidden"
            disabled={loggingOut}
            onClick={() => void handleLogout()}
          >
            {loggingOut ? "退出中…" : "退出登录"}
          </Button>
        </div>
        <nav aria-label="主导航" className="grid grid-cols-3 gap-1 px-4 pb-3 text-sm sm:grid-cols-5 lg:grid-cols-1 lg:px-3">
          {NAV.filter((item) => !item.adminOnly || isAdmin).map((item) => {
            const current = pathname === item.href;
            const active = current || pathname.startsWith(`${item.href}/`);
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={current ? "page" : active ? "location" : undefined}
                className={cx(
                  "rounded-md px-2 py-2.5 text-center transition-colors lg:px-3 lg:text-left",
                  active
                    ? "bg-accent font-semibold text-accent-foreground"
                    : "text-muted-foreground hover:bg-muted hover:text-foreground",
                )}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>
        <div className="hidden border-t border-border p-4 lg:mt-auto lg:block">
          <div className="truncate text-sm font-semibold">{user?.real_name}</div>
          <div className="mt-0.5 text-xs text-muted-foreground">
            {isAdmin ? "管理员" : "教师"}
          </div>
          <Button
            variant="outline"
            size="sm"
            className="mt-3 w-full"
            disabled={loggingOut}
            onClick={() => void handleLogout()}
          >
            {loggingOut ? "退出中…" : "退出登录"}
          </Button>
        </div>
        {logoutFailed && (
          <p role="alert" className="px-4 pb-3 text-xs text-destructive">退出失败，请重试。</p>
        )}
      </header>
      <main id="workspace-content" tabIndex={-1} className="mx-auto w-full min-w-0 max-w-7xl px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
        {children}
      </main>
    </div>
  );
}

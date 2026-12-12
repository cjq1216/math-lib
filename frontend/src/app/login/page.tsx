"use client";

import { useState } from "react";
import { useAuth } from "@/components/AuthProvider";
import { Button, ErrorBox, GeometryArtwork, Input, Label, WorkspaceIcon } from "@/components/ui";

export default function LoginPage() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [realName, setRealName] = useState("");
  const [email, setEmail] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const { user, login, register, needsBootstrapSignup } = useAuth();
  const isRegister = needsBootstrapSignup && user === null;

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (loading) return;
    setError("");
    setLoading(true);
    try {
      if (isRegister) {
        await register({
          username: username.trim(),
          password,
          real_name: realName.trim(),
          email: email.trim() || undefined,
        });
      } else {
        await login(username, password);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "操作失败");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="grid min-h-dvh place-items-center px-4 py-6 sm:p-8">
      <div className="grid w-full max-w-sm overflow-hidden rounded-2xl border border-border bg-white shadow-xl shadow-slate-200/60 md:max-w-4xl md:grid-cols-2">
        <div className="relative isolate flex min-h-24 items-center overflow-hidden bg-gradient-to-br from-teal-950 to-slate-800 px-5 text-white sm:px-7 md:min-h-[28rem] md:items-start md:p-9">
          <GeometryArtwork className="workspace-geometry pointer-events-none absolute -right-12 top-0 -z-10 h-full w-auto select-none opacity-60 md:-right-28 md:bottom-3 md:top-auto md:h-[70%] md:opacity-100" />
          <div className="flex items-center gap-3 text-lg font-bold md:text-xl">
            <span className="flex h-10 w-10 items-center justify-center rounded-lg border border-teal-200/30 bg-white/5">
              <WorkspaceIcon name="brand" className="h-7 w-7" />
            </span>
            数学题库
          </div>
        </div>

        <div className="workspace-enter self-center px-5 py-7 sm:px-7 md:p-9 lg:p-11">
          <h1 id="login-title" className="text-2xl font-bold tracking-tight sm:text-[1.75rem]">
            {isRegister ? "创建首个管理员" : "登录教研工作台"}
          </h1>
          <p className="mt-2 text-sm leading-6 text-muted-foreground">
            {isRegister ? "创建后可在用户管理中添加教师账号。" : "请使用机构分配的账号登录。"}
          </p>

          <form aria-labelledby="login-title" onSubmit={handleSubmit} className="mt-6" aria-busy={loading}>
            <fieldset disabled={loading} className="min-w-0 space-y-4">
              <div>
                <Label htmlFor="username">用户名</Label>
                <Input
                  id="username"
                  name="username"
                  type="text"
                  autoComplete="username"
                  autoCapitalize="none"
                  spellCheck={false}
                  minLength={isRegister ? 3 : undefined}
                  maxLength={isRegister ? 64 : undefined}
                  value={username}
                  onChange={(event) => setUsername(event.target.value)}
                  required
                />
              </div>
              <div>
                <Label htmlFor="password">密码</Label>
                <div className="relative">
                  <Input
                    id="password"
                    name="password"
                    type={showPassword ? "text" : "password"}
                    autoComplete={isRegister ? "new-password" : "current-password"}
                    aria-describedby={isRegister ? "password-help" : undefined}
                    autoCapitalize="none"
                    spellCheck={false}
                    minLength={isRegister ? 8 : undefined}
                    className="pr-16"
                    value={password}
                    onChange={(event) => setPassword(event.target.value)}
                    required
                  />
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    className="absolute bottom-0.5 right-1 top-0.5 h-auto px-2 text-muted-foreground"
                    aria-label={showPassword ? "隐藏密码" : "显示密码"}
                    aria-controls="password"
                    onClick={() => setShowPassword(!showPassword)}
                  >
                    {showPassword ? "隐藏" : "显示"}
                  </Button>
                </div>
                {isRegister && <p id="password-help" className="mt-1.5 text-xs text-muted-foreground">至少 8 个字符</p>}
              </div>
              {isRegister && (
                <>
                  <div>
                    <Label htmlFor="real-name">姓名</Label>
                    <Input id="real-name" name="name" autoComplete="name" maxLength={64} value={realName} onChange={(event) => setRealName(event.target.value)} required />
                  </div>
                  <div>
                    <Label htmlFor="email">邮箱 <span className="font-normal text-muted-foreground">（可选）</span></Label>
                    <Input id="email" name="email" type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} />
                  </div>
                </>
              )}
              {error && <ErrorBox message={error} />}
              <Button type="submit" size="lg" disabled={loading} className="w-full">
                {isRegister ? (loading ? "创建中…" : "创建管理员账号") : (loading ? "登录中…" : "登录")}
              </Button>
            </fieldset>
          </form>
        </div>
      </div>
    </main>
  );
}

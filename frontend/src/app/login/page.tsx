"use client";

import { useState } from "react";
import { Button, ErrorBox, Input, Label } from "@/components/ui";
import { useAuth } from "@/components/AuthProvider";

export default function LoginPage() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [realName, setRealName] = useState("");
  const [email, setEmail] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const { user, login, register, needsBootstrapSignup } = useAuth();

  const isRegister = needsBootstrapSignup && user === null;

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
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
      const message = err instanceof Error ? err.message : "操作失败";
      setError(message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="grid min-h-screen place-items-center bg-gradient-to-br from-teal-50 via-muted to-white p-4 sm:p-8">
      <div className="w-full max-w-md rounded-2xl border border-border bg-background px-5 py-7 shadow-sm sm:px-8 sm:py-9">
        <div className="mb-6">
          <div className="flex items-center gap-3 text-sm font-semibold text-primary">
            <span aria-hidden="true" className="grid h-9 w-9 place-items-center rounded-md bg-primary text-lg text-primary-foreground">∑</span>
            数学教研工作台
          </div>
          <h1 className="mt-5 text-2xl font-bold">{isRegister ? "创建首个管理员账号" : "登录工作台"}</h1>
          <p className="mt-1 text-sm leading-6 text-muted-foreground">
            {isRegister ? "首次使用需要创建管理员账号。后续账号由管理员在用户管理中创建。" : "使用机构分配的账号登录。"}
          </p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <Label htmlFor="login-username">用户名</Label>
            <Input
              id="login-username"
              name="username"
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              minLength={isRegister ? 3 : undefined}
              maxLength={64}
              required
            />
          </div>
          <div>
            <Label htmlFor="login-password">密码</Label>
            <Input
              id="login-password"
              name="password"
              type="password"
              autoComplete={isRegister ? "new-password" : "current-password"}
              aria-describedby={isRegister ? "password-hint" : undefined}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              minLength={isRegister ? 8 : undefined}
              required
            />
            {isRegister && <p id="password-hint" className="mt-1 text-xs text-muted-foreground">至少 8 个字符。</p>}
          </div>
          {isRegister && (
            <>
              <div>
                <Label htmlFor="login-name">姓名</Label>
                <Input
                  id="login-name"
                  name="real_name"
                  autoComplete="name"
                  value={realName}
                  onChange={(e) => setRealName(e.target.value)}
                  maxLength={64}
                  required
                />
              </div>
              <div>
                <Label htmlFor="login-email">邮箱（可选）</Label>
                <Input
                  id="login-email"
                  name="email"
                  type="email"
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              </div>
            </>
          )}
          {error && <div role="alert"><ErrorBox message={error} /></div>}
          <Button type="submit" size="lg" disabled={loading} className="w-full">
            {loading ? "正在提交…" : isRegister ? "创建管理员账号" : "登录"}
          </Button>
          {!isRegister && <p className="text-center text-xs text-muted-foreground">无法登录？请联系系统管理员。</p>}
        </form>
      </div>
    </main>
  );
}
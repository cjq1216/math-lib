import type { NextConfig } from "next";

// 服务端代理目标（node 侧变量，不会暴露给浏览器）
const API_BASE = process.env.API_PROXY_TARGET || "http://localhost:8000";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  // 生产镜像用 standalone 产物：只追踪 server.js 运行所需文件，
  // 避免把 devDependencies（tsc/eslint/tailwind 等约 300MB）带进镜像。
  output: "standalone",
  /**
   * FastAPI 路由以斜杠结尾（如 /api/v1/questions/），而 Next 默认会把
   * 带斜杠路径 308 到无斜杠，与后端 307 形成重定向死循环。必须关闭该规范化。
   */
  skipTrailingSlashRedirect: true,
  /**
   * 开发/生产都走同源代理：
   * 前端请求 /api/v1/* → 后端 API，避免 CORS 与 Cookie 问题。
   * 前端代码统一用相对路径调用（src/lib/api.ts 的 BASE 默认空）。
   */
  async rewrites() {
    return [
      // FastAPI 集合路由以斜杠结尾；Next 默认 :path* 匹配会吞掉尾斜杠，
      // 触发后端 307（绝对 URL 指向后端端口）→ 浏览器跨域 fetch 失败。
      // 必须先匹配带斜杠形式并在 destination 原样补回。
      {
        source: "/api/v1/:path*/",
        destination: `${API_BASE}/api/v1/:path*/`,
      },
      {
        source: "/api/v1/:path*",
        destination: `${API_BASE}/api/v1/:path*`,
      },
      {
        source: "/static/:path*",
        destination: `${API_BASE}/static/:path*`,
      },
    ];
  },
};

export default nextConfig;

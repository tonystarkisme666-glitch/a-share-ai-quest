# 部署上线与手机桌面图标指南

本项目采用 **「GitHub Actions 云端定时记账 + 静态前端自动发布」** 架构，**电脑关机也能每周一至周五 11:35 / 15:35（北京时间）自动拉取真实 A 股行情更新并刷新网页**。

---

## 一、最省心免费闭环方案：GitHub Pages + GitHub Actions（推荐）

只需一个免费 GitHub 账号，无需服务器、无需信用卡，同时获得：
- **每天两次全自动更新**（`.github/workflows/daily_trade.yml`，非交易日自动跳过）
- **公网 HTTPS 永久链接**（`https://<你的用户名>.github.io/<仓库名>/`），手机/电脑/任何浏览器随时打开

### 上线 3 步走：
1. **上传项目到 GitHub 仓库**
   - 在 GitHub 新建仓库（例如 `a-share-ai-quest`，建议设为 `Public` 以免费使用 GitHub Pages 与无限 Actions 分钟数）。
   - 将整个 `C:\Users\Jeremy\.gemini\antigravity\scratch\a-share-ai-quest` 目录推送到 `main` 分支（或直接用 GitHub Desktop / 网页上传）。
2. **开启 GitHub Pages 自动发布**
   - 打开仓库 → `Settings` → 左侧 `Pages` → `Build and deployment` 下的 `Source` 选择 **`GitHub Actions`**。
3. **开启定时任务并首次试跑**
   - 打开仓库 → `Actions` 标签 → 如提示开启 workflows 点击启用。
   - 选中左侧 **`A-Share Daily AI Trading Cycle & Deploy`** → 右侧点击 **`Run workflow`** → `Run workflow` 按钮即可立即触发一次云端构建与发布。
   - 完成后页面顶部会出现你的专属公网地址：`https://<你的用户名>.github.io/<仓库名>/`。

> **权限检查**：在仓库 `Settings → Actions → General → Workflow permissions` 中确认选中 **`Read and write permissions`**，确保定时任务能自动提交更新后的 `data/*.json` 账本。

---

## 二、可选加速方案：Vercel / Cloudflare Pages

如果你希望国内访问更快，可将同一个 GitHub 仓库导入 **Vercel** 或 **Cloudflare Pages**：
- **Vercel**：仓库根目录已内置 `vercel.json`，直接 `Import Git Repository` → 点击 `Deploy` 即可，每次 Actions 自动更新账本后会自动触发重新部署。
- **Cloudflare Pages**：连接同一 GitHub 仓库，构建命令填：
  - Build command: `cd web && npm install --no-audit --no-fund --legacy-peer-deps && npm run build`
  - Build output directory: `web/dist`

---

## 三、可选配置：AI 战报大模型简评密钥

不填任何密钥也能 100% 正常运行（自动生成零误差的确定性量化简评）。  
如果希望每日简评调用你自己的大模型润色，请在 GitHub 仓库 **`Settings → Secrets and variables → Actions → New repository secret`** 添加：
- `AI_API_KEY`：你的 OpenAI 兼容接口密钥
- `AI_BASE_URL`：接口地址（例如 `https://api.openai.com/v1` 或兼容服务商地址）
- `AI_MODEL`：模型名称（例如 `gpt-4o-mini`）

> 所有净值、税费、T+1 与买卖数量仍由 Python 确定性代码硬校验，大模型只负责润色文字简评，绝不参与算账。

---

## 四、把网页变成手机「小程序」桌面图标

拿到你的公网 HTTPS 网址（或同 Wi-Fi 局域网地址）后：
- **iPhone（Safari）**：打开网址 → 点击底部「分享」图标 → 选择 **「添加到主屏幕」** → 命名「AI模拟炒股」→ 添加。
- **Android（Chrome / Edge / 夸克等）**：打开网址 → 点击右上角菜单 `⋮` → 选择 **「添加到主屏幕」** 或 **「安装应用」**。

点击桌面图标即可以全屏 App 风格打开！

---

## 五、本地一键触发与预览命令（Windows PowerShell）

```powershell
# 进入项目目录
cd "C:\Users\Jeremy\.gemini\antigravity\scratch\a-share-ai-quest"

# 1. 实时行情探针（腾讯 vs 东方财富交叉校验）
.\scripts\run_local.ps1 probe

# 2. 运行全部单元测试
.\scripts\run_local.ps1 test

# 3. 手动演练一次盘中巡检（不修改账本）
.\scripts\run_local.ps1 patrol -ForceTradingDay -DryRun

# 4. 手动真实结算一次收盘（含 GC001 逆回购生息）
.\scripts\run_local.ps1 close -ForceTradingDay

# 5. 本地启动前端网页预览（支持同 Wi-Fi 手机访问）
cd web
npx.cmd vite --host 0.0.0.0 --port 5173
```

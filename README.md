# A股「1万元AI真实行情模拟炒股 · 升级打怪」

长期自动运行、手机与电脑端自适应（小程序视觉风格）的中国 A 股模拟炒股 Web App。

## 核心红线
- 资金为虚拟模拟盘（初始本金 **¥10,000.00**）。
- **所有行情、交易日历、买卖价格、涨跌幅、成交规则、税费计算 100% 真实**，严禁随机数、假数据或静态快照。
- 全部算账逻辑由 Python 确定性代码硬校验（整手 100 股、T+1 锁仓、税费实扣、涨跌停/停牌限制、GC001 逆回购隔夜生息）。

## 目录结构
- `data/`：策略配置 (`config.json`) 与结构化账本 JSON（后续阶段生成：`portfolio.json`、`trades.json`、`nav_history.json`、`daily_briefs.json`、`achievements.json`）
- `engine/`：Python 3 真实行情抓取与确定性交易记账引擎
  - `config.py`：配置与路径加载
  - `market_data.py`：三源实时行情抓取（主：腾讯财经 / 备：东方财富 / 兜底：新浪财经）与交叉校验
  - `probe_quotes.py`：实时行情探针脚本
- `tests/`：交易引擎单元测试（阶段 3 实现）
- `web/`：React + Vite + TypeScript + TailwindCSS + Recharts 小程序风格前端（阶段 4 实现）
- `scripts/`：本地一键触发与辅助脚本
- `.github/workflows/`：云端定时任务 `daily_trade.yml`（北京时间周一至周五 11:35 / 15:35）

## 五阶段路线图
1. **阶段 1**：架构与目录初始化（已完成）
2. **阶段 2**：真实行情源实测探针（已完成，三源零偏差）
3. **阶段 3**：确定性交易引擎、单元测试与首日 ¥10,000 真实建仓（已完成，10/10 单测通过）
4. **阶段 4**：小程序风格前端与升级打怪系统开发验收（已完成，双视图浏览器验收通过）
5. **阶段 5**：GitHub Actions 定时任务与部署上线指南（已完成，详见 [DEPLOY.md](DEPLOY.md)）

## 快速命令
```powershell
.\scripts\run_local.ps1 probe   # 实时行情探针
.\scripts\run_local.ps1 test    # 确定性引擎单元测试
cd web; npx.cmd vite --host 0.0.0.0 --port 5173   # 启动本地及局域网预览
```

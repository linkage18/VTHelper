# VTHelper

> 桌面 Live2D AI 助手 — VTuber 形象 × DeepSeek Agent × 电脑控制 × 自主工作循环

---

## 声明

本项目基于 [Open-LLM-VTuber](https://github.com/Open-LLM-VTuber/Open-LLM-VTuber) v1.2.1 进行二次开发，在其架构基础上深度改造和扩展。感谢原项目的出色工作。

### 与原项目的差异

| 维度 | Open-LLM-VTuber | VTHelper |
|------|----------------|----------|
| **定位** | 通用 AI VTuber 框架 | 桌面 AI 助手 + 自主 Agent |
| **AI 内核** | 多 LLM 可选 | DeepSeek (OpenAI 兼容) |
| **工具系统** | MCP 外部进程 | 内置 11 工具 + MCP，三级权限控制 |
| **权限控制** | 无 | allow/ask/deny，弹窗确认 |
| **Agent 循环** | 单次工具调用 | MAX_STEPS=25 硬限制循环 |
| **持久化记忆** | 无 | SQLite FTS5 全文搜索 |
| **子代理** | 无 | Actor 模型，并行任务 |
| **任务追踪** | 无 | 树形任务 T1, T1.1, T1.2 |
| **Cron 调度** | 无 | APScheduler 定时任务 |
| **工作状态** | 无 | Live2D 表情/气泡联动 |
| **提示词** | 英文 | 全中文 |

---

## 完成情况

### ✅ 已完成

- [x] Live2D 桌面显示（Electron 透明窗口 + 猫娘 Mao）
- [x] DeepSeek AI 接入（语音对话 + 文本对话）
- [x] 语音识别（sherpa-onnx 离线 ASR）
- [x] 语音合成（Edge-TTS / pyttsx3）
- [x] 11 个 OpenCode 风格工具
- [x] 三级权限系统（allow/ask/deny）
- [x] 权限确认弹窗（WebSocket 驱动）
- [x] WorkStateManager（Live2D 表情/气泡联动）
- [x] SQLite FTS5 持久化记忆
- [x] Session Checkpoint/Restore
- [x] Agent Loop（MAX_STEPS=25 硬限制）
- [x] Actor 子代理系统
- [x] Task 任务追踪系统
- [x] APScheduler Cron 调度
- [x] EventBus 组件解耦
- [x] 全中文提示词
- [x] MCP 协议兼容（time 服务器等）

### 🚧 进行中 / 待完善

- [ ] 权限系统前端弹窗联调（confirm WS 消息链路）
- [ ] 用户检测 + 自动切换交互/自主模式
- [ ] ARIS 风格的双模型评审循环
- [ ] 摄像头面部追踪（MediaPipe）
- [ ] 摄像头 → Live2D 表情驱动
- [ ] 工具输出截断（2000行/50KB）
- [ ] Edge-TTS 国内网络稳定性优化
- [ ] 打包分发（exe 安装包）

### 📅 未来计划

- **Phase 4**：摄像头用户检测 + 面部追踪 + 表情驱动
- **Phase 5**：ARIS 双模型评审循环 + Skill 系统
- **Phase 6**：Cron 自动问候 + 定时任务 + 成果汇报
- **Phase 7**：打包发布（electron-builder + PyInstaller）

---

## 技术栈

| 层级 | 技术 |
|------|------|
| 桌面壳 | Electron |
| Live2D | Cubism WebGL SDK |
| 后端 | Python 3.10+ / FastAPI |
| AI | DeepSeek API |
| ASR | sherpa-onnx |
| TTS | Edge-TTS / pyttsx3 |
| Agent 框架 | MCP + 自研 Harness |
| 持久化 | SQLite FTS5 |
| 调度 | APScheduler |

---

## 快速开始

### 环境要求

- Python 3.10+
- Node.js 18+
- Git
- DeepSeek API Key

### 安装

```bash
git clone --recurse-submodules https://github.com/linkage18/VTHelper.git
cd VTHelper
uv sync
cd frontend && npm install && cd ..
```

### 配置

```bash
cp conf.yaml.template conf.yaml
# 编辑 conf.yaml，填入你的 DeepSeek API Key
```

### 运行

```bash
# 终端 1：后端
python run_server.py

# 终端 2：前端
cd frontend && npm run dev
```

---

## 权限配置

```yaml
harness:
  max_steps: 25
  permission:
    system_info: allow    # 自动执行
    glob: allow
    grep: allow
    question: allow
    read: ask             # 弹窗确认
    bash: ask
    screenshot: ask
    webfetch: ask
    clipboard_read: ask
    clipboard_write: ask
    write: deny           # 默认禁止
```

---

## 架构

```
Electron Shell
  ├── Live2D (猫娘) + 气泡字幕 + 确认弹窗
  └── WebSocket
        │
Python Backend (FastAPI)
  ├── Harness
  │   ├── ToolRegistry   — 工具注册/执行
  │   ├── Permission     — 三级权限
  │   ├── AgentLoop      — MAX_STEPS=25
  │   ├── Memory         — SQLite FTS5
  │   ├── Actor          — 子代理
  │   ├── Task           — 任务追踪
  │   └── Scheduler      — Cron
  ├── ASR (sherpa-onnx)
  ├── TTS (Edge/pyttsx3)
  ├── MCP (time 等)
  └── WorkState         — Live2D 表情联动
```

---

## 内置工具

| 工具 | 说明 | 权限 |
|------|------|------|
| `bash` | 执行 shell 命令 | ask |
| `screenshot` | 截图（保存为文件） | ask |
| `read` | 读取文件 | ask |
| `write` | 写入文件 | deny |
| `glob` | 文件搜索 | allow |
| `grep` | 内容搜索 | allow |
| `webfetch` | 网页抓取 | ask |
| `clipboard_read` | 读取剪贴板 | ask |
| `clipboard_write` | 写入剪贴板 | ask |
| `system_info` | 系统信息 | allow |
| `question` | 询问用户 | allow |

---

## 致谢

- [Open-LLM-VTuber](https://github.com/Open-LLM-VTuber/Open-LLM-VTuber) — Live2D + LLM 基础架构
- [OpenCode](https://github.com/anomalyco/opencode) — Agent harness 设计参考
- [MiMo-Code](https://github.com/XiaomiMiMo/MiMo-Code) — 记忆、子代理等设计参考
- [Live2D Cubism](https://www.live2d.com/) — 模型渲染引擎

---

## License

MIT

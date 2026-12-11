# 本地开源大模型接入终端 Agent（Claude Code / Codex / AGY）全流程实录与纯离线极速配置指南

> **文档生成时间**：2026-12-10  
> **所属项目**：`D:\Antigravity\Models`  
> **用途说明**：完整记录本机 `Qwen4-35B-A3B` 开源模型接入终端编程助手（Claude Code `v2.1.337`）的概念拆解、协议实测、纯离线防断网/防死代理全局改造、从 `61 秒` 提速至 `3~4 秒` 的排障过程，以及 Antigravity 跨设备云端使用方案。可直接上传至 Antigravity **Remote Project**（Resources → Upload Files，单文件远小于 `8 MiB` 限制）或复制到任意新电脑作为上下文继续对话。

---

## 目录

1. [核心概念澄清：模型（大脑） vs 工具环境（手）](#一核心概念澄清模型大脑-vs-工具环境手)
2. [本机硬件与本地模型服务基线环境](#二本机硬件与本地模型服务基线环境)
3. [三大终端 CLI 直连本地 `8081` 端口实测对比](#三三大终端-cli-直连本地-8081-端口实测对比)
4. [Claude Code 永久全局本地化 & 纯离线防代理故障配置](#四claude-code-永久全局本地化--纯离线防代理故障配置)
5. [性能排障实录：从 `1m 1s` 提速 15 倍至 `3~4 秒`（附 `6276%` 溢出修复）](#五性能排障实录从-1m-1s-提速-15-倍至-34-秒附-6276-溢出修复)
6. [日常极简用法与模型一键切换脚本](#六日常极简用法与模型一键切换脚本)
7. [附录 A：Codex CLI 直连本地 `8081` 配置](#附录-acodex-cli-直连本地-8081-配置)
8. [附录 B：Antigravity 跨电脑与云端沙箱（Remote）方案对比](#附录-bantigravity-跨电脑与云端沙箱remote方案对比)

---

## 一、核心概念澄清：模型（大脑） vs 工具环境（手）

一个能干活的 AI 编程助手由两部分解耦组成：

```text
终端 AI 助手 = 模型（大脑：负责推理与决策）
             + 工具环境（手：负责读写本地文件、执行 Shell/PowerShell 命令、curl 联网、挂载 MCP 工具）
```

- **模型本身不绑定工具**：聊天网页里的模型之所以“不能改本地文件”或“不能联网”，只是因为网页没有给它配本地终端工具。
- **本地无限 Token 开源模型 + 终端 CLI = 完全体本地 Agent**：只要终端工具（如 Claude Code、Codex CLI）支持的 API 协议与本地推理引擎（`llama.cpp` `llama-server`）兼容，就能用本地显卡+内存跑的开源大脑直接驱动终端的“手”——既拥有读写文件、跑代码、联网抓数据的完整能力，又完全免费、无限 Token、断网可用、数据不出本机。

---

## 二、本机硬件与本地模型服务基线环境

### 1. 本机硬件规格
- **CPU**：13th Gen Intel Core i5-13600KF（14 核 20 线程：6P + 8E）
- **GPU**：NVIDIA GeForce RTX 4060 Ti **8 GB**
- **内存**：32 GB DDR5-4800 双通道
- **存储**：`D:` 盘 1TB NVMe SSD（项目自包含于 `D:\Antigravity\Models`，不占 C 盘）

### 2. 本地推理服务（`llama.cpp` 多模型路由模式）
- **引擎版本**：`llama-server` `1.1.1-dev`（build `b13098`，Windows CUDA 13.5 x64）
- **启动脚本**：`D:\Antigravity\Models\start-router.ps1`（内部调用 `manage.py router --port 8081 --max-models 1`）
- **监听地址**：`http://127.0.0.1:8081`
- **已注册可热切换的本地模型**（定义于 `models.json` 与 `models-preset.ini`，同时最多驻留 1 个模型防爆内存）：
  1. `Qwen4-Cyber-35B-A3B`：网络安全微调版（`IQ4_XS` imatrix + `mmproj-BF16.gguf` 视觉组件，`ctx_size = 32768`）
  2. `Qwen4-Official-35B-A3B`：官方原版（`UD-IQ4_XS` + `mmproj-BF16.gguf` 视觉组件，`ctx_size = 32768`）
- **关键三层混合卸载参数**：
  - `-ngl 999 -fa on -ctk q8_0 -ctv q8_0`：所有层注意力与 32K 8-bit KV 缓存锁在 8G 显存内（显存占用约 `6.35 / 8.0 GiB`）
  - `--cpu-moe`：MoE 稀疏专家权重（每次仅激活 3B）驻留 32G DDR5 内存，单流生成速度约 **26~31 tok/s**
  - `-ot per_layer_token_embd=CPU`：20B Engram 词表（`10.73 GiB`）隔离出显存，按需走内存/NVMe `mmap`

---

## 三、三大终端 CLI 直连本地 `8081` 端口实测对比

经真机 HTTP 请求实测，`D:\Antigravity\Models\runtime\llama.cpp\llama-server.exe`（`b13098`）**原生同时实现了三大主流 API 协议**（均直接返回 `HTTP 200`，无需额外部署 LiteLLM 等协议转换代理）：

1. **Anthropic Messages API**：`POST http://127.0.0.1:8081/v1/messages`
2. **OpenAI Responses API**：`POST http://127.0.0.1:8081/v1/responses`
3. **OpenAI Chat Completions API**：`POST http://127.0.0.1:8081/v1/chat/completions`

| 终端工具 | 所需协议 | 能否直连 `127.0.0.1:8081` | 本机安装状态 | 结论与建议 |
| :--- | :--- | :--- | :--- | :--- |
| **Claude Code** (`claude`) | Anthropic `/v1/messages` | **✅ 原生零中转直连** | **已从 `2.1.76` 更新至 `2.1.337`** | **首选主力**：工具链成熟、支持纯离线与精简模式 |
| **Codex CLI** (`codex`) | OpenAI `/v1/responses` | **✅ 原生零中转直连** | 未安装（可按需装） | 次选：配置 `config.toml` 的 `base_url` 即可直连 |
| **Antigravity CLI** (`agy`) | Google 云端 / `gemini-api://` | **❌ 暂不支持直连本地 OpenAI/Anthropic 端口** | 未安装 | `customModelsConfig` 仅接受 `gemini-api://` 格式端点 |

---

## 四、Claude Code 永久全局本地化 & 纯离线防代理故障配置

### 设计目标
- **不登录任何云端账号**：在电脑任意目录打开 PowerShell / CMD / VS Code 终端，直接敲 `claude` 就连本地 `127.0.0.1:8081`。
- **彻底断网可用**：拔掉网线、无外网时，不弹登录框、不后台刷新 OAuth、不检查更新、不拉取云端特性开关、不发遥测导致卡死。
- **防死代理故障**：即使系统残留了失效的 `HTTP_PROXY` / `HTTPS_PROXY` / `socks5://127.0.0.1:10808` 环境变量，访问本地 `127.0.0.1:8081` 也强制走本地环回直连，绝不经过代理。

### 1. 更新 Claude Code CLI 至最新版
```powershell
npm install -g @anthropic-ai/claude-code@latest
claude --version
# 当前已验证版本: 2.1.337 (Claude Code)
```

### 2. 清理云端 OAuth 残留并固定初始化状态
- 将 `%USERPROFILE%\.claude\.credentials.json` 备份重命名为 `.credentials.json.cloud.bak`（彻底消除 `claude.ai connectors` 提示及后台 OAuth 刷新）。
- 在 `%USERPROFILE%\.claude.json` 中固定 `"hasCompletedOnboarding": true` 并移除 `oauthAccount` 字段，确保离线冷启动直入会话。

### 3. 全局配置文件 `%USERPROFILE%\.claude\settings.json`
当前本机已写入的完整配置如下（路径：`C:\Users\admin\.claude\settings.json`）：

```json
{
  "skipDangerousModePermissionPrompt": true,
  "model": "Qwen4-Cyber-35B-A3B",
  "modelPicker": {
    "replaceBuiltInOptions": true,
    "options": [
      {
        "model": "Qwen4-Cyber-35B-A3B",
        "label": "Qwen4-Cyber-35B-A3B (本地网络安全版)",
        "description": "本地 127.0.0.1:8081 · 32K 上下文 · 极速精简离线"
      },
      {
        "model": "Qwen4-Official-35B-A3B",
        "label": "Qwen4-Official-35B-A3B (本地官方原版)",
        "description": "本地 127.0.0.1:8081 · 32K 上下文 · 极速精简离线"
      }
    ]
  },
  "env": {
    "ANTHROPIC_BASE_URL": "http://127.0.0.1:8081",
    "ANTHROPIC_AUTH_TOKEN": "sk-local",
    "ANTHROPIC_DEFAULT_MODEL": "Qwen4-Cyber-35B-A3B",
    "ANTHROPIC_SMALL_FAST_MODEL": "Qwen4-Cyber-35B-A3B",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL": "Qwen4-Cyber-35B-A3B",
    "ANTHROPIC_DEFAULT_SONNET_MODEL": "Qwen4-Cyber-35B-A3B",
    "ANTHROPIC_DEFAULT_OPUS_MODEL": "Qwen4-Cyber-35B-A3B",
    "CLAUDE_CODE_SIMPLE": "1",
    "CLAUDE_CODE_SIMPLE_SYSTEM_PROMPT": "1",
    "CLAUDE_CODE_MAX_CONTEXT_TOKENS": "32768",
    "DISABLE_AUTO_COMPACT": "1",
    "CLAUDE_CODE_ENABLE_GATEWAY_MODEL_DISCOVERY": "1",
    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
    "CLAUDE_CODE_DISABLE_FEATURE_FLAGS": "1",
    "CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY": "1",
    "DISABLE_AUTOUPDATER": "1",
    "DISABLE_TELEMETRY": "1",
    "DISABLE_ERROR_REPORTING": "1",
    "DISABLE_COST_WARNINGS": "1",
    "NO_PROXY": "127.0.0.1,localhost,::1",
    "no_proxy": "127.0.0.1,localhost,::1"
  }
}
```

> **配置要点说明**：
> - 使用 `ANTHROPIC_AUTH_TOKEN`（Bearer 模式）而非 `ANTHROPIC_API_KEY`，交互模式下不会弹出“是否确认使用自定义 API Key”的拦截确认框。
> - `modelPicker.replaceBuiltInOptions = true`：在交互界面输入 `/model` 时，不再列出无用的云端 Opus/Sonnet，只展示本地两个模型。
> - 将 `SMALL_FAST` / `HAIKU` / `SONNET` / `OPUS` 全部指向同一个当前激活的本地模型，防止 Claude Code 后台发子任务时请求异名模型，导致 `--models-max 1` 的路由服务来回卸载/重载 30GB 权重。

### 4. Windows 用户级持久化环境变量（换新电脑一键复现脚本）
由于 Node.js 网络栈（如 `NO_PROXY`）与部分启动期参数在读取 `settings.json` 之前就会初始化，需同步写入 Windows 用户级环境变量：

```powershell
$vars = @{
    "ANTHROPIC_BASE_URL"                         = "http://127.0.0.1:8081"
    "ANTHROPIC_AUTH_TOKEN"                       = "sk-local"
    "CLAUDE_CODE_SIMPLE"                         = "1"
    "CLAUDE_CODE_SIMPLE_SYSTEM_PROMPT"           = "1"
    "CLAUDE_CODE_MAX_CONTEXT_TOKENS"             = "32768"
    "DISABLE_AUTO_COMPACT"                       = "1"
    "CLAUDE_CODE_ENABLE_GATEWAY_MODEL_DISCOVERY" = "1"
    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"   = "1"
    "CLAUDE_CODE_DISABLE_FEATURE_FLAGS"          = "1"
    "CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY"        = "1"
    "DISABLE_AUTOUPDATER"                        = "1"
    "DISABLE_TELEMETRY"                          = "1"
    "DISABLE_ERROR_REPORTING"                    = "1"
    "DISABLE_COST_WARNINGS"                      = "1"
    "NO_PROXY"                                   = "127.0.0.1,localhost,::1"
}
foreach ($kv in $vars.GetEnumerator()) {
    [Environment]::SetEnvironmentVariable($kv.Key, $kv.Value, "User")
}
```

> **极端故障模拟实测**：在人为注入死代理（`HTTP_PROXY=http://127.0.0.1:59999`、`HTTPS_PROXY=http://127.0.0.1:59999`、`ALL_PROXY=socks5://127.0.0.1:59999`，模拟代理软件崩溃且无外网）的情况下，裸跑 `claude` 依然零报错秒连本地 `8081` 端口。

---

## 五、性能排障实录：从 `1m 1s` 提速 15 倍至 `3~4 秒`（附 `6276%` 溢出修复）

### 1. 问题现象
首次在终端打开 `claude` 提问 `你是什么模型`（仅 6 个汉字）：
- Claude Code 显示 `Thought for 1m 1s`（总耗时 **60.95 秒**），且右下角状态栏显示异常数字 `6276% until auto-compact`。
- 而同一时间在 `http://127.0.0.1:8081` 网页端问同样的问题，生成 515 tokens 长回答仅需 **19 秒**。

### 2. 根因定位（`logs/router-server.log` 精确数据）
核查服务端日志 `task 5369` 发现：
- **Prompt 预填充耗时占了 93%（56.64 秒）**：
  - `prompt eval time = 56643.62 ms / 14240 tokens (251.40 tokens per second)`
  - `eval time = 4304.42 ms / 88 tokens (20.21 tokens per second)`
- **原因**：Claude Code 默认模式在首轮对话背后硬塞了 **`14,240 tokens`**（约 2 万多字英文系统提示词 + 20 多个云端/协作内置工具的庞大 JSON Schema）。在 `--cpu-moe` 混合卸载架构下，单字生成（`26~28 tok/s`）很快，但吞吐 1.4 万 token 的批量预填充速度为 `~250 tok/s`，白白消耗了 **56.6 秒**，且直接吃掉了 32K 上下文窗口的 44%。
- **右下角 `6276% until auto-compact` 溢出原因**：
  - Claude Code 内部自动压缩触发阈值公式默认预留约 `33,000 tokens` 缓冲；当 `CLAUDE_CODE_MAX_CONTEXT_TOKENS = 32768` 时，`32768 - 33000 = -232`（变为负数），`(-232 - 14328) / (-232) = +62.76`，导致界面显示 `6276%`。

### 3. 解决措施与实测提速对比
1. **开启 `CLAUDE_CODE_SIMPLE=1`（精简极速模式）**：
   - 剔除 20+ 冗余工具 Schema 与动态路径前缀，仅保留最核心且完备的三大基础工具：**`Bash`（执行任意命令/搜索/联网 curl）+ `Read`（读文件）+ `Edit`（创建/修改文件）**。
   - 系统提示词体积从 **`14,240 tokens` 暴降至 `1,119 tokens`**（缩减 **92%**），且因不含动态工作目录前缀，跨目录启动也能直接命中 `llama-server` 的 KV 缓存！
2. **开启 `DISABLE_AUTO_COMPACT=1`**：
   - 关闭导致负数溢出的自动压缩阈值展示（保留手动 `/compact` 命令可用；初始仅占 1.1K tokens，32K 窗口可连续对话数十上百轮）。

| 指标 | 优化前（默认全量工具模式） | 优化后（`CLAUDE_CODE_SIMPLE=1`） | 提升幅度 |
| :--- | :--- | :--- | :--- |
| **初始系统+工具 Prompt** | `14,240 tokens` | **`1,119 tokens`** | **减少 92% 冗余上下文** |
| **剩余可用对话上下文** | `~18,500 tokens` | **`~31,600 tokens`** | **可用空间增加 71%** |
| **首轮冷预填充耗时** | `56.64 秒` | **`2.4 ~ 5.7 秒`** | **提速 10 ~ 23 倍** |
| **单轮问答总耗时** | `60.95 秒` | **`2.88 ~ 4.09 秒`** | **提速 ~15 倍** |
| **两轮真实工具调用总耗时**（调命令行查 `*.ps1` 并汇总） | > 65 秒 | **`8.30 秒`（全程两轮交互）** | **丝滑可用** |

---

## 六、日常极简用法与模型一键切换脚本

### 1. 日常启动步骤
1. 确认本地模型路由已启动（若刚开机，运行 `D:\Antigravity\Models\start-router.ps1`）。
2. 进入你的具体项目目录（**注意：不要在 `D:\` 整个盘符根目录下启动**，避免搜索工具遍历全盘）：
   ```powershell
   cd D:\你的项目目录
   claude
   ```

### 2. 一键切换全局默认本地模型（`switch-claude-model.ps1`）
已保存在 `D:\Antigravity\Models\switch-claude-model.ps1`，用于同时同步主模型与所有子模型环境变量，避免路由频繁卸载切换：

```powershell
# 切换为本地官方原版 (Qwen4-Official-35B-A3B)
D:\Antigravity\Models\switch-claude-model.ps1 official

# 切换为本地网络安全版 (Qwen4-Cyber-35B-A3B)
D:\Antigravity\Models\switch-claude-model.ps1 cyber
```

---

## 附录 A：Codex CLI 直连本地 `8081` 配置

若后续需要安装使用 OpenAI 的 Codex CLI，同样可零中转直连本机 `8081` 端口的 `/v1/responses` 接口：

```powershell
npm install -g @openai/codex
```

编辑 `%USERPROFILE%\.codex\config.toml`：

```toml
model = "Qwen4-Cyber-35B-A3B"
model_provider = "local_llama"

[model_providers.local_llama]
name = "Local llama.cpp Router"
base_url = "http://127.0.0.1:8081/v1"
wire_api = "responses"
```

---

## 附录 B：Antigravity 跨电脑与云端沙箱（Remote）方案对比

已有本地对话绑定本机工作区路径（记录位于 `%USERPROFILE%\.gemini\antigravity\brain\<conversation-id>`），不支持中途直接转为脱离本机的云端容器对话。跨设备使用有三种官方模式：

| 模式名称 | 代码与工具跑在哪里 | 原电脑关机后能否继续 | 适用场景与关键规格 |
| :--- | :--- | :--- | :--- |
| **1. Remote Control（远程控制本机）** | **你家里这台电脑**（可直接访问 D 盘与本地 `8081` 模型） | ❌ 原电脑需保持开机联网 | 在本机 `Settings -> Application -> Enable Remote Control` 开启；去任意电脑/手机打开 `https://antigravity.google.com` 登录同账号选中本机，即可**直接打开并继续本机的现有本地对话**。 |
| **2. Remote Agents（纯云端沙箱）** | **Google Cloud 托管隔离 Linux 容器**（`/home/antigravity`，无独立本地 GPU） | ✅ 原电脑可彻底关机，多端网页/App 实时同步 | 需个人 **Google AI Pro / Ultra** 账号，在**新建对话**时将 `This Computer` 切为 `Remote`。每个新对话分配全新干净 Linux 环境（支持终端、云端浏览器、端口预览；持久化依赖通过 `/env-setup` 写入 `/home/antigravity/env-setup.sh`）。<br>**资源配额**：本地直传单文件 `≤ 8 MiB`、单项目 `≤ 50 个文件 / 100 MiB`、账号总计 `≤ 2 GiB`（挂载 `/home/antigravity/upload`）；大仓库通过 **GitHub OAuth** 或 **Google Drive** 挂载，不受 `8 MiB` 限制。 |
| **3. Connect over SSH（连自有云服务器）** | **你自己的 64 位 Linux 云服务器 / VPS** | ✅ 原电脑可关机，任务在自有服务器持续运行 | 侧边栏 `Create New Project -> SSH Host...` 连接；硬盘、内存、GPU 与机房地区 100% 由你自己的服务器决定。 |

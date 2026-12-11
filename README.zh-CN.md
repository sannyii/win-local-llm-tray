# Windows 便携式本地开源大模型管理器 (`llama.cpp` 多模型路由 + 极简系统托盘)

[English](./README.md) | **简体中文**

一个**完全绿色自包含、Windows 即开即用**的本地 GGUF 开源大模型下载、硬件体检、多模型网页热切换与系统托盘管理模板——**不污染 C 盘、无需安装臃肿客户端，自带 17 KB 纯原生 `.NET` 防误报系统托盘开关**。

![三层混合卸载架构图](./docs/images/01-three-tier-architecture.jpg)

---

## 核心亮点

- **100% 目录自包含（零 C 盘占用）**：推理引擎（`runtime/llama.cpp`）、模型权重（`models/`）、Python 虚拟环境（`.venv`）、下载缓存与运行日志全部收拢在当前目录内，随便放在任何大容量 NVMe 固态硬盘（如 `D:\` 或移动固态）即插即用。
- **Windows 双击即开即用（`start.bat`）**：在新电脑克隆仓库后直接双击 `start.bat`，脚本会自动识别本机显卡/CUDA 版本、下载匹配的便携版 `llama.cpp`、初始化 `.venv`、调用 Windows 自带 `csc.exe` 编译托盘程序并启动到右下角。
- **17 KB 原生 `.NET` 托盘开关（`ModelTray.exe`，零杀软误报）**：
  - 直接用系统内置微软官方 C# 编译器生成，**无加壳、无 PyInstaller 自解压、无黑框弹窗**，Windows Defender 绿灯放行；
  - 右键一键**启动服务**、**仅卸载模型（释放 20G+ 内存但保留聊天网页在线）**、**彻底关闭服务释放全部显存/内存**，并支持**托盘菜单一键中/英文实时切换**。
- **网页下拉框多模型热切换（Router Mode）**：在自带聊天网页 `http://127.0.0.1:8081` 顶部下拉框直接点选不同模型，后台自动卸载旧模型再加载新模型（`--models-max 1`），严防爆显存与爆内存。
- **8G 显存畅跑 35B MoE + 视觉**：内置针对消费级显卡的三层混合卸载参数（`--cpu-moe` + `override-tensor`），实测 **RTX 4060 Ti 8GB + 32GB DDR5 + NVMe SSD** 运行 **Qwen4-35B-A3B（含识图）** 生成速度高达 **28–31 tok/s**，显存仍留有约 1.8 GB 余量。
- **多协议开箱兼容**：自带高颜值聊天网页（支持拖图识图）+ 标准 OpenAI `/v1` 接口 + 原生 Anthropic `/v1/messages` 接口（可直接纯离线驱动 **Claude Code**）。

![传统按层切分 vs llama.cpp MoE 精细卸载对比](./docs/images/02-moe-vs-layer-offload.jpg)

---

## 30 秒快速上手（Windows 10 / 11）

### 环境要求
- **Windows 10 / 11 (64 位)**
- 已安装 **Python 3.10+** 并加入 `PATH` *(若未安装，一行命令即可装好：`winget install Python.Python.3.12`)*
- *(推荐)* NVIDIA 显卡并更新好显卡驱动（若无 N 卡，初始化脚本会自动回退至 Vulkan / CPU 版本）。

### 第 1 步：克隆仓库并双击 `start.bat`

```powershell
git clone https://github.com/sannyii/win-local-llm-tray.git
cd win-local-llm-tray
.\start.bat
```

首次运行 `start.bat` 会全自动完成：
1. 创建 `.venv` 并安装 `huggingface_hub`、`requests`；
2. 自动检测本机 GPU / CUDA 版本并拉取最新便携版 `llama.cpp` 到 `runtime\llama.cpp\`；
3. 调用 Windows 自带 `csc.exe` 秒级编译 `ModelTray.exe`（17 KB）并挂入右下角托盘。

### 第 2 步：切换中文 & 硬件体检 & 高速下载模型

默认界面为英文，可随时一键切为中文（托盘与命令行共享语言设置）：

```powershell
# 1. 切换为中文界面（也可直接右键右下角托盘图标点“🌍 语言: 切换到中文”）
.\manage.bat lang zh

# 2. 查看本机硬件体检 & 评估模型是否跑得动
.\manage.bat hardware
.\manage.bat check qwen4-35b-a3b
.\manage.bat check --name "任意14B-Q4模型" --core-gb 9.0

# 3. 下载模型（支持断点续传；中文模式下 --source auto 会自动优先走魔搭 ModelScope 国内高速直连！）
.\manage.bat download qwen4-35b-a3b

# 也可显式指定下载源（modelscope / hf / hf-mirror）：
.\manage.bat download qwen4-35b-a3b --source modelscope
.\manage.bat download qwen4-35b-a3b --source hf
```

### 第 3 步：启动并使用

双击 **`start.bat`**（或双击 **`ModelTray.exe`**，或在右下角托盘右键点 **`▶ 启动模型服务`**）：
- **自带聊天网页（支持代码高亮、思考折叠、拖入图片识图）**：`http://127.0.0.1:8081`
- **OpenAI 兼容 API 地址**：`http://127.0.0.1:8081/v1`（API Key 填任意字符串，如 `sk-local`）
- **Anthropic 兼容地址（Claude Code 直连）**：`http://127.0.0.1:8081`

---

## 右下角系统托盘开关（`ModelTray.exe`）

| 托盘圆点颜色 | 状态含义 | 双击图标动作 |
| :--- | :--- | :--- |
| ⚪ **灰色圆点** | **已关闭** — `llama-server` 已彻底退出，显存与内存 100% 释放 | 自动启动路由服务 |
| 🔵 **蓝色圆点** | **路由待命中** — 网页在线，但未加载大模型权重（仅占 ~240 MB 内存，0 显存）；发消息时自动按需加载 | 打开 `http://127.0.0.1:8081` |
| 🟢 **绿色圆点** | **模型运行中** — 权重已加载工作（鼠标悬停可看当前加载的是哪个模型） | 打开 `http://127.0.0.1:8081` |

**右键菜单功能：**
- `▶ 启动模型服务`：后台静默启动多模型路由（无黑框）
- `💤 卸载当前模型 (释放内存，保留网页)`：把 20G+ 模型权重清出内存回到 🔵 待命态，同时网页不断线
- `■ 彻底关闭服务 (释放全部内存)`：彻底退出 `llama-server`
- `🌐 打开聊天网页 (127.0.0.1:8081)`
- `📂 打开项目目录`
- `🌍 语言: 切换到中文` / `🌍 Language: Switch to English`：**中英文实时无缝切换**
- `✕ 退出托盘并关闭服务`

> **省心技巧**：右键 `ModelTray.exe` **发送到 → 桌面快捷方式**；如果希望双击打开托盘时自动把后台服务也点亮，在快捷方式“目标”末尾加上 ` --autostart` 即可。

---

## 添加并管理任意 GGUF 新模型

所有模型配置都在 [`models.json`](./models.json) 中，既可直接编辑 JSON，也可通过命令行一键注册：

```powershell
# 示例 1：注册一个常规 8B 稠密模型
.\manage.bat add qwen3-8b `
  --repo-id unsloth/Qwen3-8B-GGUF `
  --files Qwen3-8B-UD-Q4_K_XL.gguf `
  --alias Qwen3-Instruct-8B `
  --core-gb 5.1

# 示例 2：注册一个 MoE + 视觉多模态大模型（自动启用 CPU 专家混合卸载）
.\manage.bat add my-moe-model `
  --repo-id <组织名>/<仓库名>-GGUF `
  --files <主模型文件>.gguf `
  --mmproj <视觉投影文件>.gguf `
  --alias MyMoE-Variant-35B-A3B `
  --core-gb 19.0 --mmproj-gb 0.84 --moe

# 评估硬件适配度 -> 下载 -> 查看列表
.\manage.bat check qwen3-8b
.\manage.bat download qwen3-8b
.\manage.bat list
```

> **网页下拉框命名小技巧**：`llama-server` 网页会提取参数量（如 `35B-A3B`）**前面**的片段作为主显示名，因此请把区分词放在参数量前面（例如 `Qwen4-Official-35B-A3B` 与 `Qwen4-Cyber-35B-A3B`）。

---

## 深度实战指南

- [8G 显存硬刚 35B 大模型还跑出 28.6 tok/s？手把手拆解 Qwen4-35B-A3B 本地极速部署全过程](./docs/8g-vram-run-qwen4-35b-a3b-guide.md)
- [本地开源大模型接入终端 Agent（Claude Code / Codex CLI）纯离线极速配置指南](./docs/claude-code-local-offline-guide.md)

---

## 开源协议

本项目基于 [MIT License](./LICENSE) 开源。

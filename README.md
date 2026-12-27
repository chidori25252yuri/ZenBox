# ZenBox — 绝区零一站式 Mod 管理器

> **作者 / 构建**：由 **Google Gemini** 全程设计与开发 · 开源免费、纯本地运行

一款基于 **PyQt6** 开发的《绝区零》（Zenless Zone Zero）开源免费一体化 Mod 管理与下载工具。纯本地运行，集成了 **GameBanana 在线浏览与多选批量下载**、**同标题多版本合并切换**、**智能皮肤哈希互斥**、**快捷键自动中文解析与可视化改键**、**内置显卡/CPU 通用 Mod 性能体检与一键优化**，以及 **XXMI 一键启动与 F10 热刷新**。

---

## 核心功能

- **在线发现与多选批量下载**
  - 直接接入 GameBanana 公开 API，支持按角色筛选、中英文关键词搜索、NSFW 开关与高清原图多图灯箱预览。
  - 多分支/多版本 Mod 支持**整块点击勾选批量加入下载队列**；内置 HTTP `Range` 断点续传、5 次指数退避自动重试与文件完整性校验，下载失败常驻右下角支持一键重试。
  - 内置 7-Zip 解压引擎，完整支持 `.zip` / `.7z` / `.rar`（含 RAR5），自动剥离不安全的可执行脚本并拆平嵌套目录。
- **本地库智能管理**
  - **多版本合并卡片**：同一角色、同标题的多个版本自动合并为一张卡片，点开 `N版 ▾` 一键切换；全局辅助类 Mod（如去虚化 + 去黑边）支持下拉菜单独立勾选多开共存。
  - **智能皮肤哈希互斥**：自动提取 `.ini` 中的 `[TextureOverride*]` 哈希，仅禁用覆盖同一套皮肤/部位的冲突 Mod，**同一角色的不同皮肤（如原皮与泳装）可同时启用**。
  - **套装预设与免管理员软链**：通过 NTFS Directory Junction 瞬时启停 Mod，支持一键保存/应用整套搭配方案、拖拽压缩包或文件夹快速导入，以及自动同步 `ShaderFixes`。
- **快捷键智能解析与可视化改键**
  - 自动解析 `.ini` 的 `[Key*]` 段、`CommandList*` 间接变量、`$var` 档位数、注释及 `ReadMe` 说明文档，将 `ctrl alt no_shift VK_OEM_COMMA` 等 3DMigoto 语法翻译为直观中文。
  - 自动检测角色 Mod 与全局辅助 Mod 的键位冲突，支持弹窗内直接按键捕获改键（首次改键自动生成 `.ini.keybak` 备份）与一键恢复默认。
- **内置 Mod 性能体检与一键优化**
  - 扫描本地 Mod 的 **8K 超大贴图**（可选无损级降至 4K BC7）、**未压缩 RGBA 贴图**、**缺失 Mipmap 链**以及 **`[numthreads(1,1,1)]` Compute Shader 每帧空转**。
  - 基于微软 DirectXTex `texconv.exe`，优先使用 **DirectX 11 DirectCompute GPU 加速（NVIDIA / AMD / Intel 通用）**，驱动异常时自动无缝回退纯 CPU 编码；优化前自动备份原文件并支持一键还原。
- **一键启动与热重载**
  - 支持通过开源 XXMI Launcher 一键注入启动游戏，启停 Mod 或改键后自动发送 `F10` 热刷新。

---

## 技术栈与开源组件清单

本项目完全基于开源与官方免费组件构建，向以下项目与作者致谢：

| 组件 / 库 | 用途 | 开源协议 / 来源 |
| :--- | :--- | :--- |
| **Python 3.10+** | 核心开发语言 | PSF License |
| **PyQt6** | 桌面端暗色 GUI 界面与多线程渲染 | GPL v3 / Riverbank |
| **requests** | GameBanana API 请求、图片缓存与断点续传下载 | Apache-2.0 |
| **pywin32** | Windows DWM 深色标题栏、`F10` 热重载按键与系统集成 | PSF License |
| **patool** | 辅助压缩包格式兼容 | GPL v3 |
| **7-Zip (`bin/7z.exe`, `7z.dll`)** | `.zip` / `.7z` / `.rar` (RAR5) 稳定解压 | LGPL (Igor Pavlov) |
| **Microsoft DirectXTex (`bin/texconv.exe`)** | DX11 GPU / CPU BC7 DDS 贴图压缩、4K 降采样与 Mipmap 生成 | MIT (Microsoft) |
| **XXMI Launcher / ZZMI** | 底层开源 3DMigoto 模型加载运行时（需另行安装或配合使用） | GPL v3 / MIT (SpectrumQT 等) |
| **GameBanana Public API (`apiv11`)** | 公开 Mod 列表、预览图、多文件版本与下载直链 | GameBanana |
| **PyInstaller** | Windows 绿色便携版打包 | GPL v2 (with bootloader exception) |

---

## 快速开始

### 方式一：下载 Release 绿色版（推荐）
1. 前往本仓库右侧 **Releases** 页面下载 `ZenBox_v1.0.0_Windows_x64.zip` 并解压到任意非中文路径（如 `D:\ModManager\ZenBox`）。
2. 双击运行 `ZenBox.exe`，首次启动会自动探测《绝区零》与 XXMI 目录；如未自动识别，在「设置」中指定包含 `ZenlessZoneZero.exe` 的目录即可。
3. 游戏画面建议：**角色质量 = 高**、**角色动态高精度 = 关闭**、无边框全屏。

### 方式二：从源码运行
```powershell
git clone https://github.com/chidori25252yuri/ZenBox.git
cd ZenBox
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```
> 若需使用内置 `.rar` 解压与「⚡ 性能体检」贴图优化功能，请确保 `bin/` 目录下已放置官方 `7z.exe`、`7z.dll` 与微软 DirectXTex `texconv.exe`。

### 自行打包绿色版
```powershell
.\.venv\Scripts\pip install pyinstaller
.\.venv\Scripts\python.exe build_release.py
```
打包产物将输出到 `release_out/ZenBox_v1.0.0_Windows_x64.zip`。

---

## 仓库目录结构

```text
ZenBox/
├── app.py                # 主窗口、导航、在线下载调度与本地库管理
├── widgets.py            # 自定义深色卡片、灯箱、多选下载与快捷键弹窗
├── hotkey_parser.py      # 3DMigoto 快捷键智能解析、冲突检测与改键写回
├── mod_ops.py            # 本地库扫描、哈希提取、NTFS 软链启停与 ShaderFixes 同步
├── mod_optimizer.py      # DDS 贴图与 HLSL 着色器性能体检与 GPU/CPU 优化引擎
├── optimizer_dialog.py   # 内置性能体检与一键优化弹窗
├── net.py                # GameBanana API v11、图片缓存与断点续传下载器
├── config.py             # 角色映射、自动路径探测与本地配置读写
├── logger.py             # 统一日志与未捕获异常记录
├── build_release.py      # 一键打包绿色便携 Release 脚本
├── assets/ & icons/      # 界面图标与角色头像资源
└── bin/                  # 7-Zip 与 DirectXTex texconv 二进制工具
```

---

## 免责声明

- 本工具为开源免费的本地 Mod 管理器，不包含任何收费功能、闭源热更新或联网遥测。
- 请勿在公开平台发布带有右下角个人 UID 的 Mod 游戏截图；通过官方启动器进入游戏即可随时恢复纯净原版。
- 所有 Mod 资源版权归 GameBanana 及原作者所有。


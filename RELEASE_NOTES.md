# ZenBox v1.0.0 — 绝区零一站式 Mod 管理器

> 由 **Google Gemini** 设计与开发，开源免费、纯本地运行。

首个开源正式版发布！开源免费、纯本地运行，集成了绝区零 Mod 的**在线浏览下载、本地智能管理、快捷键中文解析改键、内置一键性能优化与 XXMI 启动**。

## 核心亮点

- **GameBanana 在线浏览 + 多版本批量下载**：支持按角色筛选与关键词搜索、高清原图多图灯箱；多版本 Mod 支持**整块点击勾选批量加入队列**，内置 HTTP `Range` 断点续传与 5 次自动重试，内置 7-Zip 完整支持 `.zip / .7z / .rar`（含 RAR5）。
- **多版本合并卡片 + 智能皮肤互斥**：同标题多版本自动合并为单张卡片一键切换，全局辅助类 Mod（如去虚化 + 去黑边）支持独立勾选多开共存；基于 `[TextureOverride*]` 真实哈希判定互斥，同角色不同皮肤（原皮与泳装）可同时启用。
- **快捷键智能中文解析 + 弹窗直接改键**：自动解析 `.ini` 与 `ReadMe`，把晦涩的 3DMigoto 键位翻译为直观中文，精准检测角色与全局 Mod 撞键，并支持弹窗内直接按键改键与一键恢复 `.ini.keybak` 备份。
- **内置「⚡ 性能体检 & 一键优化」**：内置微软 DirectXTex `texconv.exe`，全显卡（NVIDIA / AMD / Intel）支持 DX11 GPU 加速并带 CPU 自动兜底，一键优化 8K 超大贴图、未压缩 RGBA、缺失 Mipmap 与 `[numthreads(1,1,1)]` 着色器空转，优化前自动备份支持一键还原。

## 绿色版使用方式

1. 下载下方附件 `ZenBox_v1.0.0_Windows_x64.zip` 并解压到任意英文路径。
2. 运行 `ZenBox.exe`，在「设置」中确认《绝区零》游戏目录（含 `ZenlessZoneZero.exe`）即可使用。
3. 游戏内建议设置：`角色质量 = 高`、`角色动态高精度 = 关闭`、无边框全屏，游戏中按 `F10` 热刷新。

## 内置第三方开源组件
- **PyQt6** / **requests** / **pywin32** / **patool**
- **7-Zip 24.07** (`bin/7z.exe`, `bin/7z.dll`)
- **Microsoft DirectXTex** (`bin/texconv.exe`)
- 配合开源 **XXMI Launcher / ZZMI** 与 **GameBanana API v11** 使用

# AGY 专业词典 (TechDict)

[![License: MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-red.svg)](LICENSE)

专为 Google Antigravity 打造的专业英语词典与技术百科插件，仅在 Antigravity 内生效，不消耗大模型额度。

## 核心功能

- **零额度消耗**：本地查词与发音，不占用对话额度。
- **划词查词**：仅在 Antigravity 内框选英文即可查词（支持 `Alt+Q` 或选区浮条），不影响其他软件。
- **英/美真人发音**：提供英式与美式音标及真人朗读。
- **专业词库与百科**：内置常见开发、AI 与新缩写术语，支持复合词自动拆解，集成 Wikipedia、GitHub 与 MDN 实时参考。
- **生词本与自定义术语**：支持收藏重点词汇和添加项目自定义术语。

## 环境要求

- Windows 10 / 11
- Node.js 20+
- Python 3.10+（无需安装第三方依赖）

## 安装

克隆到 Antigravity 插件目录即可生效：

```powershell
git clone https://github.com/205053kyz/agy-tech-dict.git "$env:USERPROFILE\.gemini\config\plugins\agy-tech-dict"
```

## 许可证

本项目采用 [MIT + NO CLAUDE License (MITNC-1.0)](LICENSE)（SPDX: `LicenseRef-MITNC-1.0`）发布。

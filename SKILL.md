---
name: 上传媒体文件工具
description: >
  Upload local media files (video, audio, image) to Xiaomi MiMo API for multimodal AI understanding.
  Supports MiMo-V2.5-Pro and MiMo-V2-Omni models. Auto-detects media type from file extension.
  Simulates OpenClaw client request headers. Supports both PAYG (sk-xxx) and Token Plan (tp-xxx).
  Trigger keywords: 上传媒体, 图片分析, 音频分析, 视频分析, 图片上传, 音频上传, 视频上传,
  media upload, image upload, audio upload, video upload, MiMo, 媒体文件, 多模态,
  image analysis, audio analysis, video analysis, mimo-v2-omni, mimo-v2.5-pro.
---

# 上传媒体文件工具 — MiMo 多模态上传

将本地视频、音频、图片文件上传到小米 MiMo API，进行 AI 多模态内容理解。

## Overview

本 skill 是对「上传视频-claw版本V2」的全面升级，新增支持音频和图片类型，
支持多个 MiMo 模型，并自动检测媒体类型构建正确的请求格式。

**三种媒体类型，一个脚本全搞定：**

| 媒体类型 | API 格式 | 适用模型 |
|----------|----------|----------|
| 图片 | `type: "image_url"` | mimo-v2-omni |
| 音频 | `type: "input_audio"` | mimo-v2-omni |
| 视频 | `type: "video_url"` + fps/resolution | mimo-v2-omni |

## Prerequisites

1. Python 3 + `requests` 包: `pip install requests`
2. 小米 MiMo API Key (从 https://platform.xiaomimimo.com 控制台获取)

## Quick Start

### 图片理解
```bash
python scripts/upload_media.py -f ./photo.png -k tp-xxx -p "描述这张图片的内容"
```

### 音频理解
```bash
python scripts/upload_media.py -f ./recording.mp3 -k tp-xxx -p "这段音频说了什么？总结一下"
```

### 视频理解
```bash
python scripts/upload_media.py -f ./video.mp4 -k tp-xxx -p "分析这个视频里发生了什么"
```

### 指定模型
```bash
# 使用 MiMo-V2.5-Pro (纯文本推理，不支持多模态!)
python scripts/upload_media.py -f ./photo.png -k tp-xxx -m mimo-v2.5-pro -p "..."

# 使用 MiMo-V2-Omni (多模态，推荐用于图片/视频/音频)
python scripts/upload_media.py -f ./photo.png -k tp-xxx -m mimo-v2-omni -p "..."
```

> ⚠️ **模型兼容性**: MiMo-V2.5-Pro 仅支持纯文本，图片/视频/音频会被静默丢弃。
> 多模态任务请使用 `mimo-v2-omni` (默认)。

## 模型兼容性一览

| 媒体类型 | mimo-v2-omni | mimo-v2.5 | mimo-v2.5-pro |
|----------|:---:|:---:|:---:|
| 图片 | ✅ | ✅ (略精简) | ❌ 静默丢弃 |
| 视频 | ✅ | ✅ | ❌ 不支持 |
| 音频 | ✅ (≤10MB) | ✅ (≤10MB) | ❌ 不支持 |
| 纯文本 | ✅ | ✅ | ✅ (1M 上下文) |

> `mimo-v2.5` 是 V2.5 系列的多模态版本，回答比 omni 略精简但质量相当，推理链为中英混合。

## CLI 参数

| 参数 | 简写 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `--file` | `-f` | 是 | — | 媒体文件路径 |
| `--api-key` | `-k` | 是 | — | API Key (sk-xxx / tp-xxx) |
| `--prompt` | `-p` | 是 | — | 提示词 |
| `--model` | `-m` | 否 | `mimo-v2-omni` | 模型名称 |
| `--system` | `-s` | 否 | — | 系统提示词 |
| `--fps` | — | 否 | `2` | 视频帧率 (仅视频) |
| `--resolution` | `-r` | 否 | `default` | 视频分辨率 (仅视频) |
| `--max-tokens` | — | 否 | `4096` | 最大输出 Token |
| `--timeout` | — | 否 | `300` | 请求超时秒数 |
| `--raw` | — | 否 | — | 输出原始 JSON |
| `--output` | `-o` | 否 | — | 保存响应到文件 |
| `--base-url` | — | 否 | 自动 | 覆盖 API 地址 |

## 支持的格式

### 图片
`.png` `.jpg` `.jpeg` `.gif` `.webp` `.bmp`

### 音频
`.mp3` `.wav` `.flac` `.ogg` `.m4a` `.aac` `.wma`

### 视频
`.mp4` `.mov` `.avi` `.mkv` `.webm` `.flv` `.wmv` `.m4v` `.3gp`

## Two API Modes

| 模式 | Key 前缀 | Endpoint |
|------|---------|----------|
| 按量计费 (PAYG) | `sk-` | `https://api.xiaomimimo.com/v1` |
| Token Plan (订阅) | `tp-` | `https://token-plan-cn.xiaomimimo.com/v1` |

## Common Use Cases

### 图片描述
```bash
python scripts/upload_media.py -f game_screenshot.png -k $KEY -p "这是什么游戏？画面里有什么元素？"
```

### 音频转写
```bash
python scripts/upload_media.py -f meeting.mp3 -k $KEY -p "请转写这段音频，并总结关键信息"
```

### 视频分析
```bash
python scripts/upload_media.py -f gameplay.mp4 -k $KEY -p "详细描述视频中的每个场景" --fps 3 --max-tokens 8192
```

## Technical Notes

- 传输方式：本地文件 → Base64 Data URI → JSON body → HTTP POST
- 音频使用 `data` 字段（非 `url`），格式为 `data:{mime};base64,...`
- 图片使用 `url` 字段，格式为 `data:image/xxx;base64,...`
- 视频使用 `url` 字段，并附加 `fps` 和 `media_resolution` 参数
- Base64 编码后体积约膨胀 37%
- 请求头模拟 OpenClaw 客户端 (User-Agent: OpenClaw/1.0)
- 音频 Base64 字符串有 10MB 上限（可通过 `--timeout` 调整）

## Troubleshooting

| Issue | Solution |
|-------|----------|
| "不支持的媒体类型" | 检查文件扩展名是否在支持列表中 |
| "401 Unauthorized" | 检查 API Key 是否正确且未过期 |
| "Request timed out" | 文件过大，减小尺寸或调大 `--timeout` |
| "Model not found" | 确认模型名称 (当前支持: `mimo-v2-omni`, `mimo-v2.5-pro`) |
| "Connection error" | 检查网络和 base URL 是否正确 |

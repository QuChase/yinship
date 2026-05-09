#!/usr/bin/env python3
"""
Xiaomi MiMo 媒体文件上传工具
支持将本地视频、音频、图片文件通过 Base64 编码上传到小米 MiMo API 进行多模态理解。

两种 API 模式:
  - 按量计费 (Pay-as-you-go): --api-key sk-xxx, base URL: api.xiaomimimo.com
  - Token Plan (订阅制):     --api-key tp-xxx, base URL: token-plan-cn.xiaomimimo.com

支持的媒体类型:
  - 视频: .mp4 .mov .avi .mkv .webm .flv .wmv .m4v .3gp
  - 音频: .mp3 .wav .flac .ogg .m4a .aac .wma
  - 图片: .png .jpg .jpeg .gif .webp .bmp

用法:
  python upload_media.py --file photo.png --api-key tp-xxx --prompt "描述这张图片"
  python upload_media.py --file song.mp3  --api-key tp-xxx --prompt "这段音频说了什么"
  python upload_media.py --file video.mp4 --api-key tp-xxx --prompt "分析视频"
"""

import argparse
import base64
import json
import mimetypes
import os
import sys
from pathlib import Path

try:
    import requests
except ImportError:
    print("Error: 'requests' package is required. Install it with: pip install requests")
    sys.exit(1)


# ── Constants ──────────────────────────────────────────────────────────
PAYG_BASE_URL = "https://api.xiaomimimo.com/v1"                  # 按量计费 (API Key: sk-xxx)
TOKEN_PLAN_BASE_URL = "https://token-plan-cn.xiaomimimo.com/v1"  # 订阅制 (Token Plan: tp-xxx)
DEFAULT_MODEL = "mimo-v2-omni"                                    # 默认多模态模型
DEFAULT_FPS = 2
DEFAULT_RESOLUTION = "default"
DEFAULT_MAX_TOKENS = 4096
REQUEST_TIMEOUT = 300  # 5 分钟
SIZE_WARNING_THRESHOLD = 50 * 1024 * 1024  # 50MB

OPENCLAW_HEADERS_EXTRA = {
    "User-Agent": "OpenClaw/1.0",
    "Accept": "application/json",
}

# 支持的媒体类型 → 扩展名映射
MEDIA_EXTENSIONS = {
    "image": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"},
    "audio": {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".wma"},
    "video": {".mp4", ".mov", ".avi", ".mkv", ".webm", ".flv", ".wmv", ".m4v", ".3gp"},
}

# 扩展名 → MIME 类型映射（用于 mimetypes 覆盖不了的场景）
MIME_OVERRIDES = {
    # 图片
    ".png":  "image/png",
    ".jpg":  "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif":  "image/gif",
    ".webp": "image/webp",
    ".bmp":  "image/bmp",
    # 音频
    ".mp3":  "audio/mpeg",
    ".wav":  "audio/wav",
    ".flac": "audio/flac",
    ".ogg":  "audio/ogg",
    ".m4a":  "audio/mp4",
    ".aac":  "audio/aac",
    ".wma":  "audio/x-ms-wma",
    # 视频
    ".mp4":  "video/mp4",
    ".mov":  "video/quicktime",
    ".avi":  "video/x-msvideo",
    ".mkv":  "video/x-matroska",
    ".webm": "video/webm",
    ".flv":  "video/x-flv",
    ".wmv":  "video/x-ms-wmv",
    ".m4v":  "video/x-m4v",
    ".3gp":  "video/3gpp",
}


# ── Helpers ────────────────────────────────────────────────────────────
def detect_media_type(filepath: str) -> str | None:
    """根据文件扩展名检测媒体类型: image / audio / video"""
    ext = Path(filepath).suffix.lower()
    for media_type, extensions in MEDIA_EXTENSIONS.items():
        if ext in extensions:
            return media_type
    return None


def get_mime_type(filepath: str) -> str:
    """获取文件的 MIME 类型"""
    ext = Path(filepath).suffix.lower()
    if ext in MIME_OVERRIDES:
        return MIME_OVERRIDES[ext]
    mime, _ = mimetypes.guess_type(filepath)
    return mime or "application/octet-stream"


def encode_media_base64(filepath: str) -> tuple:
    """读取媒体文件，返回 (data_uri, file_size, media_type, pure_base64, audio_format)
    
    - data_uri: 带 `data:mime;base64,...` 前缀的完整 URI (图片和视频使用)
    - pure_base64: 纯 base64 字符串 (音频使用，不含 data: 前缀)
    - audio_format: 音频格式标识 wav/mp3/flac/ogg (仅音频)
    """
    file_size = os.path.getsize(filepath)
    size_mb = file_size / (1024 * 1024)
    media_type = detect_media_type(filepath)

    if file_size > SIZE_WARNING_THRESHOLD:
        print(
            f"[WARNING] 文件较大 ({size_mb:.1f} MB)，"
            f"Base64 编码后将约 {size_mb * 1.37:.1f} MB，可能导致超时。"
        )

    mime_type = get_mime_type(filepath)
    print(f"[INFO] 读取文件: {filepath} ({size_mb:.1f} MB)")
    print(f"[INFO] 媒体类型: {media_type} | MIME: {mime_type}")

    with open(filepath, "rb") as f:
        media_bytes = f.read()

    encoded = base64.b64encode(media_bytes).decode("ascii")
    data_uri = f"data:{mime_type};base64,{encoded}"

    # 音频不使用 data URI，而是纯 base64 + format 字段
    audio_format = None
    if media_type == "audio":
        ext = Path(filepath).suffix.lower()
        fmt_map = {".mp3": "mp3", ".wav": "wav", ".flac": "flac", ".ogg": "ogg", ".m4a": "mp4", ".aac": "aac", ".wma": "wma"}
        audio_format = fmt_map.get(ext, "wav")

    print(f"[INFO] Base64 编码完成: {len(encoded):,} 字符 (data URI: {len(data_uri):,} 字符)")

    return data_uri, file_size, media_type, encoded, audio_format


def build_payload(
    media_type: str,
    data_uri: str,
    prompt: str,
    model: str = DEFAULT_MODEL,
    fps: float = DEFAULT_FPS,
    resolution: str = DEFAULT_RESOLUTION,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    system_prompt: str | None = None,
    pure_base64: str | None = None,
    audio_format: str | None = None,
) -> dict:
    """根据媒体类型构建 OpenAI 兼容的多模态 Chat Completions payload"""

    # ── 构建 content 数组 ──
    content_blocks = []

    if media_type == "image":
        content_blocks.append({
            "type": "image_url",
            "image_url": {"url": data_uri},
        })
    elif media_type == "audio":
        # 官方 MiMo API: 纯 base64 (无 data: 前缀) + format 字段
        audio_block = {
            "type": "input_audio",
            "input_audio": {
                "data": pure_base64 or "",
                "format": audio_format or "wav",
            },
        }
        content_blocks.append(audio_block)
    elif media_type == "video":
        content_blocks.append({
            "type": "video_url",
            "video_url": {"url": data_uri},
            "fps": fps,
            "media_resolution": resolution,
        })

    # 文本提示
    content_blocks.append({
        "type": "text",
        "text": prompt,
    })

    # ── 构建 messages ──
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": content_blocks})

    return {
        "model": model,
        "messages": messages,
        "max_completion_tokens": max_tokens,
    }


def call_api(
    base_url: str,
    api_key: str,
    payload: dict,
    timeout: int = REQUEST_TIMEOUT,
) -> dict:
    """发送请求到小米 MiMo API，返回解析后的 JSON 响应"""
    url = f"{base_url.rstrip('/')}/chat/completions"

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        **OPENCLAW_HEADERS_EXTRA,
    }

    print(f"[INFO] 请求地址: {url}")
    print(f"[INFO] 模型: {payload['model']}")
    print(f"[INFO] 最大输出 Token: {payload['max_completion_tokens']}")

    connect_timeout = min(30, timeout)
    read_timeout = timeout

    try:
        resp = requests.post(
            url,
            json=payload,
            headers=headers,
            timeout=(connect_timeout, read_timeout),
        )
        resp.raise_for_status()

        try:
            data = resp.json()
        except (ValueError, requests.exceptions.JSONDecodeError) as e:
            print(f"[ERROR] API 返回了非 JSON 响应: {e}")
            print(f"[DEBUG] 响应体前 500 字符: {resp.text[:500]}")
            sys.exit(1)

        if isinstance(data, dict) and "error" in data:
            err = data["error"]
            err_msg = err.get("message", str(err))
            print(f"[ERROR] API 返回错误: {err_msg}")
            sys.exit(1)

        return data

    except requests.exceptions.Timeout:
        print(f"[ERROR] 请求超时 ({timeout}s)。文件可能过大，建议压缩或降低帧率。")
        sys.exit(1)
    except requests.exceptions.HTTPError as e:
        err_detail = ""
        try:
            err_body = e.response.json()
            err_detail = err_body.get("error", {}).get("message", "")
        except Exception:
            err_detail = e.response.text[:300]
        print(f"[ERROR] HTTP {e.response.status_code}: {err_detail}")
        sys.exit(1)
    except requests.exceptions.ConnectionError:
        print(f"[ERROR] 无法连接到 {url}，请检查网络和 API 地址。")
        sys.exit(1)
    except requests.exceptions.RequestException as e:
        print(f"[ERROR] 请求异常: {e}")
        sys.exit(1)


def format_response(response: dict, media_type: str = "") -> str:
    """格式化模型响应"""
    try:
        if isinstance(response, dict) and "error" in response:
            err = response["error"]
            return f"[API ERROR] {err.get('message', str(err))} (type: {err.get('type', 'N/A')})"

        choices = response.get("choices", [])
        if not choices:
            return (
                "[WARNING] API 返回了空的 choices。\n"
                f"Raw response: {json.dumps(response, indent=2, ensure_ascii=False)}"
            )

        choice = choices[0]
        message = choice.get("message", {})
        content = message.get("content", "")
        reasoning = message.get("reasoning_content", "")

        if not content and not reasoning:
            finish_reason = choice.get("finish_reason", "N/A")
            return (
                "[WARNING] 模型返回了空内容。\n"
                f"Finish reason: {finish_reason}\n"
                f"Raw response: {json.dumps(response, indent=2, ensure_ascii=False)}"
            )

        usage = response.get("usage", {})
        prompt_tokens = usage.get("prompt_tokens", "?")
        completion_tokens = usage.get("completion_tokens", "?")
        total_tokens = usage.get("total_tokens", "?")
        token_details = usage.get("prompt_tokens_details", {})

        # 构建媒体类型标签
        type_label = {"image": "[图片]", "audio": "[音频]", "video": "[视频]"}.get(media_type, "")

        output = []
        output.append("=" * 60)
        output.append(f"模型响应 {type_label}")
        output.append("=" * 60)
        if reasoning:
            output.append(f"\n[推理过程]\n{reasoning}\n")
        if content:
            output.append(f"[回答]\n{content}")
        output.append("")
        output.append("-" * 60)

        # Token 详情
        detail_parts = [f"prompt={prompt_tokens}"]
        for key in ("image_tokens", "audio_tokens", "video_tokens"):
            if key in token_details:
                detail_parts.append(f"{key}={token_details[key]}")
        detail_parts.append(f"completion={completion_tokens}")
        detail_parts.append(f"total={total_tokens}")
        output.append(f"Token: {', '.join(detail_parts)}")

        output.append(f"Finish reason: {choice.get('finish_reason', 'N/A')}")
        output.append("=" * 60)

        return "\n".join(output)
    except Exception as e:
        return (
            f"[WARNING] 格式化响应失败: {e}\n"
            f"Raw response: {json.dumps(response, indent=2, ensure_ascii=False)}"
        )


# ── Main ───────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(
        description="上传本地媒体文件(视频/音频/图片)到小米 MiMo API 进行多模态 AI 理解",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 图片理解
  python upload_media.py -f photo.png -k tp-xxx -p "描述这张图片"

  # 音频理解
  python upload_media.py -f song.mp3  -k tp-xxx -p "这段对话说了什么"

  # 视频理解 (高分辨率)
  python upload_media.py -f video.mp4 -k tp-xxx -p "分析视频内容" --fps 5 --resolution max

  # 指定模型
  python upload_media.py -f photo.png -k tp-xxx -p "..." --model mimo-v2.5-pro

  # 保存原始 JSON 响应
  python upload_media.py -f photo.png -k tp-xxx -p "..." --output result.json --raw
        """,
    )

    parser.add_argument("--file", "-f", required=True, help="媒体文件路径 (视频/音频/图片)")
    parser.add_argument("--api-key", "-k", required=True,
                        help="Xiaomi MiMo API Key (sk-xxx 按量计费 / tp-xxx Token Plan)")
    parser.add_argument("--prompt", "-p", required=True, help="提示词/问题")
    parser.add_argument("--model", "-m", default=DEFAULT_MODEL,
                        help=f"模型名称 (默认: {DEFAULT_MODEL}，也支持 mimo-v2.5-pro)")
    parser.add_argument("--system", "-s", default=None, help="系统提示词 (可选)")
    parser.add_argument("--fps", type=float, default=DEFAULT_FPS,
                        help=f"视频帧率 0.1~10 (默认: {DEFAULT_FPS}，仅视频有效)")
    parser.add_argument("--resolution", "-r", default=DEFAULT_RESOLUTION, choices=["default", "max"],
                        help=f"视频帧分辨率 (默认: {DEFAULT_RESOLUTION}，仅视频有效)")
    parser.add_argument("--max-tokens", type=int, default=DEFAULT_MAX_TOKENS,
                        help=f"最大输出 Token (默认: {DEFAULT_MAX_TOKENS})")
    parser.add_argument("--base-url", default=None, help="覆盖 API Base URL")
    parser.add_argument("--timeout", type=int, default=REQUEST_TIMEOUT,
                        help=f"请求超时秒数 (默认: {REQUEST_TIMEOUT})")
    parser.add_argument("--raw", action="store_true", help="输出原始 JSON 而不是格式化文本")
    parser.add_argument("--output", "-o", default=None, help="保存响应到文件 (JSON 格式)")

    args = parser.parse_args()

    # ── 自动检测 Base URL ──
    api_key = args.api_key
    if args.base_url:
        base_url = args.base_url
    elif api_key.startswith("tp-"):
        base_url = TOKEN_PLAN_BASE_URL
        print("[INFO] Token Plan 模式 (api-key 前缀: tp-)")
    else:
        base_url = PAYG_BASE_URL
        print("[INFO] 按量计费模式 (api-key 前缀: sk-)")

    # ── 验证文件 ──
    file_path = Path(args.file)
    if not file_path.exists():
        print(f"Error: 文件不存在: {args.file}")
        sys.exit(1)
    if not file_path.is_file():
        print(f"Error: 不是文件: {args.file}")
        sys.exit(1)

    # ── 检测媒体类型 ──
    media_type = detect_media_type(str(file_path))
    if media_type is None:
        ext = file_path.suffix.lower()
        print(f"Error: 不支持的媒体类型: {ext}")
        print(f"支持的扩展名:")
        print(f"  图片: {', '.join(sorted(MEDIA_EXTENSIONS['image']))}")
        print(f"  音频: {', '.join(sorted(MEDIA_EXTENSIONS['audio']))}")
        print(f"  视频: {', '.join(sorted(MEDIA_EXTENSIONS['video']))}")
        sys.exit(1)

    print(f"[INFO] 检测到媒体类型: {media_type.upper()}")

    # ── 编码文件 ──
    data_uri, file_size, _, pure_base64, audio_format = encode_media_base64(str(file_path))

    # ── 构建 Payload ──
    payload = build_payload(
        media_type=media_type,
        data_uri=data_uri,
        prompt=args.prompt,
        model=args.model,
        fps=args.fps,
        resolution=args.resolution,
        max_tokens=args.max_tokens,
        system_prompt=args.system,
        pure_base64=pure_base64,
        audio_format=audio_format,
    )

    # ── 打印 payload 摘要 (不含 base64 数据) ──
    payload_summary = {
        "model": payload["model"],
        "messages_count": len(payload["messages"]),
        "max_completion_tokens": payload["max_completion_tokens"],
    }
    print(f"[INFO] Payload 摘要: {json.dumps(payload_summary, ensure_ascii=False)}")

    # ── 调用 API ──
    print(f"[INFO] 正在发送 {media_type} 文件进行分析... (可能需要等待)")
    response = call_api(
        base_url=base_url,
        api_key=api_key,
        payload=payload,
        timeout=args.timeout,
    )

    # ── 保存结果 ──
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(response, f, indent=2, ensure_ascii=False)
        print(f"[INFO] 原始响应已保存到: {args.output}")

    # ── 输出结果 ──
    if args.raw:
        print(json.dumps(response, indent=2, ensure_ascii=False))
    else:
        print("\n" + format_response(response, media_type))


if __name__ == "__main__":
    main()

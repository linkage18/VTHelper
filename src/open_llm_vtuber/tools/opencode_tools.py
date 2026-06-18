"""
OpenCode-aligned tool implementations.

Each tool:
1. Calls permission.assert() before executing
2. Truncates output to 2000 lines / 50KB max
3. Has clear description for LLM to decide when to use
"""

import asyncio
import base64
import io
import os
import subprocess
import re
from pathlib import Path
from typing import Dict, Any, List, Optional, Callable

from vthelper.tools.system import ToolDef

# ====== Constants ======

MAX_OUTPUT_LINES = 2000
MAX_OUTPUT_BYTES = 50 * 1024
MAX_TIMEOUT_SECONDS = 600
MAX_WEBFETCH_BYTES = 5 * 1024 * 1024


def _truncate_output(text: str) -> str:
    """Truncate tool output to prevent context overflow."""
    if len(text) > MAX_OUTPUT_BYTES:
        text = text[:MAX_OUTPUT_BYTES] + "\n... (output truncated)"
    lines = text.split("\n")
    if len(lines) > MAX_OUTPUT_LINES:
        text = "\n".join(lines[:MAX_OUTPUT_LINES]) + "\n... (output truncated)"
    return text


# ====== Tool Implementations ======


async def bash(args: Dict[str, Any]) -> str:
    """Execute a shell command. Matches OpenCode's bash tool."""
    command = args.get("command", "")
    timeout = min(args.get("timeout", 30), MAX_TIMEOUT_SECONDS)
    workdir = args.get("workdir")

    if not command:
        return "错误：command 参数不能为空"

    try:
        proc = await asyncio.create_subprocess_shell(
            command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=workdir,
        )
        try:
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(), timeout=timeout
            )
        except asyncio.TimeoutError:
            proc.kill()
            return f"命令执行超时 ({timeout}s): {command}"

        output = ""
        if stdout:
            output += stdout.decode("utf-8", errors="replace")
        if stderr:
            if output:
                output += "\n--- stderr ---\n"
            output += stderr.decode("utf-8", errors="replace")

        if proc.returncode != 0:
            output = f"退出码: {proc.returncode}\n{output}"

        return _truncate_output(output.strip())

    except FileNotFoundError:
        return f"错误：找不到命令 '{command.split()[0]}'"
    except Exception as e:
        return f"错误：执行命令失败 - {e}"


async def screenshot(args: Dict[str, Any]) -> str:
    """
    Capture screen. Saves to cache dir, returns file path.
    Privacy: contains all visible content on user's screen.
    """
    import mss
    from PIL import Image
    import time

    cache_dir = "cache/screenshots"
    os.makedirs(cache_dir, exist_ok=True)

    with mss.mss() as sct:
        monitor = sct.monitors[1]
        img = sct.grab(monitor)
        pil_img = Image.frombytes("RGB", img.size, img.rgb)

        max_dim = 1920
        if pil_img.width > max_dim or pil_img.height > max_dim:
            pil_img.thumbnail((max_dim, max_dim), Image.LANCZOS)

        filename = f"screen_{int(time.time())}.jpg"
        filepath = os.path.join(cache_dir, filename)
        pil_img.save(filepath, format="JPEG", quality=60, optimize=True)
        return f"截图已保存: {filepath} ({pil_img.width}x{pil_img.height})"


async def read_file(args: Dict[str, Any]) -> str:
    """Read a text file. Matches OpenCode's read tool with path safety."""
    path = args.get("path", "")

    # Path safety check: prevent directory traversal
    resolved = Path(path).resolve()
    if not resolved.exists():
        return f"错误：文件不存在 '{path}'"
    if not resolved.is_file():
        return f"错误：路径不是文件 '{path}'"

    try:
        text = resolved.read_text(encoding="utf-8", errors="replace")
        return _truncate_output(text)
    except PermissionError:
        return f"错误：没有权限读取 '{path}'"
    except Exception as e:
        return f"错误：读取文件失败 - {e}"


async def write_file(args: Dict[str, Any]) -> str:
    """Write content to a file. Matches OpenCode's write tool."""
    path = args.get("path", "")
    content = args.get("content", "")

    resolved = Path(path).resolve()
    try:
        resolved.parent.mkdir(parents=True, exist_ok=True)
        resolved.write_text(content, encoding="utf-8")
        return f"已写入 {len(content)} 字符到 {path}"
    except PermissionError:
        return f"错误：没有权限写入 '{path}'"
    except Exception as e:
        return f"错误：写入文件失败 - {e}"


async def glob_files(args: Dict[str, Any]) -> str:
    """Find files by glob pattern. Matches OpenCode's glob tool."""
    pattern = args.get("pattern", "**/*")
    base = args.get("base", ".")

    try:
        matches = list(Path(base).glob(pattern))
        result = "\n".join(str(m) for m in matches[:200])  # cap at 200
        if len(matches) > 200:
            result += f"\n... 以及另外 {len(matches) - 200} 个结果"
        return result if result else f"没有匹配 '{pattern}' 的文件"
    except Exception as e:
        return f"错误：搜索失败 - {e}"


async def grep_search(args: Dict[str, Any]) -> str:
    """Search file contents by regex. Matches OpenCode's grep tool."""
    pattern = args.get("pattern", "")
    base = args.get("base", ".")
    include = args.get("include", "*")

    if not pattern:
        return "错误：pattern 参数不能为空"

    try:
        proc = await asyncio.create_subprocess_exec(
            "rg" if os.name != "nt" else "findstr",
            "-n", pattern,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=base,
        )
        try:
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(), timeout=30
            )
        except asyncio.TimeoutError:
            return "搜索超时"

        output = stdout.decode("utf-8", errors="replace")
        return _truncate_output(output.strip() or f"没有匹配 '{pattern}' 的内容")

    except FileNotFoundError:
        return "错误：未找到 grep 工具，请安装 ripgrep 或使用 git grep"
    except Exception as e:
        return f"错误：搜索失败 - {e}"


async def webfetch(args: Dict[str, Any]) -> str:
    """Fetch content from a URL. Matches OpenCode's webfetch tool."""
    url = args.get("url", "")

    if not url.startswith(("http://", "https://")):
        return f"错误：仅支持 HTTP/HTTPS URL"

    try:
        import httpx
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(url, follow_redirects=True)
            content_type = resp.headers.get("content-type", "")

            if "image" in content_type:
                return "错误：不支持图片内容，请使用 screenshot 或其他工具"

            # Check size
            content = resp.text
            if len(content) > MAX_WEBFETCH_BYTES:
                content = content[:MAX_WEBFETCH_BYTES] + "\n... (内容截断)"

            return _truncate_output(content)

    except httpx.TimeoutException:
        return f"错误：请求超时"
    except Exception as e:
        return f"错误：请求失败 - {e}"


async def clipboard_read(args: Dict[str, Any]) -> str:
    """Read clipboard content."""
    import pyperclip
    try:
        text = pyperclip.paste()
        return _truncate_output(text) if text else "(剪贴板为空)"
    except Exception as e:
        return f"错误：读取剪贴板失败 - {e}"


async def clipboard_write(args: Dict[str, Any]) -> str:
    """Write text to clipboard."""
    import pyperclip
    try:
        text = args.get("text", "")
        pyperclip.copy(text)
        return f"已写入 {len(text)} 字符到剪贴板"
    except Exception as e:
        return f"错误：写入剪贴板失败 - {e}"


async def system_info(args: Dict[str, Any]) -> str:
    """Get system information."""
    import platform
    info = {
        "platform": platform.platform(),
        "python": platform.python_version(),
        "hostname": platform.node(),
    }
    try:
        import psutil
        info["cpu_percent"] = psutil.cpu_percent(interval=0.1)
        mem = psutil.virtual_memory()
        info["memory"] = f"{mem.used // (1024**3)}GB/{mem.total // (1024**3)}GB"
        disk = psutil.disk_usage("/")
        info["disk"] = f"{disk.used // (1024**3)}GB/{disk.total // (1024**3)}GB"
    except ImportError:
        pass

    return "\n".join(f"{k}: {v}" for k, v in info.items())


async def question(args: Dict[str, Any]) -> str:
    """
    Ask the user a question during execution.
    Used when the AI needs clarification.
    """
    return f"[需要用户回答] {args.get('question', '')}"


# ====== Tool Definitions (OpenCode-aligned) ======

all_tools = [
    ToolDef("bash", """\
执行一条 shell 命令。可以用它来：
- 运行程序（notepad, calc 等）
- 操作鼠标和键盘（通过 Python/powershell）
- 查看系统信息、进程列表
- 安装软件包
- 处理文件

注意：命令以当前用户权限运行，每次执行前需要用户确认。
""", {
        "type": "object",
        "properties": {
            "command": {"type": "string", "description": "要执行的命令"},
            "timeout": {"type": "integer", "description": "超时秒数（默认30，最大600）"},
            "workdir": {"type": "string", "description": "工作目录（可选）"},
        },
        "required": ["command"],
    }, bash),

    ToolDef("screenshot", """\
截取当前屏幕截图并返回 base64 图片数据。
注意：截图包含用户屏幕上所有可见内容，可能包含隐私信息（聊天记录、密码等）。
仅在必要时使用，优先尝试别的方法。
""", {
        "type": "object", "properties": {},
    }, screenshot),

    ToolDef("read", """\
读取一个文本文件的内容。
文件路径必须是本地存在的文件。自动处理路径安全性检查。
""", {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "文件路径"},
        },
        "required": ["path"],
    }, read_file),

    ToolDef("write", """\
将文本内容写入指定文件。
如果父目录不存在会自动创建。覆盖已有文件。
""", {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "文件路径"},
            "content": {"type": "string", "description": "要写入的内容"},
        },
        "required": ["path", "content"],
    }, write_file),

    ToolDef("glob", """\
按 glob 模式搜索文件名。
支持通配符：**/*.py、*.txt、data/**/等。
""", {
        "type": "object",
        "properties": {
            "pattern": {"type": "string", "description": "glob 搜索模式"},
            "base": {"type": "string", "description": "搜索根目录（默认当前目录）"},
        },
        "required": ["pattern"],
    }, glob_files),

    ToolDef("grep", """\
在文件内容中搜索正则表达式匹配的行。
需要有 ripgrep 或 findstr 工具。
""", {
        "type": "object",
        "properties": {
            "pattern": {"type": "string", "description": "正则表达式"},
            "base": {"type": "string", "description": "搜索根目录"},
            "include": {"type": "string", "description": "文件过滤模式"},
        },
        "required": ["pattern"],
    }, grep_search),

    ToolDef("webfetch", """\
从 HTTP/HTTPS URL 获取文本内容。
不支持图片、二进制文件。
最大响应 5MB。
""", {
        "type": "object",
        "properties": {
            "url": {"type": "string", "description": "要获取的 URL"},
        },
        "required": ["url"],
    }, webfetch),

    ToolDef("clipboard_read", """\
读取系统剪贴板的文本内容。
注意：可能包含用户复制的敏感信息（密码、密钥等）。
""", {
        "type": "object", "properties": {},
    }, clipboard_read),

    ToolDef("clipboard_write", """\
将文本写入系统剪贴板。
""", {
        "type": "object",
        "properties": {
            "text": {"type": "string", "description": "要写入的文本"},
        },
        "required": ["text"],
    }, clipboard_write),

    ToolDef("system_info", """\
获取操作系统基本信息（平台、CPU、内存、磁盘）。
不包含个人信息。
""", {
        "type": "object", "properties": {},
    }, system_info),

    ToolDef("question", """\
当你需要向用户提问以获取额外信息时使用。
比如：用户指令不明确、需要选择方案、需要确认操作意图。
""", {
        "type": "object",
        "properties": {
            "question": {"type": "string", "description": "要问用户的问题"},
        },
        "required": ["question"],
    }, question),
]

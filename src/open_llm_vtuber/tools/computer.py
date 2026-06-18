import asyncio
import base64
import io
import subprocess
from typing import Dict, Any, List

from ..harness.tool import ToolDef

# ====== Tool Implementations ======


async def screenshot(args: Dict[str, Any]) -> str:
    """Capture screen and return base64 image."""
    import mss
    with mss.mss() as sct:
        monitor = sct.monitors[1]
        img = sct.grab(monitor)
        from PIL import Image
        pil_img = Image.frombytes("RGB", img.size, img.rgb)
        buf = io.BytesIO()
        pil_img.save(buf, format="PNG")
        return base64.b64encode(buf.getvalue()).decode()


async def clipboard_read(args: Dict[str, Any]) -> str:
    import pyperclip
    return pyperclip.paste()


async def clipboard_write(args: Dict[str, Any]) -> str:
    import pyperclip
    pyperclip.copy(args.get("text", ""))
    return "ok"


async def window_list(args: Dict[str, Any]) -> List[dict]:
    import pygetwindow as gw
    return [{"title": w.title} for w in gw.getWindowsWithTitle("") if w.title]


async def window_focus(args: Dict[str, Any]) -> str:
    import pygetwindow as gw
    title = args.get("title", "")
    windows = gw.getWindowsWithTitle(title)
    if windows:
        windows[0].activate()
        return f"activated: {title}"
    return f"not found: {title}"


async def app_launch(args: Dict[str, Any]) -> str:
    name = args.get("name", "")
    try:
        subprocess.Popen(name, shell=True)
        return f"launched: {name}"
    except Exception as e:
        return f"failed to launch {name}: {e}"


async def mouse_click(args: Dict[str, Any]) -> str:
    import pyautogui
    x = args.get("x")
    y = args.get("y")
    button = args.get("button", "left")
    pyautogui.click(x, y, button=button)
    return f"clicked ({x}, {y})"


async def keyboard_type(args: Dict[str, Any]) -> str:
    import pyautogui
    text = args.get("text", "")
    pyautogui.write(text)
    return f"typed: {text}"


async def file_read(args: Dict[str, Any]) -> str:
    path = args.get("path", "")
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        return f"error reading {path}: {e}"


async def file_write(args: Dict[str, Any]) -> str:
    path = args.get("path", "")
    content = args.get("content", "")
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return f"written: {path}"
    except Exception as e:
        return f"error writing {path}: {e}"


async def system_info(args: Dict[str, Any]) -> dict:
    import platform, psutil
    return {
        "platform": platform.platform(),
        "cpu": psutil.cpu_percent(),
        "memory": psutil.virtual_memory()._asdict(),
        "disk": psutil.disk_usage("/")._asdict(),
    }


# ====== Tool Definitions ======

all_tools = [
    ToolDef("screenshot", "截取当前屏幕截图并返回 base64 图片数据", {
        "type": "object", "properties": {},
    }, screenshot),
    ToolDef("clipboard_read", "读取剪贴板文本内容", {
        "type": "object", "properties": {},
    }, clipboard_read),
    ToolDef("clipboard_write", "将文本写入剪贴板", {
        "type": "object", "properties": {
            "text": {"type": "string", "description": "要写入的文本"},
        }, "required": ["text"],
    }, clipboard_write),
    ToolDef("window_list", "列出当前所有打开的窗口标题", {
        "type": "object", "properties": {},
    }, window_list),
    ToolDef("system_info", "获取系统信息（CPU、内存、磁盘）", {
        "type": "object", "properties": {},
    }, system_info),
    ToolDef("window_focus", "激活指定标题的窗口", {
        "type": "object", "properties": {
            "title": {"type": "string", "description": "窗口标题"},
        }, "required": ["title"],
    }, window_focus),
    ToolDef("app_launch", "启动一个应用程序", {
        "type": "object", "properties": {
            "name": {"type": "string", "description": "程序名称或路径"},
        }, "required": ["name"],
    }, app_launch),
    ToolDef("mouse_click", "点击鼠标指定位置", {
        "type": "object", "properties": {
            "x": {"type": "integer", "description": "X 坐标"},
            "y": {"type": "integer", "description": "Y 坐标"},
            "button": {"type": "string", "enum": ["left", "right"], "description": "鼠标按钮"},
        }, "required": ["x", "y"],
    }, mouse_click),
    ToolDef("keyboard_type", "模拟键盘输入文本", {
        "type": "object", "properties": {
            "text": {"type": "string", "description": "要输入的文本"},
        }, "required": ["text"],
    }, keyboard_type),
    ToolDef("file_read", "读取指定文件的内容", {
        "type": "object", "properties": {
            "path": {"type": "string", "description": "文件路径"},
        }, "required": ["path"],
    }, file_read),
    ToolDef("file_write", "将内容写入指定文件", {
        "type": "object", "properties": {
            "path": {"type": "string", "description": "文件路径"},
            "content": {"type": "string", "description": "要写入的内容"},
        }, "required": ["path", "content"],
    }, file_write),
    ToolDef("system_info", "获取系统信息（CPU、内存、磁盘）", {
        "type": "object", "properties": {},
    }, system_info),
]

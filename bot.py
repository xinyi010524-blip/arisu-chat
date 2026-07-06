#!/usr/bin/env python3
"""arisu-chat: Telegram <-> Claude Code 桥接机器人。

你在 Telegram 里给机器人发消息，它把消息转交给这台机器上
已经登录好订阅的 Claude Code（claude -p 传话模式），
再把回复发回 Telegram。

配置写在同目录的 .env 文件里，安装步骤见 README.md。
"""

import json
import os
import subprocess
import threading
import time
from pathlib import Path

import requests

BASE_DIR = Path(__file__).resolve().parent
SESSION_FILE = BASE_DIR / "session_id.txt"   # 记录当前对话，重启后能接着聊
OWNER_FILE = BASE_DIR / "owner_chat_id.txt"  # 记录主人的 Telegram ID
PERSONA_FILE = BASE_DIR / "persona.md"       # 人设/系统提示词（可选）


def load_env() -> None:
    """从 .env 文件读取配置（不覆盖已有的环境变量）。"""
    env_file = BASE_DIR / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


load_env()

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
ALLOWED_CHAT_ID = os.environ.get("ALLOWED_CHAT_ID", "").strip()
CLAUDE_TIMEOUT = int(os.environ.get("CLAUDE_TIMEOUT", "600") or "600")

if not TELEGRAM_TOKEN or "BotFather" in TELEGRAM_TOKEN:
    raise SystemExit("还没有配置 Telegram token：请先照 README.md 第 4 步编辑 .env 文件")

API = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}"


# ---------------------------------------------------------------- Telegram --

def send_message(chat_id: int | str, text: str) -> None:
    """发送消息，超长时按 Telegram 的上限自动分段。"""
    text = text or "（空回复）"
    for start in range(0, len(text), 4000):
        requests.post(
            f"{API}/sendMessage",
            json={"chat_id": chat_id, "text": text[start:start + 4000]},
            timeout=30,
        )


def typing_loop(chat_id: int | str, stop: threading.Event) -> None:
    """等待回复期间让 Telegram 显示"正在输入..."。"""
    while not stop.is_set():
        try:
            requests.post(
                f"{API}/sendChatAction",
                json={"chat_id": chat_id, "action": "typing"},
                timeout=10,
            )
        except requests.RequestException:
            pass
        stop.wait(4)


# ------------------------------------------------------------- Claude Code --

def run_claude(text: str, session_id: str | None) -> subprocess.CompletedProcess:
    cmd = [
        "claude", "-p", text,
        "--output-format", "json",
        "--dangerously-skip-permissions",
    ]
    if PERSONA_FILE.exists():
        persona = PERSONA_FILE.read_text(encoding="utf-8").strip()
        if persona:
            cmd += ["--append-system-prompt", persona]
    if session_id:
        cmd += ["--resume", session_id]
    return subprocess.run(
        cmd, capture_output=True, text=True,
        timeout=CLAUDE_TIMEOUT, cwd=BASE_DIR,
    )


def ask_claude(text: str) -> str:
    session_id = None
    if SESSION_FILE.exists():
        session_id = SESSION_FILE.read_text(encoding="utf-8").strip() or None

    result = run_claude(text, session_id)
    if result.returncode != 0 and session_id:
        # 旧会话可能已失效（比如 Claude Code 升级过），丢弃后重开一个会话再试
        SESSION_FILE.unlink(missing_ok=True)
        result = run_claude(text, None)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise RuntimeError(detail[-800:] or "claude 进程异常退出")

    data = json.loads(result.stdout)
    if data.get("session_id"):
        SESSION_FILE.write_text(data["session_id"], encoding="utf-8")
    reply = (data.get("result") or "").strip()
    if data.get("is_error"):
        raise RuntimeError(reply or "claude 返回了错误")
    return reply or "（这次没有生成文字回复）"


# ------------------------------------------------------------------- 主逻辑 --

def get_owner() -> str:
    """机器人只服务一个人：优先用 .env 里填的 ID，否则认第一个来打招呼的人。"""
    if ALLOWED_CHAT_ID:
        return ALLOWED_CHAT_ID
    if OWNER_FILE.exists():
        return OWNER_FILE.read_text(encoding="utf-8").strip()
    return ""


def handle_update(update: dict) -> None:
    message = update.get("message") or {}
    chat_id = (message.get("chat") or {}).get("id")
    if chat_id is None:
        return

    owner = get_owner()
    if not owner:
        OWNER_FILE.write_text(str(chat_id), encoding="utf-8")
        owner = str(chat_id)
        send_message(chat_id, "已认主：从现在起这个机器人只回应你一个人。")
    elif str(chat_id) != owner:
        return  # 陌生人一律不理会，避免别人蹭用额度

    text = (message.get("text") or "").strip()
    if not text:
        send_message(chat_id, "我现在只能看懂文字消息哦。")
        return

    if text == "/start":
        send_message(chat_id, "我在。直接说话就行。\n/new 开启新对话，/ping 检查我是否在线。")
        return
    if text == "/ping":
        send_message(chat_id, "在线 ✅")
        return
    if text == "/new":
        SESSION_FILE.unlink(missing_ok=True)
        send_message(chat_id, "好，开始新的对话。（长期记忆不受影响）")
        return

    stop = threading.Event()
    threading.Thread(target=typing_loop, args=(chat_id, stop), daemon=True).start()
    try:
        reply = ask_claude(text)
    except subprocess.TimeoutExpired:
        reply = "这条消息想了太久没回上来……可以再发一次试试。"
    except Exception as exc:  # noqa: BLE001 - 任何错误都要回报给手机端
        reply = f"出错了：{exc}\n\n如果一直这样，去 VPS 上看看日志（README 常见问题一节）。"
    finally:
        stop.set()
    send_message(chat_id, reply)


def main() -> None:
    print("arisu bot 已启动，等待 Telegram 消息……")
    offset = None
    while True:
        try:
            resp = requests.get(
                f"{API}/getUpdates",
                params={"timeout": 50, "offset": offset},
                timeout=60,
            )
            updates = resp.json().get("result", [])
        except (requests.RequestException, ValueError) as exc:
            print(f"拉取消息失败，5 秒后重试：{exc}")
            time.sleep(5)
            continue
        for update in updates:
            offset = update["update_id"] + 1
            handle_update(update)


if __name__ == "__main__":
    main()

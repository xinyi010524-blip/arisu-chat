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

# 数据目录：对话进度、认主记录都放这里。
# 在 Zeabur 上把持久硬盘挂到 /data（Dockerfile 已设 ARISU_DATA_DIR=/data），
# 这样重启、重新部署、升级镜像都不会丢任何状态。
DATA_DIR = Path(os.environ.get("ARISU_DATA_DIR", "").strip() or BASE_DIR)
DATA_DIR.mkdir(parents=True, exist_ok=True)
SESSION_FILE = DATA_DIR / "session_id.txt"   # 当前对话，重启后接着聊
OWNER_FILE = DATA_DIR / "owner_chat_id.txt"  # 主人的 Telegram ID

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
ALLOWED_CHAT_ID = os.environ.get("ALLOWED_CHAT_ID", "").strip()
CLAUDE_TIMEOUT = int(os.environ.get("CLAUDE_TIMEOUT", "600") or "600")
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "").strip()
SHOW_THINKING = os.environ.get("SHOW_THINKING", "true").strip().lower() != "false"

if not TELEGRAM_TOKEN or "BotFather" in TELEGRAM_TOKEN:
    raise SystemExit("还没有配置 Telegram token：请先照 README.md 第 4 步编辑 .env 文件")

API = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}"


def load_persona() -> str:
    """人设：优先用环境变量 PERSONA（Zeabur 网页里直接粘贴），
    其次用数据盘或仓库里的 persona.md 文件。"""
    env_persona = os.environ.get("PERSONA", "").strip()
    if env_persona:
        return env_persona
    for path in (DATA_DIR / "persona.md", BASE_DIR / "persona.md"):
        if path.exists():
            text = path.read_text(encoding="utf-8").strip()
            if text:
                return text
    return ""


def mcp_config_path() -> Path | None:
    """Ombre-Brain 记忆系统的接入配置。

    设置了环境变量 OMBRE_MCP_URL（可选 OMBRE_MCP_KEY）就自动生成配置；
    否则退回到仓库里的 .mcp.json 文件（如果有）。
    """
    url = os.environ.get("OMBRE_MCP_URL", "").strip()
    if url:
        server: dict = {"type": "http", "url": url}
        key = os.environ.get("OMBRE_MCP_KEY", "").strip()
        if key:
            server["headers"] = {"Authorization": f"Bearer {key}"}
        path = DATA_DIR / "mcp.generated.json"
        path.write_text(
            json.dumps({"mcpServers": {"ombre-brain": server}}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return path
    local = BASE_DIR / ".mcp.json"
    return local if local.exists() else None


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

def run_claude(text: str, session_id: str | None, chat_id: int | str) -> tuple[int, str, bool]:
    """跑一轮 claude，边生成边把内容发到 Telegram。

    返回 (进程退出码, 错误信息, 是否已经发过正文)。
    """
    cmd = [
        "claude", "-p", text,
        "--output-format", "stream-json", "--verbose",
        "--dangerously-skip-permissions",
    ]
    if CLAUDE_MODEL:
        cmd += ["--model", CLAUDE_MODEL]
    persona = load_persona()
    if persona:
        cmd += ["--append-system-prompt", persona]
    mcp_path = mcp_config_path()
    if mcp_path:
        cmd += ["--mcp-config", str(mcp_path)]
    if session_id:
        cmd += ["--resume", session_id]

    proc = subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, cwd=BASE_DIR,
    )
    watchdog = threading.Timer(CLAUDE_TIMEOUT, proc.kill)
    watchdog.start()

    sent_text = False
    result_text = ""
    is_error = False
    try:
        for line in proc.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except ValueError:
                continue

            if event.get("type") == "assistant":
                blocks = (event.get("message") or {}).get("content") or []
                for block in blocks:
                    kind = block.get("type")
                    if kind == "thinking" and SHOW_THINKING:
                        thought = (block.get("thinking") or "").strip()
                        if thought:
                            send_message(chat_id, "💭 " + thought)
                    elif kind == "text":
                        piece = (block.get("text") or "").strip()
                        if piece:
                            send_message(chat_id, piece)
                            sent_text = True
            elif event.get("type") == "result":
                if event.get("session_id"):
                    SESSION_FILE.write_text(event["session_id"], encoding="utf-8")
                result_text = (event.get("result") or "").strip()
                is_error = bool(event.get("is_error"))
    finally:
        watchdog.cancel()
    proc.wait()

    if proc.returncode != 0:
        stderr = (proc.stderr.read() or "").strip()
        return proc.returncode, (stderr or result_text)[-800:], sent_text
    if is_error:
        return 1, result_text[-800:] or "claude 返回了错误", sent_text
    if not sent_text and result_text:
        send_message(chat_id, result_text)
        sent_text = True
    return 0, "", sent_text


def ask_claude(text: str, chat_id: int | str) -> None:
    session_id = None
    if SESSION_FILE.exists():
        session_id = SESSION_FILE.read_text(encoding="utf-8").strip() or None

    code, err, sent = run_claude(text, session_id, chat_id)
    if code != 0 and session_id and not sent:
        # 旧会话可能已失效（比如 Claude Code 升级过），丢弃后重开一个会话再试
        SESSION_FILE.unlink(missing_ok=True)
        code, err, sent = run_claude(text, None, chat_id)
    if code != 0:
        raise RuntimeError(err or "claude 进程异常退出")
    if not sent:
        send_message(chat_id, "（这次没有生成文字回复）")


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
        ask_claude(text, chat_id)
    except Exception as exc:  # noqa: BLE001 - 任何错误都要回报给手机端
        send_message(
            chat_id,
            f"出错了：{exc}\n\n如果一直这样，去 VPS 上看看日志（README 常见问题一节）。",
        )
    finally:
        stop.set()


def start_health_server() -> None:
    """如果平台注入了 PORT（Zeabur 会），开一个健康检查页面。
    浏览器打开服务域名看到 online 就说明机器人活着。"""
    port = os.environ.get("PORT", "").strip()
    if not port:
        return
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class Health(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 - http.server 的固定接口名
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write("arisu bot online\n".encode("utf-8"))

        def log_message(self, *args):  # 不刷屏
            pass

    server = HTTPServer(("0.0.0.0", int(port)), Health)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"健康检查已开启（端口 {port}）")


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
            try:
                handle_update(update)
            except Exception as exc:  # noqa: BLE001 - 单条消息出错不能拖垮整个机器人
                print(f"处理消息出错：{exc}")


if __name__ == "__main__":
    start_health_server()
    while True:  # 兜底：无论发生什么，机器人都会自己爬起来
        try:
            main()
        except Exception as exc:  # noqa: BLE001
            print(f"主循环异常，10 秒后自动恢复：{exc}")
            time.sleep(10)

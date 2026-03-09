#!/usr/bin/env python3
"""
s08_background_tasks.py - Background Tasks
核心目标

- 让长耗时工作（安装、构建、测试等）在后台线程执行，主循环不阻塞；结果通过“通知队列”在下一次 LLM 调用前注入，形成自然的对话节奏。
工作机制

- 后台管理器：维护任务表与线程安全通知队列， BackgroundManager 定义 。
- 启动任务：run(command) 新建守护线程立即返回 task_id，主循环可继续其他工作， run 实现 。
- 执行线程：_execute 运行子进程，完毕后把结果推入通知队列。
- 注入结果：主循环每轮开头 drain_notifications，将结果作为一条用户内容 <background-results> 注入，再附一条 assistant 确认，然后正常进行本轮 LLM 调用，agent_loop 注入逻辑。</background-results>
新增工具

- background_run：在后台执行命令，立即返回“任务已启动”，定义见 s08_background_tasks.py:L181 。
- check_background：查询任务状态，若不带 task_id 列出全部，定义同上段相邻位置。
循环整合

- 每轮开始：BG.drain_notifications() → 若有结果，构造多行摘要注入到 messages（role=user, 包在 <background-results> 标签），再附一条“Noted background results.” 的 assistant 说明。</background-results>
- 之后按常规：调用模型 → 执行工具 → 回灌 tool_result → 下一轮继续。
并发模型

- Agent 循环本质保持单线程、一次一个 LLM 调用。
- 并行化只发生在 I/O 绑定的子进程（通过守护线程发动），从而实现“火并忘”（Fire-and-Forget）。
- 结果在下一次模型调用前被排队注入，避免打断模型思考过程。
为什么这样设计

- 解决阻塞：让“跑很久的命令”不拖慢其他工作。
- 自然节奏：通知在回合边界注入，叙事清晰。
- 最小侵入：主循环结构不变，仅在每轮前后插入排队/注入逻辑。
关键代码

- BackgroundManager 与队列操作（含 drain）： s08_background_tasks.py:L1-L48 与文档示例实现。
- 主循环集成与注入： s08_background_tasks.py:L181-L207 。
- 文档图解与时间线： docs/zh/s08-background-tasks.md 。
试一试

- 运行：
  
  ```
  cd /Users/dds/data/git/learn-claude-code
  python agents/s08_background_tasks.py
  ```
- 示例提示：
  
  - Run "sleep 5 && echo done" in the background, then create a file while it runs
  - Start 3 background tasks: "sleep 2", "sleep 4", "sleep 6". Check their status.
  - Run pytest in the background and keep working on other things
实践建议

- 仅用于 I/O 密集命令；CPU 密集工作会与解释器争用 GIL，应外部进程化。
- 结果体积控制：可对长日志截断或落盘，只在通知里给摘要+路径。
- 可靠性：任务表落盘可提升可恢复性；必要时加入心跳与重试策略。
Run commands in background threads. A notification queue is drained
before each LLM call to deliver results.

    Main thread                Background thread
    +-----------------+        +-----------------+
    | agent loop      |        | task executes   |
    | ...             |        | ...             |
    | [LLM call] <---+------- | enqueue(result) |
    |  ^drain queue   |        +-----------------+
    +-----------------+

    Timeline:
    Agent ----[spawn A]----[spawn B]----[other work]----
                 |              |
                 v              v
              [A runs]      [B runs]        (parallel)
                 |              |
                 +-- notification queue --> [results injected]

Key insight: "Fire and forget -- the agent doesn't block while the command runs."
"""

import os
import subprocess
import threading
import uuid
from pathlib import Path
import json
import httpx

from anthropic import Anthropic
from dotenv import load_dotenv

load_dotenv()

if os.getenv("ANTHROPIC_BASE_URL"):
    os.environ.pop("ANTHROPIC_AUTH_TOKEN", None)

WORKDIR = Path.cwd()
client = Anthropic(base_url=os.getenv("ANTHROPIC_BASE_URL"))
MODEL = os.environ["MODEL_ID"]
BASE_URL = os.getenv("ANTHROPIC_BASE_URL", "")
API_KEY = os.getenv("OPENAI_API_KEY") or os.getenv("ANTHROPIC_API_KEY", "")
OPENAI_COMPAT = "/chat/completions" in BASE_URL

SYSTEM = f"You are a coding agent at {WORKDIR}. Use background_run for long-running commands."


# -- BackgroundManager: threaded execution + notification queue --
class BackgroundManager:
    def __init__(self):
        self.tasks = {}  # task_id -> {status, result, command}
        self._notification_queue = []  # completed task results
        self._lock = threading.Lock()

    def run(self, command: str) -> str:
        """Start a background thread, return task_id immediately."""
        task_id = str(uuid.uuid4())[:8]
        self.tasks[task_id] = {"status": "running", "result": None, "command": command}
        thread = threading.Thread(
            target=self._execute, args=(task_id, command), daemon=True
        )
        thread.start()
        return f"Background task {task_id} started: {command[:80]}"

    def _execute(self, task_id: str, command: str):
        """Thread target: run subprocess, capture output, push to queue."""
        try:
            r = subprocess.run(
                command, shell=True, cwd=WORKDIR,
                capture_output=True, text=True, timeout=300
            )
            output = (r.stdout + r.stderr).strip()[:50000]
            status = "completed"
        except subprocess.TimeoutExpired:
            output = "Error: Timeout (300s)"
            status = "timeout"
        except Exception as e:
            output = f"Error: {e}"
            status = "error"
        self.tasks[task_id]["status"] = status
        self.tasks[task_id]["result"] = output or "(no output)"
        with self._lock:
            self._notification_queue.append({
                "task_id": task_id,
                "status": status,
                "command": command[:80],
                "result": (output or "(no output)")[:500],
            })

    def check(self, task_id: str = None) -> str:
        """Check status of one task or list all."""
        if task_id:
            t = self.tasks.get(task_id)
            if not t:
                return f"Error: Unknown task {task_id}"
            return f"[{t['status']}] {t['command'][:60]}\n{t.get('result') or '(running)'}"
        lines = []
        for tid, t in self.tasks.items():
            lines.append(f"{tid}: [{t['status']}] {t['command'][:60]}")
        return "\n".join(lines) if lines else "No background tasks."

    def drain_notifications(self) -> list:
        """Return and clear all pending completion notifications."""
        with self._lock:
            notifs = list(self._notification_queue)
            self._notification_queue.clear()
        return notifs


BG = BackgroundManager()


# -- Tool implementations --
def safe_path(p: str) -> Path:
    path = (WORKDIR / p).resolve()
    if not path.is_relative_to(WORKDIR):
        raise ValueError(f"Path escapes workspace: {p}")
    return path

def run_bash(command: str) -> str:
    dangerous = ["rm -rf /", "sudo", "shutdown", "reboot", "> /dev/"]
    if any(d in command for d in dangerous):
        return "Error: Dangerous command blocked"
    try:
        r = subprocess.run(command, shell=True, cwd=WORKDIR,
                           capture_output=True, text=True, timeout=120)
        out = (r.stdout + r.stderr).strip()
        return out[:50000] if out else "(no output)"
    except subprocess.TimeoutExpired:
        return "Error: Timeout (120s)"

def run_read(path: str, limit: int = None) -> str:
    try:
        lines = safe_path(path).read_text().splitlines()
        if limit and limit < len(lines):
            lines = lines[:limit] + [f"... ({len(lines) - limit} more)"]
        return "\n".join(lines)[:50000]
    except Exception as e:
        return f"Error: {e}"

def run_write(path: str, content: str) -> str:
    try:
        fp = safe_path(path)
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(content)
        return f"Wrote {len(content)} bytes"
    except Exception as e:
        return f"Error: {e}"

def run_edit(path: str, old_text: str, new_text: str) -> str:
    try:
        fp = safe_path(path)
        c = fp.read_text()
        if old_text not in c:
            return f"Error: Text not found in {path}"
        fp.write_text(c.replace(old_text, new_text, 1))
        return f"Edited {path}"
    except Exception as e:
        return f"Error: {e}"


TOOL_HANDLERS = {
    "bash":             lambda **kw: run_bash(kw["command"]),
    "read_file":        lambda **kw: run_read(kw["path"], kw.get("limit")),
    "write_file":       lambda **kw: run_write(kw["path"], kw["content"]),
    "edit_file":        lambda **kw: run_edit(kw["path"], kw["old_text"], kw["new_text"]),
    "background_run":   lambda **kw: BG.run(kw["command"]),
    "check_background": lambda **kw: BG.check(kw.get("task_id")),
}

TOOLS = [
    {"name": "bash", "description": "Run a shell command (blocking).",
     "input_schema": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}},
    {"name": "read_file", "description": "Read file contents.",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string"}, "limit": {"type": "integer"}}, "required": ["path"]}},
    {"name": "write_file", "description": "Write content to file.",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}},
    {"name": "edit_file", "description": "Replace exact text in file.",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string"}, "old_text": {"type": "string"}, "new_text": {"type": "string"}}, "required": ["path", "old_text", "new_text"]}},
    {"name": "background_run", "description": "Run command in background thread. Returns task_id immediately.",
     "input_schema": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}},
    {"name": "check_background", "description": "Check background task status. Omit task_id to list all.",
     "input_schema": {"type": "object", "properties": {"task_id": {"type": "string"}}}},
]

def openai_tools():
    tools = []
    for t in TOOLS:
        tools.append({
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t["description"],
                "parameters": t["input_schema"],
            },
        })
    return tools

def chat_completions_create(messages: list) -> dict:
    auth_header = os.getenv("OPENAI_AUTH_HEADER", "Authorization")
    headers = {auth_header: f"Bearer {API_KEY}", "Content-Type": "application/json"}
    payload = {"model": MODEL, "messages": messages, "tools": openai_tools(), "tool_choice": "auto", "temperature": 0}
    with httpx.Client(timeout=120) as c:
        r = c.post(BASE_URL, headers=headers, json=payload)
    r.raise_for_status()
    return r.json()


def agent_loop(messages: list):
    if OPENAI_COMPAT:
        messages.insert(0, {"role": "system", "content": SYSTEM})
        while True:
            notifs = BG.drain_notifications()
            if notifs and messages:
                notif_text = "\n".join(f"[bg:{n['task_id']}] {n['status']}: {n['result']}" for n in notifs)
                messages.append({"role": "user", "content": f"<background-results>\n{notif_text}\n</background-results>"})
                messages.append({"role": "assistant", "content": "Noted background results."})
            data = chat_completions_create(messages)
            msg = data["choices"][0]["message"]
            tool_calls = msg.get("tool_calls", [])
            assistant_message = {"role": "assistant"}
            if msg.get("content") is not None:
                assistant_message["content"] = msg["content"]
            if tool_calls:
                assistant_message["tool_calls"] = tool_calls
            messages.append(assistant_message)
            if not tool_calls:
                return
            for tc in tool_calls:
                name = tc["function"]["name"]
                args = json.loads(tc["function"].get("arguments", "{}"))
                handler = TOOL_HANDLERS.get(name)
                try:
                    output = handler(**args) if handler else f"Unknown tool: {name}"
                except Exception as e:
                    output = f"Error: {e}"
                print(f"> {name}: {str(output)[:200]}")
                messages.append({"role": "tool", "tool_call_id": tc["id"], "content": str(output)})
    else:
        while True:
            notifs = BG.drain_notifications()
            if notifs and messages:
                notif_text = "\n".join(
                    f"[bg:{n['task_id']}] {n['status']}: {n['result']}" for n in notifs
                )
                messages.append({"role": "user", "content": f"<background-results>\n{notif_text}\n</background-results>"})
                messages.append({"role": "assistant", "content": "Noted background results."})
            response = client.messages.create(
                model=MODEL, system=SYSTEM, messages=messages,
                tools=TOOLS, max_tokens=8000,
            )
            messages.append({"role": "assistant", "content": response.content})
            if response.stop_reason != "tool_use":
                return
            results = []
            for block in response.content:
                if block.type == "tool_use":
                    handler = TOOL_HANDLERS.get(block.name)
                    try:
                        output = handler(**block.input) if handler else f"Unknown tool: {block.name}"
                    except Exception as e:
                        output = f"Error: {e}"
                    print(f"> {block.name}: {str(output)[:200]}")
                    results.append({"type": "tool_result", "tool_use_id": block.id, "content": str(output)})
            messages.append({"role": "user", "content": results})


if __name__ == "__main__":
    history = []
    while True:
        try:
            query = input("\033[36ms08 >> \033[0m")
        except (EOFError, KeyboardInterrupt):
            break
        if query.strip().lower() in ("q", "exit", ""):
            break
        history.append({"role": "user", "content": query})
        agent_loop(history)
        print()

#!/usr/bin/env python3
"""
s03_todo_write.py - TodoWrite
目标与心智模型

- 让模型在执行前“外化计划”，通过 Todo 工具维护一个可见、可追踪的任务清单，而不是把计划藏在思维链里。
- 引入“提醒机制”：如果模型连续多轮不更新 todo，就自动向下一轮注入提醒标签，促使模型回到计划上。
关键组成

- TodoManager：在内存中维护一个 todo 列表，确保规则成立（同时最多只有一个 in_progress）。
- todo 工具：新增一个工具用于批量更新清单。模型调用时传入 items 数组（id、text、status）。
- nag 注入计数器：rounds_since_todo 在循环中累加；≥3 时在下一次 user 内容里插入 <reminder>。</reminder>
系统提示

- 系统提示明确要求“用 todo 工具规划多步骤任务；开始前标记 in_progress，完成后标记 completed；尽量用工具而非长篇解释”。
核心代码位置

- TodoManager 定义与 update 校验渲染： s03_todo_write.py:L51-L85
- todo 工具 schema 与工具列表 TOOLS： s03_todo_write.py:L145-L160
- nag 注入与循环计数： s03_todo_write.py:L162-L187
- 入口与交互主循环： s03_todo_write.py:L190-L206
与 s02 的差异

- 工具数量：s02 为 4 个（bash/read/write/edit）；s03 增加第 5 个 todo。
- 规划状态：新增 TodoManager，任务项有 pending/in_progress/completed 三态。
- 循环增强：新增 rounds_since_todo 计数和 <reminder> 注入。</reminder>
- 行为效应：模型会先产出一个“可见的计划”，然后逐项执行并更新状态。
调用流程

- 用户输入任务 → 模型倾向先调用 todo 工具写出计划（每项含 id、text、status）。
- Agent 执行工具 → 返回渲染后的清单（可见化进度）。
- 若 3 轮未更新 todo → 注入 <reminder>Update your todos.</reminder> → 促使模型继续同步计划。
- 最终当模型不再发起 tool_use，循环结束，输出面向用户的文本总结。
可用交互示例

- Refactor the file hello.py: add type hints, docstrings, and a main guard
- Create a Python package with init .py, utils.py, and tests/test_utils.py
- Review all Python files and fix any style issues

The model tracks its own progress via a TodoManager. A nag reminder
forces it to keep updating when it forgets.

    +----------+      +-------+      +---------+
    |   User   | ---> |  LLM  | ---> | Tools   |
    |  prompt  |      |       |      | + todo  |
    +----------+      +---+---+      +----+----+
                          ^               |
                          |   tool_result |
                          +---------------+
                                |
                    +-----------+-----------+
                    | TodoManager state     |
                    | [ ] task A            |
                    | [>] task B <- doing   |
                    | [x] task C            |
                    +-----------------------+
                                |
                    if rounds_since_todo >= 3:
                      inject <reminder>

Key insight: "The agent can track its own progress -- and I can see it."
"""

import os
import subprocess
import json
from pathlib import Path

from anthropic import Anthropic
from dotenv import load_dotenv
import httpx

load_dotenv()

if os.getenv("ANTHROPIC_BASE_URL"):
    os.environ.pop("ANTHROPIC_AUTH_TOKEN", None)

WORKDIR = Path.cwd()
client = Anthropic(base_url=os.getenv("ANTHROPIC_BASE_URL"))
MODEL = os.environ["MODEL_ID"]
BASE_URL = os.getenv("ANTHROPIC_BASE_URL", "")
API_KEY = os.getenv("OPENAI_API_KEY") or os.getenv("ANTHROPIC_API_KEY", "")
OPENAI_COMPAT = "/chat/completions" in BASE_URL

SYSTEM = f"""You are a coding agent at {WORKDIR}.
Use the todo tool to plan multi-step tasks. Mark in_progress before starting, completed when done.
Prefer tools over prose."""


# -- TodoManager: structured state the LLM writes to --
class TodoManager:
    def __init__(self):
        self.items = []

    def update(self, items: list) -> str:
        if isinstance(items, str):
            items = [items]
        elif isinstance(items, dict):
            items = [items]
        elif not isinstance(items, list):
            items = [str(items)]
        normalized = []
        for i, item in enumerate(items):
            if isinstance(item, dict):
                text = str(item.get("text", "")).strip()
                status = str(item.get("status", "pending")).lower()
                item_id = str(item.get("id", str(i + 1)))
                normalized.append({"id": item_id, "text": text, "status": status})
            else:
                normalized.append({"id": str(i + 1), "text": str(item).strip(), "status": "pending"})
        items = normalized
        if len(items) > 20:
            raise ValueError("Max 20 todos allowed")
        validated = []
        in_progress_count = 0
        for i, item in enumerate(items):
            text = item["text"]
            status = item["status"]
            item_id = item["id"]
            if not text:
                raise ValueError(f"Item {item_id}: text required")
            if status not in ("pending", "in_progress", "completed"):
                raise ValueError(f"Item {item_id}: invalid status '{status}'")
            if status == "in_progress":
                in_progress_count += 1
            validated.append({"id": item_id, "text": text, "status": status})
        if in_progress_count > 1:
            raise ValueError("Only one task can be in_progress at a time")
        self.items = validated
        return self.render()

    def render(self) -> str:
        if not self.items:
            return "No todos."
        lines = []
        for item in self.items:
            marker = {"pending": "[ ]", "in_progress": "[>]", "completed": "[x]"}[item["status"]]
            lines.append(f"{marker} #{item['id']}: {item['text']}")
        done = sum(1 for t in self.items if t["status"] == "completed")
        lines.append(f"\n({done}/{len(self.items)} completed)")
        return "\n".join(lines)


TODO = TodoManager()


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
        content = fp.read_text()
        if old_text not in content:
            return f"Error: Text not found in {path}"
        fp.write_text(content.replace(old_text, new_text, 1))
        return f"Edited {path}"
    except Exception as e:
        return f"Error: {e}"


TOOL_HANDLERS = {
    "bash":       lambda **kw: run_bash(kw["command"]),
    "read_file":  lambda **kw: run_read(kw["path"], kw.get("limit")),
    "write_file": lambda **kw: run_write(kw["path"], kw["content"]),
    "edit_file":  lambda **kw: run_edit(kw["path"], kw["old_text"], kw["new_text"]),
    "todo":       lambda **kw: TODO.update(kw["items"]),
}

TOOLS = [
    {"name": "bash", "description": "Run a shell command.",
     "input_schema": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}},
    {"name": "read_file", "description": "Read file contents.",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string"}, "limit": {"type": "integer"}}, "required": ["path"]}},
    {"name": "write_file", "description": "Write content to file.",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}},
    {"name": "edit_file", "description": "Replace exact text in file.",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string"}, "old_text": {"type": "string"}, "new_text": {"type": "string"}}, "required": ["path", "old_text", "new_text"]}},
    {"name": "todo", "description": "Update task list. Track progress on multi-step tasks.",
     "input_schema": {"type": "object", "properties": {"items": {"type": "array", "items": {"type": "object", "properties": {"id": {"type": "string"}, "text": {"type": "string"}, "status": {"type": "string", "enum": ["pending", "in_progress", "completed"]}}, "required": ["id", "text", "status"]}}}, "required": ["items"]}},
]

def openai_tools():
    return [
        {"type": "function", "function": {
            "name": "bash", "description": "Run a shell command.",
            "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]},
        }},
        {"type": "function", "function": {
            "name": "read_file", "description": "Read file contents.",
            "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "limit": {"type": "integer"}}, "required": ["path"]},
        }},
        {"type": "function", "function": {
            "name": "write_file", "description": "Write content to file.",
            "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]},
        }},
        {"type": "function", "function": {
            "name": "edit_file", "description": "Replace exact text in file.",
            "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "old_text": {"type": "string"}, "new_text": {"type": "string"}}, "required": ["path", "old_text", "new_text"]},
        }},
        {"type": "function", "function": {
            "name": "todo", "description": "Update task list.",
            "parameters": {"type": "object", "properties": {"items": {"type": "array"}}, "required": ["items"]},
        }},
    ]

def chat_completions_create(messages: list) -> dict:
    auth_header = os.getenv("OPENAI_AUTH_HEADER", "Authorization")
    headers = {auth_header: f"Bearer {API_KEY}", "Content-Type": "application/json"}
    payload = {
        "model": MODEL,
        "messages": messages,
        "tools": openai_tools(),
        "tool_choice": "auto",
        "temperature": 0,
    }
    print(messages)
    with httpx.Client(timeout=120) as c:
        r = c.post(BASE_URL, headers=headers, json=payload)
    r.raise_for_status()
    return r.json()


# -- Agent loop with nag reminder injection --
def agent_loop(messages: list):
    rounds_since_todo = 0
    while True:
        # Nag reminder: if 3+ rounds without a todo update, inject reminder
        if rounds_since_todo >= 3 and messages:
            last = messages[-1]
            if last["role"] == "user" and isinstance(last.get("content"), list):
                last["content"].insert(0, {"type": "text", "text": "<reminder>Update your todos.</reminder>"})
        response = client.messages.create(
            model=MODEL, system=SYSTEM, messages=messages,
            tools=TOOLS, max_tokens=8000,
        )
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason != "tool_use":
            return
        results = []
        used_todo = False
        for block in response.content:
            if block.type == "tool_use":
                handler = TOOL_HANDLERS.get(block.name)
                try:
                    output = handler(**block.input) if handler else f"Unknown tool: {block.name}"
                except Exception as e:
                    output = f"Error: {e}"
                print(f"> {block.name}: {str(output)[:200]}")
                results.append({"type": "tool_result", "tool_use_id": block.id, "content": str(output)})
                if block.name == "todo":
                    used_todo = True
        rounds_since_todo = 0 if used_todo else rounds_since_todo + 1
        messages.append({"role": "user", "content": results})

def agent_loop_openai(messages: list):
    rounds_since_todo = 0
    while True:
        if rounds_since_todo >= 3 and messages:
            last = messages[-1]
            if last.get("role") == "user" and isinstance(last.get("content"), list):
                last["content"].insert(0, {"type": "text", "text": "<reminder>Update your todos.</reminder>"})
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
            text = msg.get("content", "")
            if text:
                print(text)
            return
        used_todo = False
        for tc in tool_calls:
            name = tc["function"]["name"]
            args = json.loads(tc["function"].get("arguments", "{}"))
            if name == "bash":
                output = run_bash(args.get("command", ""))
            elif name == "read_file":
                output = run_read(args.get("path", ""), args.get("limit"))
            elif name == "write_file":
                output = run_write(args.get("path", ""), args.get("content", ""))
            elif name == "edit_file":
                output = run_edit(args.get("path", ""), args.get("old_text", ""), args.get("new_text", ""))
            elif name == "todo":
                output = TODO.update(args.get("items", []))
                used_todo = True
            else:
                output = f"Unknown tool: {name}"
            print(f"> {name}: {str(output)[:200]}")
            messages.append({"role": "tool", "tool_call_id": tc["id"], "content": output})
        rounds_since_todo = 0 if used_todo else rounds_since_todo + 1


if __name__ == "__main__":
    history = []
    if OPENAI_COMPAT:
        history.append({"role": "system", "content": SYSTEM})
    while True:
        try:
            query = input("\033[36ms03 >> \033[0m")
        except (EOFError, KeyboardInterrupt):
            break
        if query.strip().lower() in ("q", "exit", ""):
            break
        if OPENAI_COMPAT:
            history.append({"role": "user", "content": query})
            try:
                agent_loop_openai(history)
            except Exception as e:
                print(f"Error: {e}")
            print()
        else:
            history.append({"role": "user", "content": query})
            agent_loop(history)
            print()

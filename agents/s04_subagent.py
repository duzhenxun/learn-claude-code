#!/usr/bin/env python3
"""
s04_subagent.py - Subagents
核心目标

- 通过“子智能体”把探索/子任务隔离在全新的对话上下文中，避免污染父会话。
- 父子共享同一文件系统，但子会话的 messages 在结束后丢弃，仅把总结文本返还父会话。
关键机制

- 子会话上下文新建： run_subagent 使用 sub_messages = [{"role":"user","content":prompt}] 开始循环，最多 30 轮，处理 tool_use，直到模型停止工具调用，将最后一轮文本拼接返回。
- 父→子调度：父循环遇到 tool_use 且 name=="task" 时，调用 run_subagent 执行子任务，再把子结果作为 tool_result 回灌父会话历史， agent_loop 分支 。
- 工具隔离：
  - 父工具集 PARENT_TOOLS = 基础工具 + task（可派生子任务） 定义 。
  - 子工具集 CHILD_TOOLS = 基础工具，不含 task（禁止递归派生） 定义 。
- 安全与边界：
  - 路径校验 safe_path 防目录逃逸， safe_path 。
  - 危险命令阻断与 120s 超时， run_bash 。
  - 仅返回子会话的“最终文本总结”，不返还子会话所有细节， 返回汇总 。
父子角色定位

- 父系统提示：要求使用 task 工具委派探索或子任务， SYSTEM 。
- 子系统提示：专注完成接收的子任务，然后产出总结， SUBAGENT_SYSTEM 。
基础工具
设计取舍

- 上下文隔离：子会话使用全新 messages，探索/冗余内容不会淤积在父会话历史中。
- 能力受限：子会话不能再派生子任务（无 task 工具），避免无限递归。
- 可观测性 vs 细节：仅返还总结文本，减少污染但丢失细粒度过程；若需保留细节，可在父层追加需求让子代理把关键输出写入文件再返回摘要。
- 错误处理：最小实现，主要是 try/except 包裹工具执行并打印概要；生产场景可加重试、流式、token 预算等。

- bash/read_file/write_file/edit_file 的实现与 s02 类似，统一通过 TOOL_HANDLERS 分发表映射， 实现与分发表 。
Spawn a child agent with fresh messages=[]. The child works in its own
context, sharing the filesystem, then returns only a summary to the parent.

    Parent agent                     Subagent
    +------------------+             +------------------+
    | messages=[...]   |             | messages=[]      |  <-- fresh
    |                  |  dispatch   |                  |
    | tool: task       | ---------->| while tool_use:  |
    |   prompt="..."   |            |   call tools     |
    |   description="" |            |   append results |
    |                  |  summary   |                  |
    |   result = "..." | <--------- | return last text |
    +------------------+             +------------------+
              |
    Parent context stays clean.
    Subagent context is discarded.

Key insight: "Process isolation gives context isolation for free."
"""

import os
import subprocess
import json
from pathlib import Path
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

SYSTEM = f"You are a coding agent at {WORKDIR}. Use the task tool to delegate exploration or subtasks."
SUBAGENT_SYSTEM = f"You are a coding subagent at {WORKDIR}. Complete the given task, then summarize your findings."


# -- Tool implementations shared by parent and child --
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
}

# Child gets all base tools except task (no recursive spawning)
CHILD_TOOLS = [
    {"name": "bash", "description": "Run a shell command.",
     "input_schema": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}},
    {"name": "read_file", "description": "Read file contents.",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string"}, "limit": {"type": "integer"}}, "required": ["path"]}},
    {"name": "write_file", "description": "Write content to file.",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}},
    {"name": "edit_file", "description": "Replace exact text in file.",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string"}, "old_text": {"type": "string"}, "new_text": {"type": "string"}}, "required": ["path", "old_text", "new_text"]}},
]

def openai_child_tools():
    return [
        {"type": "function", "function": {"name": "bash", "description": "Run a shell command.", "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}}},
        {"type": "function", "function": {"name": "read_file", "description": "Read file contents.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "limit": {"type": "integer"}}, "required": ["path"]}}},
        {"type": "function", "function": {"name": "write_file", "description": "Write content to file.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}}},
        {"type": "function", "function": {"name": "edit_file", "description": "Replace exact text in file.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "old_text": {"type": "string"}, "new_text": {"type": "string"}}, "required": ["path", "old_text", "new_text"]}}},
    ]

def openai_parent_tools():
    return openai_child_tools() + [
        {"type": "function", "function": {"name": "task", "description": "Spawn a subagent with fresh context.", "parameters": {"type": "object", "properties": {"prompt": {"type": "string"}, "description": {"type": "string"}}, "required": ["prompt"]}}}
    ]

def chat_completions_create(messages: list, tools: list) -> dict:
    auth_header = os.getenv("OPENAI_AUTH_HEADER", "Authorization")
    headers = {auth_header: f"Bearer {API_KEY}", "Content-Type": "application/json"}
    payload = {"model": MODEL, "messages": messages, "tools": tools, "tool_choice": "auto", "temperature": 0}
    with httpx.Client(timeout=120) as c:
        r = c.post(BASE_URL, headers=headers, json=payload)
    r.raise_for_status()
    return r.json()

# -- Subagent: fresh context, filtered tools, summary-only return --
def run_subagent(prompt: str) -> str:
    sub_messages = [{"role": "user", "content": prompt}]  # fresh context
    for _ in range(30):  # safety limit
        response = client.messages.create(
            model=MODEL, system=SUBAGENT_SYSTEM, messages=sub_messages,
            tools=CHILD_TOOLS, max_tokens=8000,
        )
        sub_messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason != "tool_use":
            break
        results = []
        for block in response.content:
            if block.type == "tool_use":
                handler = TOOL_HANDLERS.get(block.name)
                output = handler(**block.input) if handler else f"Unknown tool: {block.name}"
                results.append({"type": "tool_result", "tool_use_id": block.id, "content": str(output)[:50000]})
        sub_messages.append({"role": "user", "content": results})
    # Only the final text returns to the parent -- child context is discarded
    return "".join(b.text for b in response.content if hasattr(b, "text")) or "(no summary)"

def run_subagent_openai(prompt: str) -> str:
    sub_messages = [{"role": "system", "content": SUBAGENT_SYSTEM}, {"role": "user", "content": prompt}]
    for _ in range(30):
        data = chat_completions_create(sub_messages, openai_child_tools())
        msg = data["choices"][0]["message"]
        tool_calls = msg.get("tool_calls", [])
        assistant_message = {"role": "assistant"}
        if msg.get("content") is not None:
            assistant_message["content"] = msg["content"]
        if tool_calls:
            assistant_message["tool_calls"] = tool_calls
        sub_messages.append(assistant_message)
        if not tool_calls:
            text = msg.get("content", "")
            return text or "(no summary)"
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
            else:
                output = f"Unknown tool: {name}"
            sub_messages.append({"role": "tool", "tool_call_id": tc["id"], "content": str(output)[:50000]})
    return "(no summary)"

# -- Parent tools: base tools + task dispatcher --
PARENT_TOOLS = CHILD_TOOLS + [
    {"name": "task", "description": "Spawn a subagent with fresh context. It shares the filesystem but not conversation history.",
     "input_schema": {"type": "object", "properties": {"prompt": {"type": "string"}, "description": {"type": "string", "description": "Short description of the task"}}, "required": ["prompt"]}},
]


def agent_loop(messages: list):
    if OPENAI_COMPAT:
        messages.insert(0, {"role": "system", "content": SYSTEM})
        while True:
            data = chat_completions_create(messages, openai_parent_tools())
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
                if name == "task":
                    desc = args.get("description", "subtask")
                    print(f"> task ({desc}): {args.get('prompt','')[:80]}")
                    output = run_subagent_openai(args.get("prompt", ""))
                elif name == "bash":
                    output = run_bash(args.get("command", ""))
                elif name == "read_file":
                    output = run_read(args.get("path", ""), args.get("limit"))
                elif name == "write_file":
                    output = run_write(args.get("path", ""), args.get("content", ""))
                elif name == "edit_file":
                    output = run_edit(args.get("path", ""), args.get("old_text", ""), args.get("new_text", ""))
                else:
                    output = f"Unknown tool: {name}"
                print(f"  {str(output)[:200]}")
                messages.append({"role": "tool", "tool_call_id": tc["id"], "content": str(output)})
    else:
        while True:
            response = client.messages.create(
                model=MODEL, system=SYSTEM, messages=messages,
                tools=PARENT_TOOLS, max_tokens=8000,
            )
            messages.append({"role": "assistant", "content": response.content})
            if response.stop_reason != "tool_use":
                return
            results = []
            for block in response.content:
                if block.type == "tool_use":
                    if block.name == "task":
                        desc = block.input.get("description", "subtask")
                        print(f"> task ({desc}): {block.input['prompt'][:80]}")
                        output = run_subagent(block.input["prompt"])
                    else:
                        handler = TOOL_HANDLERS.get(block.name)
                        output = handler(**block.input) if handler else f"Unknown tool: {block.name}"
                    print(f"  {str(output)[:200]}")
                    results.append({"type": "tool_result", "tool_use_id": block.id, "content": str(output)})
            messages.append({"role": "user", "content": results})


if __name__ == "__main__":
    history = []
    while True:
        try:
            query = input("\033[36ms04 >> \033[0m")
        except (EOFError, KeyboardInterrupt):
            break
        if query.strip().lower() in ("q", "exit", ""):
            break
        history.append({"role": "user", "content": query})
        agent_loop(history)
        print()

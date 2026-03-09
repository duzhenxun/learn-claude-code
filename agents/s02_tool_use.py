#!/usr/bin/env python3
"""
s02_tool_use.py - Tools
核心目标

- 在不改变“Agent 循环”的前提下，引入多种“工具”，让模型不仅能跑 bash，还能读/写/编辑文件
- 通过工具分发表把模型的 tool_use 调用路由到对应的本地实现，完成更复杂的任务编排
工作机制

- 循环不变：仍是 “调用模型 → 若产生 tool_use → 执行工具 → 把结果作为用户消息反馈给模型 → 继续”的闭环
- 工具清单：在数组里声明工具的名称、描述和输入 schema，供模型选择使用
- 分发路由：用一个 name→handler 的映射执行具体函数，避免在循环里写大量 if/else
- 兼容两类后端：
  - 原生 Anthropic：直接用 SDK messages 接口
  - OpenAI 兼容网关（含 Cloudflare/ModelScope）：当 Base URL 含有 /chat/completions 时走兼容分支，支持 function calling
主要代码位置

- 文件入口与循环： s02_tool_use.py
- 工具分发表（TOOL_HANDLERS）：将 bash/read_file/write_file/edit_file 路由到对应实现
- 工具定义（TOOLS）：声明四个工具的 JSON schema，供模型选择
- 兼容分支：根据 ANTHROPIC_BASE_URL 是否包含 /chat/completions 决定走原生还是兼容路径
内置工具

- bash：执行 shell 命令（带危险命令阻断）
- read_file：读取文件内容，可选 limit 限制行数
- write_file：写入文件（自动创建目录）
- edit_file：进行一次性精确文本替换
交互示例（在提示符 s02 >> 输入）

- 列表文件：List all Python files in this directory
- 读文件：Read file contents of agents/s01_agent_loop.py with limit 20
- 写文件：Write a short note to tmp/demo.txt
- 编辑文件：Replace “foo” with “bar” in tmp/demo.txt
与 s01 的区别

- s01 只有 bash，一个工具即可完成最小可用闭环
- s02 在相同循环上“横向扩展”了工具能力，并用分发表做清晰的责任边界：模型只说“用哪个工具、传什么参数”，具体执行逻辑在本地实现
The agent loop from s01 didn't change. We just added tools to the array
and a dispatch map to route calls.

    +----------+      +-------+      +------------------+
    |   User   | ---> |  LLM  | ---> | Tool Dispatch    |
    |  prompt  |      |       |      | {                |
    +----------+      +---+---+      |   bash: run_bash |
                          ^          |   read: run_read |
                          |          |   write: run_wr  |
                          +----------+   edit: run_edit |
                          tool_result| }                |
                                     +------------------+

Key insight: "The loop didn't change at all. I just added tools."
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

## print("API_KEY:", API_KEY, "OPENAI_COMPAT:", OPENAI_COMPAT)

SYSTEM = f"You are a coding agent at {WORKDIR}. Use tools to solve tasks. Act, don't explain."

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
        text = safe_path(path).read_text()
        lines = text.splitlines()
        if limit and limit < len(lines):
            lines = lines[:limit] + [f"... ({len(lines) - limit} more lines)"]
        return "\n".join(lines)[:50000]
    except Exception as e:
        return f"Error: {e}"


def run_write(path: str, content: str) -> str:
    try:
        fp = safe_path(path)
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(content)
        return f"Wrote {len(content)} bytes to {path}"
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


# -- The dispatch map: {tool_name: handler} --
TOOL_HANDLERS = {
    "bash":       lambda **kw: run_bash(kw["command"]),
    "read_file":  lambda **kw: run_read(kw["path"], kw.get("limit")),
    "write_file": lambda **kw: run_write(kw["path"], kw["content"]),
    "edit_file":  lambda **kw: run_edit(kw["path"], kw["old_text"], kw["new_text"]),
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
    ]


def chat_completions_create(messages: list) -> dict:
    auth_header = os.getenv("OPENAI_AUTH_HEADER", "Authorization")
    headers = {auth_header: f"Bearer {API_KEY}", "Content-Type": "application/json"}

    print(headers)
    
    payload = {
        "model": MODEL,
        "messages": messages,
        "tools": openai_tools(),
        "tool_choice": "auto",
        "temperature": 0,
    }
   ##print("payload",payload)
      

    with httpx.Client(timeout=120) as c:
        r = c.post(BASE_URL, headers=headers, json=payload)
    r.raise_for_status()
    return r.json()


def agent_loop(messages: list):
    while True:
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
                output = handler(**block.input) if handler else f"Unknown tool: {block.name}"
                print(f"> {block.name}: {output[:200]}")
                results.append({"type": "tool_result", "tool_use_id": block.id, "content": output})
        messages.append({"role": "user", "content": results})


def agent_loop_openai(messages: list):
    while True:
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
            print(f"> {name}: {str(output)[:200]}")
            messages.append({"role": "tool", "tool_call_id": tc["id"], "content": output})


if __name__ == "__main__":
    history = []
    if OPENAI_COMPAT:
        history.append({"role": "system", "content": SYSTEM})
    while True:
        try:
            query = input("\033[36ms02 >> \033[0m")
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

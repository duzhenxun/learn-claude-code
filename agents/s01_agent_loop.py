#!/usr/bin/env python3
"""
s01_agent_loop.py - The Agent Loop
核心概念

- s01 是整个课程的“最小 Agent 内核”：一条 while 循环 + 一个工具（bash）。
- 流程：调用模型 → 若产生 tool_use → 执行工具 → 把结果作为用户消息回灌 → 继续；直到模型不再调用工具即结束。
工作机制

- 模型与工具绑定：只暴露一个工具 bash（执行 shell 命令），就能完成最小闭环。
- tool_result 回灌：每次工具输出不直接展示给终端，而是作为下一轮的 user 消息提供给模型，驱动后续思考与行动。
- 兼容两类后端：
  - 原生 Anthropic：未设置 ANTHROPIC_BASE_URL 时直接走 client.messages.create。
  - OpenAI 兼容网关：当 Base URL 含 /chat/completions 时走兼容分支（function calling），请求头可通过 OPENAI_AUTH_HEADER 覆盖（默认 Authorization）。
关键代码

- 工具定义（bash）： s01_agent_loop.py:L47-L55
- OpenAI 兼容判断与变量： s01_agent_loop.py:L39-L44
- OpenAI 兼容请求实现： s01_agent_loop.py:L86-L101
- 核心循环（Anthropic 路径）： s01_agent_loop.py:L100-L126
运行方法

- 安装依赖（若未装）：
  
  ```
  cd /Users/dds/data/git/learn-claude-code
  python -m pip install -r requirements.txt
  ```
- 启动：
  
  ```
  python agents/s01_agent_loop.py
  ```
- 交互示例（在 s01 >> 输入）：
  
  - Create a file called hello.py that prints "Hello, World!"
  - List all Python files in this directory
  - What is the current git branch?
环境变量配置

- 原生 Anthropic：
  - 需 ANTHROPIC_API_KEY、MODEL_ID（如 claude-sonnet-4-6）
  - 不设置 ANTHROPIC_BASE_URL
- OpenAI 兼容网关（如 Cloudflare）：
  - ANTHROPIC_BASE_URL=".../compat/chat/completions"（路径需含 /chat/completions）
  - OPENAI_API_KEY="<你的令牌>"
  - MODEL_ID（如 deepseek/deepseek-chat）
  - 可选 OPENAI_AUTH_HEADER（Cloudflare 建议设为 cf-aig-authorization）
The entire secret of an AI coding agent in one pattern:

    while stop_reason == "tool_use":
        response = LLM(messages, tools)
        execute tools
        append results

    +----------+      +-------+      +---------+
    |   User   | ---> |  LLM  | ---> |  Tool   |
    |  prompt  |      |       |      | execute |
    +----------+      +---+---+      +----+----+
                          ^               |
                          |   tool_result |
                          +---------------+
                          (loop continues)

This is the core loop: feed tool results back to the model
until the model decides to stop. Production agents layer
policy, hooks, and lifecycle controls on top.
"""

import os
import subprocess
import json
import httpx

MODEL = os.getenv("MODEL_ID")
BASE_URL = os.getenv("OPENAI_BASE_URL")
API_KEY = os.getenv("OPENAI_API_KEY")
AUTH_HEADER_NAME = os.getenv("OPENAI_AUTH_HEADER")

SYSTEM = f"You are a coding agent at {os.getcwd()}. Use bash to solve tasks. Act, don't explain."

TOOLS = [{
    "name": "bash",
    "description": "Run a shell command.",
    "input_schema": {
        "type": "object",
        "properties": {"command": {"type": "string"}},
        "required": ["command"],
    },
}]


def run_bash(command: str) -> str:
    dangerous = ["rm -rf /", "sudo", "shutdown", "reboot", "> /dev/"]
    if any(d in command for d in dangerous):
        return "Error: Dangerous command blocked"
    try:
        r = subprocess.run(command, shell=True, cwd=os.getcwd(),
                           capture_output=True, text=True, timeout=120)
        out = (r.stdout + r.stderr).strip()
        return out[:50000] if out else "(no output)"
    except subprocess.TimeoutExpired:
        return "Error: Timeout (120s)"


def openai_tools():
    return [{
        "type": "function",
        "function": {
            "name": "bash",
            "description": "Run a shell command.",
            "parameters": {
                "type": "object",
                "properties": {"command": {"type": "string"}},
                "required": ["command"],
            },
        },
    }]


def chat_completions_create(messages: list, *, model: str, base_url: str, api_key: str, auth_header_name: str) -> dict:
    headers = {auth_header_name: f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {
        "model": model,
        "messages": messages,
        "tools": openai_tools(),
        "tool_choice": "auto",
        "temperature": 0,
    }
    with httpx.Client(timeout=120) as c:
        r = c.post(base_url, headers=headers, json=payload)
    r.raise_for_status()
    return r.json()


def agent_loop(messages: list):
    while True:
        data = chat_completions_create(
            messages,
            model=MODEL,
            base_url=BASE_URL,
            api_key=API_KEY,
            auth_header_name=AUTH_HEADER_NAME or "Authorization",
        )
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
                command = args.get("command", "")
                print(f"\033[33m$ {command}\033[0m")
                output = run_bash(command)
                print(output[:200])
            else:
                output = f"Unknown tool: {name}"
            messages.append({
                "role": "tool",
                "tool_call_id": tc["id"],
                "content": output,
            })


if __name__ == "__main__":
    history = []
    history.append({"role": "system", "content": SYSTEM})
    while True:
        try:
            query = input("\033[36ms01 >> \033[0m")
        except (EOFError, KeyboardInterrupt):
            break
        if query.strip().lower() in ("q", "exit", ""):
            break
        history.append({"role": "user", "content": query})
        try:
            agent_loop(history)
        except Exception as e:
            print(f"Error: {e}")
        print()

#!/usr/bin/env python3
"""
s06_context_compact.py - Compact
核心目标

- 在上下文窗口有限的前提下，让代理“无限工作”。s06 引入三层压缩管道：微缩、自动、手动。
三层压缩

- 第一层 micro_compact（每轮静默执行）
  
  - 在每次调用模型前，扫描历史，把“最近 3 次之外的工具结果”内容替换成简短占位符，形如 “[Previous: used {tool_name}]”。
  - 作用：显著缩短消息体积，同时保留“当时用了什么工具”的轨迹线索，便于模型回忆语义脉络。
  - 参考实现： s06_context_compact.py:L1-L54 、文档中的伪码示例说明逻辑。
- 第二层 auto_compact（阈值触发）
  
  - 使用 estimate_tokens(messages) 估算上下文 token；超过 THRESHOLD（示例为 50000）时触发。
  - 将完整对话写入 .transcripts/ 目录保存，再请求模型对“到目前为止的对话”生成概要摘要；随后用该摘要替换整段历史，只保留两条消息：[Compressed] 摘要 和 Assistant 的确认。
  - 作用：在上下文接近极限时做一次“章节总结+重置”，既保留关键信息，又把上下文彻底压缩。
  - 关键代码与流程： s06_context_compact.py:L170-L228 ，文档详述保存与替换逻辑： docs/en/s06-context-compact.md 。
- 第三层 manual compact（工具触发）
  
  - 新增 compact 工具，模型可在合适时机显式调用它；父循环检测到该工具被调用后，立即执行与自动压缩相同的摘要与替换。
  - 作用：把压缩作为能力暴露给模型，让模型在任务阶段切换、上下文噪声变多时主动“打包归档、轻装上阵”。
循环整合

- 主循环将三层串联：
  - 开始前 micro_compact；
  - 阈值超限时 auto_compact；
  - 执行工具后若检测到 compact 调用，进行 manual compact。
- 参考位置： agent_loop ；文档里的流程图展示每步触发条件与数据流。
工具集合

- 仍包含基础四件套（bash/read_file/write_file/edit_file），新增 compact 工具用于手动压缩：
  - 工具定义与分发表： s06_context_compact.py:L170-L189 。
设计动机

- 遗忘是特性：不丢弃信息，而是把“细节历史”转存硬盘（.transcripts/），在活动上下文中只保留可继续工作的“摘要态”。
- 分层好处：
  - micro：细粒度、随手清理，常驻。
  - auto：接近上限时的安全阀。
  - manual：把控制权交给模型，在阶段边界主动精简。
- 文档详解与示例： docs/zh/s06-context-compact.md 、 docs/en/s06-context-compact.md 。
尝试方式

- 运行：
  
  ```
  cd /Users/dds/data/git/learn-claude-code
  python agents/s06_context_compact.py
  ```
- 示例互动：
  
  - 连续读取多个大文件（观察 micro-compact 将早期工具输出替换为占位符）。
  - 一直读到阈值触发（打印 [auto_compact triggered]，随后对话被摘要为压缩版）。
  - 直接让模型调用 compact 工具（触发手动压缩）。
实践建议

- 阈值与保留数量：
  - 根据具体模型/上下文窗口调整 THRESHOLD。
  - KEEP_RECENT 控制保留多少次“最新工具结果”细节，一般 3~5 足以保持连续性。
- 摘要提示语可定制：强调“保留未完成任务、关键约束、已完成决策”，提升压缩后的可用性。
- 转录持久化策略：可按会话/任务 ID 分目录，便于后期调试与审计。

Three-layer compression pipeline so the agent can work forever:

    Every turn:
    +------------------+
    | Tool call result |
    +------------------+
            |
            v
    [Layer 1: micro_compact]        (silent, every turn)
      Replace tool_result content older than last 3
      with "[Previous: used {tool_name}]"
            |
            v
    [Check: tokens > 50000?]
       |               |
       no              yes
       |               |
       v               v
    continue    [Layer 2: auto_compact]
                  Save full transcript to .transcripts/
                  Ask LLM to summarize conversation.
                  Replace all messages with [summary].
                        |
                        v
                [Layer 3: compact tool]
                  Model calls compact -> immediate summarization.
                  Same as auto, triggered manually.

Key insight: "The agent can forget strategically and keep working forever."
"""

import json
import os
import subprocess
import time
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

SYSTEM = f"You are a coding agent at {WORKDIR}. Use tools to solve tasks."

THRESHOLD = 50000
TRANSCRIPT_DIR = WORKDIR / ".transcripts"
KEEP_RECENT = 3


def estimate_tokens(messages: list) -> int:
    """Rough token count: ~4 chars per token."""
    return len(str(messages)) // 4


# -- Layer 1: micro_compact - replace old tool results with placeholders --
def micro_compact(messages: list) -> list:
    # Collect (msg_index, part_index, tool_result_dict) for all tool_result entries
    tool_results = []
    for msg_idx, msg in enumerate(messages):
        if msg["role"] == "user" and isinstance(msg.get("content"), list):
            for part_idx, part in enumerate(msg["content"]):
                if isinstance(part, dict) and part.get("type") == "tool_result":
                    tool_results.append((msg_idx, part_idx, part))
    if len(tool_results) <= KEEP_RECENT:
        return messages
    # Find tool_name for each result by matching tool_use_id in prior assistant messages
    tool_name_map = {}
    for msg in messages:
        if msg["role"] == "assistant":
            content = msg.get("content", [])
            if isinstance(content, list):
                for block in content:
                    if hasattr(block, "type") and block.type == "tool_use":
                        tool_name_map[block.id] = block.name
    # Clear old results (keep last KEEP_RECENT)
    to_clear = tool_results[:-KEEP_RECENT]
    for _, _, result in to_clear:
        if isinstance(result.get("content"), str) and len(result["content"]) > 100:
            tool_id = result.get("tool_use_id", "")
            tool_name = tool_name_map.get(tool_id, "unknown")
            result["content"] = f"[Previous: used {tool_name}]"
    return messages


# -- Layer 2: auto_compact - save transcript, summarize, replace messages --
def auto_compact(messages: list) -> list:
    # Save full transcript to disk
    TRANSCRIPT_DIR.mkdir(exist_ok=True)
    transcript_path = TRANSCRIPT_DIR / f"transcript_{int(time.time())}.jsonl"
    with open(transcript_path, "w") as f:
        for msg in messages:
            f.write(json.dumps(msg, default=str) + "\n")
    print(f"[transcript saved: {transcript_path}]")
    # Ask LLM to summarize
    conversation_text = json.dumps(messages, default=str)[:80000]
    response = client.messages.create(
        model=MODEL,
        messages=[{"role": "user", "content":
            "Summarize this conversation for continuity. Include: "
            "1) What was accomplished, 2) Current state, 3) Key decisions made. "
            "Be concise but preserve critical details.\n\n" + conversation_text}],
        max_tokens=2000,
    )
    summary = response.content[0].text
    # Replace all messages with compressed summary
    return [
        {"role": "user", "content": f"[Conversation compressed. Transcript: {transcript_path}]\n\n{summary}"},
        {"role": "assistant", "content": "Understood. I have the context from the summary. Continuing."},
    ]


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
    "compact":    lambda **kw: "Manual compression requested.",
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
    {"name": "compact", "description": "Trigger manual conversation compression.",
     "input_schema": {"type": "object", "properties": {"focus": {"type": "string", "description": "What to preserve in the summary"}}}},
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
            micro_compact(messages)
            if estimate_tokens(messages) > THRESHOLD:
                print("[auto_compact triggered]")
                messages[:] = auto_compact(messages)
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
            manual_compact = False
            for tc in tool_calls:
                name = tc["function"]["name"]
                args = json.loads(tc["function"].get("arguments", "{}"))
                if name == "compact":
                    manual_compact = True
                    output = "Compressing..."
                else:
                    handler = TOOL_HANDLERS.get(name)
                    try:
                        output = handler(**args) if handler else f"Unknown tool: {name}"
                    except Exception as e:
                        output = f"Error: {e}"
                print(f"> {name}: {str(output)[:200]}")
                messages.append({"role": "tool", "tool_call_id": tc["id"], "content": str(output)})
            if manual_compact:
                print("[manual compact]")
                messages[:] = auto_compact(messages)
    else:
        while True:
            micro_compact(messages)
            if estimate_tokens(messages) > THRESHOLD:
                print("[auto_compact triggered]")
                messages[:] = auto_compact(messages)
            response = client.messages.create(
                model=MODEL, system=SYSTEM, messages=messages,
                tools=TOOLS, max_tokens=8000,
            )
            messages.append({"role": "assistant", "content": response.content})
            if response.stop_reason != "tool_use":
                return
            results = []
            manual_compact = False
            for block in response.content:
                if block.type == "tool_use":
                    if block.name == "compact":
                        manual_compact = True
                        output = "Compressing..."
                    else:
                        handler = TOOL_HANDLERS.get(block.name)
                        try:
                            output = handler(**block.input) if handler else f"Unknown tool: {block.name}"
                        except Exception as e:
                            output = f"Error: {e}"
                    print(f"> {block.name}: {str(output)[:200]}")
                    results.append({"type": "tool_result", "tool_use_id": block.id, "content": str(output)})
            messages.append({"role": "user", "content": results})
            if manual_compact:
                print("[manual compact]")
                messages[:] = auto_compact(messages)


if __name__ == "__main__":
    history = []
    while True:
        try:
            query = input("\033[36ms06 >> \033[0m")
        except (EOFError, KeyboardInterrupt):
            break
        if query.strip().lower() in ("q", "exit", ""):
            break
        history.append({"role": "user", "content": query})
        agent_loop(history)
        print()

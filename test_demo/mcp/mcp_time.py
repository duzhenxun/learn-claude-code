#!/usr/bin/env python3
"""
MCP时间服务器 - 单文件版本
用法: python mcp_time.py --stdio
"""

import json
import sys
import datetime
import time

def get_current_time():
    """获取当前时间"""
    now = datetime.datetime.now()
    return {
        "timestamp": time.time(),
        "iso": now.isoformat(),
        "date": now.strftime("%Y-%m-%d"),
        "time": now.strftime("%H:%M:%S"),
        "weekday": now.strftime("%A"),
        "datetime": now.strftime("%Y-%m-%d %H:%M:%S")
    }

def get_formatted_time(format_str="%Y-%m-%d %H:%M:%S"):
    """获取格式化时间"""
    now = datetime.datetime.now()
    return {
        "formatted": now.strftime(format_str),
        "format": format_str,
        "timestamp": time.time()
    }

def handle_request(data):
    """处理请求"""
    try:
        method = data.get("method")
        params = data.get("params", {})
        req_id = data.get("id")
        
        if method == "time":
            result = get_current_time()
        elif method == "format":
            fmt = params.get("format", "%Y-%m-%d %H:%M:%S")
            result = get_formatted_time(fmt)
        elif method == "ping":
            result = {"status": "ok", "timestamp": time.time()}
        else:
            return {
                "jsonrpc": "2.0",
                "error": {"code": -32601, "message": f"未知方法: {method}"},
                "id": req_id
            }
        
        return {
            "jsonrpc": "2.0",
            "result": result,
            "id": req_id
        }
        
    except Exception as e:
        return {
            "jsonrpc": "2.0",
            "error": {"code": -32603, "message": str(e)},
            "id": data.get("id")
        }

def main():
    """主函数"""
    if len(sys.argv) > 1 and sys.argv[1] == "--stdio":
        # stdio模式 - 用于MCP
        while True:
            try:
                line = sys.stdin.readline()
                if not line:
                    break
                
                request = json.loads(line.strip())
                response = handle_request(request)
                print(json.dumps(response))
                sys.stdout.flush()
                
            except (json.JSONDecodeError, KeyboardInterrupt):
                break
    else:
        # 命令行模式
        print("MCP时间服务器")
        print("=============")
        print(f"当前时间: {get_current_time()['datetime']}")
        print(f"时间戳: {time.time()}")
        print()
        print("使用方法:")
        print("  作为MCP服务器: python mcp_time.py --stdio")
        print("  直接查看时间: python mcp_time.py")

if __name__ == "__main__":
    main()
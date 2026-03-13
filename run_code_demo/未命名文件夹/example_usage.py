#!/usr/bin/env python3
"""
MCP时间服务器使用示例
"""

import subprocess
import json
import time

def test_mcp_server():
    """测试MCP服务器"""
    
    # 启动服务器
    server = subprocess.Popen(
        ["python", "mcp_time.py", "--stdio"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1
    )
    
    print("MCP时间服务器使用示例")
    print("=" * 50)
    
    try:
        # 测试1: ping
        print("1. 测试服务器连接:")
        ping_request = {
            "jsonrpc": "2.0",
            "method": "ping",
            "id": 1
        }
        server.stdin.write(json.dumps(ping_request) + "\n")
        server.stdin.flush()
        response = json.loads(server.stdout.readline().strip())
        print(f"响应: {response['result']['status']}")
        print()
        
        # 测试2: 获取当前时间
        print("2. 获取当前时间:")
        time_request = {
            "jsonrpc": "2.0",
            "method": "time",
            "id": 2
        }
        server.stdin.write(json.dumps(time_request) + "\n")
        server.stdin.flush()
        response = json.loads(server.stdout.readline().strip())
        result = response["result"]
        print(f"ISO格式: {result['iso']}")
        print(f"日期时间: {result['datetime']}")
        print(f"日期: {result['date']}")
        print(f"时间: {result['time']}")
        print(f"星期: {result['weekday']}")
        print()
        
        # 测试3: 获取格式化时间
        print("3. 获取自定义格式时间:")
        format_request = {
            "jsonrpc": "2.0",
            "method": "format",
            "params": {"format": "现在是 %Y年%m月%d日，星期%A，%H:%M:%S"},
            "id": 3
        }
        server.stdin.write(json.dumps(format_request) + "\n")
        server.stdin.flush()
        response = json.loads(server.stdout.readline().strip())
        print(f"格式化结果: {response['result']['formatted']}")
        print()
        
        # 测试4: 批量请求
        print("4. 批量请求测试:")
        requests = [
            {"jsonrpc": "2.0", "method": "ping", "id": 4},
            {"jsonrpc": "2.0", "method": "time", "id": 5},
            {"jsonrpc": "2.0", "method": "format", "params": {"format": "%c"}, "id": 6}
        ]
        
        for req in requests:
            server.stdin.write(json.dumps(req) + "\n")
            server.stdin.flush()
            response = json.loads(server.stdout.readline().strip())
            print(f"请求 {req['id']} ({req['method']}): {response['result']}")
        
    finally:
        # 清理
        server.terminate()
        server.wait()
        print("\n测试完成!")

def quick_test():
    """快速测试"""
    print("快速测试 - 直接调用函数")
    print("=" * 50)
    
    # 模拟服务器函数
    from mcp_time import get_current_time, get_formatted_time
    
    print("1. 当前时间:")
    time_info = get_current_time()
    for key, value in time_info.items():
        print(f"  {key}: {value}")
    
    print("\n2. 格式化时间:")
    formats = [
        "%Y-%m-%d %H:%M:%S",
        "%A, %B %d, %Y",
        "%I:%M %p",
        "%Y年%m月%d日 %H时%M分%S秒"
    ]
    
    for fmt in formats:
        result = get_formatted_time(fmt)
        print(f"  {fmt}: {result['formatted']}")

if __name__ == "__main__":
    print("选择测试模式:")
    print("1. MCP服务器测试")
    print("2. 快速函数测试")
    choice = input("请输入选择 (1或2): ").strip()
    
    if choice == "1":
        test_mcp_server()
    else:
        quick_test()
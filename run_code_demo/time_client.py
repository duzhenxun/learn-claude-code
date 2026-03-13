#!/usr/bin/env python3
"""
MCP时间客户端 - 用于测试时间服务器
"""

import json
import subprocess
import sys
from typing import Dict, Any

class TimeClient:
    """MCP时间客户端"""
    
    def __init__(self, server_path="python simple_time_server.py --stdio"):
        self.server_path = server_path
        self.process = None
    
    def start_server(self):
        """启动服务器进程"""
        self.process = subprocess.Popen(
            self.server_path,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            shell=True,
            bufsize=1
        )
        print(f"已启动服务器进程 (PID: {self.process.pid})")
    
    def stop_server(self):
        """停止服务器进程"""
        if self.process:
            self.process.terminate()
            self.process.wait()
            print("服务器已停止")
    
    def send_request(self, request: Dict[str, Any]) -> Dict[str, Any]:
        """发送请求到服务器"""
        if not self.process:
            self.start_server()
        
        # 发送请求
        request_json = json.dumps(request) + "\n"
        self.process.stdin.write(request_json)
        self.process.stdin.flush()
        
        # 读取响应
        response_line = self.process.stdout.readline()
        return json.loads(response_line.strip())
    
    def get_current_time(self):
        """获取当前时间"""
        request = {
            "jsonrpc": "2.0",
            "method": "get_current_time",
            "id": 1
        }
        return self.send_request(request)
    
    def get_formatted_time(self, format_str=None):
        """获取格式化时间"""
        params = {}
        if format_str:
            params["format"] = format_str
        
        request = {
            "jsonrpc": "2.0",
            "method": "get_formatted_time",
            "params": params,
            "id": 2
        }
        return self.send_request(request)
    
    def ping(self):
        """ping测试"""
        request = {
            "jsonrpc": "2.0",
            "method": "ping",
            "id": 3
        }
        return self.send_request(request)

def main():
    """主函数"""
    client = TimeClient()
    
    try:
        print("MCP时间客户端 - 测试模式")
        print("=" * 50)
        
        # 测试ping
        print("1. 测试ping:")
        response = client.ping()
        print(json.dumps(response, indent=2, ensure_ascii=False))
        print()
        
        # 测试获取当前时间
        print("2. 获取当前时间:")
        response = client.get_current_time()
        result = response.get("result", {})
        print(f"ISO格式: {result.get('iso_format')}")
        print(f"日期: {result.get('date')}")
        print(f"时间: {result.get('time')}")
        print(f"星期: {result.get('weekday')}")
        print()
        
        # 测试格式化时间
        print("3. 获取格式化时间 (默认格式):")
        response = client.get_formatted_time()
        result = response.get("result", {})
        print(f"格式化时间: {result.get('formatted_time')}")
        print()
        
        # 测试自定义格式
        print("4. 获取格式化时间 (自定义格式):")
        response = client.get_formatted_time("%Y年%m月%d日 %H时%M分%S秒")
        result = response.get("result", {})
        print(f"格式化时间: {result.get('formatted_time')}")
        print(f"使用的格式: {result.get('format_used')}")
        
    except Exception as e:
        print(f"错误: {e}")
    finally:
        client.stop_server()

if __name__ == "__main__":
    main()
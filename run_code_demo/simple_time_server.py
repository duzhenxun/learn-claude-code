#!/usr/bin/env python3
"""
简单的MCP时间服务器 - 提供当前时间查询功能
"""

import json
import sys
import datetime
import time
from typing import Dict, Any

class SimpleTimeServer:
    """简单的MCP时间服务器"""
    
    def __init__(self):
        self.methods = {
            "get_current_time": self.get_current_time,
            "get_formatted_time": self.get_formatted_time,
            "ping": self.ping,
        }
    
    def get_current_time(self, params: Dict[str, Any] = None) -> Dict[str, Any]:
        """获取当前时间"""
        current_time = datetime.datetime.now()
        return {
            "timestamp": time.time(),
            "iso_format": current_time.isoformat(),
            "year": current_time.year,
            "month": current_time.month,
            "day": current_time.day,
            "hour": current_time.hour,
            "minute": current_time.minute,
            "second": current_time.second,
            "weekday": current_time.strftime("%A"),
            "date": current_time.strftime("%Y-%m-%d"),
            "time": current_time.strftime("%H:%M:%S"),
        }
    
    def get_formatted_time(self, params: Dict[str, Any] = None) -> Dict[str, Any]:
        """获取格式化时间"""
        if params and "format" in params:
            format_str = params["format"]
        else:
            format_str = "%Y-%m-%d %H:%M:%S"
        
        current_time = datetime.datetime.now()
        formatted = current_time.strftime(format_str)
        
        return {
            "formatted_time": formatted,
            "format_used": format_str,
            "timestamp": time.time(),
        }
    
    def ping(self, params: Dict[str, Any] = None) -> Dict[str, Any]:
        """ping测试"""
        return {
            "status": "ok",
            "message": "Time server is running",
            "timestamp": time.time(),
        }
    
    def handle_request(self, request: Dict[str, Any]) -> Dict[str, Any]:
        """处理JSON-RPC请求"""
        try:
            method = request.get("method")
            params = request.get("params", {})
            request_id = request.get("id")
            
            if method not in self.methods:
                return {
                    "jsonrpc": "2.0",
                    "error": {
                        "code": -32601,
                        "message": f"Method not found: {method}"
                    },
                    "id": request_id
                }
            
            result = self.methods[method](params)
            
            return {
                "jsonrpc": "2.0",
                "result": result,
                "id": request_id
            }
            
        except Exception as e:
            return {
                "jsonrpc": "2.0",
                "error": {
                    "code": -32603,
                    "message": f"Internal error: {str(e)}"
                },
                "id": request.get("id")
            }
    
    def run_stdio(self):
        """运行标准输入输出模式"""
        print("MCP时间服务器已启动 (stdio模式)", file=sys.stderr)
        
        while True:
            try:
                line = sys.stdin.readline()
                if not line:
                    break
                
                request = json.loads(line.strip())
                response = self.handle_request(request)
                print(json.dumps(response))
                sys.stdout.flush()
                
            except json.JSONDecodeError:
                error_response = {
                    "jsonrpc": "2.0",
                    "error": {
                        "code": -32700,
                        "message": "Parse error"
                    },
                    "id": None
                }
                print(json.dumps(error_response))
                sys.stdout.flush()
            except KeyboardInterrupt:
                break
            except Exception as e:
                print(f"错误: {e}", file=sys.stderr)

def test_server():
    """测试服务器"""
    server = SimpleTimeServer()
    
    # 测试ping
    print("测试ping:")
    ping_request = {
        "jsonrpc": "2.0",
        "method": "ping",
        "id": 1
    }
    response = server.handle_request(ping_request)
    print(json.dumps(response, indent=2))
    print()
    
    # 测试获取当前时间
    print("测试获取当前时间:")
    time_request = {
        "jsonrpc": "2.0",
        "method": "get_current_time",
        "id": 2
    }
    response = server.handle_request(time_request)
    print(json.dumps(response, indent=2))
    print()
    
    # 测试格式化时间
    print("测试格式化时间:")
    format_request = {
        "jsonrpc": "2.0",
        "method": "get_formatted_time",
        "params": {"format": "%Y年%m月%d日 %H时%M分%S秒"},
        "id": 3
    }
    response = server.handle_request(format_request)
    print(json.dumps(response, indent=2))

def main():
    """主函数"""
    if len(sys.argv) > 1:
        if sys.argv[1] == "--test":
            test_server()
        elif sys.argv[1] == "--stdio":
            server = SimpleTimeServer()
            server.run_stdio()
        elif sys.argv[1] == "--help":
            print("用法:")
            print("  python simple_time_server.py --test    # 测试模式")
            print("  python simple_time_server.py --stdio   # stdio模式 (用于MCP)")
            print("  python simple_time_server.py           # 交互模式")
    else:
        # 交互模式
        server = SimpleTimeServer()
        print("MCP时间服务器 - 交互模式")
        print("输入 'exit' 退出，'test' 测试，'help' 帮助")
        print()
        
        while True:
            try:
                cmd = input("> ").strip().lower()
                if cmd == "exit":
                    break
                elif cmd == "test":
                    test_server()
                elif cmd == "help":
                    print("可用命令:")
                    print("  time - 显示当前时间")
                    print("  formatted - 显示格式化时间")
                    print("  test - 运行测试")
                    print("  exit - 退出")
                elif cmd == "time":
                    result = server.get_current_time()
                    print(f"当前时间: {result['iso_format']}")
                    print(f"日期: {result['date']}")
                    print(f"时间: {result['time']}")
                    print(f"星期: {result['weekday']}")
                elif cmd == "formatted":
                    format_str = input("输入格式 (默认: %Y-%m-%d %H:%M:%S): ").strip()
                    params = {"format": format_str} if format_str else {}
                    result = server.get_formatted_time(params)
                    print(f"格式化时间: {result['formatted_time']}")
                else:
                    print("未知命令，输入 'help' 查看帮助")
                    
            except KeyboardInterrupt:
                print("\n再见!")
                break
            except Exception as e:
                print(f"错误: {e}")

if __name__ == "__main__":
    main()
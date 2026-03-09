#!/usr/bin/env python3
"""
MCP时间服务器 - 提供当前时间查询功能
"""

import json
import sys
import datetime
import time
from typing import Dict, Any, List, Optional

class TimeServer:
    """MCP时间服务器"""
    
    def __init__(self):
        self.methods = {
            "get_current_time": self.get_current_time,
            "get_formatted_time": self.get_formatted_time,
            "get_time_in_timezone": self.get_time_in_timezone,
            "list_timezones": self.list_timezones,
        }
    
    def get_current_time(self, params: Dict[str, Any] = None) -> Dict[str, Any]:
        """获取当前时间"""
        current_time = datetime.datetime.now()
        return {
            "timestamp": current_time.timestamp(),
            "iso_format": current_time.isoformat(),
            "year": current_time.year,
            "month": current_time.month,
            "day": current_time.day,
            "hour": current_time.hour,
            "minute": current_time.minute,
            "second": current_time.second,
            "microsecond": current_time.microsecond,
            "weekday": current_time.strftime("%A"),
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
            "timestamp": current_time.timestamp(),
        }
    
    def get_time_in_timezone(self, params: Dict[str, Any] = None) -> Dict[str, Any]:
        """获取指定时区的时间"""
        import pytz
        
        if not params or "timezone" not in params:
            return {
                "error": "Missing timezone parameter",
                "available_timezones": list(pytz.all_timezones[:10]),  # 只显示前10个
            }
        
        timezone_str = params["timezone"]
        try:
            tz = pytz.timezone(timezone_str)
            current_time = datetime.datetime.now(tz)
            
            return {
                "timezone": timezone_str,
                "local_time": current_time.strftime("%Y-%m-%d %H:%M:%S"),
                "utc_offset": current_time.utcoffset().total_seconds() / 3600,
                "is_dst": current_time.dst() != datetime.timedelta(0),
            }
        except pytz.exceptions.UnknownTimeZoneError:
            return {
                "error": f"Unknown timezone: {timezone_str}",
                "available_timezones": list(pytz.all_timezones[:10]),
            }
    
    def list_timezones(self, params: Dict[str, Any] = None) -> Dict[str, Any]:
        """列出可用时区"""
        import pytz
        
        limit = params.get("limit", 20) if params else 20
        filter_str = params.get("filter", "") if params else ""
        
        all_tz = pytz.all_timezones
        
        if filter_str:
            filtered = [tz for tz in all_tz if filter_str.lower() in tz.lower()]
        else:
            filtered = all_tz
        
        return {
            "timezones": filtered[:limit],
            "total_count": len(filtered),
            "showing": min(limit, len(filtered)),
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

def main():
    """主函数"""
    server = TimeServer()
    
    # 检查是否以stdio模式运行
    if len(sys.argv) > 1 and sys.argv[1] == "--stdio":
        server.run_stdio()
    else:
        # 交互模式
        print("MCP时间服务器 - 交互模式")
        print("输入 'exit' 退出")
        print()
        
        while True:
            try:
                cmd = input("> ").strip()
                if cmd.lower() == "exit":
                    break
                
                # 解析简单命令
                if cmd == "time":
                    result = server.get_current_time()
                    print(f"当前时间: {result['iso_format']}")
                elif cmd == "help":
                    print("可用命令:")
                    print("  time - 显示当前时间")
                    print("  formatted - 显示格式化时间")
                    print("  timezones - 列出时区")
                    print("  exit - 退出")
                elif cmd == "formatted":
                    result = server.get_formatted_time()
                    print(f"格式化时间: {result['formatted_time']}")
                elif cmd == "timezones":
                    result = server.list_timezones({"limit": 10})
                    print("常用时区:")
                    for tz in result["timezones"]:
                        print(f"  - {tz}")
                else:
                    print("未知命令，输入 'help' 查看帮助")
                    
            except KeyboardInterrupt:
                print("\n再见!")
                break
            except Exception as e:
                print(f"错误: {e}")

if __name__ == "__main__":
    main()
# MCP时间服务器

一个简单的Model Context Protocol (MCP)服务器，用于查询当前时间。

## 功能特性

- 获取当前时间（ISO格式、时间戳、分解的日期时间组件）
- 获取自定义格式的时间
- 支持JSON-RPC 2.0协议
- 支持stdio传输模式
- 简单的ping测试接口

## 安装和运行

### 1. 直接运行（交互模式）

```bash
python simple_time_server.py
```

### 2. 测试模式

```bash
python simple_time_server.py --test
```

### 3. stdio模式（用于MCP客户端）

```bash
python simple_time_server.py --stdio
```

### 4. 使用客户端测试

```bash
python time_client.py
```

## API接口

### get_current_time
获取当前时间信息

**请求示例：**
```json
{
  "jsonrpc": "2.0",
  "method": "get_current_time",
  "id": 1
}
```

**响应示例：**
```json
{
  "jsonrpc": "2.0",
  "result": {
    "timestamp": 1678886400.123456,
    "iso_format": "2023-03-15T14:40:00.123456",
    "year": 2023,
    "month": 3,
    "day": 15,
    "hour": 14,
    "minute": 40,
    "second": 0,
    "weekday": "Wednesday",
    "date": "2023-03-15",
    "time": "14:40:00"
  },
  "id": 1
}
```

### get_formatted_time
获取格式化时间

**参数：**
- `format` (可选): 时间格式字符串，默认为"%Y-%m-%d %H:%M:%S"

**请求示例：**
```json
{
  "jsonrpc": "2.0",
  "method": "get_formatted_time",
  "params": {
    "format": "%Y年%m月%d日 %H时%M分%S秒"
  },
  "id": 2
}
```

**响应示例：**
```json
{
  "jsonrpc": "2.0",
  "result": {
    "formatted_time": "2023年03月15日 14时40分00秒",
    "format_used": "%Y年%m月%d日 %H时%M分%S秒",
    "timestamp": 1678886400.123456
  },
  "id": 2
}
```

### ping
服务器健康检查

**请求示例：**
```json
{
  "jsonrpc": "2.0",
  "method": "ping",
  "id": 3
}
```

**响应示例：**
```json
{
  "jsonrpc": "2.0",
  "result": {
    "status": "ok",
    "message": "Time server is running",
    "timestamp": 1678886400.123456
  },
  "id": 3
}
```

## 与Claude Desktop集成

要将此MCP服务器与Claude Desktop集成，需要在Claude Desktop的配置中添加服务器配置。

### macOS配置

编辑 `~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "time-server": {
      "command": "python",
      "args": ["/path/to/simple_time_server.py", "--stdio"]
    }
  }
}
```

### Windows配置

编辑 `%APPDATA%\Claude\claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "time-server": {
      "command": "python",
      "args": ["C:\\path\\to\\simple_time_server.py", "--stdio"]
    }
  }
}
```

## 时间格式说明

时间格式字符串使用Python的strftime格式：

- `%Y`: 四位数的年份（如：2023）
- `%m`: 两位数的月份（01-12）
- `%d`: 两位数的日期（01-31）
- `%H`: 24小时制的小时（00-23）
- `%M`: 分钟（00-59）
- `%S`: 秒（00-59）
- `%A`: 完整的星期名称（如：Monday）
- `%a`: 缩写的星期名称（如：Mon）
- `%B`: 完整的月份名称（如：January）
- `%b`: 缩写的月份名称（如：Jan）

## 文件说明

- `simple_time_server.py`: 主要的MCP时间服务器
- `time_client.py`: 测试客户端
- `time_server.py`: 更复杂的版本（包含时区支持，需要pytz库）
- `README.md`: 说明文档

## 依赖

- Python 3.6+
- 无外部依赖（基础版本）
- 可选：pytz（用于时区支持，在time_server.py中）

## 许可证

MIT
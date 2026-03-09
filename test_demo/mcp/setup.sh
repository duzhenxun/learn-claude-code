#!/bin/bash

# MCP时间服务器安装脚本

echo "MCP时间服务器安装脚本"
echo "====================="

# 检查Python版本
echo "检查Python版本..."
python3 --version
if [ $? -ne 0 ]; then
    echo "错误: 需要Python 3.6或更高版本"
    exit 1
fi

# 创建必要的目录
echo "创建目录..."
mkdir -p ~/.mcp/servers

# 复制文件
echo "复制文件..."
cp mcp_time.py ~/.mcp/servers/
chmod +x ~/.mcp/servers/mcp_time.py

# 创建配置文件
echo "创建配置文件..."
cat > ~/.mcp/config.json << EOF
{
  "servers": {
    "time-server": {
      "command": "python3",
      "args": ["~/.mcp/servers/mcp_time.py", "--stdio"],
      "env": {
        "PYTHONUNBUFFERED": "1"
      }
    }
  }
}
EOF

# 创建Claude Desktop配置文件示例
echo "创建Claude Desktop配置示例..."
cat > claude_desktop_example.json << EOF
{
  "mcpServers": {
    "time-server": {
      "command": "python3",
      "args": ["/绝对路径/到/mcp_time.py", "--stdio"]
    }
  }
}
EOF

echo ""
echo "安装完成!"
echo ""
echo "使用方法:"
echo "1. 直接运行: python3 mcp_time.py"
echo "2. MCP模式: python3 mcp_time.py --stdio"
echo ""
echo "Claude Desktop配置:"
echo "编辑 ~/Library/Application\\ Support/Claude/claude_desktop_config.json (macOS)"
echo "或 %APPDATA%\\Claude\\claude_desktop_config.json (Windows)"
echo ""
echo "添加以下配置:"
cat claude_desktop_example.json
echo ""
echo "测试命令:"
echo "  python3 example_usage.py"
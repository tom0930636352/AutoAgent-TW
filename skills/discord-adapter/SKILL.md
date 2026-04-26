# Discord Adapter Skill

## 基本資訊
| 欄位 | 值 |
|------|-----|
| **name** | `discord-adapter` |
| **version** | `1.0.0` |
| **description** | Discord 多渠道適配器，支援伺服器管理、頻道訊息、命令審批 |
| **author** | AutoAgent-TW Team |
| **created** | 2026-04-26 |

## 觸發關鍵字
```json
["discord", "DC", "Discord"]
```

## 功能清單

### 核心功能
- ✅ 發送文字訊息 (一般/嵌入訊息)
- ✅ 發送圖片/文件/語音
- ✅ 接收訊息並路由到 MessageRouter
- ✅ 伺服器/頻道管理
- ✅ 命令審批整合
- ✅ Role 權限控制

### 進階功能
- 🚧 Slash Commands (/command)
- 🚧 Button/Select Menu 互動
- 🚧 Voice Channel 整合
- 🚧 Thread 支援

## 設定檔

### 環境變數
```bash
export DISCORD_BOT_TOKEN="your_bot_token_here"
export DISCORD_ADMIN_UIDS="123456789012345678,876543210987654321"  # 可選
export DISCORD_GUILD_ID="your_server_id"  # 可選，限制特定伺服器
export DISCORD_INTENTS="all"  # all, minimal, privileged
```

### 設定檔 (`config.json`)
```json
{
  "bot_token": "${DISCORD_BOT_TOKEN}",
  "admin_uids": ["123456789012345678"],
  "guild_id": null,
  "allowed_channels": [],
  "blocked_channels": [],
  "intents": {
    "message_content": true,
    "members": true,
    "presences": false
  },
  "activity": {
    "type": "watching",
    "text": "AutoAgent-TW"
  }
}
```

## API 參考

### 發送訊息
```python
from src.harness.messages import MessageRouter, MessageChannel

router = MessageRouter()
result = router.send(
    content="Hello from AutoAgent-TW!",
    to="channel_id_or_mention",
    channel=MessageChannel.DISCORD
)
```

### 發送嵌入訊息 (Embed)
```python
msg = Message(
    msg_id="custom_id",
    channel=MessageChannel.DISCORD,
    content="Check this out!",
    to="channel_id",
    metadata={
        "embed": {
            "title": "🤖 AutoAgent-TW",
            "description": "Industrial-grade AI Agent Framework",
            "color": 0x00ff00,
            "fields": [
                {"name": "Version", "value": "v3.3.2", "inline": True},
                {"name": "Status", "value": "Online", "inline": True}
            ]
        }
    }
)
```

## 安全機制

### DM 審批
- 陌生用戶私訊需經 admin 審批
- 支援伺服器黑名單/白名單

### 命令分級
| 等級 | 範例 | 審批需求 |
|------|------|----------|
| LOW | `/ping`, `/help` | 無需審批 |
| MEDIUM | `/run skill-name` | 需 admin 確認 |
| HIGH | `/exec rm -rf` | 需雙重確認 |
| CRITICAL | `/flash firmware` | 需多重簽核 |

### Role 權限
可設定特定 Role 才能執行高風險命令：
```json
{
  "permission_roles": {
    "HIGH": ["Admin", "Developer"],
    "CRITICAL": ["Owner"]
  }
}
```

## 依賴套件
```bash
pip install discord.py==2.3.2
```

## 測試指令
```bash
# 啟動測試
python -m skills.discord-adapter.adapter --test

# 檢查健康狀態
aa-harness doctor --channel discord
```

## 故障排除

### 常見問題
1. **Bot 無法回應**: 檢查 `DISCORD_BOT_TOKEN` 是否正確
2. **Intent 錯誤**: 確認已啟用 required intents (Message Content Intent)
3. **權限錯誤**: 確認 Bot 有足夠的伺服器權限

### Discord Developer Portal 設定
1. 訪問 https://discord.com/developers/applications
2. 選擇你的應用程式
3. 進入 "Bot" 頁面
4. 啟用 "Message Content Intent"
5. 複製 Token 到環境變數

### 日誌位置
```
logs/discord_adapter.log
```

---
*文檔版本：1.0.0 | 最後更新：2026-04-26*

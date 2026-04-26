# Telegram Adapter Skill

## 基本資訊
| 欄位 | 值 |
|------|-----|
| **name** | `telegram-adapter` |
| **version** | `1.0.0` |
| **description** | Telegram 多渠道適配器，支援收發訊息、群組管理、命令審批 |
| **author** | AutoAgent-TW Team |
| **created** | 2026-04-26 |

## 觸發關鍵字
```json
["telegram", "TG", "電報"]
```

## 功能清單

### 核心功能
- ✅ 發送文字訊息
- ✅ 發送圖片/文件/語音
- ✅ 接收訊息並路由到 MessageRouter
- ✅ 群組管理 (加入/離開/設定)
- ✅ 命令審批整合

### 進階功能
- 🚧 Inline Keyboard 按鈕支援
- 🚧 Webhook 模式 (生產環境)
- 🚧 多 Bot 負載平衡

## 設定檔

### 環境變數
```bash
export TELEGRAM_BOT_TOKEN="your_bot_token_here"
export TELEGRAM_ADMIN_UIDS="123456789,987654321"  # 可選
export TELEGRAM_MODE="polling"  # polling 或 webhook
export TELEGRAM_WEBHOOK_URL="https://your-domain.com/webhook"  # webhook 模式需要
```

### 設定檔 (`config.json`)
```json
{
  "bot_token": "${TELEGRAM_BOT_TOKEN}",
  "admin_uids": ["123456789", "987654321"],
  "mode": "polling",
  "webhook": {
    "url": "https://your-domain.com/webhook",
    "cert": "/path/to/cert.pem",
    "port": 8443
  },
  "allowed_chats": [],  // 空表示允許所有
  "blocked_chats": []
}
```

## API 參考

### 發送訊息
```python
from src.harness.messages import MessageRouter, MessageChannel

router = MessageRouter()
result = router.send(
    content="Hello from AutoAgent-TW!",
    to="@username_or_chat_id",
    channel=MessageChannel.TELEGRAM
)
```

### 接收訊息
Telegram Adapter 會自動將收到的訊息轉換為 `Message` 物件並路由到對應的 Agent。

## 安全機制

### DM 審批
- 陌生用戶私訊需經 admin 審批
- 支援黑名單/白名單機制

### 命令分級
| 等級 | 範例 | 審批需求 |
|------|------|----------|
| LOW | `/status`, `/help` | 無需審批 |
| MEDIUM | `/run skill-name` | 需 admin 確認 |
| HIGH | `/exec rm -rf` | 需雙重確認 |
| CRITICAL | `/flash firmware` | 需多重簽核 |

## 依賴套件
```bash
pip install python-telegram-bot==20.7
```

## 測試指令
```bash
# 啟動測試
python -m skills.telegram-adapter.adapter --test

# 檢查健康狀態
aa-harness doctor --channel telegram
```

## 故障排除

### 常見問題
1. **Bot 無法回應**: 檢查 `TELEGRAM_BOT_TOKEN` 是否正確
2. **Webhook 失敗**: 確認 SSL 憑證有效且 port 已開放
3. **權限錯誤**: 確認 Bot 已加入群組且有足夠權限

### 日誌位置
```
logs/telegram_adapter.log
```

---
*文檔版本：1.0.0 | 最後更新：2026-04-26*

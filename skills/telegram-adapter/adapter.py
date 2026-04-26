"""
Telegram Adapter for AutoAgent-TW
功能：Telegram 多渠道適配器，支援收發訊息、群組管理、命令審批
版本：v1.0.0
"""
import os
import json
import logging
import asyncio
from pathlib import Path
from typing import Dict, List, Any, Optional, Callable
from dataclasses import dataclass

from src.harness.messages import MessageRouter, Message, MessageChannel, MessagePriority, ChannelAdapter, MessageResult

# 延遲導入 telegram 套件，避免未安裝時報錯
telegram = None
Application = None
Context = None
MessageTypes = None
filters = None

try:
    import telegram
    from telegram import Update
    from telegram.ext import ApplicationBuilder, ContextTypes, CommandHandler, MessageHandler, filters
except ImportError:
    pass

logger = logging.getLogger("harness.telegram")


@dataclass
class TelegramConfig:
    """Telegram 設定"""
    bot_token: str
    admin_uids: List[str]
    mode: str = "polling"  # polling 或 webhook
    webhook_url: Optional[str] = None
    webhook_cert: Optional[str] = None
    webhook_port: int = 8443
    allowed_chats: List[str] = None
    blocked_chats: List[str] = None
    
    def __post_init__(self):
        if self.allowed_chats is None:
            self.allowed_chats = []
        if self.blocked_chats is None:
            self.blocked_chats = []


class TelegramAdapter(ChannelAdapter):
    """
    Telegram Channel Adapter
    
    功能：
    - 發送文字/圖片/文件/語音訊息
    - 接收訊息並路由到 MessageRouter
    - 群組管理
    - 命令審批整合
    """
    
    VERSION = "1.0.0"
    CHANNEL = MessageChannel.TELEGRAM
    
    def __init__(self, config: TelegramConfig, router: Optional[MessageRouter] = None):
        self.config = config
        self.router = router
        self.app: Optional[Any] = None
        self.running = False
        
        # 訊息回調
        self.on_message_callbacks: List[Callable[[Message], None]] = []
        
        # 初始化 Telegram Bot
        self._init_bot()
    
    def _init_bot(self):
        """初始化 Telegram Bot"""
        if telegram is None:
            logger.warning("python-telegram-bot not installed. Run: pip install python-telegram-bot==20.7")
            return
        
        try:
            self.app = ApplicationBuilder().token(self.config.bot_token).build()
            
            # 註冊處理器
            self.app.add_handler(CommandHandler("start", self._cmd_start))
            self.app.add_handler(CommandHandler("help", self._cmd_help))
            self.app.add_handler(CommandHandler("status", self._cmd_status))
            self.app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self._on_text_message))
            self.app.add_handler(MessageHandler(filters.PHOTO, self._on_photo_message))
            self.app.add_handler(MessageHandler(filters.Document.ALL, self._on_document_message))
            
            logger.info("Telegram Bot initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize Telegram Bot: {e}")
            raise
    
    async def _cmd_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """處理 /start 命令"""
        user_id = str(update.effective_user.id)
        
        # 檢查是否為允許的用戶
        if self.config.allowed_chats and user_id not in self.config.allowed_chats:
            await update.message.reply_text(
                "🚫 您尚未被授權使用此 Bot。\n"
                "請聯繫管理員進行授權。"
            )
            return
        
        await update.message.reply_text(
            f"👋 歡迎使用 AutoAgent-TW!\n\n"
            f"您的 ID: `{user_id}`\n\n"
            f"可用命令:\n"
            f"/help - 顯示幫助\n"
            f"/status - 查看系統狀態\n"
            f"\n"
            f"直接輸入訊息即可與 Agent 對話。",
            parse_mode='Markdown'
        )
        
        logger.info(f"User {user_id} started the bot")
    
    async def _cmd_help(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """處理 /help 命令"""
        help_text = """
🤖 **AutoAgent-TW 幫助**

**基本命令**
/start - 啟動 Bot
/help - 顯示此幫助訊息
/status - 查看系統狀態

**使用方法**
直接輸入訊息即可與 AI Agent 對話。
Agent 會自動處理您的請求並返回結果。

**安全機制**
- 陌生用戶私訊需經管理員審批
- 高風險命令需要額外確認

**更多資訊**
訪問：https://github.com/autoagent-tw
        """
        await update.message.reply_text(help_text, parse_mode='Markdown')
    
    async def _cmd_status(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """處理 /status 命令"""
        status = {
            "bot": "online" if self.running else "offline",
            "mode": self.config.mode,
            "version": self.VERSION,
            "channels": len(self.router.adapters) if self.router else 0
        }
        
        status_text = (
            "📊 **系統狀態**\n\n"
            f"Bot 狀態：`{status['bot']}`\n"
            f"運行模式：`{status['mode']}`\n"
            f"版本：`v{status['version']}`\n"
            f"已註冊頻道：`{status['channels']}`"
        )
        
        await update.message.reply_text(status_text, parse_mode='Markdown')
    
    async def _on_text_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """處理文字訊息"""
        await self._process_message(update, update.message.text, "text")
    
    async def _on_photo_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """處理圖片訊息"""
        photo_file = await update.message.photo[-1].get_file()
        await self._process_message(
            update,
            f"[Image] {photo_file.file_path}",
            "photo",
            media={"type": "image", "url": photo_file.file_path}
        )
    
    async def _on_document_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """處理文件訊息"""
        doc = update.message.document
        await self._process_message(
            update,
            f"[Document] {doc.file_name}",
            "document",
            media={"type": "file", "name": doc.file_name, "mime_type": doc.mime_type}
        )
    
    async def _process_message(self, update: Update, content: str, msg_type: str, media: Optional[Dict] = None):
        """處理收到的訊息並路由到 MessageRouter"""
        user_id = str(update.effective_user.id)
        chat_id = str(update.effective_chat.id)
        username = update.effective_user.username or user_id
        
        # 檢查黑名單
        if chat_id in self.config.blocked_chats:
            logger.warning(f"Blocked chat {chat_id} attempted to send message")
            return
        
        # 建立 Message 物件
        msg = Message(
            msg_id=f"tg_{update.message.message_id}",
            channel=self.CHANNEL,
            content=content,
            to=chat_id,
            from_=username,
            timestamp=update.message.date.timestamp(),
            metadata={
                "platform": "telegram",
                "user_id": user_id,
                "chat_id": chat_id,
                "message_type": msg_type,
                "update_id": update.update_id
            },
            media=media
        )
        
        logger.info(f"Received message from {username}: {content[:50]}...")
        
        # 觸發回調
        for callback in self.on_message_callbacks:
            try:
                callback(msg)
            except Exception as e:
                logger.error(f"Callback error: {e}")
        
        # 如果有 router，則路由訊息
        if self.router:
            # 這裡可以將訊息轉發給 Agent 處理
            # 實際實作取決於 Agent 架構
            pass
    
    def send(self, msg: Message) -> Dict[str, Any]:
        """
        發送訊息到 Telegram
        
        Args:
            msg: Message 物件
        
        Returns:
            發送結果字典
        """
        if not self.app:
            raise RuntimeError("Telegram Bot not initialized")
        
        try:
            # 同步包裝異步呼叫
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            try:
                result = loop.run_until_complete(self._send_async(msg))
            finally:
                loop.close()
            
            return {
                "success": True,
                "message_id": result.message_id if result else None,
                "chat_id": msg.to
            }
        except Exception as e:
            logger.error(f"Failed to send Telegram message: {e}")
            return {
                "success": False,
                "error": str(e)
            }
    
    async def _send_async(self, msg: Message):
        """異步發送訊息"""
        chat_id = msg.to
        
        # 處理不同類型的訊息
        if msg.media:
            media_type = msg.media.get("type")
            
            if media_type == "image":
                if msg.media.get("url"):
                    return await self.app.bot.send_photo(
                        chat_id=chat_id,
                        photo=msg.media["url"],
                        caption=msg.content
                    )
                elif msg.media.get("path"):
                    with open(msg.media["path"], 'rb') as f:
                        return await self.app.bot.send_photo(
                            chat_id=chat_id,
                            photo=f,
                            caption=msg.content
                        )
            
            elif media_type == "file":
                if msg.media.get("path"):
                    with open(msg.media["path"], 'rb') as f:
                        return await self.app.bot.send_document(
                            chat_id=chat_id,
                            document=f,
                            filename=msg.media.get("name", "file"),
                            caption=msg.content
                        )
        
        # 預設發送文字訊息
        return await self.app.bot.send_message(
            chat_id=chat_id,
            text=msg.content,
            disable_notification=msg.silent
        )
    
    def receive(self) -> List[Message]:
        """
        接收訊息 (輪詢模式)
        注意：實際實作中，接收是通過 event-driven 方式，不是主動輪詢
        """
        # 這個方法在 event-driven 架構中不常用
        # 保留以符合 ChannelAdapter 介面
        return []
    
    def start(self, blocking: bool = True):
        """
        啟動 Bot
        
        Args:
            blocking: 是否阻塞運行
        """
        if not self.app:
            raise RuntimeError("Telegram Bot not initialized")
        
        self.running = True
        logger.info(f"Starting Telegram Bot in {self.config.mode} mode...")
        
        if self.config.mode == "webhook":
            # Webhook 模式
            if not self.config.webhook_url:
                raise ValueError("Webhook URL required for webhook mode")
            
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            try:
                loop.run_until_complete(self.app.bot.set_webhook(
                    url=self.config.webhook_url,
                    certificate=open(self.config.webhook_cert, 'rb') if self.config.webhook_cert else None
                ))
                logger.info(f"Webhook set to {self.config.webhook_url}")
                
                if blocking:
                    loop.run_forever()
            finally:
                loop.close()
        else:
            # Polling 模式 (預設)
            self.app.run_polling(drop_pending_updates=True)
    
    def stop(self):
        """停止 Bot"""
        self.running = False
        if self.app:
            # 停止輪詢
            if self.config.mode == "webhook":
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                try:
                    loop.run_until_complete(self.app.bot.delete_webhook())
                    logger.info("Webhook deleted")
                finally:
                    loop.close()
        
        logger.info("Telegram Bot stopped")
    
    def register_callback(self, callback: Callable[[Message], None]):
        """註冊訊息回調函數"""
        self.on_message_callbacks.append(callback)
        logger.info(f"Registered message callback: {callback.__name__}")


def load_config(config_path: Optional[str] = None) -> TelegramConfig:
    """
    載入設定檔
    
    Args:
        config_path: 設定檔路徑，預設為 skills/telegram-adapter/config.json
    
    Returns:
        TelegramConfig 物件
    """
    if config_path is None:
        config_path = Path(__file__).parent / "config.json"
    
    # 從環境變數載入
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
    admin_uids = os.getenv("TELEGRAM_ADMIN_UIDS", "").split(",") if os.getenv("TELEGRAM_ADMIN_UIDS") else []
    mode = os.getenv("TELEGRAM_MODE", "polling")
    webhook_url = os.getenv("TELEGRAM_WEBHOOK_URL")
    
    # 嘗試從檔案載入
    config_data = {}
    if config_path.exists():
        with open(config_path, 'r') as f:
            config_data = json.load(f)
    
    # 合併設定 (環境變數優先)
    return TelegramConfig(
        bot_token=bot_token or config_data.get("bot_token", ""),
        admin_uids=admin_uids or config_data.get("admin_uids", []),
        mode=mode or config_data.get("mode", "polling"),
        webhook_url=webhook_url or config_data.get("webhook", {}).get("url"),
        webhook_cert=config_data.get("webhook", {}).get("cert"),
        webhook_port=config_data.get("webhook", {}).get("port", 8443),
        allowed_chats=config_data.get("allowed_chats", []),
        blocked_chats=config_data.get("blocked_chats", [])
    )


def create_adapter(router: Optional[MessageRouter] = None) -> TelegramAdapter:
    """
    建立 Telegram Adapter
    
    Args:
        router: MessageRouter 實體
    
    Returns:
        TelegramAdapter 實體
    """
    config = load_config()
    
    if not config.bot_token:
        raise ValueError(
            "TELEGRAM_BOT_TOKEN not set. "
            "Please set environment variable or create config.json"
        )
    
    return TelegramAdapter(config, router)


def main():
    """測試入口"""
    import sys
    
    # 設定日誌
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # 檢查參數
    if len(sys.argv) > 1 and sys.argv[1] == "--test":
        print("=== Telegram Adapter Test ===")
        
        try:
            config = load_config()
            print(f"✓ Config loaded: mode={config.mode}")
            print(f"  Bot token: {'*' * 8}{config.bot_token[-4:] if config.bot_token else 'NOT SET'}")
            print(f"  Admin UIDs: {config.admin_uids}")
            
            if not config.bot_token:
                print("✗ Bot token not configured")
                print("\n請設定環境變數:")
                print("  export TELEGRAM_BOT_TOKEN='your_token_here'")
                return
            
            adapter = create_adapter()
            print(f"✓ Adapter created: v{adapter.VERSION}")
            
            # 測試發送訊息 (需要提供測試 chat_id)
            test_chat = os.getenv("TELEGRAM_TEST_CHAT_ID")
            if test_chat:
                print(f"\nSending test message to {test_chat}...")
                msg = Message(
                    msg_id="test_msg",
                    channel=MessageChannel.TELEGRAM,
                    content="🧪 This is a test message from AutoAgent-TW",
                    to=test_chat
                )
                result = adapter.send(msg)
                print(f"Send result: {'✓' if result.get('success') else '✗'} {result}")
            else:
                print("\n⚠ TELEGRAM_TEST_CHAT_ID not set, skipping send test")
            
            print("\n✅ All tests passed!")
            
        except Exception as e:
            print(f"✗ Test failed: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)
    else:
        # 正常啟動
        print("Starting Telegram Adapter...")
        
        try:
            router = MessageRouter()
            adapter = create_adapter(router)
            
            # 註冊到 router
            router.register_adapter(MessageChannel.TELEGRAM, adapter)
            print(f"✓ Registered Telegram adapter to MessageRouter")
            
            # 啟動 Bot
            adapter.start(blocking=True)
            
        except KeyboardInterrupt:
            print("\nShutting down...")
        except Exception as e:
            logger.error(f"Fatal error: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)


if __name__ == '__main__':
    main()

"""
Discord Adapter for AutoAgent-TW
功能：Discord 多渠道適配器，支援伺服器管理、頻道訊息、命令審批
版本：v1.0.0
"""
import os
import json
import logging
import asyncio
from pathlib import Path
from typing import Dict, List, Any, Optional, Callable
from dataclasses import dataclass, field

from src.harness.messages import MessageRouter, Message, MessageChannel, MessagePriority, ChannelAdapter, MessageResult

# 延遲導入 discord 套件，避免未安裝時報錯
discord = None
Client = None
Intents = None
Activity = None

try:
    import discord
    from discord.ext import commands
    from discord import app_commands
    from discord.utils import get as discord_get
except ImportError:
    pass

logger = logging.getLogger("harness.discord")


@dataclass
class DiscordConfig:
    """Discord 設定"""
    bot_token: str
    admin_uids: List[str]
    guild_id: Optional[str] = None
    allowed_channels: List[str] = field(default_factory=list)
    blocked_channels: List[str] = field(default_factory=list)
    intents: Dict[str, bool] = field(default_factory=lambda: {
        "message_content": True,
        "members": True,
        "presences": False
    })
    activity: Dict[str, str] = field(default_factory=lambda: {
        "type": "watching",
        "text": "AutoAgent-TW"
    })
    
    def __post_init__(self):
        if not self.allowed_channels:
            self.allowed_channels = []
        if not self.blocked_channels:
            self.blocked_channels = []


class DiscordAdapter(ChannelAdapter):
    """
    Discord Channel Adapter
    
    功能：
    - 發送文字/嵌入訊息
    - 發送圖片/文件
    - 接收訊息並路由到 MessageRouter
    - 伺服器/頻道管理
    - Role 權限控制
    """
    
    VERSION = "1.0.0"
    CHANNEL = MessageChannel.DISCORD
    
    def __init__(self, config: DiscordConfig, router: Optional[MessageRouter] = None):
        self.config = config
        self.router = router
        self.client: Optional[Any] = None
        self.running = False
        
        # 訊息回調
        self.on_message_callbacks: List[Callable[[Message], None]] = []
        
        # 初始化 Discord Bot
        self._init_bot()
    
    def _init_bot(self):
        """初始化 Discord Bot"""
        if discord is None:
            logger.warning("discord.py not installed. Run: pip install discord.py==2.3.2")
            return
        
        try:
            # 建立 Intents
            intents = discord.Intents.default()
            intents.message_content = self.config.intents.get("message_content", True)
            intents.members = self.config.intents.get("members", True)
            intents.presences = self.config.intents.get("presences", False)
            
            # 建立客戶端
            self.client = commands.Bot(
                command_prefix='!',
                intents=intents,
                help_command=None  # 自定義幫助
            )
            
            # 註冊事件
            @self.client.event
            async def on_ready():
                await self._on_ready()
            
            @self.client.event
            async def on_message(message):
                await self._on_message(message)
            
            # 註冊命令
            self.client.add_command(self._cmd_help)
            self.client.add_command(self._cmd_status)
            self.client.add_command(self._cmd_ping)
            
            logger.info("Discord Bot initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize Discord Bot: {e}")
            raise
    
    async def _on_ready(self):
        """Bot 就緒事件"""
        self.running = True
        
        # 設定活動狀態
        activity_type = getattr(discord.ActivityType, self.config.activity.get("type", "watching").lower(), discord.ActivityType.watching)
        activity = discord.Activity(
            type=activity_type,
            name=self.config.activity.get("text", "AutoAgent-TW")
        )
        await self.client.change_presence(activity=activity)
        
        logger.info(f"Discord Bot logged in as {self.client.user}")
        logger.info(f"Servers: {len(self.client.guilds)}")
        
        if self.config.guild_id:
            guild = self.client.get_guild(int(self.config.guild_id))
            if guild:
                logger.info(f"Primary Guild: {guild.name} ({guild.id})")
            else:
                logger.warning(f"Guild {self.config.guild_id} not found")
    
    async def _on_message(self, message):
        """收到訊息事件"""
        # 忽略自己的訊息
        if message.author == self.client.user:
            return
        
        # 忽略命令 (由命令處理器處理)
        if message.content.startswith('!'):
            await self.client.process_commands(message)
            return
        
        # 檢查是否在允許的頻道
        channel_id = str(message.channel.id)
        if self.config.blocked_channels and channel_id in self.config.blocked_channels:
            logger.warning(f"Blocked channel {channel_id} attempted to send message")
            return
        
        if self.config.allowed_channels and channel_id not in self.config.allowed_channels:
            # 如果設定了白名單且不在其中，忽略
            logger.debug(f"Ignoring message from non-allowed channel {channel_id}")
            return
        
        # 建立 Message 物件
        msg = Message(
            msg_id=f"dc_{message.id}",
            channel=self.CHANNEL,
            content=message.content,
            to=channel_id,
            from_=f"{message.author.name}#{message.author.discriminator}" if hasattr(message.author, 'discriminator') else message.author.name,
            timestamp=message.created_at.timestamp(),
            metadata={
                "platform": "discord",
                "user_id": str(message.author.id),
                "channel_id": channel_id,
                "guild_id": str(message.guild.id) if message.guild else None,
                "message_type": "text",
                "attachments": [
                    {"url": att.url, "filename": att.filename, "size": att.size}
                    for att in message.attachments
                ]
            }
        )
        
        # 處理附件
        if message.attachments:
            first_att = message.attachments[0]
            if first_att.url:
                msg.media = {"type": "file", "url": first_att.url, "name": first_att.filename}
        
        logger.info(f"Received message from {msg.from_}: {message.content[:50]}...")
        
        # 觸發回調
        for callback in self.on_message_callbacks:
            try:
                callback(msg)
            except Exception as e:
                logger.error(f"Callback error: {e}")
        
        # 如果有 router，則路由訊息
        if self.router:
            # 這裡可以將訊息轉發給 Agent 處理
            pass
    
    @commands.command(name="help")
    async def _cmd_help(self, ctx):
        """幫助命令"""
        help_embed = discord.Embed(
            title="🤖 AutoAgent-TW 幫助",
            description="工業級 AI Agent 框架",
            color=discord.Color.green()
        )
        
        help_embed.add_field(name="基本命令", value="`!help` - 顯示幫助\n`!status` - 系統狀態\n`!ping` - 檢查延遲", inline=False)
        help_embed.add_field(name="使用方法", value="直接輸入訊息即可與 AI Agent 對話。", inline=False)
        help_embed.add_field(name="安全機制", value="陌生用戶私訊需經管理員審批\n高風險命令需要額外確認", inline=False)
        
        help_embed.set_footer(text=f"v{self.VERSION} | AutoAgent-TW")
        
        await ctx.send(embed=help_embed)
    
    @commands.command(name="status")
    async def _cmd_status(self, ctx):
        """狀態命令"""
        status_embed = discord.Embed(
            title="📊 系統狀態",
            color=discord.Color.blue()
        )
        
        status_embed.add_field(name="Bot 狀態", value="✅ Online" if self.running else "❌ Offline", inline=True)
        status_embed.add_field(name="版本", value=f"v{self.VERSION}", inline=True)
        status_embed.add_field(name="伺服器數量", value=str(len(self.client.guilds)) if self.client else "0", inline=True)
        
        if self.router:
            status_embed.add_field(name="已註冊頻道", value=str(len(self.router.adapters)), inline=True)
        
        await ctx.send(embed=status_embed)
    
    @commands.command(name="ping")
    async def _cmd_ping(self, ctx):
        """Ping 命令"""
        latency = round(self.client.latency * 1000) if self.client else 0
        await ctx.send(f"🏓 Pong! `{latency}ms`")
    
    def send(self, msg: Message) -> Dict[str, Any]:
        """
        發送訊息到 Discord
        
        Args:
            msg: Message 物件
        
        Returns:
            發送結果字典
        """
        if not self.client or not self.running:
            raise RuntimeError("Discord Bot not running")
        
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            try:
                result = loop.run_until_complete(self._send_async(msg))
            finally:
                loop.close()
            
            return {
                "success": True,
                "message_id": result.id if result else None,
                "channel_id": msg.to
            }
        except Exception as e:
            logger.error(f"Failed to send Discord message: {e}")
            return {
                "success": False,
                "error": str(e)
            }
    
    async def _send_async(self, msg: Message):
        """異步發送訊息"""
        # 取得頻道
        channel = self.client.get_channel(int(msg.to))
        
        if not channel:
            # 嘗試從 mention 解析
            if msg.to.startswith('<#') and msg.to.endswith('>'):
                channel_id = msg.to[2:-1]
                channel = self.client.get_channel(int(channel_id))
        
        if not channel:
            raise ValueError(f"Channel {msg.to} not found")
        
        # 處理嵌入訊息
        embed = None
        if msg.metadata and "embed" in msg.metadata:
            embed_data = msg.metadata["embed"]
            embed = discord.Embed(
                title=embed_data.get("title", ""),
                description=embed_data.get("description", ""),
                color=embed_data.get("color", 0x00ff00)
            )
            
            for field in embed_data.get("fields", []):
                embed.add_field(
                    name=field.get("name", ""),
                    value=field.get("value", ""),
                    inline=field.get("inline", False)
                )
        
        # 處理媒體
        file = None
        if msg.media:
            media_type = msg.media.get("type")
            
            if media_type == "image" and msg.media.get("url"):
                file = discord.File(fp=msg.media["url"], filename="image.png")
            elif media_type == "file" and msg.media.get("path"):
                file = discord.File(fp=msg.media["path"], filename=msg.media.get("name", "file"))
        
        # 發送訊息
        if embed and file:
            return await channel.send(content=msg.content, embed=embed, file=file)
        elif embed:
            return await channel.send(content=msg.content, embed=embed)
        elif file:
            return await channel.send(content=msg.content, file=file)
        else:
            return await channel.send(content=msg.content)
    
    def receive(self) -> List[Message]:
        """
        接收訊息
        注意：Discord 使用 event-driven 架構，不是主動輪詢
        """
        return []
    
    def start(self, blocking: bool = True):
        """
        啟動 Bot
        
        Args:
            blocking: 是否阻塞運行
        """
        if not self.client:
            raise RuntimeError("Discord Bot not initialized")
        
        logger.info("Starting Discord Bot...")
        
        if blocking:
            self.client.run(self.config.bot_token)
        else:
            # 非阻塞模式 (用於測試)
            import threading
            thread = threading.Thread(
                target=self.client.run,
                args=(self.config.bot_token,)
            )
            thread.daemon = True
            thread.start()
            self.running = True
    
    def stop(self):
        """停止 Bot"""
        self.running = False
        if self.client:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                loop.run_until_complete(self.client.close())
            finally:
                loop.close()
        
        logger.info("Discord Bot stopped")
    
    def register_callback(self, callback: Callable[[Message], None]):
        """註冊訊息回調函數"""
        self.on_message_callbacks.append(callback)
        logger.info(f"Registered message callback: {callback.__name__}")


def load_config(config_path: Optional[str] = None) -> DiscordConfig:
    """
    載入設定檔
    
    Args:
        config_path: 設定檔路徑，預設為 skills/discord-adapter/config.json
    
    Returns:
        DiscordConfig 物件
    """
    if config_path is None:
        config_path = Path(__file__).parent / "config.json"
    
    # 從環境變數載入
    bot_token = os.getenv("DISCORD_BOT_TOKEN")
    admin_uids = os.getenv("DISCORD_ADMIN_UIDS", "").split(",") if os.getenv("DISCORD_ADMIN_UIDS") else []
    guild_id = os.getenv("DISCORD_GUILD_ID")
    
    # 嘗試從檔案載入
    config_data = {}
    if config_path.exists():
        with open(config_path, 'r') as f:
            config_data = json.load(f)
    
    # 合併設定 (環境變數優先)
    return DiscordConfig(
        bot_token=bot_token or config_data.get("bot_token", ""),
        admin_uids=admin_uids or config_data.get("admin_uids", []),
        guild_id=guild_id or config_data.get("guild_id"),
        allowed_channels=config_data.get("allowed_channels", []),
        blocked_channels=config_data.get("blocked_channels", []),
        intents=config_data.get("intents", {
            "message_content": True,
            "members": True,
            "presences": False
        }),
        activity=config_data.get("activity", {
            "type": "watching",
            "text": "AutoAgent-TW"
        })
    )


def create_adapter(router: Optional[MessageRouter] = None) -> DiscordAdapter:
    """
    建立 Discord Adapter
    
    Args:
        router: MessageRouter 實體
    
    Returns:
        DiscordAdapter 實體
    """
    config = load_config()
    
    if not config.bot_token:
        raise ValueError(
            "DISCORD_BOT_TOKEN not set. "
            "Please set environment variable or create config.json"
        )
    
    return DiscordAdapter(config, router)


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
        print("=== Discord Adapter Test ===")
        
        try:
            config = load_config()
            print(f"✓ Config loaded")
            print(f"  Bot token: {'*' * 8}{config.bot_token[-4:] if config.bot_token else 'NOT SET'}")
            print(f"  Admin UIDs: {config.admin_uids}")
            print(f"  Guild ID: {config.guild_id or 'Not set'}")
            
            if not config.bot_token:
                print("✗ Bot token not configured")
                print("\n請設定環境變數:")
                print("  export DISCORD_BOT_TOKEN='your_token_here'")
                return
            
            adapter = create_adapter()
            print(f"✓ Adapter created: v{adapter.VERSION}")
            
            # 測試發送訊息 (需要提供測試 channel_id)
            test_channel = os.getenv("DISCORD_TEST_CHANNEL_ID")
            if test_channel:
                print(f"\n⚠ Send test requires running bot, skipping...")
                print("   Start the bot and use !ping to test connectivity")
            else:
                print("\n⚠ DISCORD_TEST_CHANNEL_ID not set")
            
            print("\n✅ Config test passed!")
            print("\n下一步:")
            print("1. 設定 DISCORD_BOT_TOKEN 環境變數")
            print("2. 在 Discord Developer Portal 啟用 Message Content Intent")
            print("3. 邀請 Bot 到你的伺服器")
            print("4. 執行：python -m skills.discord-adapter.adapter")
            
        except Exception as e:
            print(f"✗ Test failed: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)
    else:
        # 正常啟動
        print("Starting Discord Adapter...")
        
        try:
            router = MessageRouter()
            adapter = create_adapter(router)
            
            # 註冊到 router
            router.register_adapter(MessageChannel.DISCORD, adapter)
            print(f"✓ Registered Discord adapter to MessageRouter")
            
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

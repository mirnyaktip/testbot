import discord
from discord.ext import commands
import logging
import os
from pathlib import Path

# Import config
from config import TOKEN, PREFIX, BOT_STATUS

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('bot.log', encoding='utf-8')
    ]
)
logger = logging.getLogger('discord')

# Set up intents
intents = discord.Intents.default()
intents.message_content = True
intents.members = True

# Initialize bot
bot = commands.Bot(
    command_prefix=commands.when_mentioned_or(PREFIX),
    intents=intents,
    help_command=None,
    activity=discord.Game(name=BOT_STATUS)
)

# Load cogs
async def load_extensions():
    """Load all cogs from the cogs directory"""
    for filename in os.listdir('.'):
        if filename.endswith('.py') and filename not in ('main.py', 'config.py'):
            try:
                await bot.load_extension(f"{filename[:-3]}")
                logger.info(f"Loaded extension: {filename}")
            except Exception as e:
                logger.error(f"Failed to load extension {filename}: {e}")

@bot.event
async def on_ready():
    """Event triggered when the bot is ready"""
    logger.info(f'Logged in as {bot.user} (ID: {bot.user.id})')
    logger.info('------')
    
    # Set status
    await bot.change_presence(activity=discord.Game(name=BOT_STATUS))

@bot.event
async def on_command_error(ctx, error):
    """Handle command errors"""
    if isinstance(error, commands.CommandNotFound):
        return  # Игнорировать ошибку ненайденной команды
    
    logger.error(f'Ошибка в команде {ctx.command}: {error}', exc_info=error)
    
    # Отправить сообщение об ошибке пользователю
    if isinstance(error, commands.MissingPermissions):
        await ctx.send("❌ У вас нет прав на использование этой команды.")
    elif isinstance(error, commands.BotMissingPermissions):
        await ctx.send("❌ У меня нет прав для выполнения этого действия!")
    elif isinstance(error, commands.MissingRequiredArgument):
        await ctx.send(f"❌ Отсутствует обязательный аргумент: {error.param.name}")
    else:
        await ctx.send(f"❌ Произошла ошибка: {str(error)}")

@bot.command()
async def ping(ctx):
    """Проверить задержку бота"""
    latency = round(bot.latency * 1000)  # Конвертируем в мс
    await ctx.send(f'🏓 Понг! Задержка: {latency}мс')

@bot.command()
@commands.has_permissions(administrator=True)
async def reload(ctx):
    """Перезагрузить все расширения"""
    try:
        for filename in os.listdir('.'):
            if filename.endswith('.py') and filename not in ('main.py', 'config.py'):
                try:
                    await bot.reload_extension(f"{filename[:-3]}")
                    logger.info(f"Перезагружено расширение: {filename}")
                except Exception as e:
                    logger.error(f"Ошибка при перезагрузке расширения {filename}: {e}")
        await ctx.send("✅ Расширения успешно перезагружены!")
    except Exception as e:
        await ctx.send(f"❌ Error reloading extensions: {e}")
        logger.error(f"Ошибка при перезагрузке расширений: {e}")

async def main():
    """Main function to start the bot"""
    async with bot:
        # Load extensions
        await load_extensions()
        
        # Start the bot
        await bot.start(TOKEN)

if __name__ == "__main__":
    # Create logs directory if it doesn't exist
    Path("logs").mkdir(exist_ok=True)
    
    # Run the bot
    import asyncio
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Выключение бота...")
    except Exception as e:
        logger.critical(f"Fatal error: {e}", exc_info=True)
    finally:
        logger.info("Бот выключен.")

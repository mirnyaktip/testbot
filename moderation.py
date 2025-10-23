import re
import json
import discord
from discord.ext import commands
from typing import Optional, Dict, List, Union
from pathlib import Path

class Moderation(commands.Cog):
    """Модуль модерации для Discord бота.
    
    Отвечает за:
    - Защиту от пригласительных ссылок
    - Управление черным списком пользователей
    - Удаление сообщений от забаненных пользователей
    """
    
    def __init__(self, bot):
        self.bot = bot
        self.invite_regex = re.compile(
            r'(?:https?:\/\/)?(?:www\.)?(?:discord\.(?:gg|io|me|li)|discordapp\.com\/invite)\/[a-zA-Z0-9]+',
            re.IGNORECASE
        )
        self.blacklist_file = Path('blacklist.json')
        self.blacklist = self._load_blacklist()
    
    def _load_blacklist(self) -> Dict[str, List[str]]:
        """Загружает черный список из файла"""
        try:
            if self.blacklist_file.exists():
                with open(self.blacklist_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
        except Exception as e:
            print(f"Ошибка при загрузке черного списка: {e}")
        return {"users": [], "guilds": []}
    
    def _save_blacklist(self) -> None:
        """Сохраняет черный список в файл"""
        try:
            with open(self.blacklist_file, 'w', encoding='utf-8') as f:
                json.dump(self.blacklist, f, indent=4, ensure_ascii=False)
        except Exception as e:
            print(f"Ошибка при сохранении черного списка: {e}")
    
    def is_blacklisted(self, user_id: Union[int, str]) -> bool:
        """Проверяет, находится ли пользователь в черном списке"""
        return str(user_id) in self.blacklist['users']
    
    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        """Обработчик входящих сообщений"""
        # Игнорируем сообщения от ботов и в ЛС
        if message.author.bot or not message.guild:
            return
            
        # Проверяем на наличие в черном списке
        if self.is_blacklisted(message.author.id):
            try:
                await message.delete()
                await self.log_action(
                    message.guild,
                    f"Удалено сообщение от пользователя из ЧС: {message.author} ({message.author.id})\n"
                    f"Канал: {message.channel.mention}\n"
                    f"Сообщение: {message.content[:150]}{'...' if len(message.content) > 150 else ''}"
                )
                return
            except Exception as e:
                print(f"Ошибка при удалении сообщения: {e}")
            return
            
        # Проверяем права на обход защиты
        if await self.has_bypass_permission(message.author):
            return
            
        # Проверяем на наличие запрещенных пригласительных ссылок
        if self.contains_invite(message.content):
            await self.handle_invite_violation(message)
    
    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message) -> None:
        """Проверяет отредактированные сообщения на наличие нарушений"""
        await self.on_message(after)
    
    @commands.command(name='blacklist')
    @commands.has_permissions(administrator=True)
    async def blacklist_user(self, ctx, user: discord.Member, *, reason: str = "Не указана"):
        """Добавляет пользователя в черный список
        
        Параметры:
        user: Упоминание пользователя или его ID
        reason: Причина добавления в ЧС
        """
        if str(user.id) in self.blacklist['users']:
            await ctx.send(f"❌ {user.mention} уже находится в черном списке.")
            return
            
        self.blacklist['users'].append(str(user.id))
        self._save_blacklist()
        
        await ctx.send(f"✅ {user.mention} добавлен в черный список.\nПричина: {reason}")
        await self.log_action(
            ctx.guild,
            f"Пользователь {user} ({user.id}) добавлен в ЧС.\n"
            f"Модератор: {ctx.author}\n"
            f"Причина: {reason}"
        )
    
    @commands.command(name='unblacklist')
    @commands.has_permissions(administrator=True)
    async def unblacklist_user(self, ctx, user: discord.Member):
        """Удаляет пользователя из черного списка
        
        Параметры:
        user: Упоминание пользователя или его ID
        """
        if str(user.id) not in self.blacklist['users']:
            await ctx.send(f"❌ {user.mention} не найден в черном списке.")
            return
            
        self.blacklist['users'].remove(str(user.id))
        self._save_blacklist()
        
        await ctx.send(f"✅ {user.mention} удален из черного списка.")
        await self.log_action(
            ctx.guild,
            f"Пользователь {user} ({user.id}) удален из ЧС.\n"
            f"Модератор: {ctx.author}"
        )
    
    def contains_invite(self, content: str) -> bool:
        """Check if message contains unauthorized invite links"""
        from config import ALLOWED_INVITE_DOMAINS
        
        # Find all potential invite links
        invites = self.invite_regex.findall(content)
        if not invites:
            return False
            
        # Check if any invite is not in the allowed domains
        for invite in invites:
            if not any(domain in invite for domain in ALLOWED_INVITE_DOMAINS):
                return True
        return False
    
    async def has_bypass_permission(self, member: discord.Member) -> bool:
        """Check if member has permission to bypass protection"""
        from config import ADMIN_ROLES, MODERATOR_ROLES
        
        # Check admin or moderator roles
        if any(role.id in ADMIN_ROLES + MODERATOR_ROLES for role in member.roles):
            return True
            
        # Check for administrator permission
        return member.guild_permissions.administrator
    
    async def handle_invite_violation(self, message: discord.Message) -> None:
        """Обработка нарушения правил пригласительных ссылок"""
        try:
            # Check if bot has permission to manage messages
            if not message.channel.permissions_for(message.guild.me).manage_messages:
                await self.log_action(
                    message.guild,
                    f"❌ Недостаточно прав для удаления сообщения с приглашением\n"
                    f"Пользователь: {message.author} ({message.author.id})\n"
                    f"Канал: {message.channel.mention}\n"
                    f"Сообщение: {message.content}"
                )
                return
                
            # Delete the message with the invite
            await message.delete()
            
            # Send a warning to the user
            try:
                warning = await message.channel.send(
                    f"{message.author.mention}, отправка пригласительных ссылок запрещена на этом сервере!",
                    delete_after=10.0
                )
            except discord.Forbidden:
                pass  # Can't send messages in this channel
            
            # Try to mute the user
            try:
                # Check if we have mute role set up
                mute_role = discord.utils.get(message.guild.roles, name="Muted")
                
                if mute_role and message.guild.me.guild_permissions.manage_roles:
                    # Check if user already has the mute role
                    if mute_role not in message.author.roles:
                        await message.author.add_roles(mute_role, reason="Автоматический мут за пригласительную ссылку")
                        mute_msg = "Пользователь получил мут"
                    else:
                        mute_msg = "Пользователь уже в муте"
                else:
                    mute_msg = "Роль Muted не найдена или недостаточно прав"
            except Exception as e:
                mute_msg = f"Ошибка при выдаче мута: {str(e)}"
            
            # Log the action
            await self.log_action(
                message.guild,
                f"Удалена пригласительная ссылка от {message.author} в {message.channel.mention}\n"
                f"{mute_msg}\n"
                f"Сообщение: {message.content[:150]}{'...' if len(message.content) > 150 else ''}"
            )
            
        except discord.Forbidden as e:
            await self.log_action(
                message.guild,
                f"❌ Ошибка при обработке пригласительной ссылки: {str(e)}\n"
                f"Пользователь: {message.author} ({message.author.id})\n"
                f"Канал: {message.channel.mention}"
            )
    
    async def log_action(self, guild: discord.Guild, message: str, level: str = "info") -> None:
        """Логирование действий модерации в указанный канал
        
        Параметры:
        guild: Объект сервера
        message: Сообщение для логирования
        level: Уровень важности (info, warning, error)
        """
        from config import LOG_CHANNEL_ID
        
        if not LOG_CHANNEL_ID:
            return
            
        try:
            channel = guild.get_channel(int(LOG_CHANNEL_ID))
            if not channel or not isinstance(channel, discord.TextChannel):
                print(f"Не удалось найти канал для логов: {LOG_CHANNEL_ID}")
                return
                
            if not channel.permissions_for(guild.me).send_messages:
                print(f"Нет прав на отправку сообщений в канал логов: {channel.name}")
                return
                
            # Определяем цвет в зависимости от уровня важности
            color = {
                'info': discord.Color.blue(),
                'warning': discord.Color.orange(),
                'error': discord.Color.red()
            }.get(level.lower(), discord.Color.greyple())
            
            # Создаем эмбед
            embed = discord.Embed(
                title="🛡️ Модерация" if level == 'info' else f"⚠️ {level.upper()}",
                description=message,
                color=color,
                timestamp=discord.utils.utcnow()
            )
            
            # Добавляем футер с информацией о боте
            embed.set_footer(text=f"ID: {guild.me.id} • {guild.me.name}")
            
            await channel.send(embed=embed)
            
        except Exception as e:
            print(f"Ошибка при логировании: {e}")

async def setup(bot):
    await bot.add_cog(Moderation(bot))

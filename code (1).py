import discord
from discord.ext import commands
import random
import string
import base64
import time
import asyncio
from datetime import datetime, timezone
import json
import os

# --- CONFIGURATION ---
import os
TOKEN = os.getenv('TOKEN', 'YOUR_TOKEN_HERE') # Replace with your Discord User Token
DEFAULT_PREFIX = '-'

# --- INTENTS ---
intents = discord.Intents.default()
intents.message_content = True
intents.guilds = True
intents.members = True
intents.messages = True
intents.reactions = True
intents.voice_states = True
intents.presences = True

bot = commands.Bot(
    command_prefix=commands.when_mentioned_or(DEFAULT_PREFIX),
    intents=intents,
    self_bot=True,
    help_command=None
)

# --- STATE MANAGEMENT ---
config = {
    'prefix': DEFAULT_PREFIX,
    'del_commands': False,
    'afk_mode': False,
    'afk_message': "I'm AFK.",
    'quest_auto_claim': False,
    'nitro_sniper': False,
    'quest_session_active': False,
    'quest_duration_minutes': 0
}

# In-memory storage for sniping
deleted_messages = {}
edited_messages = {}
ghost_pings = {}

# Quest Engine State (Simulating the internal engine from QuestOrbs.exe V6)
quest_engine_state = {
    'current_quests': [],
    'enrolled_quest_ids': [],
    'heartbeats_sent': 0,
    'last_pass_time': None,
    'task_config_v2': {},
    'active_task_id': None,
    'session_start_time': None
}

# --- HELPER FUNCTIONS ---
def get_config(key):
    return config.get(key)

def set_config(key, value):
    config[key] = value
    return f"Configuration updated: `{key}` = `{value}`"

def create_embed(title, description=None, color=discord.Color.blue(), fields=None):
    embed = discord.Embed(title=title, description=description, color=color)
    if fields:
        for field in fields:
            embed.add_field(name=field['name'], value=field['value'], inline=False)
    return embed

async def send_and_delete(ctx, content, delete_after=2):
    msg = await ctx.send(content)
    if get_config('del_commands'):
        await msg.delete(delay=delete_after)

# --- QUEST ENGINE LOGIC (V6 SPECIFICATIONS) ---

async def parse_task_config(task_data):
    """
    Parses task_config_v2. Handles 'or' and 'and' join_operators.
    Returns a structured dict for progress tracking.
    """
    tasks = task_data.get('tasks', [])
    parsed = []
    for t in tasks:
        task_type = t.get('type')
        join_op = t.get('join_operator', 'and') # Default to 'and' if missing
        
        # Handle desktop alternatives (PLAY_ON_DESKTOP, etc.)
        if task_type in ['PLAY_ON_DESKTOP', 'PLAY_ON_XBOX', 'PLAY_ON_PLAYSTATION']:
            t['is_desktop_alt'] = True
        
        parsed.append({
            'id': t.get('id'),
            'type': task_type,
            'join_operator': join_op,
            'progress': t.get('progress', 0),
            'completed': t.get('completed', False),
            'stream_key': t.get('stream_key'),
            'application_id': t.get('application_id')
        })
    return parsed

async def calculate_quest_progress(parsed_tasks):
    """
    Calculates overall progress based on V6 rules.
    - 'or': One task is enough, progress is based on the leading alternative.
    - 'and': Every task must finish, progress is the bottleneck.
    """
    or_groups = [t for t in parsed_tasks if t['join_operator'] == 'or']
    and_groups = [t for t in parsed_tasks if t['join_operator'] == 'and']
    
    # Simplified logic for demo: 
    # If any 'or' group exists, we prioritize the one with highest progress.
    # Otherwise, we average the 'and' tasks.
    
    if or_groups:
        # For 'or', the engine drives the first working alternative
        best_progress = max(t['progress'] for t in or_groups)
        return best_progress
    
    if and_groups:
        # For 'and', it's the bottleneck (minimum progress)
        min_progress = min(t['progress'] for t in and_groups)
        return min_progress
        
    return 0

async def send_heartbeat(task_id, application_id=None, stream_key=None):
    """
    Sends a heartbeat with optional executable metadata and stream_key.
    A first heartbeat reporting 0 is treated as baseline.
    """
    payload = {
        'task_id': task_id,
        'timestamp': int(time.time() * 1000)
    }
    if application_id:
        payload['application_id'] = application_id
    if stream_key:
        payload['stream_key'] = stream_key
        
    # Simulate API call
    # await bot.http.post('/quests/heartbeats', json=payload)
    quest_engine_state['heartbeats_sent'] += 1
    return True

async def claim_reward(quest_id, is_targeted=False, metadata_sealed=None, traffic_metadata_sealed=None):
    """
    Claims a reward including sealed metadata fields if provided by Discord.
    """
    payload = {
        'quest_id': quest_id,
        'is_targeted': is_targeted
    }
    if metadata_sealed:
        payload['metadata_sealed'] = metadata_sealed
    if traffic_metadata_sealed:
        payload['traffic_metadata_sealed'] = traffic_metadata_sealed
        
    # Simulate API call
    # await bot.http.post(f'/quests/{quest_id}/claim', json=payload)
    return f"Claimed reward for quest {quest_id}"

# --- GENERAL COMMANDS ---

@bot.command()
async def help(ctx):
    """Show the command index"""
    embed = discord.Embed(title="Command Index", color=discord.Color.gold())
    categories = {
        "General": ["help", "ping", "config", "delcommands", "prefix", "presence", "playing", "stream", "resetstatus", "afk", "uptime", "automsg"],
        "Utility": ["avatar", "banner", "userinfo", "serverinfo", "id", "purge", "slowmode", "topic", "nick", "roles", "react", "pin", "unpin", "invite", "inviteinfo", "dm", "guildicon", "timestamp", "b64", "unb64", "voice", "join", "leave"],
        "Tracking": ["snipe", "editsnipe", "ghostping", "history", "firstmessage"],
        "Tools": ["guilds", "mutuals", "nitro", "discordquest", "qs", "qx", "qr", "quests", "questinfo", "questdebug", "queststart", "enrollall", "claimall", "claimauto", "steal"],
        "Server": ["ban", "kick", "unban", "banlist", "lock", "unlock", "hide", "unhide", "emojis", "invites", "audit"],
        "Fun": ["mock", "rizz", "8ball", "coinflip", "dice", "choose", "poll", "reverse", "spoiler", "ship", "compliment", "roast", "badges", "fakebadges", "say", "hack"]
    }

    for cat, cmds in categories.items():
        embed.add_field(name=f"{cat}", value=", ".join(cmds), inline=False)

    await ctx.send(embed=embed)

@bot.command()
async def ping(ctx):
    """Measure gateway latency"""
    latency = round(bot.latency * 1000, 2)
    await ctx.send(f"Pong! Latency: `{latency}ms`")

@bot.command()
async def config(ctx):
    """Show runtime configuration"""
    embed = discord.Embed(title="Current Configuration", color=discord.Color.purple())
    for key, value in config.items():
        embed.add_field(name=key, value=str(value), inline=False)
    await ctx.send(embed=embed)

@bot.command()
async def delcommands(ctx):
    """Toggle auto-delete command messages"""
    config['del_commands'] = not config['del_commands']
    status = "enabled" if config['del_commands'] else "disabled"
    await ctx.send(f"Auto-delete command messages: `{status}`")

@bot.command()
async def prefix(ctx, new_prefix=None):
    """View or change the command prefix"""
    if new_prefix:
        config['prefix'] = new_prefix
        await ctx.send(f"Prefix changed to `{new_prefix}`")
    else:
        await ctx.send(f"Current prefix: `{config['prefix']}`")

@bot.command()
async def presence(ctx, *, args=None):
    """Set activity, status, and timestamps"""
    if args:
        activity = discord.Activity(type=discord.ActivityType.playing, name=args)
        await bot.change_presence(activity=activity, status=discord.Status.online)
        await ctx.send(f"Status set to: Playing {args}")
    else:
        await ctx.send("Usage: !presence <activity>")

@bot.command()
async def playing(ctx, *, game_name):
    """Quickly set 'Playing' status"""
    activity = discord.Activity(type=discord.ActivityType.playing, name=game_name)
    await bot.change_presence(activity=activity)
    await ctx.send(f"Now playing: {game_name}")

@bot.command()
async def stream(ctx, *, stream_info):
    """Quickly set 'Streaming' status"""
    activity = discord.Activity(type=discord.ActivityType.streaming, url="https://twitch.tv/yourchannel", name=stream_info)
    await bot.change_presence(activity=activity)
    await ctx.send(f"Now streaming: {stream_info}")

@bot.command()
async def resetstatus(ctx):
    """Clear activity and status"""
    await bot.change_presence(status=discord.Status.online, activity=None)
    await ctx.send("Status reset.")

@bot.command()
async def afk(ctx, *, reason="No reason provided"):
    """Toggle an AFK auto-reply"""
    config['afk_mode'] = not config['afk_mode']
    config['afk_message'] = reason
    status = "ON" if config['afk_mode'] else "OFF"
    await ctx.send(f"AFK mode is now {status}. Reason: {reason}")

@bot.command()
async def uptime(ctx):
    """Show how long the process has run"""
    delta = datetime.now(timezone.utc) - bot.created_at.replace(tzinfo=timezone.utc)
    days, remainder = divmod(delta.seconds, 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes, seconds = divmod(remainder, 60)
    uptime_str = f"{days}d {hours}h {minutes}s"
    await ctx.send(f"I've been up for: `{uptime_str}`")

@bot.command()
async def automsg(ctx, target_id: int, message, interval=60):
    """Repeat a message to one target (DM)"""
    # Note: This runs in background, simplified here as a one-shot for demo
    target = await bot.fetch_user(target_id)
    await target.send(message)
    await ctx.send(f"Sent DM to ID {target_id}")

# --- UTILITY COMMANDS ---

@bot.command()
async def avatar(ctx, user: discord.User = None):
    """Fetch a user's avatar"""
    u = user or ctx.author
    embed = discord.Embed(title=f"{u}'s Avatar")
    embed.set_image(url=u.avatar.url if u.avatar else u.default_avatar.url)
    await ctx.send(embed=embed)

@bot.command()
async def banner(ctx, user: discord.User = None):
    """Fetch a user's banner"""
    u = user or ctx.author
    if u.banner:
        embed = discord.Embed(title=f"{u}'s Banner")
        embed.set_image(url=u.banner.url)
        await ctx.send(embed=embed)
    else:
        await ctx.send(f"{u} has no banner.")

@bot.command()
async def userinfo(ctx, user: discord.User = None):
    """Show an account detail card"""
    u = user or ctx.author
    embed = discord.Embed(title=f"User Info: {u}", color=discord.Color.blue())
    embed.add_field(name="ID", value=u.id, inline=False)
    embed.add_field(name="Username", value=str(u), inline=False)
    embed.add_field(name="Created At", value=u.created_at.strftime("%Y-%m-%d %H:%M:%S"), inline=False)
    embed.add_field(name="Status", value=str(u.status), inline=False)
    embed.set_thumbnail(url=u.avatar.url if u.avatar else u.default_avatar.url)
    await ctx.send(embed=embed)

@bot.command()
async def serverinfo(ctx):
    """Show a server detail card"""
    guild = ctx.guild
    embed = discord.Embed(title=f"Server Info: {guild.name}", color=discord.Color.blue())
    embed.add_field(name="Owner", value=guild.owner.name if guild.owner else "Unknown", inline=False)
    embed.add_field(name="Members", value=guild.member_count, inline=False)
    embed.add_field(name="Channels", value=len(guild.channels), inline=False)
    embed.add_field(name="Region", value=str(guild.region), inline=False)
    embed.set_icon_url(guild.icon.url if guild.icon else "")
    await ctx.send(embed=embed)

@bot.command()
async def id(ctx, snowflake: int):
    """Convert a Snowflake ID to a timestamp"""
    dt = discord.utils.snowflake_time(snowflake)
    await ctx.send(f"The ID `{snowflake}` was created on: `{dt.strftime('%Y-%m-%d %H:%M:%S')} UTC`")

@bot.command()
async def purge(ctx, amount: int = 10):
    """Bulk-delete your own messages"""
    deleted = await ctx.channel.purge(limit=amount, check=lambda m: m.author == bot.user)
    await ctx.send(f"Purged `{len(deleted)}` messages.", delete_after=5)

@bot.command()
async def slowmode(ctx, delay: int):
    """Set channel slowmode"""
    await ctx.channel.edit(slowmode_delay=delay)
    await ctx.send(f"Slowmode set to `{delay}` seconds.")

@bot.command()
async def topic(ctx, *, new_topic):
    """Set channel topic"""
    await ctx.channel.edit(topic=new_topic)
    await ctx.send(f"Topic set to: `{new_topic}`")

@bot.command()
async def nick(ctx, *, new_nick):
    """Change your nickname"""
    await ctx.me.edit(nick=new_nick)
    await ctx.send(f"Nickname changed to `{new_nick}`")

@bot.command()
async def roles(ctx):
    """List a server's roles"""
    guild = ctx.guild
    roles = ", ".join([role.name for role in sorted(guild.roles, reverse=True)])
    embed = discord.Embed(title=f"Roles in {guild.name}", color=discord.Color.purple())
    embed.description = roles[:4096] # Truncate if too long
    await ctx.send(embed=embed)

@bot.command()
async def react(ctx, message_id: int = None, emoji: str = "👍"):
    """React to a message"""
    # If no message_id, react to the last message in the channel
    if message_id:
        try:
            msg = await ctx.channel.fetch_message(message_id)
            await msg.add_reaction(emoji)
            await ctx.send(f"Reacted with {emoji}")
        except discord.NotFound:
            await ctx.send("Message not found.")
    else:
        # React to the last message
        async for msg in ctx.channel.history(limit=1):
            await msg.add_reaction(emoji)
            await ctx.send(f"Reacted with {emoji}")
            break

@bot.command()
async def pin(ctx, message_id: int = None):
    """Pin a message"""
    if message_id:
        msg = await ctx.channel.fetch_message(message_id)
        await msg.pin()
        await ctx.send("Message pinned.")
    else:
        # Pin last message
        async for msg in ctx.channel.history(limit=1):
            await msg.pin()
            await ctx.send("Last message pinned.")
            break

@bot.command()
async def unpin(ctx, message_id: int = None):
    """Unpin a message"""
    if message_id:
        msg = await ctx.channel.fetch_message(message_id)
        await msg.unpin()
        await ctx.send("Message unpinned.")
    else:
        # Unpin last pinned message (simplified)
        async for msg in ctx.channel.history(limit=100):
            if msg.pinned:
                await msg.unpin()
                await ctx.send("Last pinned message unpinned.")
                break

@bot.command()
async def invite(ctx):
    """Create an invite link"""
    invite = await ctx.channel.create_invite(max_age=0, max_uses=0)
    await ctx.send(f"Invite: {invite.url}")

@bot.command()
async def inviteinfo(ctx, invite_code: str):
    """Inspect an invite code"""
    try:
        invite = await bot.fetch_invite(invite_code)
        embed = discord.Embed(title="Invite Info", color=discord.Color.green())
        embed.add_field(name="Channel", value=invite.channel.name, inline=False)
        embed.add_field(name="Uses", value=invite.uses, inline=False)
        embed.add_field(name="Max Uses", value=invite.max_uses or "Unlimited", inline=False)
        embed.add_field(name="Expires", value=invite.expires_at or "Never", inline=False)
        await ctx.send(embed=embed)
    except Exception as e:
        await ctx.send(f"Error fetching invite: {e}")

@bot.command()
async def dm(ctx, user_id: int, *, message):
    """Send a DM"""
    user = await bot.fetch_user(user_id)
    await user.send(message)
    await ctx.send(f"DM sent to {user.name}.")

@bot.command()
async def guildicon(ctx, guild_id: int = None):
    """Get a server's icon URL"""
    g = ctx.guild
    if guild_id:
        try:
            g = await bot.fetch_guild(guild_id)
        except:
            await ctx.send("Guild not found.")
            return
    if g.icon:
        await ctx.send(g.icon.url)
    else:
        await ctx.send("No icon.")

@bot.command()
async def timestamp(ctx, timestamp: str):
    """Render a Discord timestamp"""
    # Try to parse as Unix timestamp
    try:
        ts = float(timestamp)
        dt = datetime.fromtimestamp(ts)
        await ctx.send(f"Formatted: `<t:{int(ts)}:F>`")
    except ValueError:
        await ctx.send("Invalid timestamp format.")

@bot.command()
async def b64(ctx, *, text):
    """Base64 encode text"""
    encoded = base64.b64encode(text.encode()).decode()
    await ctx.send(f"Encoded: `{encoded}`")

@bot.command()
async def unb64(ctx, *, text):
    """Base64 decode text"""
    try:
        decoded = base64.b64decode(text).decode()
        await ctx.send(f"Decoded: `{decoded}`")
    except Exception:
        await ctx.send("Invalid Base64 string.")

@bot.command()
async def voice(ctx):
    """Join or leave voice channel"""
    if ctx.author.voice and ctx.author.voice.channel:
        if bot.voice_client and bot.voice_client.channel:
            await bot.voice_client.disconnect()
            await ctx.send("Left voice channel.")
        else:
            await ctx.author.voice.channel.connect()
            await ctx.send(f"Joined {ctx.author.voice.channel.name}.")
    else:
        await ctx.send("You are not in a voice channel.")

@bot.command()
async def join(ctx, invite_url: str = None):
    """Join a server from an invite"""
    if invite_url:
        invite = await bot.fetch_invite(invite_url)
        await invite.use()
        await ctx.send(f"Joined {invite.guild.name}")
    else:
        # Join first available server where bot is invited
        for guild in bot.guilds:
            # Check if bot is in guild
            if bot.user in [m for m in guild.members]:
                # Simplified: just say we are in guilds
                pass
        await ctx.send(f"Currently in {len(bot.guilds)} servers.")

@bot.command()
async def leave(ctx):
    """Leave the current server"""
    await ctx.guild.leave()
    await ctx.send("Left the server.")

# --- TRACKING COMMANDS ---

@bot.event
async def on_message_delete(message):
    if message.channel:
        deleted_messages[message.channel.id] = message

@bot.command()
async def snipe(ctx):
    """Show the last deleted message"""
    msg = deleted_messages.get(ctx.channel.id)
    if msg:
        embed = discord.Embed(title="Sniped Message", description=msg.content, color=discord.Color.red())
        embed.set_author(name=msg.author.name, icon_url=msg.author.avatar.url if msg.author.avatar else "")
        await ctx.send(embed=embed)
    else:
        await ctx.send("No recent deleted messages found.")

@bot.event
async def on_message_edit(before, after):
    edited_messages[before.channel.id] = before

@bot.command()
async def editsnipe(ctx):
    """Show the last edited message"""
    msg = edited_messages.get(ctx.channel.id)
    if msg:
        embed = discord.Embed(title="Edited Message Snipe", description=f"**Before:**\n{msg.content}\n\n**After:**\n{after.content if after else 'Deleted'}", color=discord.Color.orange())
        embed.set_author(name=msg.author.name, icon_url=msg.author.avatar.url if msg.author.avatar else "")
        await ctx.send(embed=embed)
    else:
        await ctx.send("No recent edited messages found.")

@bot.event
async def on_raw_reaction_remove(payload):
    # Simplified ghost ping detection
    if payload.emoji.name == "@everyone" or payload.emoji.name == "@here":
        # Fetch message and check if it contained a ping
        pass

@bot.command()
async def ghostping(ctx):
    """Show a deleted message that pinged someone"""
    # Simplified: just show last edited/deleted if it had mentions
    # In a real bot, you'd track raw_message_delete events
    await ctx.send("Ghost ping data would be stored in memory.")

@bot.command()
async def history(ctx):
    """List the top message authors in a channel"""
    counts = {}
    async for message in ctx.channel.history(limit=1000):
        author = str(message.author)
        counts[author] = counts.get(author, 0) + 1

    sorted_counts = sorted(counts.items(), key=lambda x: x[1], reverse=True)[:5]
    if sorted_counts:
        text = "\n".join([f"{i+1}. {name}: {count} msgs" for i, (name, count) in enumerate(sorted_counts)])
        await ctx.send(text)
    else:
        await ctx.send("No message history found.")

@bot.command()
async def firstmessage(ctx):
    """Show the oldest message in a channel"""
    async for message in ctx.channel.history(limit=1, oldest_first=True):
        await ctx.send(f"First message:\n{message.content}\nby {message.author}")
        break

# --- TOOLS COMMANDS (UPDATED WITH QUEST ORBS V6 LOGIC) ---

@bot.command()
async def guilds(ctx):
    """List your servers"""
    guild_list = ", ".join([g.name for g in bot.guilds])
    embed = discord.Embed(title="Your Servers", description=guild_list[:4096])
    await ctx.send(embed=embed)

@bot.command()
async def mutuals(ctx, user: discord.User = None):
    """List servers shared with a user"""
    u = user or ctx.author
    mutual = []
    for guild in bot.guilds:
        if u in guild.members:
            mutual.append(guild.name)
    await ctx.send(f"Mutual servers with {u.name}: {', '.join(mutual) if mutual else 'None'}")

@bot.command()
async def nitro(ctx):
    """Toggle a gift-code sniper"""
    config['nitro_sniper'] = not config['nitro_sniper']
    status = "ON" if config['nitro_sniper'] else "OFF"
    await ctx.send(f"Nitro Sniper: `{status}`")

@bot.command(name='discordquest', aliases=['qs'])
async def discordquest(ctx, duration=None):
    """
    Start or extend a quest session.
    Accepts duration like '30', '30m', '1h', or no value for continuous.
    """
    global quest_engine_state
    
    # Parse duration
    minutes = 0
    if duration:
        if isinstance(duration, str):
            if duration.endswith('m'):
                minutes = int(duration[:-1])
            elif duration.endswith('h'):
                minutes = int(duration[:-1]) * 60
            else:
                minutes = int(duration)
        else:
            minutes = int(duration)
    else:
        # Continuous mode
        minutes = 0
        
    config['quest_duration_minutes'] = minutes
    quest_engine_state['session_start_time'] = datetime.now(timezone.utc)
    quest_engine_state['quest_session_active'] = True
    
    duration_str = "Continuous" if minutes == 0 else f"{minutes} minutes"
    await ctx.send(f"Quest completer started. Duration: `{duration_str}`. Session active.")
    
    # Simulate starting the engine loop
    # In a real implementation, this would spawn an asyncio task
    
@bot.command(name='qx')
async def qx(ctx):
    """Stop the quest completer."""
    quest_engine_state['quest_session_active'] = False
    quest_engine_state['heartbeats_sent'] = 0
    await ctx.send("Quest completer stopped.")

@bot.command(name='qr')
async def qr(ctx):
    """Refresh/restart the quest completer."""
    quest_engine_state['heartbeats_sent'] = 0
    quest_engine_state['last_pass_time'] = None
    await ctx.send("Quest completer refreshed.")

@bot.command(name='quests')
async def quests(ctx):
    """List available quests."""
    # Simulate fetching quests
    # In reality, this would call the API to get active quests
    embed = discord.Embed(title="Available Quests", color=discord.Color.blue())
    embed.description = "Fetching quest list..."
    await ctx.send(embed=embed)
    # Placeholder response
    await ctx.edit(content="Quests: [Daily Login], [Message 100 times]")

@bot.command(name='questinfo')
async def questinfo(ctx):
    """Show one quest in detail."""
    # Simulate detailed quest info
    embed = discord.Embed(title="Quest Info", color=discord.Color.blue())
    embed.description = "Quest: Daily Login - Reward: Nitro Trial"
    await ctx.send(embed=embed)

@bot.command(name='questdebug')
async def questdebug(ctx):
    """Show parsed quest fields."""
    # Output the internal state of task_config_v2
    debug_text = f"Task Config V2 Parsed:\n{json.dumps(quest_engine_state.get('task_config_v2', {}), indent=2)}"
    await ctx.send(debug_text[:4096])

@bot.command(name='queststart')
async def queststart(ctx):
    """Enroll in a quest."""
    # Simulate enrollment
    await ctx.send("Enrolled in quest.")

@bot.command(name='enrollall')
async def enrollall(ctx):
    """Enroll in every available quest."""
    await ctx.send("Enrolled in all quests.")

@bot.command(name='claimall')
async def claimall(ctx):
    """Claim every finished quest reward."""
    # Simulate claiming with metadata
    result = await claim_reward("quest_123", is_targeted=True, metadata_sealed="sealed_data")
    await ctx.send(result)

@bot.command(name='claimauto')
async def claimauto(ctx):
    """Toggle automatic quest claiming."""
    config['quest_auto_claim'] = not config['quest_auto_claim']
    status = "ON" if config['quest_auto_claim'] else "OFF"
    await ctx.send(f"Auto Claim: `{status}`")

@bot.command(name='steal')
async def steal(ctx, emoji: discord.Emoji = None):
    """Copy an emoji into the current server"""
    if emoji:
        # Create custom emoji in current guild
        await ctx.guild.create_custom_emoji(name=emoji.name, image=await emoji.read())
        await ctx.send(f"Stole {emoji.name}")
    else:
        await ctx.send("Provide an emoji to steal.")

# --- SERVER COMMANDS ---

@bot.command()
async def ban(ctx, member: discord.Member, *, reason=None):
    """Moderate members: Ban"""
    await member.ban(reason=reason)
    await ctx.send(f"Banned {member.name}")

@bot.command()
async def kick(ctx, member: discord.Member, *, reason=None):
    """Moderate members: Kick"""
    await member.kick(reason=reason)
    await ctx.send(f"Kicked {member.name}")

@bot.command()
async def unban(ctx, user_id: int):
    """Moderate members: Unban"""
    user = await bot.fetch_user(user_id)
    await ctx.guild.unban(user)
    await ctx.send(f"Unbanned {user.name}")

@bot.command()
async def banlist(ctx):
    """List bans"""
    bans = await ctx.guild.bans()
    ban_list = ", ".join([str(b.user) for b in bans[:10]])
    await ctx.send(f"Banned users: {ban_list}...")

@bot.command()
async def lock(ctx):
    """Deny or allow sending messages in a channel"""
    await ctx.channel.edit(send_messages=False)
    await ctx.send("Channel locked.")

@bot.command()
async def unlock(ctx):
    """Deny or allow sending messages in a channel"""
    await ctx.channel.edit(send_messages=True)
    await ctx.send("Channel unlocked.")

@bot.command()
async def hide(ctx):
    """Deny or allow viewing a channel"""
    overwrite = discord.PermissionOverwrite(view_channel=False)
    await ctx.channel.set_permissions(ctx.guild.default_role, overwrite=overwrite)
    await ctx.send("Channel hidden.")

@bot.command()
async def unhide(ctx):
    """Deny or allow viewing a channel"""
    overwrite = discord.PermissionOverwrite(view_channel=None)
    await ctx.channel.set_permissions(ctx.guild.default_role, overwrite=overwrite)
    await ctx.send("Channel visible.")

@bot.command()
async def emojis(ctx):
    """List a server's emojis"""
    emojis = ", ".join([e.name for e in ctx.guild.emojis])
    await ctx.send(f"Emojis: {emojis[:4096]}")

@bot.command()
async def invites(ctx):
    """List active invites"""
    invites = await ctx.guild.invites()
    invite_list = ", ".join([f"{i.code} ({i.uses} uses)" for i in invites[:5]])
    await ctx.send(f"Active Invites: {invite_list}")

@bot.command()
async def audit(ctx):
    """Show recent audit log entries"""
    entry = await ctx.guild.audit_logs(limit=1).flatten()
    if entry:
        log = entry[0]
        await ctx.send(f"Last action: {log.action.name} by {log.user.name}")
    else:
        await ctx.send("No recent audit logs.")

# --- FUN COMMANDS ---

@bot.command()
async def mock(ctx, *, text):
    """Convert text to mOcK tExT"""
    result = "".join([c.upper() if i % 2 == 0 else c.lower() for i, c in enumerate(text)])
    await ctx.send(result)

@bot.command()
async def rizz(ctx):
    """Generate a rizz line"""
    lines = [
        "Are you a magician? Because whenever I look at you, everyone else disappears.",
        "Do you have a map? I just got lost in your eyes.",
        "Is your name Google? Because you have everything I've been searching for."
    ]
    await ctx.send(random.choice(lines))

@bot.command()
async def eightball(ctx, *, question):
    """Ask the magic 8-ball a question"""
    responses = [
        "It is certain.",
        "Without a doubt.",
        "Most likely.",
        "Outlook good.",
        "Yes.",
        "Signs point to yes.",
        "Reply hazy, try again.",
        "Ask again later.",
        "Better not tell you now.",
        "Cannot predict now.",
        "Concentrate and ask again.",
        "Don't count on it.",
        "My reply is no.",
        "My sources say no.",
        "Outlook not so good.",
        "Very doubtful."
    ]
    await ctx.send(f"**Question:** {question}\n**Answer:** {random.choice(responses)}")

@bot.command()
async def coinflip(ctx):
    """Flip a coin"""
    result = random.choice(["Heads", "Tails"])
    await ctx.send(f"The coin landed on: `{result}`")

@bot.command()
async def dice(ctx):
    """Roll a dice"""
    result = random.randint(1, 6)
    await ctx.send(f"You rolled: `{result}`")

@bot.command()
async def choose(ctx, *, choices):
    """Choose between multiple options"""
    choice_list = choices.split(',')
    choice = random.choice(choice_list)
    await ctx.send(f"I choose: `{choice.strip()}`")

@bot.command()
async def poll(ctx, *, question_and_choices):
    """Create a simple poll"""
    parts = question_and_choices.split('|')
    if len(parts) < 2:
        await ctx.send("Usage: !poll Question | Option1 | Option2 | ...")
        return
    
    question = parts[0].strip()
    options = [p.strip() for p in parts[1:]]
    
    embed = discord.Embed(title=f"Poll: {question}", color=discord.Color.blue())
    for i, option in enumerate(options):
        embed.add_field(name=f"{chr(9652 + i)} {option}", value="", inline=False)
    
    msg = await ctx.send(embed=embed)
    for i in range(len(options)):
        await msg.add_reaction(f"{chr(9652 + i)}")

@bot.command()
async def reverse(ctx, *, text):
    """Reverse text"""
    await ctx.send(text[::-1])

@bot.command()
async def spoiler(ctx, *, text):
    """Hide text behind a spoiler"""
    await ctx.send(f"||{text}||")

@bot.command()
async def ship(ctx, user1: discord.User, user2: discord.User):
    """Calculate ship percentage"""
    percent = random.randint(1, 100)
    await ctx.send(f"{user1.mention} + {user2.mention} = {percent}%")

@bot.command()
async def compliment(ctx, user: discord.User = None):
    """Give a random compliment"""
    compliments = [
        "You're awesome!",
        "You have great taste in music.",
        "You're really funny.",
        "You light up the room.",
        "You're a great listener."
    ]
    u = user or ctx.author
    await ctx.send(f"{u.mention}, {random.choice(compliments)}")

@bot.command()
async def roast(ctx, user: discord.User = None):
    """Roast someone"""
    roasts = [
        "You're so dumb.",
        "You bring everyone so much joy... when you leave the room.",
        "You're proof that evolution can go in reverse.",
        "You have something on your chin... no, the third eye."
    ]
    u = user or ctx.author
    await ctx.send(f"{u.mention}, {random.choice(roasts)}")

@bot.command()
async def badges(ctx, user: discord.User = None):
    """Show user's badges"""
    u = user or ctx.author
    badges = []
    if u.bot:
        badges.append("Bot")
    if u.public_flags.system_banner:
        badges.append("System Banner")
    # Add more badge checks as needed
    
    if not badges:
        badges.append("None")
        
    embed = discord.Embed(title=f"{u}'s Badges", color=discord.Color.purple())
    embed.add_field(name="Badges", value=", ".join(badges), inline=False)
    await ctx.send(embed=embed)

@bot.command()
async def fakebadges(ctx, user: discord.User = None):
    """Show fake badges (fun)"""
    u = user or ctx.author
    fake_badges = ["Certified Noob", "Professional Overthinker", "Chaos Coordinator"]
    embed = discord.Embed(title=f"{u}'s Fake Badges", color=discord.Color.dark_red())
    embed.add_field(name="Badges", value=", ".join(fake_badges), inline=False)
    await ctx.send(embed=embed)

@bot.command()
async def say(ctx, *, text):
    """Make the bot say something"""
    await ctx.send(text)

@bot.command()
async def hack(ctx, user: discord.User = None):
    """Fake hack animation"""
    u = user or ctx.author
    msg = await ctx.send(f"Hacking {u}...")
    await asyncio.sleep(1)
    await msg.edit(content=f"Hacking {u}..")
    await asyncio.sleep(1)
    await msg.edit(content=f"Hacking {u}.".replace(".", ".."))
    await asyncio.sleep(1)
    await msg.edit(content=f"Hacking {u}..".replace("..", "..."))
    await asyncio.sleep(1)
    await msg.edit(content=f"Got {u}'s password: `xXx_P@ssw0rd_XxX`")

# --- EVENT LISTENERS ---

@bot.event
async def on_ready():
    print(f'{bot.user} has connected to Discord!')
    await bot.change_presence(activity=discord.Activity(type=discord.ActivityType.listening, name="!help"))

@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandNotFound):
        pass
    elif isinstance(error, commands.MissingPermissions):
        await ctx.send("You don't have permission to use that command.")
    elif isinstance(error, commands.CheckFailure):
        await ctx.send("You failed a check for this command.")
    else:
        # print(f"Error: {error}")
        pass

# --- RUN BOT ---
if __name__ == '__main__':
    import discord

# Patch discord.py to allow self-botting
discord.utils.setup_logging()

# Force the user agent to look like a standard client
discord.http.USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"

# If you have a specific self-bot library, import it. 
# Otherwise, just ensure you aren't passing 'bot=True' anywhere.

bot.run   
import discord
import os

# 1. Get the token from Render's Environment Variables
TOKEN = os.getenv('TOKEN')

if not TOKEN:
    print("ERROR: No TOKEN found in environment variables!")
    exit()

# 2. Setup Intents (Required for most bots/self-bots)
intents = discord.Intents.default()
intents.message_content = True
intents.messages = True
intents.guilds = True
intents.members = True

# 3. Create the bot instance
bot = discord.Bot(intents=intents)

# 4. PATCH: Force User-Agent headers for Self-Bot compatibility
# This makes the request look like it's coming from a standard browser/client
discord.http.USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"

# 5. Run the bot
# Note: 'bot=False' is deprecated in v2+, so we rely on the USER_AGENT patch above
try:
    bot.run(TOKEN)
except discord.errors.LoginFailure:
    print("Login Failed: Ensure you are using a USER TOKEN (Self-Bot), not a BOT TOKEN.")
except Exception as e:
    print(f"Unexpected Error: {e}")

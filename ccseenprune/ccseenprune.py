from __future__ import annotations

import contextlib
from typing import Optional

import discord
from redbot.core import Config, commands


class CCSeenPrune(commands.Cog):
	"""Prune a user's previous seen messages when they post a new one."""

	def __init__(self, bot: commands.Bot):
		self.bot = bot
		self.config = Config.get_conf(self, identifier=853217640117, force_registration=True)
		self.config.register_guild(
			enabled=True,
			channels={},
		)
		# Cache per (guild_id, channel_id, user_id): latest message id observed from that user
		self._latest_user_message: dict[tuple[int, int, int], int] = {}

	def _cache_key(self, guild_id: int, channel_id: int, user_id: int) -> tuple[int, int, int]:
		return guild_id, channel_id, user_id

	async def _is_channel_configured(self, guild: discord.Guild, channel_id: int) -> bool:
		channels = await self.config.guild(guild).channels()
		entry = channels.get(str(channel_id), {})
		return bool(entry.get("enabled", False))

	async def _has_intervening_other_user_message(
		self,
		channel: discord.TextChannel,
		author_id: int,
		previous_message_id: int,
		current_message_id: int,
	) -> bool:
		after_obj = discord.Object(id=previous_message_id)
		with contextlib.suppress(discord.Forbidden, discord.HTTPException):
			async for candidate in channel.history(limit=100, after=after_obj, before=discord.Object(id=current_message_id)):
				if candidate.author.id != author_id:
					return True
		return False

	async def _prune_previous_message_if_seen(self, message: discord.Message) -> None:
		if message.guild is None:
			return
		if not await self._is_channel_configured(message.guild, message.channel.id):
			return

		key = self._cache_key(message.guild.id, message.channel.id, message.author.id)
		previous_message_id = self._latest_user_message.get(key)
		# Always update to latest post first, so repeated posts move the window forward.
		self._latest_user_message[key] = message.id

		if previous_message_id is None or previous_message_id == message.id:
			return

		if not await self._has_intervening_other_user_message(
			message.channel,
			message.author.id,
			previous_message_id,
			message.id,
		):
			return

		with contextlib.suppress(discord.NotFound, discord.Forbidden, discord.HTTPException):
			old_message = await message.channel.fetch_message(previous_message_id)
			if old_message.author.id != message.author.id:
				return
			await old_message.delete()

	@commands.Cog.listener()
	async def on_message(self, message: discord.Message) -> None:
		if message.guild is None or message.author.bot:
			return
		if not await self.config.guild(message.guild).enabled():
			return

		# Deletion decision uses what has already been seen in-channel.
		await self._prune_previous_message_if_seen(message)

	@commands.Cog.listener()
	async def on_message_delete(self, message: discord.Message) -> None:
		if message.guild is None:
			return
		key = self._cache_key(message.guild.id, message.channel.id, message.author.id)
		if self._latest_user_message.get(key) == message.id:
			self._latest_user_message.pop(key, None)

	@commands.group(invoke_without_command=True)
	@commands.guild_only()
	@commands.admin_or_permissions(manage_messages=True)
	async def ccseenpruneset(self, ctx: commands.Context) -> None:
		"""Configure seen-gated auto-pruning behavior."""
		if ctx.invoked_subcommand is None:
			await ctx.send_help()

	@ccseenpruneset.command(name="enable")
	async def ccseenpruneset_enable(self, ctx: commands.Context) -> None:
		await self.config.guild(ctx.guild).enabled.set(True)
		await ctx.send("CCSeenPrune enabled.")

	@ccseenpruneset.command(name="disable")
	async def ccseenpruneset_disable(self, ctx: commands.Context) -> None:
		await self.config.guild(ctx.guild).enabled.set(False)
		await ctx.send("CCSeenPrune disabled.")

	@ccseenpruneset.command(name="channeladd")
	async def ccseenpruneset_channeladd(self, ctx: commands.Context, channel: discord.TextChannel) -> None:
		"""Enable pruning in a specific channel."""
		async with self.config.guild(ctx.guild).channels() as channels:
			entry = channels.get(str(channel.id), {})
			entry["enabled"] = True
			channels[str(channel.id)] = entry
		await ctx.send(f"Seen-prune enabled in {channel.mention}.")

	@ccseenpruneset.command(name="channelremove")
	async def ccseenpruneset_channelremove(self, ctx: commands.Context, channel: discord.TextChannel) -> None:
		"""Disable pruning in a specific channel."""
		async with self.config.guild(ctx.guild).channels() as channels:
			channels.pop(str(channel.id), None)
		await ctx.send(f"Seen-prune disabled in {channel.mention}.")

	@ccseenpruneset.command(name="channels")
	async def ccseenpruneset_channels(self, ctx: commands.Context) -> None:
		"""List configured channels."""
		channels = await self.config.guild(ctx.guild).channels()
		configured = []
		for channel_id_str, payload in channels.items():
			if not payload.get("enabled", False):
				continue
			try:
				channel_id = int(channel_id_str)
			except ValueError:
				continue
			channel = ctx.guild.get_channel(channel_id)
			configured.append(channel.mention if isinstance(channel, discord.TextChannel) else f"#{channel_id}")

		if not configured:
			await ctx.send("No channels configured for CCSeenPrune.")
			return
		await ctx.send("Configured channels:\n- " + "\n- ".join(configured))

	@ccseenpruneset.command(name="status")
	async def ccseenpruneset_status(self, ctx: commands.Context) -> None:
		enabled = await self.config.guild(ctx.guild).enabled()
		await ctx.send(f"CCSeenPrune enabled: `{enabled}`")


async def setup(bot: commands.Bot):
	await bot.add_cog(CCSeenPrune(bot))

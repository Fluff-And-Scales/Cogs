import copy
import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import discord


def command_decorator(*args, **kwargs):
	def decorate(func):
		func.command = command_decorator
		func.group = command_decorator
		return func
	return decorate


class FakeCog:
	listener = staticmethod(command_decorator)


class FakeValue:
	def __init__(self, data, key):
		self.data = data
		self.key = key

	def __call__(self):
		return self

	def __await__(self):
		async def get():
			return copy.deepcopy(self.data[self.key])
		return get().__await__()

	async def __aenter__(self):
		self.value = copy.deepcopy(self.data[self.key])
		return self.value

	async def __aexit__(self, exc_type, exc, tb):
		if exc_type is None:
			self.data[self.key] = self.value

	async def set(self, value):
		self.data[self.key] = copy.deepcopy(value)


class FakeGuildConfig:
	def __init__(self, data):
		self.data = data

	def __getattr__(self, key):
		return FakeValue(self.data, key)


class FakeConfig:
	def __init__(self):
		self.defaults = {}
		self.guilds = {}

	def register_guild(self, **defaults):
		self.defaults = defaults

	def guild(self, guild):
		return FakeGuildConfig(self.guilds.setdefault(guild.id, copy.deepcopy(self.defaults)))


def load_cog():
	fake_config = FakeConfig()
	commands = types.SimpleNamespace(
		Cog=FakeCog, Bot=object, Context=object, group=command_decorator,
		guild_only=command_decorator, admin_or_permissions=command_decorator,
	)
	core = types.ModuleType("redbot.core")
	core.Config = types.SimpleNamespace(get_conf=lambda *args, **kwargs: fake_config)
	core.commands = commands
	redbot = types.ModuleType("redbot")
	redbot.core = core
	spec = importlib.util.spec_from_file_location("ccwordreact_under_test", Path(__file__).parents[1] / "ccwordreact.py")
	module = importlib.util.module_from_spec(spec)
	with patch.dict(sys.modules, {"redbot": redbot, "redbot.core": core}):
		spec.loader.exec_module(module)
	return module.CCWordReact, fake_config


class FakeThread:
	def __init__(self, channel_id, parent_id):
		self.id = channel_id
		self.parent_id = parent_id
		self.mention = f"<#{channel_id}>"


class ChannelExclusionTests(unittest.IsolatedAsyncioTestCase):
	async def asyncSetUp(self):
		cog_class, self.config = load_cog()
		self.bot = types.SimpleNamespace(user=types.SimpleNamespace(id=99))
		self.cog = cog_class(self.bot)
		self.guild = types.SimpleNamespace(id=1, get_channel_or_thread=lambda channel_id: None)
		self.ctx = types.SimpleNamespace(guild=self.guild, send=AsyncMock())
		self.channel = types.SimpleNamespace(id=10, mention="<#10>")
		self.cog._run_custom_command = AsyncMock()
		self.cog._maybe_sanitize_trigger_response = AsyncMock()
		await self.config.guild(self.guild).triggers.set([
			{"user_id": "*", "word": "hello", "command_name": "greet", "last_triggered_at": 0}
		])

	def message(self, channel, guild=None, bot=False):
		return types.SimpleNamespace(
			guild=guild or self.guild, channel=channel,
			author=types.SimpleNamespace(id=99 if bot else 42, bot=bot), content="hello",
		)

	async def test_exclusion_commands_and_guild_isolation(self):
		other_guild = types.SimpleNamespace(id=2)
		await self.cog.ccwordreactset_channels_add(self.ctx, self.channel)
		await self.cog.ccwordreactset_channels_add(self.ctx, self.channel)
		self.assertEqual(await self.config.guild(self.guild).excluded_channel_ids(), [10])
		self.assertEqual(await self.config.guild(other_guild).excluded_channel_ids(), [])
		await self.cog.ccwordreactset_channels_list(self.ctx)
		self.assertIn("Channel ID 10", self.ctx.send.await_args.args[0])
		await self.cog.ccwordreactset_channels_remove(self.ctx, self.channel)
		await self.cog.ccwordreactset_channels_remove(self.ctx, self.channel)
		self.assertIn("was not in the exclusion list", self.ctx.send.await_args.args[0])
		await self.cog.ccwordreactset_channels_add(self.ctx, self.channel)
		await self.cog.ccwordreactset_channels_clear(self.ctx)
		self.assertEqual(await self.config.guild(self.guild).excluded_channel_ids(), [])

	async def test_monitoring_exclusions_and_thread_inheritance(self):
		thread = FakeThread(11, 10)
		other_thread = FakeThread(12, 20)
		with patch.object(discord, "Thread", FakeThread):
			await self.cog.on_message(self.message(self.channel))
			self.cog._run_custom_command.assert_awaited_once()
			self.cog._run_custom_command.reset_mock()
			await self.cog.ccwordreactset_channels_add(self.ctx, self.channel)
			before = await self.config.guild(self.guild).triggers()
			await self.cog.on_message(self.message(self.channel))
			await self.cog.on_message(self.message(thread))
			self.cog._run_custom_command.assert_not_awaited()
			self.assertEqual(await self.config.guild(self.guild).triggers(), before)
			await self.cog.on_message(self.message(other_thread))
			self.cog._run_custom_command.assert_awaited_once()
			self.cog._run_custom_command.reset_mock()
			await self.cog.ccwordreactset_channels_add(self.ctx, thread)
			await self.cog.ccwordreactset_channels_remove(self.ctx, self.channel)
			await self.cog.on_message(self.message(thread))
			self.cog._run_custom_command.assert_not_awaited()
			await self.cog.ccwordreactset_channels_remove(self.ctx, thread)
			await self.cog.on_message(self.message(thread))
			self.cog._run_custom_command.assert_awaited_once()

	async def test_excluded_channel_still_sanitizes_bot_response(self):
		await self.cog.ccwordreactset_channels_add(self.ctx, self.channel)
		message = self.message(self.channel, bot=True)
		await self.cog.on_message(message)
		self.cog._maybe_sanitize_trigger_response.assert_awaited_once_with(message)


if __name__ == "__main__":
	unittest.main()

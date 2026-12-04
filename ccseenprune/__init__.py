from .ccseenprune import CCSeenPrune


async def setup(bot):
	await bot.add_cog(CCSeenPrune(bot))

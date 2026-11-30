"""LolRnPbot: League of Legends rank-and-position roles for a Discord server.

Members pick a position and a rank with /selfroles and get a role such as
"GoldJungle", which carries the matching rank icon. Admins create the 45 roles
once with /createroles.
"""
import asyncio
import os
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parent
ICONS = ROOT / "ranked-positions"

# Role names are rank + position, e.g. "PlatSupport". They match the icon files
# in ranked-positions/. Values are the short button labels.
POSITIONS = {"Top": "Top", "Jungle": "Jng", "Mid": "Mid", "Bot": "Bot", "Support": "Sup"}
RANKS = ["Iron", "Bronze", "Silver", "Gold", "Plat", "Diamond",
         "Master", "Grandmaster", "Challenger"]


def role_name(rank: str, position: str) -> str:
    return rank + position


intents = discord.Intents.default()
intents.message_content = True  # for the "=" prefix commands in cogs/
client = commands.Bot(command_prefix="=", intents=intents)


@client.event
async def on_ready():
    await client.tree.sync()
    print(f"{client.user} is connected.")


class RankView(discord.ui.View):
    """Second step: pick a rank for the chosen position."""

    def __init__(self, position: str):
        super().__init__(timeout=60)
        self.position = position
        for rank in RANKS:
            button = discord.ui.Button(label=rank, style=discord.ButtonStyle.primary)
            button.callback = self.make_callback(rank)
            self.add_item(button)

    def make_callback(self, rank: str):
        async def callback(interaction: discord.Interaction):
            await give_rank_role(interaction, rank, self.position)
        return callback


class PositionView(discord.ui.View):
    """First step: pick a position."""

    def __init__(self):
        super().__init__(timeout=60)
        for position, label in POSITIONS.items():
            button = discord.ui.Button(label=label, style=discord.ButtonStyle.primary)
            button.callback = self.make_callback(position)
            self.add_item(button)

    @staticmethod
    def make_callback(position: str):
        async def callback(interaction: discord.Interaction):
            await interaction.response.send_message(
                f"Selected {position}. Now choose your rank.",
                view=RankView(position), ephemeral=True)
        return callback


async def give_rank_role(interaction: discord.Interaction, rank: str, position: str):
    """Give the member rank+position, replacing any other rank they had for it."""
    name = role_name(rank, position)
    role = discord.utils.get(interaction.guild.roles, name=name)
    if role is None:
        await interaction.response.send_message(
            f"The role **{name}** doesn't exist yet. Ask an admin to run /createroles.",
            ephemeral=True)
        return

    same_position = {role_name(r, position) for r in RANKS}
    old = [r for r in interaction.user.roles if r.name in same_position and r != role]
    try:
        if old:
            await interaction.user.remove_roles(*old, reason="Changed rank")
        await interaction.user.add_roles(role, reason="Self-assigned rank")
    except discord.Forbidden:
        await interaction.response.send_message(
            "I can't manage that role. My role must sit above the rank roles in "
            "Server Settings > Roles.", ephemeral=True)
        return
    await interaction.response.send_message(f"You now have **{name}**.", ephemeral=True)


@client.tree.command(name="ping", description="Show the bot's latency")
async def ping(interaction: discord.Interaction):
    await interaction.response.send_message(f"Pong! {round(client.latency * 1000)} ms")


@client.tree.command(name="selfroles", description="Give yourself a rank and position role")
@app_commands.guild_only()
async def selfroles(interaction: discord.Interaction):
    await interaction.response.send_message(
        "Choose your position.", view=PositionView(), ephemeral=True)


@client.tree.command(name="createroles", description="Create every rank and position role")
@app_commands.default_permissions(manage_roles=True)
@app_commands.guild_only()
async def createroles(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True, thinking=True)
    existing = {r.name for r in interaction.guild.roles}
    # Role icons need server boost level 2; create plain roles otherwise.
    icons_allowed = "ROLE_ICONS" in interaction.guild.features
    created, skipped = 0, 0
    for position in POSITIONS:
        for rank in RANKS:
            name = role_name(rank, position)
            if name in existing:
                skipped += 1
                continue
            kwargs = {"name": name, "reason": "LolRnPbot /createroles"}
            if icons_allowed:
                kwargs["display_icon"] = (ICONS / f"{name}.png").read_bytes()
            await interaction.guild.create_role(**kwargs)
            created += 1
    note = "" if icons_allowed else " (without icons: role icons need boost level 2)"
    await interaction.followup.send(
        f"Created {created} roles{note}; {skipped} already existed.", ephemeral=True)


async def main():
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        raise SystemExit("Set DISCORD_TOKEN in a .env file (see .env.example).")
    async with client:
        for path in sorted((ROOT / "cogs").glob("*.py")):
            await client.load_extension(f"cogs.{path.stem}")
        await client.start(token)


if __name__ == "__main__":
    asyncio.run(main())

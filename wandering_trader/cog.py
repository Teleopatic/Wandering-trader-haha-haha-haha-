"""Wandering Trader for BallsDex: a merchant shows up now and then and sells a few cards for the dex's
built-in currency. Rarer cards cost more. Each item has limited stock; first come, first served.

Players:  /trader            see what the trader is selling right now
Admins:   /traderadmin channel #ch    where he shows up (run in each server)
          /traderadmin summon         bring him now
          /traderadmin leave          send him away

EDIT THE SETTINGS BELOW to change prices, how often he comes and what he sells.
"""
import asyncio
import json
import logging
import os
import random
import time
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands, tasks
from django.db.models import F

from bd_models.models import Ball, BallInstance, Player, Special

if TYPE_CHECKING:
    from ballsdex.core.bot import BallsDexBot

log = logging.getLogger("ballsdex.packages.wandering_trader")

# ---------------- SETTINGS ----------------
TRADER_NAME = "Wandering Trader"
TRADER_IMAGE = None            # optional image URL for the trader's picture
VISIT_EVERY = (3, 6)           # hours between visits (random in this range)
STAY_MINUTES = 30              # how long he stays
ITEMS = 5                      # cards for sale per visit
STOCK = (1, 3)                 # copies of each card (random in this range)
PRICE_COMMON, PRICE_RAREST = 500, 25_000   # price of the most common / rarest card; others in between
SPECIAL_CHANCE = 0.10          # chance an item is a special version (costs SPECIAL_MULT x)
SPECIAL_MULT = 3
BONUS_RANGE = 20               # random ATK/HP bonus of bought cards, -X%..+X%
PER_USER_LIMIT = 2             # cards one person can buy per visit
STATE_FILE = os.path.join(os.environ.get("BALLSDEX_LOG_DIR", "."), "wandering_trader.json")
# -------------------------------------------


def money(n: int) -> str:
    try:
        from settings.utils import format_currency

        return format_currency(n)
    except Exception:
        try:
            from settings.models import settings

            return f"{n:,} {getattr(settings, 'currency_name', 'coins')}"
        except Exception:
            return f"{n:,} coins"


def load() -> dict:
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except Exception:
        return {"channels": {}, "visit": None, "next_at": 0}


def save(st: dict) -> None:
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(st, f)
    os.replace(tmp, STATE_FILE)


class WanderingTrader(commands.Cog):
    """A wandering merchant who sells cards for currency."""

    admin = app_commands.Group(name="traderadmin", description="Manage the wandering trader",
                               default_permissions=discord.Permissions(administrator=True), guild_only=True)

    def __init__(self, bot: "BallsDexBot"):
        self.bot = bot
        self.lock = asyncio.Lock()
        self.ticker.start()

    async def cog_unload(self):
        self.ticker.cancel()

    # ---------- the visit ----------
    async def make_stock(self):
        balls = [b async for b in Ball.objects.filter(enabled=True, rarity__gt=0)]
        if not balls:
            return []
        balls.sort(key=lambda b: b.rarity)  # in BallsDex, a lower rarity = rarer
        n = len(balls)
        weights = [b.rarity for b in balls]  # pick common cards more often
        picks, seen = [], set()
        for _ in range(ITEMS * 6):
            if len(picks) >= ITEMS:
                break
            b = random.choices(balls, weights=weights)[0]
            if b.pk in seen:
                continue
            seen.add(b.pk)
            rank = balls.index(b) / max(1, n - 1)           # 0 = rarest, 1 = most common
            price = PRICE_RAREST - (PRICE_RAREST - PRICE_COMMON) * (rank ** 0.5)
            special = None
            if random.random() < SPECIAL_CHANCE:
                sp = [s async for s in Special.objects.filter(rarity__gt=0)]
                sp = [s for s in sp if not getattr(s, "hidden", False)]
                if sp:
                    special = random.choice(sp)
                    price *= SPECIAL_MULT
            price = int(round(price / 50) * 50)
            picks.append({"ball": b.pk, "special": special.pk if special else None, "price": price,
                          "stock": random.randint(*STOCK)})
        return picks

    async def arrive(self):
        st = load()
        items = await self.make_stock()
        if not items:
            return False
        st["visit"] = {"items": items, "until": time.time() + STAY_MINUTES * 60, "bought": {}}
        st["next_at"] = time.time() + STAY_MINUTES * 60 + random.uniform(*VISIT_EVERY) * 3600
        save(st)
        for gid, cid in st["channels"].items():
            ch = self.bot.get_channel(cid)
            if ch is None:
                continue
            try:
                await ch.send(content=f"🛒 **{TRADER_NAME}** has arrived! He's leaving <t:{int(st['visit']['until'])}:R>.",
                              embed=await self.embed(st["visit"]), view=ShopView(self))
            except discord.HTTPException:
                log.exception("trader: couldn't post in %s", cid)
        return True

    async def leave(self):
        st = load()
        if not st.get("visit"):
            return
        st["visit"] = None
        save(st)
        for cid in st["channels"].values():
            ch = self.bot.get_channel(cid)
            if ch:
                try:
                    await ch.send(f"👋 **{TRADER_NAME}** packed up and left. See you next time!")
                except discord.HTTPException:
                    pass

    @tasks.loop(minutes=1)
    async def ticker(self):
        try:
            st = load()
            v = st.get("visit")
            if v and time.time() >= v["until"]:
                await self.leave()
            elif not v and st["channels"] and time.time() >= st.get("next_at", 0):
                await self.arrive()
        except Exception:
            log.exception("trader: tick failed")

    @ticker.before_loop
    async def _wait(self):
        await self.bot.wait_until_ready()

    # ---------- display ----------
    async def embed(self, visit) -> discord.Embed:
        e = discord.Embed(title=f"🛒 {TRADER_NAME}", colour=discord.Colour.gold(),
                          description=f"*\"Take a look, friend. Everything's for sale... for the right price.\"*\n"
                                      f"Leaves <t:{int(visit['until'])}:R> · max {PER_USER_LIMIT} per person")
        balls = {b.pk: b async for b in Ball.objects.filter(pk__in=[i["ball"] for i in visit["items"]])}
        specials = {s.pk: s async for s in Special.objects.filter(pk__in=[i["special"] for i in visit["items"] if i["special"]])}
        for n, it in enumerate(visit["items"], 1):
            b = balls.get(it["ball"])
            if not b:
                continue
            sp = specials.get(it["special"])
            emoji = self.bot.get_emoji(b.emoji_id) or ""
            name = f"{sp.emoji or '✨'} {sp.name} {b.country}" if sp else b.country
            stock = f"{it['stock']} left" if it["stock"] > 0 else "**SOLD OUT**"
            e.add_field(name=f"{n}. {name}", value=f"{emoji} {money(it['price'])} · {stock}", inline=False)
        if TRADER_IMAGE:
            e.set_thumbnail(url=TRADER_IMAGE)
        return e

    @app_commands.command(name="trader", description="See what the wandering trader is selling")
    async def trader(self, interaction: discord.Interaction):
        st = load()
        v = st.get("visit")
        if not v or time.time() >= v["until"]:
            nxt = st.get("next_at") or 0
            when = f" He'll be back <t:{int(nxt)}:R>." if nxt > time.time() else ""
            return await interaction.response.send_message(f"The {TRADER_NAME} isn't here right now.{when}", ephemeral=True)
        await interaction.response.send_message(embed=await self.embed(v), view=ShopView(self), ephemeral=True)

    # ---------- buying ----------
    async def buy(self, interaction: discord.Interaction, idx: int):
        async with self.lock:
            st = load()
            v = st.get("visit")
            if not v or time.time() >= v["until"]:
                return "The trader already left."
            if idx >= len(v["items"]):
                return "That item doesn't exist."
            it = v["items"][idx]
            uid = str(interaction.user.id)
            if it["stock"] <= 0:
                return "That one's sold out."
            if v["bought"].get(uid, 0) >= PER_USER_LIMIT:
                return f"You already bought {PER_USER_LIMIT} cards from this visit."
            player, _ = await Player.objects.aget_or_create(discord_id=interaction.user.id)
            # take the money only if they have enough (one database step, so it can't go negative)
            paid = await Player.objects.filter(pk=player.pk, money__gte=it["price"]).aupdate(money=F("money") - it["price"])
            if not paid:
                return f"You need {money(it['price'])} but only have {money(player.money)}."
            try:
                ball = await Ball.objects.aget(pk=it["ball"])
                inst = await BallInstance.objects.acreate(
                    ball=ball, player=player, special_id=it["special"],
                    attack_bonus=random.randint(-BONUS_RANGE, BONUS_RANGE),
                    health_bonus=random.randint(-BONUS_RANGE, BONUS_RANGE))
            except Exception:
                log.exception("trader: couldn't give the card, refunding")
                await Player.objects.filter(pk=player.pk).aupdate(money=F("money") + it["price"])
                return "Something went wrong. You weren't charged."
            it["stock"] -= 1
            v["bought"][uid] = v["bought"].get(uid, 0) + 1
            save(st)
        log.info("trader: %s bought %s for %s", interaction.user.id, ball.country, it["price"])
        return inst

    # ---------- admin ----------
    @admin.command(name="channel", description="Where the trader shows up in this server")
    async def set_channel(self, interaction: discord.Interaction, channel: discord.TextChannel):
        st = load()
        st["channels"][str(interaction.guild_id)] = channel.id
        if not st.get("next_at"):
            st["next_at"] = time.time() + random.uniform(*VISIT_EVERY) * 3600
        save(st)
        await interaction.response.send_message(f"The trader will show up in {channel.mention}.", ephemeral=True)

    @admin.command(name="summon", description="Bring the trader right now")
    async def summon(self, interaction: discord.Interaction):
        st = load()
        if not st["channels"]:
            return await interaction.response.send_message("Set a channel first with `/traderadmin channel`.", ephemeral=True)
        if st.get("visit") and time.time() < st["visit"]["until"]:
            return await interaction.response.send_message("He's already here.", ephemeral=True)
        await interaction.response.defer(ephemeral=True)
        ok = await self.arrive()
        await interaction.followup.send("🛒 The trader arrived!" if ok else "No enabled cards to sell.", ephemeral=True)

    @admin.command(name="leave", description="Send the trader away")
    async def send_away(self, interaction: discord.Interaction):
        await self.leave()
        await interaction.response.send_message("The trader left.", ephemeral=True)


class ShopView(discord.ui.View):
    def __init__(self, cog: WanderingTrader):
        super().__init__(timeout=STAY_MINUTES * 60)
        self.cog = cog
        for i in range(ITEMS):
            btn = discord.ui.Button(label=f"Buy {i + 1}", style=discord.ButtonStyle.success, row=i // 5)
            btn.callback = self._make(i)
            self.add_item(btn)

    def _make(self, i):
        async def cb(interaction: discord.Interaction):
            await interaction.response.defer(ephemeral=True, thinking=True)
            res = await self.cog.buy(interaction, i)
            if isinstance(res, str):
                return await interaction.followup.send(f"❌ {res}", ephemeral=True)
            sp = f"{res.special.name} " if res.special_id else ""
            await interaction.followup.send(
                f"✅ You bought **{sp}{res.ball.country}** (`#{res.pk:X}`, {res.attack_bonus:+d}%/{res.health_bonus:+d}%)!",
                ephemeral=True)
            try:  # refresh the stock numbers on the trader's message
                st = load()
                if st.get("visit") and interaction.message and interaction.message.embeds:
                    await interaction.message.edit(embed=await self.cog.embed(st["visit"]))
            except discord.HTTPException:
                pass
        return cb

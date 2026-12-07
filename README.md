# Wandering Trader for BallsDex

A merchant shows up every few hours in a channel you choose and sells a few cards for your dex's
**built-in currency**. Rarer cards cost more, stock is limited, and each person can buy up to 2 per visit.

## Install
1. Download this repo (green **Code** button → **Download ZIP**) and put the `wandering_trader` folder in your
   BallsDex packages folder (`ballsdex/packages/`, or your extra packages folder if you use one).
2. Add it to the packages list in `config.yml`, the same way as the other packages:
   ```yaml
   - ballsdex.packages.wandering_trader
   ```
3. Restart the bot and sync slash commands.
4. In Discord: `/traderadmin channel #channel`, then `/traderadmin summon` to test.

## Commands
| Command | Who | What it does |
|---|---|---|
| `/trader` | anyone | what he's selling right now (or when he's back) |
| `/traderadmin channel #ch` | admins | where he shows up |
| `/traderadmin summon` | admins | bring him now |
| `/traderadmin leave` | admins | send him away |

## Settings
Everything is at the top of `wandering_trader/cog.py` under **SETTINGS**: change a number, save, restart.

```py
TRADER_NAME = "Wandering Trader"   # what he's called
TRADER_IMAGE = None                # picture URL
VISIT_EVERY = (3, 6)               # hours between visits
STAY_MINUTES = 30                  # how long he stays
ITEMS = 5                          # cards for sale per visit
STOCK = (1, 3)                     # copies of each card
PRICE_COMMON, PRICE_RAREST = 500, 25_000   # cheapest and most expensive card
SPECIAL_CHANCE = 0.10              # chance an item is a special
SPECIAL_MULT = 3                   # specials cost 3x
BONUS_RANGE = 20                   # bought cards get -20%..+20% stats
PER_USER_LIMIT = 2                 # max buys per person per visit
```
Prices for every card in between scale automatically with its rarity.

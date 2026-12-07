WANDERING TRADER for BallsDex
A merchant shows up every few hours in a channel you choose and sells a few cards for your dex's
built-in currency. Rarer cards cost more, stock is limited, max 2 per person per visit.

INSTALL
1. Put the "wandering_trader" folder in your BallsDex packages folder
   (ballsdex/packages/, or your extra/ packages folder if you use one).
2. Add it to the packages list in config.yml, the same way as the other packages:
       - ballsdex.packages.wandering_trader
3. Restart the bot and sync slash commands.
4. In Discord: /traderadmin channel #channel   then   /traderadmin summon   to test.

COMMANDS
/trader                     what he's selling right now (anyone)
/traderadmin channel #ch    where he shows up
/traderadmin summon         bring him now
/traderadmin leave          send him away

SETTINGS (top of cog.py)
Visit frequency, how long he stays, number of items, stock, prices (cheapest/rarest), special chance,
bonus range and per-person limit. Edit and restart.

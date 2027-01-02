"""Both services of this process."""

from app import bank, mobile

SERVERS = {"uzum-bank": bank.server, "ucell": mobile.server}

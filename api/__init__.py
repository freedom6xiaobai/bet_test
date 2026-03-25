import os
import time
from datetime import datetime
from colorama import init, Fore, Style
from dotenv import load_dotenv

#log init
init(autoreset=True)

# 加载环境变量
load_dotenv()


# ─────────────────────────────────────────
# 配置
# ─────────────────────────────────────────
KALSHI_API_KEY = os.getenv("KALSHI_API_KEY", "")
# 需要先获取 API Key
# https://manifold.markets/profile → API key
MANIFOLD_API_KEY = os.getenv("MANIFOLD_API_KEY", "")
MANIFOLD_USER_ID = os.getenv("MANIFOLD_USER_ID", "")

POLL_INTERVAL_INSURANCE = 60  # 保险模型 60s
POLL_INTERVAL_ARBITRAGE = 5  # 套利 5s

INSURANCE_MAX_YES = 0.12  # Yes 价格低于12¢才考虑保险模型 ✅, 低于12代表不可能发生，高于12代表可能发生

# INSUR_MIN_DELTA = 0.04  # 保险盈利超过6¢就平仓 💰💵
# YES 上涨超过0.30¢就发出平仓信号，避免被割韭菜


ARBIT_MIN_DELTA = 0.04  # 跨平台价差超过4¢发出套利信号 💰💵

DRY_RUN = False # 仅打印信号，不执行交易


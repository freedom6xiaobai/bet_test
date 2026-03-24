"""
预测市场多平台聚合器
====================
对接：Polymarket + Kalshi + Manifold
功能：实时拉取价格 → 跨平台比价 → 保险模型信号 → 套利信号

安装依赖：
    pip install requests colorama python-dotenv schedule

API 申请：
    Polymarket : https://docs.polymarket.com  (无需注册，公开)
    Kalshi     : https://kalshi.com/api-docs  (需注册)
    Manifold   : https://docs.manifold.markets (无需注册，公开)
"""




# ─────────────────────────────────────────
# 配置
# ─────────────────────────────────────────
KALSHI_API_KEY = os.getenv("KALSHI_API_KEY", "")
# 需要先获取 API Key
# https://manifold.markets/profile → API key
MANIFOLD_API_KEY = os.getenv("MANIFOLD_API_KEY", "")

POLL_INTERVAL_INSURANCE = 60  # 保险模型 60s
POLL_INTERVAL_ARBITRAGE = 5  # 套利 5s

INSURANCE_MAX_YES = 0.12  # Yes 价格低于12¢才考虑保险模型 ✅, 低于12代表不可能发生，高于12代表可能发生

# INSUR_MIN_DELTA = 0.04  # 保险盈利超过6¢就平仓 💰💵
# YES 上涨超过0.30¢就发出平仓信号，避免被割韭菜


ARBIT_MIN_DELTA = 0.04  # 跨平台价差超过4¢发出套利信号 💰💵

DRY_RUN = False # 仅打印信号，不执行交易




# ─────────────────────────────────────────
# 信号引擎
# ─────────────────────────────────────────
class SignalEngine:

    def __init__(self):
        # self.poly     = PolymarketAPI()
        # self.kalshi   = KalshiAPI(KALSHI_API_KEY)
        self.manifold = ManifoldAPI()
        self.all_markets: list[dict] = []
        self.signals: list[dict] = []

    def fetch_all(self):
        """并行拉取所有平台数据"""
        print(Fore.CYAN + f"\n[{ts()}] 拉取市场数据...")

        # poly_raw     = self.poly.get_markets(100)
        # kalshi_raw   = self.kalshi.get_markets(50)
        manifold_raw = self.manifold.get_markets(50)

        # poly_markets     = self.poly.parse_markets(poly_raw)
        # kalshi_markets   = self.kalshi.parse_markets(kalshi_raw)
        manifold_markets = self.manifold.parse_markets(manifold_raw)

        # self.all_markets = poly_markets + kalshi_markets + manifold_markets
        self.all_markets = manifold_markets

        print(Fore.WHITE + Style.DIM +
              # f"  Polymarket {len(poly_markets)} | "
              # f"Kalshi {len(kalshi_markets)} | "
              f"Manifold {len(manifold_markets)} 个市场")



    # ── 主循环 ─────────────────
    def run(self):
        print(Fore.CYAN + "\n" + "═" * 60)
        print(Fore.CYAN + "  预测市场多平台聚合器  |  保险模型 + 套利信号")
        print(Fore.CYAN + "  Polymarket + Kalshi + Manifold")
        print(Fore.CYAN + "\n" + "═" * 60)
        if not KALSHI_API_KEY:
            print(Fore.YELLOW + "\n" + "  ⚠️  未设置 KALSHI_API_KEY，跳过 Kalshi 数据")
        print(f"  DRY_RUN={DRY_RUN}  |  套利={POLL_INTERVAL_ARBITRAGE}s  |  保险={POLL_INTERVAL_INSURANCE}s\n")
        print(Fore.CYAN + "\n" + "═" * 60)
        last_insurance_time = 0  # 上次执行保险模型的时间

        while True:
            try:
                now = time.time()

                # 套利：每轮都跑（5s）
                self.fetch_all()
                arbitrage_signals = self.scan_arbitrage()  # 跨平台套利信号

                # 保险模型：60s 才跑一次
                insurance_signals = []
                if now - last_insurance_time >= POLL_INTERVAL_INSURANCE:
                    insurance_signals = self.scan_insurance()
                    last_insurance_time = now
                    print(Fore.WHITE + Style.DIM +
                          f"\n  [{ts()}] 本轮保险check完成，{POLL_INTERVAL_INSURANCE}s 后刷新 | "
                          f"累计信号 {len(self.signals)} 个")

                if not insurance_signals and not arbitrage_signals:
                    print(Fore.WHITE + Style.DIM + f"  [{ts()}] 暂无信号，等待下轮...")
                else:
                    self.print_insurance(insurance_signals)
                    self.print_arbitrage(arbitrage_signals)
                    self.signals.extend(insurance_signals + arbitrage_signals)

                print(Fore.WHITE + Style.DIM +
                      f"\n  [{ts()}] 本轮套利check完成，{POLL_INTERVAL_ARBITRAGE}s 后刷新 | "
                      f"累计信号 {len(self.signals)} 个")
                time.sleep(POLL_INTERVAL_ARBITRAGE)

            except KeyboardInterrupt:
                print(Fore.CYAN + f"\n\n已停止。本次共捕捉信号 {len(self.signals)} 个")
                break
            except Exception as e:
                print(Fore.RED + f"主循环错误: {e}")
                time.sleep(10)


def ts():
    return datetime.now().strftime("%H:%M:%S")


if __name__ == "__main__":
    SignalEngine().run()

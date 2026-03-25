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
from api import Fore, Style, KALSHI_API_KEY, DRY_RUN, POLL_INTERVAL_ARBITRAGE, POLL_INTERVAL_INSURANCE, datetime, time
from api.utils import Utils
from api.req_api import ManifoldAPI
import threading
import schedule


# ─────────────────────────────────────────
# 信号引擎
# ─────────────────────────────────────────
class SignalEngine:

    def __init__(self):
        self.lock = threading.Lock()

        # self.poly     = PolymarketAPI()
        # self.kalshi   = KalshiAPI(KALSHI_API_KEY)
        self.manifold = ManifoldAPI()
        self.all_markets: list[dict] = []

    # ── 数据拉取 ─────────────────
    def fetch_all(self):
        print(Fore.CYAN + f"\n[{Utils.ts()}] 拉取市场数据...")
        try:
            # poly_raw     = self.poly.get_markets(100)
            # kalshi_raw   = self.kalshi.get_markets(50)
            manifold_raw = self.manifold.get_markets(50)

            # poly_markets     = self.poly.parse_markets(poly_raw)
            # kalshi_markets   = self.kalshi.parse_markets(kalshi_raw)
            manifold_markets = self.manifold.parse_markets(manifold_raw)

            with self.lock:
                # self.all_markets = poly_markets + kalshi_markets + manifold_markets
                self.all_markets = manifold_markets

                print(Fore.WHITE + Style.DIM +
                      # f"  Polymarket {len(poly_markets)} | "
                      # f"Kalshi {len(kalshi_markets)} | "
                      f"Manifold {len(manifold_markets)} 个市场")
        except Exception as e:
            print(f"[{Utils.ts()}] fetch error: {e}")

    # ───────── 套利（5s） ─────────
    def run_arbitrage(self):
        with self.lock:
            markets = list(self.all_markets)

        if not markets:
            return

        signals = Utils.scan_arbitrage(markets)
        print(
            Fore.WHITE + Style.DIM + f"\n  [{Utils.ts()}] 本轮套利check完成，{POLL_INTERVAL_ARBITRAGE}s 后刷新 | "   f"累计信号 {len(signals)} 个")
        Utils.print_arbitrage(signals)

    # ───────── 保险（60s） ─────────
    def run_insurance(self):
        with self.lock:
            markets = list(self.all_markets)

        if not markets:
            return

        signals = Utils.scan_insurance(markets)
        print(
            Fore.WHITE + Style.DIM + f"\n  [{Utils.ts()}] 本轮保险check完成，{POLL_INTERVAL_INSURANCE}s 后刷新 | "  f"累计信号 {len(signals)} 个")
        Utils.print_insurance(signals)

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

        # 数据刷新（建议独立频率）
        schedule.every(5).seconds.do(self.fetch_all)

        # # 策略
        # schedule.every(5).seconds.do(
        #     lambda: threading.Thread(target=self.run_arbitrage).start() # 暂时不用
        # )
        schedule.every(60).seconds.do(
            lambda: threading.Thread(target=self.run_insurance).start()
        )


if __name__ == "__main__":
    SignalEngine().run()
    while True:
        try:
            schedule.run_pending()
            time.sleep(1)
        except KeyboardInterrupt:
            print(Fore.YELLOW + "\n  🛑 程序已终止")
            break
        except Exception as e:
            print(Fore.RED + f"\n  ❌ 程序错误: {e}")

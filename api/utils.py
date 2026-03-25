from api import time, Fore, Style, INSURANCE_MAX_YES, DRY_RUN, ARBIT_MIN_DELTA, datetime
import re
from difflib import SequenceMatcher

from api.req_api import ManifoldAPI


class Utils:

    #
    @staticmethod
    def normalize_key(question: str) -> str:
        # 去标点、转小写、只保留实词
        q = question.lower()
        q = re.sub(r'[^\w\s]', '', q)  # 去标点
        words = q.split()
        # 去掉无意义停用词
        stopwords = {'will', 'the', 'a', 'an', 'be', 'in', 'by', 'to', 'of', 'or', 'and', 'is', 'on'}
        keywords = [w for w in words if w not in stopwords]
        return ' '.join(keywords[:6])  # 取前6个实词

    #
    @staticmethod
    def similar(a: str, b: str) -> float:
        return SequenceMatcher(None, a.lower(), b.lower()).ratio()

    # ── 策略一：保险模型 ───────────────────
    '''
    年化收益率 = 单次利润率 × 每年可做次数 × 100
    
    例：Yes=$0.08, No=$0.92
    profit_rate   = 0.08 / 0.92 = 8.7%
    annual_return = 8.7% × 12.17 = 105.8%
    '''

    @staticmethod
    def scan_insurance(all_markets: list[dict]) -> list[dict]:
        """找 Yes 价格极低的市场，买 No 收保费"""
        MIN_VOLUME = 100
        signals = []
        for m in all_markets:
            yp = m["yes_price"]
            if not 0.02 <= yp <= INSURANCE_MAX_YES:  # Yes价格过高就没什么保险价值了
                continue
            if m.get("volume", 0) < MIN_VOLUME:  # 交易量太小的市场流动性不足，风险较大，
                continue

            cost = m["no_price"]
            profit = m["yes_price"]
            roi = round(profit / cost * 100, 1)  # 单次利润率 = yes利润 / no成本
            days = (m.get("close_date_time", 0) - int(time.time() * 1000)) / (1000 * 60 * 60 * 24)  # 距离到期的天数
            if days < 1 or days > 30:  # 到期时间太短来不及操作，或者到期时间太长不确定性太大，都不适合做保险
                continue
            annual_return = round((profit / cost) * (365 / 30) * 100, 1)
            signals.append({
                "type": "🛡️  保险模型",
                "platform": m["platform"],
                "question": m["question"][:60],
                "action": f"买 No @ {cost:.3f}",  # 买入成本，买入NO价格，NO价格很close 1，说明Yes价格很低，保险价值高
                "yes_price": yp,
                "edge": f"投${cost:.2f} 赚${profit:.3f}  ROI={roi}%",
                "annual_est": f"~{annual_return}% 年化（{round(days)}天到期）",
                "end_date": m.get("end_date", ""),
                "volume": m.get("volume", 0),
            })

            # insert if-for invoke manifold API自动交易
            if not DRY_RUN and m["platform"] == "Manifold":
                # 先判断是否有仓位，有仓位跳过，没有仓位才下
                if m["id"] in ManifoldAPI.open_positions:
                    print(Fore.RED + Style.DIM + f"  [跳过] 已有持仓: {m['question'][:40]}, prepare update clear position")

                    buy_price = ManifoldAPI.open_positions.get(m["id"], 0)
                    current_no = m["no_price"]
                    profit = current_no - buy_price  # 当前 No 价 - 买入 No 价

                    if yp >= 0.30: # 止损：Yes 涨超 30%，说明事件可能真的发生，快跑
                        print(Fore.RED + f"  [止损] Yes={yp:.3f}，平仓")
                        ManifoldAPI.sell_shares(m["id"], outcome="NO")
                        ManifoldAPI.open_positions.pop(m["id"], None)

                    # 止盈：No 价格涨了 4 分以上（Yes 跌了），锁利
                    elif profit >= 0.04:  # Yes 跌到 2% 以下，No ≈ 0.98，涨了足够多
                        print(Fore.GREEN + f"  [止盈] 盈利={profit:.3f}，平仓锁利")
                        ManifoldAPI.sell_shares(m["id"], outcome="NO")
                        ManifoldAPI.open_positions.pop(m["id"], None)
                    else:
                        print(Fore.WHITE + Style.DIM + f"  [持仓中] Yes={yp:.3f}  {m['question'][:40]}")
                        # ManifoldAPI.sell_shares(m["id"], outcome="NO")
                        # ManifoldAPI.open_positions.pop(m["id"], None)
                    continue  # 无论如何跳过下注

                bet_response = ManifoldAPI.place_bet(contract_id=m["id"])
                if bet_response.get("betId"):
                    print(Fore.GREEN + f"  [已下注] {m['question'][:50]}... 买 NO @ {cost:.3f}")
                    ManifoldAPI.open_positions.add(m["id"])  # ← 下注成功后加入缓存，避免同轮重复
                else:
                    print(Fore.RED + f"  [下注失败] {m['question'][:50]}... 买 NO @ {cost:.3f}")

        return sorted(signals, key=lambda x: x["yes_price"])  # Yes价格越低，理论利润越高, 排序dic

    # ── 策略二：跨平台套利 ⚠️多平台管用 ─────────────────
    '''
    ## 套利逻辑图
    Polymarket  Yes = $0.08  ← buy_side  （便宜，买这里）
    Kalshi      Yes = $0.12  ← sell_side （贵，卖这里）
    
    操作：
      Polymarket 买 Yes @ $0.08
      Kalshi     买 No  @ $0.88  （= 1 - 0.12）
    
    两边合计成本 = $0.08 + $0.88 = $0.96
    事件结束必有一边赢 = $1.00
    无风险利润 = $1.00 - $0.96 = $0.04
    对比总结
    | 平台       | Yes价格 | No价格 | 操作   | 成本   | 结果   |
    |------------|---------|--------|--------|--------|--------|
    | Polymarket | $0.08   | $0.92  | 买 Yes | $0.08  | 赢 $1.00 |
    | Kalshi     | $0.12   | $0.88  | 买 No  | $0.88  | 赢 $1.00 |
    
    ## 注意事项
    1. 需要确认两个市场的问题是相同的（模糊匹配），并且事件结束时间接近，否则可能不是同一事件。
    2. 需要考虑交易成本（手续费）和资金占用时间，如果利润空间较小，可能不划算。
    
    '''

    @staticmethod
    def scan_arbitrage(all_markets: list[dict]) -> list[dict]:
        signals = []
        markets = all_markets

        for i, m in enumerate(markets):
            for j, prev in enumerate(markets):
                if i >= j: continue  # 避免重复比较
                if m["platform"] == prev["platform"]: continue  # 同平台跳过

                # 先快速过滤：关键词匹配
                if Utils.normalize_key(m["question"]) != Utils.normalize_key(prev["question"]):
                    # 再用相似度兜底
                    if Utils.similar(m["question"], prev["question"]) < 0.80:
                        continue

                delta = abs(m["yes_price"] - prev["yes_price"])
                if delta >= ARBIT_MIN_DELTA:
                    buy_side = m if m["yes_price"] < prev["yes_price"] else prev  # 买入价格更低的那个
                    sell_side = prev if m["yes_price"] < prev["yes_price"] else m  # 卖出价格更高的那个
                    signals.append({
                        "type": "⚡ 跨平台套利",
                        "question": m["question"][:55],
                        "buy": f"{buy_side['platform']} Yes @ {buy_side['yes_price']:.3f}",
                        "sell": f"{sell_side['platform']} No @ {sell_side['no_price']:.3f}",
                        "delta": round(delta, 4),
                        "profit": f"${round(delta - 0.02, 4):.3f} 扣手续费后",
                    })

        return sorted(signals, key=lambda x: x["delta"], reverse=True)

    # ── 输出格式化 ─────────────────
    @staticmethod
    def print_insurance(signals: list[dict]):
        if not signals:
            print(Fore.WHITE + Style.DIM + f"  [{Utils.ts()}] 暂无信号，等待下轮...")
            return
        print(Fore.YELLOW + f"\n{'─' * 60}")
        print(Fore.YELLOW + f"  🛡️  保险模型信号 × {len(signals)}")
        print(f"{'─' * 60}")
        for s in signals[:8]:
            print(Fore.WHITE + f"  [{s['platform']}] {s['question']}")
            print(Fore.GREEN + f"  → {s['action']}  |  Yes={s['yes_price']:.3f}  |  {s['edge']}")
            print(Fore.WHITE + Style.DIM + f"     {s['annual_est']}  到期:{s['end_date']}\n")

    # ── 输出格式化 ─────────────────
    @staticmethod
    def print_arbitrage(signals: list[dict]):
        if not signals:
            print(Fore.WHITE + Style.DIM + f"  [{Utils.ts()}] 暂无信号，等待下轮...")
            return
        print(Fore.CYAN + f"\n{'─' * 60}")
        print(Fore.CYAN + f"  ⚡ 跨平台套利信号 × {len(signals)}")
        print(f"{'─' * 60}")
        for s in signals[:5]:
            print(Fore.WHITE + f"  {s['question']}")
            print(Fore.GREEN + f"  买  : {s['buy']}")
            print(Fore.RED + f"  卖  : {s['sell']}")
            print(Fore.YELLOW + f"  价差: {s['delta']:.3f}  预期利润: {s['profit']}\n")

    @staticmethod
    def ts():
        return datetime.now().strftime("%H:%M:%S")

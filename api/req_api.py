from api import Fore, MANIFOLD_API_KEY, MANIFOLD_USER_ID, datetime, time
import requests


# ─────────────────────────────────────────
# Polymarket API（完全公开，无需Key）
# ─────────────────────────────────────────
class PolymarketAPI:
    BASE = "https://clob.polymarket.com"
    GAMMA = "https://gamma-api.polymarket.com"

    def get_markets(self, limit=50) -> list[dict]:
        """获取活跃市场列表"""
        try:
            r = requests.get(
                f"{self.GAMMA}/markets",
                params={"active": "true", "closed": "false", "limit": limit},
                timeout=10
            )
            r.raise_for_status()
            return r.json() if isinstance(r.json(), list) else r.json().get("data", [])
        except Exception as e:
            print(Fore.RED + f"[Polymarket] 市场列表错误: {e}")
            return []

    def get_orderbook(self, token_id: str) -> dict | None:
        """获取订单簿，计算中间价"""
        try:
            r = requests.get(
                f"{self.BASE}/book",
                params={"token_id": token_id},
                timeout=8
            )
            r.raise_for_status()
            book = r.json()
            bids = book.get("bids", [])
            asks = book.get("asks", [])
            if bids and asks:
                bid = float(bids[0]["price"])
                ask = float(asks[0]["price"])
                return {
                    "mid": round((bid + ask) / 2, 4),
                    "bid": bid,
                    "ask": ask,
                    "spread": round(ask - bid, 4),
                }
            return None
        except Exception as e:
            print(Fore.RED + f"[Polymarket] 订单簿错误: {e}")
            return None

    def parse_markets(self, raw: list) -> list[dict]:
        """标准化市场结构"""
        out = []
        for m in raw:
            try:
                tokens = m.get("tokens") or m.get("outcomePrices") or []
                yes_price = None
                token_id = None

                if isinstance(tokens, list) and len(tokens) >= 2:
                    for t in tokens:
                        if isinstance(t, dict) and t.get("outcome", "").upper() == "YES":
                            yes_price = float(t.get("price", 0))
                            token_id = t.get("token_id") or t.get("tokenId")

                if yes_price is None:
                    continue
                # close_ms = m.get("closeTime", 0)
                # end_date = datetime.fromtimestamp(close_ms / 1000).strftime("%Y-%m-%d") if close_ms else ""
                out.append({
                    "platform": "Polymarket",
                    "id": m.get("id") or m.get("conditionId", ""),
                    "token_id": token_id,
                    "question": m.get("question", ""),
                    "yes_price": yes_price,
                    "no_price": round(1 - yes_price, 4),
                    "end_date": m.get("endDate", ""),
                    "close_date_time": m.get("closeTime", 0),
                    "volume": m.get("volume", 0),
                })
            except Exception:
                continue
        return out


# ─────────────────────────────────────────
# Kalshi API（需要 API Key）
# ─────────────────────────────────────────
class KalshiAPI:
    BASE = "https://trading-api.kalshi.com/trade-api/v2"

    def __init__(self, api_key: str):
        self.headers = {
            "Authorization": f"Token {api_key}",
            "Content-Type": "application/json",
        }
        self.enabled = bool(api_key)

    def get_markets(self, limit=50) -> list[dict]:
        if not self.enabled:
            return []
        try:
            r = requests.get(
                f"{self.BASE}/markets",
                params={"status": "open", "limit": limit},
                headers=self.headers,
                timeout=10
            )
            r.raise_for_status()
            return r.json().get("markets", [])
        except Exception as e:
            print(Fore.RED + f"[Kalshi] 市场列表错误: {e}")
            return []

    def parse_markets(self, raw: list) -> list[dict]:
        out = []
        for m in raw:
            try:
                yes_price = m.get("yes_bid", 0) / 100  # Kalshi 用整数cents
                out.append({
                    "platform": "Kalshi",
                    "id": m.get("ticker", ""),
                    "token_id": m.get("ticker", ""),
                    "question": m.get("title", ""),
                    "yes_price": round(yes_price, 4),
                    "no_price": round(1 - yes_price, 4),
                    "end_date": m.get("close_time", ""),
                    "volume": m.get("volume", 0),
                })
            except Exception:
                continue
        return out


# ─────────────────────────────────────────
# Manifold API（完全公开，无需Key）
# ─────────────────────────────────────────
class ManifoldAPI:
    BASE = "https://api.manifold.markets/v0"

    open_positions: dict[str, float] = {}  # 存储当前持仓的市场ID contractId → 买入时 no_price

    def __init__(self):
        ManifoldAPI.get_all_my_bets()  # 初始化时查询持仓，填充 open_positions 集合

    # Manifold 的市场结构比较复杂，且没有直接的价格数据接口。我们只能获取市场列表和一些基本信息。
    @staticmethod
    def get_markets(limit=50) -> list[dict]:
        time.sleep(0.2)  # ✅ 限速（关键位置）
        try:
            r = requests.get(
                f"{ManifoldAPI.BASE}/search-markets",
                params={"limit": limit, },
                timeout=10
            )
            r.raise_for_status()
            print(Fore.GREEN + f"[Manifold] url: {r.url}")
            return r.json()
        except Exception as e:
            print(Fore.RED + f"[Manifold] 市场列表错误: {e}")
            return []

    # Manifold 的市场数据结构非常不统一，我们需要根据实际返回的数据来解析。以下是一个示例解析函数，可能需要根据实际数据调整。
    @staticmethod
    def parse_markets(raw: list) -> list[dict]:
        out = []
        '''
{
    "id": "8gqlISQ2Pt",
    "creatorId": "PeRqBsrdiSRzGxnW09RNjNcliGn1",
    "creatorUsername": "waterlilly",
    "creatorName": "Shrilaxmi 🍄",
    "createdTime": 1774329081842,
    "creatorAvatarUrl": "https://firebasestorage.googleapis.com/v0/b/mantic-markets.appspot.com/o/user-images%2Fwaterlilly%2FylUOtCUO8R.jpg?alt=media&token=8d278473-2b32-42af-ac0c-b21dfd2a0749",
    "closeTime": 1777593540000,
    "question": "Will 10 or more desalination plants in the Middle East be attacked before the end of April?",
    "slug": "will-10-or-more-desalination-plants",
    "url": "https://manifold.markets/waterlilly/will-10-or-more-desalination-plants",
    "pool": {
        "NO": 71.42857142857139,
        "YES": 140
    },
    "probability": 0.3378378378378378,
    "p": 0.5000000000000001,
    "totalLiquidity": 100,
    "outcomeType": "BINARY",
    "mechanism": "cpmm-1",
    "volume": 40,
    "volume24Hours": 40,
    "isResolved": false,
    "uniqueBettorCount": 2,
    "lastUpdatedTime": 1774332501164,
    "lastBetTime": 1774332501164
}
        '''
        for m in raw:
            try:
                if m.get("outcomeType") != "BINARY":
                    continue
                prob = m.get("probability", 0.5)
                close_ms = m.get("closeTime", 0)
                end_date = datetime.fromtimestamp(close_ms / 1000).strftime("%Y-%m-%d") if close_ms else ""
                out.append({
                    "platform": "Manifold",
                    "id": m.get("id", ""),
                    "token_id": m.get("id", ""),
                    "question": m.get("question", ""),
                    "yes_price": round(prob, 4),
                    "no_price": round(1 - prob, 4),
                    "end_date": end_date,
                    "close_date_time": m.get("closeTime", 0),
                    "volume": m.get("volume", 0),
                    "url": m.get("url", ""),
                })
            except Exception:
                continue
        return out

    # Manifold 的下注接口需要提供市场ID、选择的结果（YES/NO）和下注金额（Mana数量）。以下是一个示例下注函数。
    @staticmethod
    def place_bet(contract_id: str, outcome: str = 'NO', amount: int = 10) -> dict:
        """
        下注
        contract_id : 市场 id
        outcome     : "YES" or "NO"
        amount      : Mana 数量（整数，最低 1）
        """
        if not MANIFOLD_API_KEY:
            print(Fore.RED + "  ⚠️  未设置 MANIFOLD_API_KEY")
            return {}
        try:
            r = requests.post(
                f"{ManifoldAPI.BASE}/bet",
                headers={"Authorization": f"Key {MANIFOLD_API_KEY}"},
                json={
                    "contractId": contract_id,
                    "outcome": outcome,
                    "amount": amount,
                },
                timeout=10
            )
            r.raise_for_status()
            return r.json()
        except Exception as e:
            print(Fore.RED + f"  [下注失败] {e}")
            return {}

    # ManifoldAPI 加卖出方法
    @staticmethod
    def sell_shares(contract_id: str, outcome: str) -> dict:
        """卖出所有持仓份额"""
        try:
            r = requests.post(
                f"{ManifoldAPI.BASE}/market/{contract_id}/sell",
                headers={"Authorization": f"Key {MANIFOLD_API_KEY}"},
                json={"outcome": outcome},
                timeout=10
            )
            r.raise_for_status()
            code = r.status_code
            if code != 200:
                print(Fore.RED + f"  [卖出失败] {r.json().get('message')}")
                return {}
            return r.json()
        except Exception as e:
            print(Fore.RED + f"  [卖出失败] {e}")
            return {}

    # 查询当前市场的持仓
    @staticmethod
    def get_all_my_bets() -> bool:
        try:
            r = requests.get(
                f"{ManifoldAPI.BASE}/bets",
                headers={"Authorization": f"Key {MANIFOLD_API_KEY}"},
                params={"limit": 100, "userId": f"{MANIFOLD_USER_ID}"},
                timeout=10
            )
            r.raise_for_status()
            bets = r.json()
            for bet in bets:
                if not bet.get("isRedemption") and float(bet.get("shares", 0)) > 0.01:
                    # 买入时的 no_price = 1 - probBefore
                    buy_no_price = round(1 - float(bet["probBefore"]), 4)
                    ManifoldAPI.open_positions[bet["contractId"]] = buy_no_price  # 记录买入价
            print(Fore.GREEN + f"  [持仓] {ManifoldAPI.open_positions}")
            return True
        except Exception as e:
            print(Fore.RED + f"  [查询持仓失败] {e}")
            return False

# curl -X GET "https://api.manifold.markets/v0/user/pengbaihenry" \
#   -H "Authorization: Key 5df9dedd-cc0a-45ea-a602-655ae80a9e62"

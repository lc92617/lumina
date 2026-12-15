import sys
import json
import os
from pathlib import Path
import pandas as pd
import numpy as np
from datetime import datetime, timedelta, timezone


def _configured_skill_dir() -> str:
    """统一从根 config 读取 VSIGNALS_SKILL_DIR；独立运行时回退环境变量。"""
    root = Path(__file__).resolve().parents[3]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    try:
        import config as _app_config
        return _app_config.VSIGNALS_SKILL_DIR
    except Exception:
        return os.environ.get("VSIGNALS_SKILL_DIR", "")


def get_vsignals_skill_dir() -> Path:
    configured = _configured_skill_dir()
    if configured:
        return Path(configured).expanduser()
    # 优先项目内置 skill 目录（与根 config 默认值一致），再回退用户级目录。
    project_skill = Path(__file__).resolve().parents[2] / ".agents" / "skills" / "vsignals"
    if project_skill.exists():
        return project_skill
    return Path.home() / ".gemini" / "config" / "skills" / "vsignals"


def get_vsignals_scripts_path() -> Path:
    return get_vsignals_skill_dir() / "scripts"


def format_code(symbol: str) -> str:
    """
    Formats standard 6-digit stock codes into standard exchange suffixes (.SH / .SZ / .SI).
    """
    symbol = symbol.strip().upper()
    if '.' in symbol:
        return symbol
    if len(symbol) == 6:
        # Industry indices in VSignals use .SI suffix
        if symbol.startswith(('801', '850', '851', '852', '857', '858', '859')):
            return f"{symbol}.SI"
        # Shanghai stocks / ETF / indices
        elif symbol.startswith(('60', '68', '90', '51', '11', '000')):
            return f"{symbol}.SH"
        else:
            return f"{symbol}.SZ"
    return symbol


def is_explicit_index_code(symbol: str) -> bool:
    """Return True when the user selected a concrete exchange index code."""
    symbol = symbol.strip().upper()
    if "." not in symbol:
        return False
    code, suffix = symbol.split(".", 1)
    if suffix == "SI":
        return True
    if suffix == "SH" and code.startswith(("000", "880")):
        return True
    if suffix == "SZ" and code.startswith(("399", "980")):
        return True
    return False


def is_vsignals_configured() -> bool:
    """
    Checks if VSignals credentials exist to avoid blocking interactive input prompts.
    """
    try:
        state_dir = get_vsignals_skill_dir() / "state"
        session_path = state_dir / "session.json"
        if session_path.exists():
            with open(session_path, 'r', encoding='utf-8') as f:
                session = json.load(f)
            token = str(session.get("token") or "").strip()
            expires_at = str(session.get("expires_at") or "").strip()
            if token and expires_at:
                expiry = datetime.fromisoformat(expires_at)
                if expiry.tzinfo is None:
                    expiry = expiry.replace(tzinfo=timezone.utc)
                if expiry > datetime.now(timezone.utc) + timedelta(minutes=1):
                    return True

        creds_path = state_dir / "credentials.json"
        if creds_path.exists():
            with open(creds_path, 'r', encoding='utf-8') as f:
                creds = json.load(f)
                if creds.get('account') and creds.get('password'):
                    return True
        return False
    except Exception:
        return False

def generate_mock_ohlcv(symbol: str, days: int = 300) -> pd.DataFrame:
    """
    Generates highly realistic mock daily OHLCV data for testing.
    Includes trends, ranges, and volume spikes to test all 9 technical indicator rules.
    """
    np.random.seed(hash(symbol) % (2**32))
    
    # Start date
    start_date = datetime.now() - timedelta(days=days)
    dates = [start_date + timedelta(days=i) for i in range(days)]
    
    # Generate prices using a random walk with trend components
    prices = []
    base_price = 50.0 + (hash(symbol) % 50)
    current_price = base_price
    
    stage_lengths = [days // 4, days // 3, days // 6, days - (days // 4 + days // 3 + days // 6)]
    
    volumes = []
    
    for idx, d in enumerate(dates):
        if idx < stage_lengths[0]:
            drift = 0.0
            volatility = 0.8
            base_vol = 50000
        elif idx < stage_lengths[0] + stage_lengths[1]:
            drift = 0.25
            volatility = 1.2
            base_vol = 100000
        elif idx < stage_lengths[0] + stage_lengths[1] + stage_lengths[2]:
            drift = 0.05
            volatility = 1.5
            base_vol = 80000
        else:
            drift = -0.3
            volatility = 1.8
            base_vol = 60000
            
        change = np.random.normal(drift, volatility)
        current_price = max(5.0, current_price + change)
        prices.append(current_price)
        
        vol_spike = 0
        if abs(change) > 1.5 * volatility:
            vol_spike = base_vol * np.random.uniform(1.0, 2.5)
        vol = max(10000, base_vol + np.random.normal(0, base_vol * 0.2) + vol_spike)
        volumes.append(int(vol))

    # Construct OHLC based on close price
    df = pd.DataFrame(index=dates)
    df.index.name = 'Date'
    df['Close'] = prices
    
    opens = []
    highs = []
    lows = []
    for i in range(len(df)):
        c = df['Close'].iloc[i]
        prev_c = df['Close'].iloc[i-1] if i > 0 else c
        
        o = prev_c + np.random.normal(0, 0.3)
        o = max(c * 0.97, min(c * 1.03, o))
        
        h = max(o, c) + abs(np.random.normal(0.5, 0.4))
        l = min(o, c) - abs(np.random.normal(0.5, 0.4))
        
        opens.append(round(o, 3))
        highs.append(round(h, 3))
        lows.append(round(l, 3))
        df.iloc[i, df.columns.get_loc('Close')] = round(c, 3)
        
    df['Open'] = opens
    df['High'] = highs
    df['Low'] = lows
    df['Volume'] = volumes
    
    df = df[['Open', 'High', 'Low', 'Close', 'Volume']]
    return df.reset_index()

def fetch_ohlcv(symbol: str, start_date: str = None, end_date: str = None, is_sector: bool = False, period: str = 'day') -> pd.DataFrame:
    """
    Main entry point to fetch OHLCV data.
    If VSignals is authenticated, it queries market history via VSignals API.
    Otherwise, it automatically falls back to generating high-quality mock data.
    Resamples to weekly or monthly if requested.
    """
    formatted_symbol = format_code(symbol)
    
    df = None
    
    # 1. Check VSignals config
    if is_vsignals_configured():
        try:
            print(f"[DataLoader] VSignals configured. Fetching from VSignals: {symbol} (is_sector={is_sector})")
            # Dynamically add vsignals script folder to sys.path
            vsignals_scripts_path = str(get_vsignals_scripts_path())
            if vsignals_scripts_path not in sys.path:
                sys.path.append(vsignals_scripts_path)
                
            from vsignals_client import VSignalsClient, parse_chanlun_payload
            client = VSignalsClient()
            fetched_code = formatted_symbol
            trim_to_recent_5y = False
            
            date_range = "5Y"
            if is_sector or is_explicit_index_code(formatted_symbol):
                # Bypass globalSearch for indices by calling get_index_price_history directly
                payload = client.get_index_price_history(formatted_symbol, cycle="DayLine", date_range=date_range, type_=1)
            else:
                resolve_symbol = formatted_symbol if "." in symbol else symbol
                security = client.resolve_security(resolve_symbol)
                secu_code = str(security.get("code") or formatted_symbol)
                fetched_code = secu_code
                secu_type = int(security.get("type", 0))
                
                # Type 31 is Index, 32 is ETF. Both often use index_price_history in VSignals.
                if secu_type in (31, 32):
                    request_range = "100Y" if secu_type == 32 else date_range
                    trim_to_recent_5y = secu_type == 32
                    payload = client.get_index_price_history(secu_code, cycle="DayLine", date_range=request_range, type_=1)
                else:
                    payload = client.get_stock_price_history(secu_code, cycle="DayLine", date_range=date_range)
                    # Auto fallback to index endpoint if stock endpoint returns no records
                    if not payload.get("data", {}).get("rows"):
                        payload = client.get_index_price_history(secu_code, cycle="DayLine", date_range=date_range, type_=1)
            
            parsed = parse_chanlun_payload(payload)
            records = parsed.get("records", [])
            
            if records:
                data_list = []
                for rec in records:
                    data_list.append({
                        'Date': pd.to_datetime(rec['date']),
                        'Open': float(rec['open']),
                        'High': float(rec['high']),
                        'Low': float(rec['low']),
                        'Close': float(rec['close']),
                        'Volume': float(rec['volume']) if rec.get('volume') is not None else 0.0
                    })
                df = pd.DataFrame(data_list)
                if trim_to_recent_5y and not df.empty:
                    cutoff = df["Date"].max() - pd.DateOffset(years=5)
                    df = df[df["Date"] >= cutoff].reset_index(drop=True)
                print(f"[DataLoader] Successfully loaded {len(df)} rows from VSignals for {fetched_code}")
            else:
                print(f"[DataLoader] VSignals returned empty records for {fetched_code}")
        except Exception as e:
            print(f"[DataLoader] Failed to query VSignals for {symbol}: {e}")
            
    # 2. Fallback to Mock Data Generator if df is empty or None
    if df is None or df.empty:
        print(f"[DataLoader] Using Mock Data Generator for {formatted_symbol}")
        df = generate_mock_ohlcv(formatted_symbol, days=1825) # 5 years
        
    # Apply date filters if provided
    if start_date:
        df = df[df['Date'] >= pd.to_datetime(start_date)]
    if end_date:
        df = df[df['Date'] <= pd.to_datetime(end_date)]
        
    # Resample if period is week or month
    if period in ['week', 'month'] and not df.empty:
        df.set_index('Date', inplace=True)
        # For weekly, we align to Friday (W-FRI). For monthly, to end of month (ME/M)
        rule = 'W-FRI' if period == 'week' else 'ME' 
        # For older pandas versions compatibility, try ME then M
        try:
            resampled = df.resample(rule)
        except ValueError:
            rule = 'W-FRI' if period == 'week' else 'M'
            resampled = df.resample(rule)
            
        logic = {'Open': 'first', 'High': 'max', 'Low': 'min', 'Close': 'last', 'Volume': 'sum'}
        df = resampled.agg(logic).dropna()
        df.reset_index(inplace=True)
        
    return df

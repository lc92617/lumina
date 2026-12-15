import os
import sys

# Ensure backend directory is in python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.data_loader import fetch_ohlcv
from backend.technical_engine import analyze_full_stock
from backend.scorer import run_sector_analysis, compute_final_verdict
from backend.llm_client import generate_local_fallback_report

def main():
    print("==================================================")
    print("Testing Technical Trading Master Agent calculation pipeline...")
    print("==================================================")
    
    # 1. Fetch stock data (Moutai) and industry data
    print("1. Fetching daily OHLCV data...")
    stock_df = fetch_ohlcv("600519", is_sector=False)
    sector_df = fetch_ohlcv("801120", is_sector=True)
    
    print(f"   Stock data loaded: {len(stock_df)} rows")
    print(f"   Sector data loaded: {len(sector_df)} rows")
    
    # 2. Run calculations
    print("\n2. Running Technical Calculation Engine (Layers 1, 2, 3)...")
    stock_results = analyze_full_stock(stock_df)
    print("   [Layer 1] Trend Direction:", stock_results['layer1']['trend_direction'])
    print("   [Layer 1] Weinstein Stage:", stock_results['layer1']['stage'])
    print("   [Layer 2] Wyckoff Phase:", stock_results['layer2']['wyckoff_phase'])
    print("   [Layer 2] Wyckoff Event:", stock_results['layer2']['wyckoff_key_event'])
    print("   [Layer 2] Elliott Primary wave:", stock_results['layer2']['elliott_primary'])
    print("   [Layer 3] RSI (14):", stock_results['layer3']['rsi_value'])
    print("   [Layer 3] 10 EMA Position:", stock_results['layer3']['ema10_position'])
    
    # 3. Run sector comparison and resonance scorer
    print("\n3. Running Scorer and Conflict Resolver...")
    sector_results = run_sector_analysis(sector_df)
    verdict = compute_final_verdict(stock_results, sector_results, "食品饮料-饮料制造")
    print("   [Layer 4] Sector Score:", verdict['sector_score'])
    print("   [Layer 4] Resonance:", verdict['resonance_type'], f"(Multiplier: {verdict['resonance_modifier']})")
    print("   [Combined] Final Confidence Score:", verdict['final_confidence'])
    print("   [Combined] Operation Recommendation:", verdict['operation_direction'])
    print("   [Combined] Suggested Position:", verdict['position_rec'])
    print("   [Combined] Stop-loss:", verdict['stop_loss'])
    print("   [Combined] Profit Target 1 (T1):", verdict['take_profit_t1'])
    print("   [Combined] Profit Target 2 (T2):", verdict['take_profit_t2'])
    
    # 4. Generate local report
    print("\n4. Running Local Markdown Copywriter...")
    report = generate_local_fallback_report("600519", "贵州茅台", stock_results, verdict)
    print("   Report Generated Successfully! Length:", len(report), "characters")
    
    print("\n==================================================")
    print("SUCCESS: Full Technical pipeline passed with zero issues!")
    print("==================================================")

if __name__ == "__main__":
    main()

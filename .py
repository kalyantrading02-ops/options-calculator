# streamlit_option_manip_sim.py
"""
Streamlit app: Simulate manipulative algo behavior in an illiquid option market.

Save as: streamlit_option_manip_sim.py
Run: streamlit run streamlit_option_manip_sim.py

Dependencies:
    pip install streamlit pandas numpy matplotlib
"""

import streamlit as st
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from io import StringIO

st.set_page_config(page_title="Illiquid Option - Algo Manipulation Simulator", layout="wide")

st.title("Illiquid Option — Algorithmic Liquidity / Manipulation Simulator")
st.markdown(
    "Simulates a simplified scenario where algorithmic quoted liquidity (bid/ask) "
    "is present but non-liquid. When a human buyer pushes price above a trigger, "
    "algos flip and sell into that buyer, then revert visible quotes — illustrating "
    "how a human can be picked off in thin markets."
)

# Sidebar: parameters
st.sidebar.header("Simulation Parameters")

fair_price = st.sidebar.number_input("Fair price (option)", value=40.0, step=1.0, min_value=0.01)
initial_bid = st.sidebar.number_input("Algorithm initial bid (algo buy)", value=20.0, step=1.0, min_value=0.0)
initial_ask = st.sidebar.number_input("Algorithm initial ask (algo sell)", value=100.0, step=1.0, min_value=0.0)
trigger_pct = st.sidebar.slider("Trigger above fair price (%)", min_value=0, max_value=200, value=20)
trigger_price = fair_price * (1 + trigger_pct / 100.0)
st.sidebar.markdown(f"**Trigger price** = {trigger_price:.2f} (={trigger_pct}% above fair)")

# Human bidding steps (comma-separated) or default sequence
human_steps_input = st.sidebar.text_input(
    "Human successive bid prices (comma-separated)",
    value="21,25,30,35,40,45,48"
)
try:
    human_steps = [float(x.strip()) for x in human_steps_input.split(",") if x.strip() != ""]
    if len(human_steps) == 0:
        human_steps = [21, 25, 30, 35, 40, 45, 48]
except:
    st.sidebar.error("Invalid human steps. Using defaults.")
    human_steps = [21, 25, 30, 35, 40, 45, 48]

# Algo visible response mapping: either single offset or list
st.sidebar.markdown("**Algo visible response** (how algos show bid when human posts bid)")
algo_response_mode = st.sidebar.radio("Algo response mode", ["Proportional (same length)", "Fixed offset"])
if algo_response_mode == "Proportional (same length)":
    algo_response_input = st.sidebar.text_input(
        "Algo visible prices (comma-separated, same length as human steps)",
        value="22,26,32,38,44,48,48"
    )
    try:
        algo_visible = [float(x.strip()) for x in algo_response_input.split(",") if x.strip() != ""]
        if len(algo_visible) != len(human_steps):
            st.sidebar.warning("Length mismatch — auto-generating algo visible as human_steps + 1")
            algo_visible = [p + 1 for p in human_steps]
    except:
        algo_visible = [p + 1 for p in human_steps]
else:
    offset = st.sidebar.number_input("Fixed visible offset (algo shows human_bid + offset)", value=1.0, step=0.1)
    algo_visible = [p + offset for p in human_steps]

# Qty per trade
qty = st.sidebar.number_input("Quantity per trade (contracts)", min_value=1, value=1, step=1)

# Buttons
if st.sidebar.button("Run simulation"):
    # Simulation logic (single human participant)
    events = []
    time_steps = []
    mid_prices = []

    best_bid = initial_bid
    best_ask = initial_ask
    revert_bid = initial_bid
    revert_ask = initial_ask
    t = 0
    mid_prices.append((best_bid + best_ask) / 2)
    time_steps.append(t)

    human_executed = False
    human_fill_price = None

    for i, human_bid in enumerate(human_steps, start=1):
        t += 1
        # human posts buy limit
        events.append({"t": float(t), "actor": "human", "action": "post_buy_limit", "price": float(human_bid), "qty": qty})
        # algo shows visible buy (to simulate price chase)
        visible = algo_visible[i - 1] if i - 1 < len(algo_visible) else human_bid + 1
        # update best bid to simulate algo 'pushing' bid
        best_bid = max(best_bid, visible)
        mid_prices.append((best_bid + best_ask) / 2)
        time_steps.append(t)

        # If human's limit >= trigger, assume human lifts the ask (i.e. executes buy)
        if human_bid >= trigger_price and not human_executed:
            # algos flip to aggressive sellers at trigger_price and sell to human
            trade_price = trigger_price
            events.append({"t": float(t) + 0.1, "actor": "algo", "action": "sell_to_human", "price": float(trade_price), "qty": qty})
            events.append({"t": float(t) + 0.2, "actor": "human", "action": "fill_buy", "price": float(trade_price), "qty": qty})
            human_executed = True
            human_fill_price = trade_price
            # algos revert visible quotes immediately after the trade
            best_bid = revert_bid
            best_ask = revert_ask
            t += 1
            mid_prices.append((best_bid + best_ask) / 2)
            time_steps.append(t)
            break

    # After execution (or after all steps if not executed) simulate mid price path
    # We simulate a return to fair price and then possible collapse to algo bid
    post_steps = 6
    start_mid = mid_prices[-1]
    path_to_fair = np.linspace(start_mid, fair_price, post_steps // 2 + 1)
    path_after = np.linspace(fair_price, revert_bid, post_steps - (post_steps // 2 + 1))
    full_post = np.concatenate([path_to_fair, path_after])

    for i, mid in enumerate(full_post, start=1):
        t += 1
        mid_prices.append(float(mid))
        time_steps.append(t)
        events.append({"t": float(t), "actor": "market", "action": "mid_price_update", "mid": float(mid)})

    # Build DataFrames
    events_df = pd.DataFrame(events)
    # Trade summary
    if human_executed:
        final_mid = mid_prices[-1]
        pl_unrealized = final_mid - human_fill_price
        pl_pct = (pl_unrealized / human_fill_price) * 100.0
        summary_df = pd.DataFrame([{
            "fill_price": human_fill_price,
            "final_mark": final_mid,
            "unrealized_pnl": pl_unrealized,
            "unrealized_pnl_%": pl_pct
        }])
    else:
        summary_df = pd.DataFrame([{
            "fill_price": np.nan,
            "final_mark": np.nan,
            "unrealized_pnl": np.nan,
            "unrealized_pnl_%": np.nan
        }])

    # Display results
    st.subheader("Event log (chronological)")
    st.dataframe(events_df.sort_values("t").reset_index(drop=True), height=320)

    st.subheader("Human trade summary")
    st.table(summary_df.style.format({"fill_price":"{:.2f}", "final_mark":"{:.2f}", "unrealized_pnl":"{:.2f}", "unrealized_pnl_%":"{:.2f}%"}))

    # Plot mid price evolution
    st.subheader("Mid-price evolution")
    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.plot(time_steps, mid_prices, marker='o')
    ax.set_xlabel("Time step")
    ax.set_ylabel("Mid Price")
    ax.set_title("Simulated Mid-Price Evolution (Illiquid Option + Algo Liquidity)")
    ax.grid(True)
    # annotate fill if any
    if human_executed:
        fill_row = events_df[(events_df['actor'] == 'human') & (events_df['action'] == 'fill_buy')].iloc[0]
        fill_t = fill_row['t']
        fill_price = fill_row['price']
        ax.scatter([fill_t], [fill_price], marker='x', s=100, color='red')
        ax.annotate(f"Human filled at {fill_price:.2f}", xy=(fill_t, fill_price),
                    xytext=(fill_t + 0.5, fill_price + (0.2 * fair_price)),
                    arrowprops=dict(arrowstyle="->", lw=1))
    # show fair and trigger lines
    ax.axhline(fair_price, linestyle='--', label=f"Fair = {fair_price:.2f}")
    ax.axhline(trigger_price, linestyle=':', label=f"Trigger = {trigger_price:.2f}")
    ax.legend()
    st.pyplot(fig)

    # CSV download
    csv_buffer = StringIO()
    events_df.to_csv(csv_buffer, index=False)
    csv_data = csv_buffer.getvalue()

    st.download_button("Download event log CSV", data=csv_data, file_name="algo_manip_sim_events.csv", mime="text/csv")

    st.success("Simulation finished. Change parameters and re-run to test other scenarios.")

else:
    st.info("Set parameters in the sidebar and click 'Run simulation' to simulate the scenario.")
    st.markdown(
        "- Try different `trigger %`, `human bids`, and `algo response` to see how the pick-off works.\n"
        "- This is a simplified educational model — not a full market microstructure simulator.\n"
    )

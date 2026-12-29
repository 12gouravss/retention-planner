"""The planner: streamlit run app.py"""
import importlib
import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import look
from retention.agent import FORBIDDEN, check, draft, make_facts
from retention.data import ROOT
from retention.decision import Offer, choose, expected_profit

MAIN, MARK, GREY = "#C8401B", "#3D5A98", "#A58F9F"
NAMES = {"Contract": "Contract type", "tenure": "Time as a customer", "MonthlyCharges": "Monthly bill", "TotalCharges": "Total paid so far",
         "InternetService": "Internet service", "PaymentMethod": "Payment method", "TechSupport": "Technical support",
         "OnlineSecurity": "Online security", "PaperlessBilling": "Paperless billing", "MultipleLines": "Several phone lines",
         "price_change": "Change in the bill", "addon_count": "Number of add-ons", "OnlineBackup": "Online backup",
         "StreamingTV": "Streaming TV", "StreamingMovies": "Streaming films", "DeviceProtection": "Device protection",
         "PhoneService": "Phone service"}

importlib.reload(look)      # after an update the running server may still hold the old version of this file
st.set_page_config(page_title="Retention planner", page_icon="✉️", layout="wide")


@st.cache_data
def load():
    customers = pd.read_csv(ROOT / "artifacts" / "customers.csv", keep_default_na=False)
    return customers, *(json.loads((ROOT / "artifacts" / f"{n}_metrics.json").read_text()) for n in ("churn", "uplift", "message", "safe_test", "segment"))


customers, churn, uplift, messages, safe, segments = load()
st.html(look.CSS)
st.html(look.head("Retention planner", "Who may leave, whose decision an offer can change, and a person who approves each offer."))
plan, groups, message, campaign, which, done, quality = st.tabs(
    ["Offer list", "Customer groups", "Draft an offer", "Who can be persuaded?", "Which message?", "When to stop a test?", "Can I trust it?"])

with plan:
    left, right = st.columns([1, 2.6], gap="large")
    with left:
        st.subheader("Your assumptions")
        offer = Offer(credit=st.slider("Cost of one offer (€)", 10, 100, 40, 5),
                      success_rate=st.slider("Leaving customers who stay because of it (%)", 5, 60, 30, 5) / 100,
                      margin=st.slider("Profit share of the bill (%)", 10, 80, 40, 5) / 100)
        budget = st.number_input("Budget (€)", 0, 50_000, 5_000, 500)
        st.caption("The success rate is a guess until the company runs its own test. `check_test.py` turns the result into this number.")
    chosen = choose(customers["risk"], customers["MonthlyCharges"], offer, budget)
    listed = customers.assign(profit=expected_profit(customers["risk"], customers["MonthlyCharges"], offer))[chosen] \
        .sort_values("profit", ascending=False)
    with right:
        st.html(look.rack(customers["risk"], chosen, len(listed) * offer.credit, listed["profit"].sum()))
        if listed.empty:
            st.info("No offer pays off with these assumptions and this budget.")
        else:
            st.dataframe(pd.DataFrame({
                "Customer": listed["customerID"], "Risk": listed["risk"] * 100, "Monthly bill": listed["MonthlyCharges"],
                "Expected profit": listed["profit"],
                "Main reasons": [", ".join(NAMES[r] for r in s.split(";") if r) for s in listed["reasons"]]}),
                hide_index=True, width="stretch", height=390,
                column_config={"Risk": st.column_config.ProgressColumn(format="%.0f%%", min_value=0, max_value=100),
                               "Monthly bill": st.column_config.NumberColumn(format="€%.2f"),
                               "Expected profit": st.column_config.NumberColumn(format="€%.2f")})
        st.caption(f"{len(customers):,} customers of a fictional company, from a public IBM sample. The model never saw them during training.")

with groups:
    st.subheader("Three kinds of customers")
    st.write("I grouped customers by what they buy and for how long, without telling the method who left. The groups were found on "
             "other customers. Here you see how many of the customers it had never seen have left.")

    def describe(g):
        if g["no_internet"] > 0.5:
            return "Mostly phone only", f"Small bills, about €{g['bill']:.0f} a month, and almost no extras."
        if g["monthly_contract"] > 0.5:
            return "New and not bound", f"About {g['tenure']} months here, €{g['bill']:.0f} a month, {g['monthly_contract']:.0%} can leave any month."
        return "Loyal with many extras", f"About {g['tenure'] // 12} years here, €{g['bill']:.0f} a month, {g['addons']:.0f} extras on average."

    st.html(look.postcards([(*describe(g), g["share"], g["left_unseen"]["value"]) for g in segments["groups"]]))
    a, b = segments["auc_groups"]["value"], segments["auc_simple_table"]["value"]
    st.warning(f"Good for understanding customers, not for choosing who gets an offer. A plain table of contract type and internet "
               f"service sorts customers better (ROC-AUC {b:.2f}) than these groups ({a:.2f}), and the churn model is best "
               f"({churn['test_auc']['value']:.2f}).")
    with st.expander("Why three groups?"):
        st.write("For each number of groups I measured two things. Separation: how clearly the groups differ. Stability: if I build the "
                 "groups from two different halves of the customers, does everybody land in the same group? Only sizes with a "
                 "stability of at least 0.8 were allowed, and the one with the clearest separation won.")
        st.dataframe(pd.DataFrame(segments["sizes"]).rename(columns=str.capitalize), hide_index=True)

with message:
    st.subheader("Draft, check, approve")
    st.write("A language model or a template writes the text. Fixed rules check it. A person approves it in "
             "[VierAugen](https://github.com/12gouravss/vieraugen) before anything is sent.")
    pool = listed if len(listed) else customers.nlargest(20, "risk")
    who = st.selectbox("Customer", pool["customerID"])
    row = customers.set_index("customerID").loc[who]
    facts = make_facts([r for r in row["reasons"].split(";") if r], offer.credit)
    result = draft(facts)
    write, sheet = st.columns(2, gap="large")
    with write:
        edited = st.text_area(f"Message, written by the {result['written_by']}. Try to break a rule, for example with another amount.",
                              result["message"], height=250, key=f"text-{who}-{offer.credit}")
        problems = check(edited, facts)
        if problems:
            st.error("This text would be refused. It " + "; it ".join(problems) + ".")
        else:
            st.success("No rule is broken. It can go to the reviewer.")
    with sheet:
        st.html(look.letter(who, offer.credit, edited, FORBIDDEN.values(), not problems))
    st.caption("This demo sends nothing.")

with campaign:
    st.subheader("Risk is not the same as a chance to persuade")
    st.write("Some customers leave whatever you do, and some stay anyway. To see whose behaviour a message changes, you need a test "
             "in which chance decides who gets it. This is a real email campaign of an online shop.")
    arm = st.radio("Campaign", list(uplift), format_func={"Womens E-Mail": "Women's products", "Mens E-Mail": "Men's products"}.get, horizontal=True)
    u = uplift[arm]
    order = ["Least likely to come back", "Most likely to visit", "Uplift model"]
    values = [u["top_30"][n] for n in order]
    fig = go.Figure(go.Bar(x=[v["value"] * 100 for v in values], y=order, orientation="h", marker_color=[GREY, GREY, MAIN], width=0.55,
                           error_x={"type": "data", "symmetric": False, "color": "#3B1636", "array": [(v["high"] - v["value"]) * 100 for v in values],
                                        "arrayminus": [(v["value"] - v["low"]) * 100 for v in values]},
                           hovertemplate="%{y}: %{x:.1f}<extra></extra>"))
    average = u["average_effect"]["value"] * 100
    fig.add_vline(x=average, line_dash="dash", line_color=MARK, annotation_text=f"Everybody: {average:.1f}", annotation_position="top")
    fig.update_layout(height=320, margin={"l": 10, "r": 10, "t": 40, "b": 10}, xaxis_title="Extra visits per 100 emails,<br>if 30% of customers get one",
                      yaxis_autorange="reversed")
    st.plotly_chart(fig, width="stretch")
    gain, other = u["uplift_minus_risk"], u["uplift_minus_likely"]
    st.write(f"Compared with writing to the customers least likely to come back, the uplift model brings **{gain['value'] * 100:.1f} more visits "
             f"per 100 emails** (95% interval {gain['low'] * 100:.1f} to {gain['high'] * 100:.1f}).")
    if other["low"] <= 0:
        st.warning("In this campaign, simply writing to the most likely visitors works about as well. The extra model is not needed here.")
    st.caption(f"{u['customers']:,} customers of another company, an older campaign. It measures website visits, not cancelled contracts.")

with which:
    st.subheader("One good message beat personal messages")
    st.write("The same campaign had two emails and a group without one. So we can estimate what other strategies would have brought, "
             "even though nobody tried them.")
    names = list(messages["strategies"])
    rows = [messages["strategies"][n]["visits_per_100"] for n in names]
    fig = go.Figure(go.Scatter(
        x=[v["value"] for v in rows], y=names, mode="markers+text", text=[f"{v['value']:.1f}" for v in rows], textposition="top center",
        marker={"size": 13, "color": [MAIN if n.startswith("Model") else GREY for n in names]},
        error_x={"type": "data", "symmetric": False, "color": "#3B1636", "array": [v["high"] - v["value"] for v in rows],
                 "arrayminus": [v["value"] - v["low"] for v in rows]}, hovertemplate="%{y}: %{x:.1f}<extra></extra>"))
    fig.update_layout(height=380, xaxis_title="Visits per 100 customers (95% interval)", yaxis_autorange="reversed", margin={"l": 10, "r": 10, "t": 20, "b": 10})
    st.plotly_chart(fig, width="stretch")
    worse, model = messages["strategies"]["Women's email to everybody"]["more_than_best_single"], messages["strategies"]["Model picks the email"]["more_than_best_single"]
    st.write(f"Choosing the wrong email for everybody costs {-worse['value']:.1f} visits per 100 customers. Letting a model choose for each "
             f"customer changes {model['value']:+.2f} (95% interval {model['low']:+.2f} to {model['high']:+.2f}), so it isn't worth building here.")
    st.caption(f"{messages['customers']:,} customers. Red: strategies that need a model.")

with done:
    st.subheader("Look every day, without fooling yourself")
    f = safe["false_alarms"]
    a, b, c = st.columns(3)
    a.metric("False alarms if you check often", f"{f['check_often']:.0%}")
    b.metric("False alarms if you check once", f"{f['check_once']:.0%}")
    c.metric("Check often, safe interval", f"{f['safe']:.0%}")
    st.write(f"{f['repeats']:,} tests without any real effect, each checked {f['looks']} times. Whoever stops at the first good-looking "
             "result often celebrates pure chance. The safe interval is wider, and stays reliable however often you look.")
    arm2 = st.radio("Replay a real campaign", list(safe["campaigns"]), format_func={"Womens E-Mail": "Women's products", "Mens E-Mail": "Men's products"}.get,
                    horizontal=True, key="replay")
    path = pd.DataFrame(safe["campaigns"][arm2]["example"])
    seen = st.slider("Customers so far", 500, 10_000, 1_500, 500)
    part, now = path[path["customers"] <= seen], path[path["customers"] == seen].iloc[0]
    fig = go.Figure([
        go.Scatter(x=part["customers"], y=part["high"], mode="lines", line_width=0, showlegend=False, hoverinfo="skip"),
        go.Scatter(x=part["customers"], y=part["low"], mode="lines", line_width=0, fill="tonexty", fillcolor="rgba(200,64,27,0.18)", name="Safe interval"),
        go.Scatter(x=part["customers"], y=part["effect"], mode="lines+markers", line_color=MAIN, name="Effect so far")])
    fig.add_hline(y=0, line_dash="dash", line_color=MARK)
    fig.update_layout(height=340, xaxis={"title": "Customers so far", "range": [0, 10_200]}, yaxis_title="Extra visits per 100 emails", margin={"l": 10, "r": 10, "t": 10, "b": 10})
    st.plotly_chart(fig, width="stretch")
    if now["low"] > 0:
        st.success(f"Stop: the email works. {now['effect']:.1f} extra visits per 100 emails (safe interval {now['low']:.1f} to {now['high']:.1f}).")
    else:
        st.info(f"Keep going. The safe interval still includes zero ({now['low']:.1f} to {now['high']:.1f}).")
    c = safe["campaigns"][arm2]
    st.caption(f"One random order of the real customers. Over 500 orders, the safe method stopped after {c['median_stop']:,} customers in the "
               f"middle case. The campaign used {c['customers']:,}.")

with quality:
    a, b, c = st.columns(3)
    auc, top = churn["test_auc"], churn["test_found_in_top_20"]
    a.metric("ROC-AUC on unseen customers", f"{auc['value']:.2f}", help=f"95% interval {auc['low']:.2f} to {auc['high']:.2f}. 0.5 is guessing.")
    b.metric("Leaving customers in the riskiest 20%", f"{top['value']:.0%}")
    c.metric("Model in use", "Logistic regression" if churn["winner"] == "simple" else "LightGBM")
    lead = churn["strong_minus_simple_on_validation"]
    st.write(f"LightGBM led the simple model by only {lead['value']:.4f} AUC (95% interval {lead['low']:.4f} to {lead['high']:.4f}). "
             + ("That could be chance, so the simple model stays: it is easier to explain and to run." if churn["winner"] == "simple" else ""))
    cal = pd.DataFrame(churn["calibration"]) * 100
    fig = go.Figure([go.Scatter(x=[0, 100], y=[0, 100], mode="lines", line={"dash": "dash", "color": GREY}, name="Perfect"),
                     go.Scatter(x=cal["predicted"], y=cal["actual"], mode="lines+markers", line_color=MAIN, name="Model")])
    fig.update_layout(height=380, xaxis_title="Predicted risk (%)", yaxis_title="Customers who really left (%)", margin={"l": 10, "r": 10, "t": 10, "b": 10})
    st.plotly_chart(fig, width="stretch")
    st.caption("Each point is a tenth of the unseen customers. Close to the dashed line means that the risk can be taken at its word.")

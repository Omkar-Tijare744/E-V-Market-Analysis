# chatbot.py — EV Assistant for Streamlit
# Natural responses + conversation memory + smart follow-up suggestions
import streamlit as st
import pandas as pd
import random
import re

_chatbot_data = None

def set_chatbot_data(data):
    global _chatbot_data
    _chatbot_data = data


# ──────────────────────────────────────────────────────────────────────
# ANSWER ENGINE (unchanged from your original)
# ──────────────────────────────────────────────────────────────────────
class ChatEngine:
    def __init__(self, data):
        self.sales = data.get('sales')
        self.mfg   = data.get('mfg')
        self.chg   = data.get('chg')
        self._precompute()

    def _precompute(self):
        self.makers, self.categories, self.states, self.years = [], [], [], []
        self.total_sales, self.yearly = 0, None
        self.top_maker, self.top_cat = None, None

        if self.sales is not None and not self.sales.empty:
            self.makers     = sorted(self.sales['Maker'].dropna().unique().tolist())
            self.categories = sorted(self.sales['Category'].dropna().unique().tolist())
            self.years      = sorted(self.sales['Year'].dropna().unique().tolist())
            self.total_sales = self.sales['Sales'].sum()
            self.yearly = self.sales.groupby('Year')['Sales'].sum().sort_index()
            mt = self.sales.groupby('Maker')['Sales'].sum()
            ct = self.sales.groupby('Category')['Sales'].sum()
            self.top_maker = mt.idxmax() if not mt.empty else None
            self.top_cat   = ct.idxmax() if not ct.empty else None

        if self.chg is not None and not self.chg.empty:
            self.states = sorted(self.chg['State'].dropna().unique().tolist())
        elif self.mfg is not None and not self.mfg.empty:
            self.states = sorted(self.mfg['State'].dropna().unique().tolist())

    def _find_makers(self, txt):
        low = txt.lower()
        return [m for m in self.makers if m.lower() in low]

    def _find_state(self, txt):
        low = txt.lower()
        for s in self.states:
            if s.lower() in low:
                return s
        return None

    def _inr(self, v):
        if v >= 1e7: return f"₹{v/1e7:.2f} Cr"
        if v >= 1e5: return f"₹{v/1e5:.2f} L"
        return f"₹{v:,.0f}"

    @staticmethod
    def _pick(*options):
        return random.choice(options)

    def _resolve_pronouns(self, txt, ctx):
        last = ctx.get('last_subject')
        if not last: return txt
        if re.search(r'\b(their|them|they|its|it)\b', txt, re.IGNORECASE):
            return txt + f" {last.lower()}"
        return txt

    def answer(self, user_input, ctx=None):
        ctx = ctx or {}
        txt = self._resolve_pronouns(user_input.strip().lower(), ctx)
        new_ctx = dict(ctx)

        # GREETINGS
        if any(g in txt for g in ['hi', 'hello', 'hey', 'hii', 'namaste']) and len(txt) < 20:
            opener = self._pick(
                f"👋 Hey there! I've got data on {len(self.makers)} makers across {len(self.years)} years.",
                f"Hi! 👋 Ready when you are — {len(self.makers)} makers, {len(self.states)} states in the dataset.",
                f"Hello! 👋 Ask me anything about EV sales, makers, or infrastructure."
            )
            return self._wrap(opener, ["Total EV sales", "Top maker", "Biggest infrastructure gap"], new_ctx)

        if any(t in txt for t in ['thanks', 'thank you', 'thx']):
            return self._wrap(
                self._pick("Anytime! 🙂", "You got it 👍", "Glad to help!"),
                ["What else can you do?", "Top maker", "Show growth"], new_ctx)

        # LIST QUERIES
        if 'list maker' in txt or 'all maker' in txt or re.search(r'(which|what)\s+maker', txt):
            if not self.makers:
                return self._wrap("No maker data loaded.", ["Help"], new_ctx)
            shown = self.makers[:25]
            extra = f" *(+{len(self.makers)-25} more)*" if len(self.makers) > 25 else ""
            fu = []
            if len(self.makers) >= 2:
                fu.append(f"Compare {self.makers[0]} and {self.makers[1]}")
            fu += ["Top maker", "Market shares"]
            return self._wrap("**Makers in the dataset:** " + ", ".join(shown) + extra,
                              fu, new_ctx)

        if 'list state' in txt or 'all state' in txt or re.search(r'(which|what)\s+state', txt):
            fu = ["Most charging stations", "Biggest infrastructure gap"]
            if self.states: fu.append(f"Tell me about {self.states[0]}")
            return self._wrap(
                "**States:** " + ", ".join(self.states) if self.states else "No state data.",
                fu, new_ctx)

        if 'list categor' in txt or re.search(r'(which|what)\s+categor', txt):
            return self._wrap("**Categories:** " + ", ".join(self.categories),
                              ["Top category", "Fastest growing category", "Help"], new_ctx)

        if 'how many year' in txt or 'data range' in txt or 'time period' in txt:
            return self._wrap(
                f"📅 Data spans **{min(self.years)}–{max(self.years)}** — that's {len(self.years)} years of records.",
                ["Show growth", "Total sales", "Sales by year"], new_ctx)

        # TOTAL SALES
        if any(k in txt for k in ['total sales', 'overall sales', 'market size', 'total ev sales']):
            new_ctx['last_topic'] = 'total_sales'
            ans = self._pick(
                f"💰 Total EV sales come in at **{self._inr(self.total_sales)}** ({self.total_sales/1e6:.1f}M units value).",
                f"The market's at **{self._inr(self.total_sales)}** in total — across {len(self.years)} years and {len(self.makers)} makers.",
                f"All-up, you're looking at **{self._inr(self.total_sales)}** in cumulative EV sales."
            )
            return self._wrap(ans, ["What's the growth rate?", "Top maker", "Year-by-year breakdown"], new_ctx)

        # SALES IN A SPECIFIC YEAR
        m = re.search(r'(\d{4})', txt)
        if m and any(k in txt for k in ['sale', 'sold', 'in ', 'during']):
            yr = int(m.group(1))
            if self.yearly is not None and yr in self.yearly.index:
                v = self.yearly[yr]
                rank = self.yearly.rank(ascending=False)[yr]
                tone = ""
                if rank == 1: tone = " — that's the peak year, by the way."
                elif rank == len(self.yearly): tone = " — the lowest year on record."
                ans = f"📊 EV sales in **{yr}**: {self._inr(v)}{tone}"
                new_ctx['last_topic'] = 'year_sales'
                new_ctx['last_subject'] = str(yr)
                fu = []
                if yr - 1 in self.yearly.index: fu.append(f"Sales in {yr-1}")
                if yr + 1 in self.yearly.index: fu.append(f"Sales in {yr+1}")
                fu.append("Show growth rate")
                return self._wrap(ans, fu, new_ctx)
            return self._wrap(
                f"No data for {yr}. We've got **{min(self.years)}–{max(self.years)}** covered.",
                [f"Sales in {max(self.years)}", "Total sales", "Show growth"], new_ctx)

        # YEAR BY YEAR BREAKDOWN
        if any(k in txt for k in ['year by year', 'year-by-year', 'yearly breakdown', 'sales by year']):
            if self.yearly is None or self.yearly.empty:
                return self._wrap("No yearly data.", ["Help"], new_ctx)
            lines = ["📊 **Year-by-year sales:**"]
            for y, v in self.yearly.items():
                lines.append(f"• {y}: {self._inr(v)}")
            return self._wrap("\n".join(lines),
                ["Show growth rate", "Fastest growing category", "Top maker"], new_ctx)

        # GROWTH / CAGR
        if any(k in txt for k in ['growth', 'cagr', 'how fast', 'increase', 'rising']):
            new_ctx['last_topic'] = 'growth'
            if self.yearly is not None and len(self.yearly) >= 2:
                first, last = self.yearly.iloc[0], self.yearly.iloc[-1]
                yrs = len(self.yearly) - 1
                if first > 0:
                    cagr = ((last/first)**(1/yrs) - 1) * 100
                    yoy  = ((last - self.yearly.iloc[-2]) / self.yearly.iloc[-2]) * 100
                    flavor = "explosive 🚀" if cagr > 50 else ("strong 📈" if cagr > 20 else "steady")
                    ans = (f"The market's growing at a **{flavor}** pace:\n"
                           f"• **CAGR: {cagr:.1f}%** over {yrs} years\n"
                           f"• Latest YoY: **{yoy:+.1f}%**")
                    return self._wrap(ans,
                        ["Fastest growing category", "Top maker", "Forecast next year"], new_ctx)
            return self._wrap("Need at least 2 years of data for growth math.",
                              ["Total sales", "Help"], new_ctx)

        # COMPARE 2 MAKERS
        if 'compare' in txt or ' vs ' in txt or ' versus ' in txt or ' v/s ' in txt:
            found = self._find_makers(txt)
            if len(found) >= 2:
                m1, m2 = found[0], found[1]
                s1 = self.sales[self.sales['Maker'] == m1]['Sales'].sum()
                s2 = self.sales[self.sales['Maker'] == m2]['Sales'].sum()
                if s2 > 0:
                    diff = (s1 - s2) / s2 * 100
                    winner = m1 if diff > 0 else m2
                    intro = self._pick(
                        f"Here's the head-to-head:",
                        f"Comparing **{m1}** and **{m2}**:",
                        f"Side by side:")
                    ans = (f"{intro}\n• {m1}: {self._inr(s1)}\n• {m2}: {self._inr(s2)}\n\n"
                           f"→ **{winner}** wins by **{abs(diff):.1f}%**.")
                    new_ctx['last_topic'] = 'compare'
                    new_ctx['last_subject'] = winner
                    new_ctx['last_makers'] = [m1, m2]
                    others = [x for x in self.makers if x not in (m1, m2)]
                    fu = [f"Add {others[0]} to compare"] if others else []
                    fu += [f"Tell me more about {winner}", "Top maker overall"]
                    return self._wrap(ans, fu[:3], new_ctx)
            elif len(found) == 1:
                others = [x for x in self.makers if x != found[0]][:3]
                fu = [f"{found[0]} vs {o}" for o in others] if others else ["Top maker"]
                return self._wrap(f"Got **{found[0]}** — who should I compare them with?",
                                  fu[:3], new_ctx)
            sample = f"{self.makers[0]} and {self.makers[1]}" if len(self.makers) >= 2 else "two makers"
            return self._wrap(f"I need two makers to compare. Try *compare {sample}*.",
                              ["List all makers", "Top maker"], new_ctx)

        # TOP MAKER
        if any(k in txt for k in ['top maker', 'best maker', 'market leader', 'biggest maker',
                                   'number 1 maker', 'leading maker', 'dominant']):
            if self.top_maker:
                ts = self.sales[self.sales['Maker'] == self.top_maker]['Sales'].sum()
                share = (ts/self.total_sales*100) if self.total_sales else 0
                ans = self._pick(
                    f"🏆 **{self.top_maker}** leads the pack — {self._inr(ts)} in sales, **{share:.1f}%** market share.",
                    f"🏆 Top spot goes to **{self.top_maker}**, holding **{share:.1f}%** of the market with {self._inr(ts)}.",
                    f"That'd be **{self.top_maker}** 🏆 — they've moved {self._inr(ts)} ({share:.1f}% share)."
                )
                new_ctx['last_topic'] = 'top_maker'
                new_ctx['last_subject'] = self.top_maker
                ranks = self.sales.groupby('Maker')['Sales'].sum().sort_values(ascending=False)
                second = ranks.index[1] if len(ranks) > 1 else None
                fu = [f"Compare {self.top_maker} and {second}"] if second else []
                fu += [f"{self.top_maker}'s growth", "Top category"]
                return self._wrap(ans, fu[:3], new_ctx)
            return self._wrap("No maker data available.", ["Help"], new_ctx)

        # SINGLE MAKER STATS
        found = self._find_makers(txt)
        if found:
            mk = found[0]
            df_m = self.sales[self.sales['Maker'] == mk]
            ms = df_m['Sales'].sum()
            share = (ms/self.total_sales*100) if self.total_sales else 0
            rank = int(self.sales.groupby('Maker')['Sales'].sum().rank(ascending=False).get(mk, 0))

            if any(k in txt for k in ['growth', 'cagr', 'rising', 'trend']):
                yearly = df_m.groupby('Year')['Sales'].sum().sort_index()
                if len(yearly) >= 2 and yearly.iloc[0] > 0:
                    cagr = ((yearly.iloc[-1]/yearly.iloc[0])**(1/(len(yearly)-1)) - 1)*100
                    new_ctx['last_subject'] = mk
                    return self._wrap(
                        f"📈 **{mk}**'s CAGR is **{cagr:.1f}%** ({yearly.index[0]}–{yearly.index[-1]}).",
                        [f"Compare {mk} with top maker", f"{mk}'s categories", "Market growth"], new_ctx)

            if 'categor' in txt or 'segment' in txt:
                cats = df_m.groupby('Category')['Sales'].sum().sort_values(ascending=False)
                if not cats.empty:
                    lines = [f"**{mk}** sells in:"]
                    for c, v in cats.items():
                        lines.append(f"• {c}: {self._inr(v)}")
                    new_ctx['last_subject'] = mk
                    return self._wrap("\n".join(lines),
                        [f"{mk}'s growth", f"Compare {mk} and top maker", "Top category"], new_ctx)

            ans = self._pick(
                f"**{mk}** — {self._inr(ms)} total sales, **{share:.1f}%** share, ranked **#{rank}**.",
                f"Here's **{mk}**: {self._inr(ms)} in sales, sitting at #{rank} with {share:.1f}% of the market.",
                f"**{mk}** is at #{rank} — {self._inr(ms)} ({share:.1f}% share)."
            )
            new_ctx['last_topic'] = 'maker_stats'
            new_ctx['last_subject'] = mk
            others = [x for x in self.makers if x != mk][:2]
            fu = [f"Compare {mk} and {others[0]}"] if others else []
            fu += [f"{mk}'s growth", f"{mk}'s categories"]
            return self._wrap(ans, fu[:3], new_ctx)

        # CATEGORY
        if any(k in txt for k in ['top category', 'best selling', 'popular category', 'best category']):
            if self.top_cat:
                cs = self.sales[self.sales['Category'] == self.top_cat]['Sales'].sum()
                ans = self._pick(
                    f"🚗 **{self.top_cat}** is the top category — {self._inr(cs)} in sales.",
                    f"That'd be **{self.top_cat}** 🚗, pulling in {self._inr(cs)}.")
                new_ctx['last_topic'] = 'top_category'
                new_ctx['last_subject'] = self.top_cat
                return self._wrap(ans,
                    ["Fastest growing category", "Top maker", "List all categories"], new_ctx)

        if 'fastest growing' in txt:
            cy = self.sales.groupby(['Category', 'Year'])['Sales'].sum().unstack().fillna(0)
            if cy.shape[1] >= 2:
                g = ((cy.iloc[:, -1] - cy.iloc[:, -2]) / cy.iloc[:, -2].replace(0, 1)) * 100
                cat = g.idxmax()
                new_ctx['last_topic'] = 'fastest_category'
                new_ctx['last_subject'] = cat
                return self._wrap(
                    f"🚀 **{cat}** is the fastest grower — up **{g.max():+.1f}%** YoY.",
                    [f"Top makers in {cat}", "Forecast next year", "Show CAGR"], new_ctx)
            return self._wrap("Insufficient data for growth comparison.", ["Help"], new_ctx)

        # STATE-SPECIFIC
        state = self._find_state(txt)
        if state:
            parts = [f"**{state}** snapshot:"]
            chg_v, mfg_v = None, None
            if self.chg is not None:
                row = self.chg[self.chg['State'] == state]
                if not row.empty:
                    chg_v = int(row['Charging Stations'].iloc[0])
                    parts.append(f"🔌 Charging stations: **{chg_v}**")
            if self.mfg is not None:
                row = self.mfg[self.mfg['State'] == state]
                if not row.empty:
                    mfg_v = int(row['Manufacturers'].iloc[0])
                    parts.append(f"🏭 Manufacturers: **{mfg_v}**")
            if chg_v is not None and mfg_v is not None:
                ratio = chg_v / max(mfg_v, 1)
                if ratio < 1.5:
                    parts.append(f"⚠️ Charger-to-manufacturer ratio is low ({ratio:.1f}) — infrastructure-light.")
                elif ratio > 5:
                    parts.append(f"✅ Strong charger coverage ({ratio:.1f}× manufacturers).")
            new_ctx['last_topic'] = 'state'
            new_ctx['last_subject'] = state
            others = [s for s in self.states if s != state][:2]
            fu = [f"Compare with {others[0]}"] if others else []
            fu += ["Biggest infrastructure gap", "Most charging stations"]
            return self._wrap("\n".join(parts), fu[:3], new_ctx)

        # CHARGING STATIONS
        if any(k in txt for k in ['most charging', 'most charger', 'top charging']):
            if self.chg is not None and not self.chg.empty:
                t = self.chg.nlargest(1, 'Charging Stations').iloc[0]
                new_ctx['last_subject'] = t['State']
                return self._wrap(
                    f"🔌 **{t['State']}** has the most chargers — {int(t['Charging Stations'])} stations.",
                    [f"Tell me about {t['State']}", "Fewest chargers", "Biggest gap"], new_ctx)

        if any(k in txt for k in ['least charging', 'fewest charger', 'lowest charging']):
            if self.chg is not None and not self.chg.empty:
                t = self.chg.nsmallest(1, 'Charging Stations').iloc[0]
                return self._wrap(
                    f"⚠️ **{t['State']}** has the fewest — only {int(t['Charging Stations'])} stations.",
                    [f"Tell me about {t['State']}", "Most chargers", "Biggest gap"], new_ctx)

        # INFRASTRUCTURE GAP
        if any(k in txt for k in ['infrastructure gap', 'biggest gap', 'underserved', 'need more charger']):
            if self.mfg is not None and self.chg is not None:
                merged = pd.merge(self.mfg, self.chg, on='State', how='outer').fillna(0)
                merged['Gap'] = (merged['Manufacturers']*2 - merged['Charging Stations']).clip(lower=0)
                top3 = merged.nlargest(3, 'Gap')
                lines = ["⚠️ **States with the biggest infrastructure gaps:**"]
                for _, r in top3.iterrows():
                    lines.append(f"• **{r['State']}** — needs ~{int(r['Gap'])} more chargers")
                worst = top3.iloc[0]['State']
                new_ctx['last_topic'] = 'infra_gap'
                new_ctx['last_subject'] = worst
                return self._wrap("\n".join(lines),
                    [f"Tell me about {worst}", "Most chargers", "Forecast"], new_ctx)
            return self._wrap("Need both manufacturer and charging data for this.",
                              ["Help"], new_ctx)

        # FORECAST
        if any(k in txt for k in ['forecast', 'predict', 'future', 'next year', 'projection']):
            return self._wrap(
                "🔮 Head to the **Forecasting tab** — it runs ML linear regression with a scenario slider so you can play with subsidy/tax assumptions.",
                ["Show current growth", "Top maker", "Policy simulator"], new_ctx)

        # TAB EXPLAINERS
        tab_map = {
            'market pulse':   "📊 **Market Pulse** — total sales, top maker/category, manufacturing map. Your 30-second market snapshot.",
            'infrastructure': "🔌 **Infrastructure** — manufacturers vs charging stations per state, with a built-in ROI calculator.",
            'leaderboard':    "🏆 **Maker Leaderboard** — pit up to 3 makers head-to-head on sales, growth, and share.",
            'segment':        "🔍 **Segment Deep-Dive** — 2W / 3W / 4W broken out separately. Useful for spotting which segment is heating up.",
            'forecasting':    "🔮 **Forecasting** — linear regression projection with a scenario slider for what-if analysis.",
            'penetration':    "📈 **Penetration** — EV share of total vehicle sales over time.",
            'policy':         "🏛️ **Policy Simulator** — tweak subsidies, taxes, or charger rollout and watch the sales projection update.",
        }
        for k, v in tab_map.items():
            if k in txt:
                return self._wrap(v,
                    ["What other tabs are there?", "Help", "Total sales"], new_ctx)

        # HELP
        if 'help' in txt or 'what can you' in txt or 'capabilities' in txt or 'options' in txt:
            ans = ("**Here's what I can dig into:**\n"
                   "• Total sales, year-by-year, growth/CAGR\n"
                   "• Top maker, top category, fastest grower\n"
                   "• Compare any 2 makers\n"
                   "• State infrastructure (chargers + manufacturers)\n"
                   "• Biggest infrastructure gaps\n"
                   "• Tab explanations\n\n"
                   "Just ask in plain English — I'll keep up.")
            return self._wrap(ans, ["Total sales", "Top maker", "Biggest gap"], new_ctx)

        # SMART FALLBACK
        hints = []
        if any(w in txt for w in ['sale', 'sell', 'sold', 'revenue']):
            hints.append("'total sales'")
        if any(w in txt for w in ['maker', 'company', 'brand']):
            hints.append("'top maker'")
        if any(w in txt for w in ['state', 'region']):
            hints.append(f"'tell me about {self.states[0]}'" if self.states else "state queries")
        if any(w in txt for w in ['charge', 'charger', 'station']):
            hints.append("'most charging stations'")

        msg = self._pick(
            "Hmm, didn't quite catch that. ",
            "Not sure what you mean there. ",
            "🤔 Let me re-check — ")
        msg += ("Try: " + " or ".join(hints)) if hints else "Type **help** to see what I can do."
        return self._wrap(msg, ["Help", "Total sales", "Top maker"], new_ctx)

    def _wrap(self, text, follow_ups, ctx):
        return {"text": text, "follow_ups": follow_ups[:3], "ctx": ctx}


# ──────────────────────────────────────────────────────────────────────
# UI — Native dialog with auto‑reopen hack
# ──────────────────────────────────────────────────────────────────────
def _process_input(user_input, engine):
    st.session_state.chat_messages.append({"role": "user", "content": user_input})
    result = engine.answer(user_input, st.session_state.chat_context)
    st.session_state.chat_messages.append({
        "role": "assistant",
        "content": result["text"],
        "follow_ups": result["follow_ups"],
    })
    st.session_state.chat_context = result["ctx"]
    # Flag that we need to reopen the dialog after rerun
    st.session_state.reopen_chat = True


@st.dialog("🤖 EV Assistant")
def _chat_dialog():
    engine = ChatEngine(_chatbot_data)

    if "chat_messages" not in st.session_state:
        st.session_state.chat_messages = [{
            "role": "assistant",
            "content": "👋 Hi! I'm your EV data assistant. Ask me about sales, makers, states, growth — or pick a starter below.",
            "follow_ups": ["Total EV sales", "Top marker", "Biggest infrastructure gap"],
        }]
    if "chat_context" not in st.session_state:
        st.session_state.chat_context = {}

    # Render conversation
    last_idx = len(st.session_state.chat_messages) - 1
    for i, msg in enumerate(st.session_state.chat_messages):
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            # Follow‑up chips only on the latest assistant message
            if (msg["role"] == "assistant"
                    and i == last_idx
                    and msg.get("follow_ups")):
                fus = msg["follow_ups"]
                cols = st.columns(len(fus))
                for j, q in enumerate(fus):
                    if cols[j].button(q, key=f"fu_{i}_{j}", use_container_width=True):
                        _process_input(q, engine)
                        st.rerun()

    # Free-text input
    user_input = st.chat_input("Ask anything about EV data…")
    if user_input:
        _process_input(user_input, engine)
        st.rerun()

    # Footer
    c1, c2 = st.columns([1, 2])
    if c1.button("🗑️ Clear", key="clr_chat", use_container_width=True):
        st.session_state.chat_messages = [{
            "role": "assistant",
            "content": "👋 Fresh chat. What would you like to know?",
            "follow_ups": ["Total EV sales", "Top maker", "Help"],
        }]
        st.session_state.chat_context = {}
        st.rerun()
    msg_count = sum(1 for m in st.session_state.chat_messages if m["role"] == "user")
    c2.caption(f"💬 {msg_count} questions asked")


def display_chatbot():
    if _chatbot_data is None:
        st.warning("Chatbot not initialised. Call set_chatbot_data(data) first.")
        return

    # Floating action button (CSS selector to position it)
    st.markdown("""
    <style>
    div.element-container:has(> div.fab-anchor) + div.element-container button {
        position: fixed !important;
        bottom: 24px !important; right: 24px !important;
        width: 60px !important; height: 60px !important;
        border-radius: 50% !important;
        background: linear-gradient(135deg, #1e3a5f 0%, #2c5282 100%) !important;
        color: white !important; font-size: 26px !important;
        border: none !important;
        box-shadow: 0 4px 20px rgba(0,0,0,0.3) !important;
        z-index: 9999 !important; padding: 0 !important;
        transition: all 0.2s ease;
    }
    div.element-container:has(> div.fab-anchor) + div.element-container button:hover {
        background: linear-gradient(135deg, #e94560 0%, #c2185b 100%) !important;
        transform: scale(1.08) !important;
    }
    </style>
    """, unsafe_allow_html=True)

    st.markdown('<div class="fab-anchor"></div>', unsafe_allow_html=True)

    # Open dialog when button clicked OR when reopen flag is set
    if st.button("💬", key="ev_chat_fab", help="Open EV Assistant") or st.session_state.get("reopen_chat", False):
        # Reset the reopen flag
        st.session_state.reopen_chat = False
        _chat_dialog()
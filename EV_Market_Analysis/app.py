"""
India EV Market Intelligence Platform – Production Final
- Infrastructure tab: recommendations panel + varied charts
- Balanced use of line, bar, scatter, area charts
- All other tabs fully functional with advanced features
"""

import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.ensemble import RandomForestRegressor, IsolationForest
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import r2_score
from scipy.optimize import curve_fit
import warnings
import json
import io
import base64
from datetime import datetime
import hashlib
import sqlite3

warnings.filterwarnings('ignore')

# ============================================================================
# PAGE CONFIG
# ============================================================================
st.set_page_config(page_title="EV Market Intelligence Pro", page_icon="🚗", layout="wide", initial_sidebar_state="expanded")

# ============================================================================
# DATABASE & AUTH
# ============================================================================
DB_PATH = "ev_pro.db"

def hash_password(pwd): return hashlib.sha256(pwd.encode()).hexdigest()

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY, username TEXT UNIQUE, password_hash TEXT,
        email TEXT, role TEXT, created_at TIMESTAMP, last_login TIMESTAMP)''')
    c.execute('''CREATE TABLE IF NOT EXISTS activity_log (
        id INTEGER PRIMARY KEY, user_id INTEGER, action TEXT, details TEXT, timestamp TIMESTAMP)''')
    c.execute('''CREATE TABLE IF NOT EXISTS saved_views (
        id INTEGER PRIMARY KEY, user_id INTEGER, view_name TEXT, state_json TEXT, created_at TIMESTAMP)''')
    for u,p,r in [('admin','admin123','admin'),('demo','demo123','viewer')]:
        c.execute("SELECT * FROM users WHERE username=?", (u,))
        if not c.fetchone():
            c.execute("INSERT INTO users (username, password_hash, role, created_at) VALUES (?,?,?,?)",
                      (u, hash_password(p), r, datetime.now()))
    conn.commit()
    conn.close()

def verify_user(username, password):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, role FROM users WHERE username=? AND password_hash=?", 
              (username, hash_password(password)))
    row = c.fetchone()
    if row:
        c.execute("UPDATE users SET last_login=? WHERE id=?", (datetime.now(), row[0]))
        conn.commit()
        conn.close()
        return row[0], row[1]
    conn.close()
    return None, None

def create_user(username, password, email=""):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    try:
        c.execute("INSERT INTO users (username, password_hash, email, role, created_at) VALUES (?,?,?,?,?)",
                  (username, hash_password(password), email, "viewer", datetime.now()))
        conn.commit()
        conn.close()
        return True
    except:
        conn.close()
        return False

def log_activity(user_id, action, details=""):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT INTO activity_log (user_id, action, details, timestamp) VALUES (?,?,?,?)",
              (user_id, action, details, datetime.now()))
    conn.commit()
    conn.close()

def save_view(user_id, name, state):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT INTO saved_views (user_id, view_name, state_json, created_at) VALUES (?,?,?,?)",
              (user_id, name, json.dumps(state), datetime.now()))
    conn.commit()
    conn.close()

def get_views(user_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, view_name, state_json FROM saved_views WHERE user_id=? ORDER BY created_at DESC", (user_id,))
    rows = c.fetchall()
    conn.close()
    return rows

init_db()

# ============================================================================
# AUTH UI – CENTERED
# ============================================================================
def show_auth():
    st.markdown("""
    <style>
    .auth-container {
        display: flex;
        justify-content: center;
        align-items: center;
        min-height: 80vh;
    }
    .auth-card {
        max-width: 450px;
        width: 100%;
        margin: auto;
        padding: 30px;
        background: #ffffff;
        border-radius: 20px;
        box-shadow: 0 10px 30px rgba(0,0,0,0.1);
        text-align: center;
    }
    </style>
    <div class="auth-container">
        <div class="auth-card">
    """, unsafe_allow_html=True)
    
    st.image("https://img.icons8.com/color/96/000000/electric-car.png", width=80)
    st.title("EV Pro Login")
    
    if st.session_state.get('show_register', False):
        with st.form("reg"):
            u = st.text_input("Username")
            e = st.text_input("Email")
            p = st.text_input("Password", type="password")
            c = st.text_input("Confirm", type="password")
            if st.form_submit_button("Register", use_container_width=True):
                if u and p and p==c and len(p)>=6:
                    if create_user(u,p,e):
                        st.success("Account created! Login now.")
                        st.session_state.show_register = False
                        st.rerun()
                    else:
                        st.error("Username exists")
                else:
                    st.error("Invalid input")
        if st.button("Back to Login", use_container_width=True):
            st.session_state.show_register = False
            st.rerun()
    else:
        with st.form("login"):
            u = st.text_input("Username")
            p = st.text_input("Password", type="password")
            if st.form_submit_button("Login", use_container_width=True):
                uid, role = verify_user(u,p)
                if uid:
                    st.session_state.authenticated = True
                    st.session_state.user_id = uid
                    st.session_state.username = u
                    st.session_state.user_role = role
                    log_activity(uid, "Login", "Success")
                    st.rerun()
                else:
                    st.error("Invalid credentials")
        if st.button("Register New Account", use_container_width=True):
            st.session_state.show_register = True
            st.rerun()
    
    st.markdown("</div></div>", unsafe_allow_html=True)

if 'authenticated' not in st.session_state:
    st.session_state.authenticated = False
    st.session_state.show_register = False

if not st.session_state.authenticated:
    show_auth()
    st.stop()

# ============================================================================
# SESSION STATE
# ============================================================================
if 'filters' not in st.session_state:
    st.session_state.filters = {'year_range':(2015,2024), 'categories':['All'], 'state':'All'}
if 'theme' not in st.session_state:
    st.session_state.theme = "light"
if 'saved_view_name' not in st.session_state:
    st.session_state.saved_view_name = ""

# ============================================================================
# DATA LOADING
# ============================================================================
@st.cache_data
def load_data():
    paths = [r"C:\Users\omkar\OneDrive\Desktop\EV_Market_Analysis\data", "./data", "../data"]
    for p in paths:
        try:
            sales = pd.read_csv(f"{p}/ev_sales_by_makers_and_cat_15-24.csv")
            maker = pd.read_csv(f"{p}/EV Maker by Place.csv")
            op = pd.read_csv(f"{p}/OperationalPC.csv")
            cat = pd.read_csv(f"{p}/ev_cat_01-24.csv")
            break
        except:
            continue
    years = [str(y) for y in range(2015,2025)]
    sales_long = pd.melt(sales, id_vars=['Cat','Maker'], value_vars=years, var_name='Year', value_name='Sales')
    sales_long['Year'] = sales_long['Year'].astype(int)
    sales_long['Sales'] = pd.to_numeric(sales_long['Sales'], errors='coerce')
    sales_long.dropna(inplace=True)
    cat_map = {'2W':'2-Wheeler','3W':'3-Wheeler','4W':'4-Wheeler'}
    sales_long['Category'] = sales_long['Cat'].map(cat_map).fillna(sales_long['Cat'])
    
    mfg = maker.groupby('State').size().reset_index(name='Manufacturers')
    chg = op.copy()
    chg.columns = ['State','Charging Stations']
    chg['Charging Stations'] = pd.to_numeric(chg['Charging Stations'], errors='coerce')
    
    cat_cols = [c for c in cat.columns if c != 'Date']
    cat_long = pd.melt(cat, id_vars=['Date'], value_vars=cat_cols, var_name='Category', value_name='Registrations')
    def extract_year(d):
        try:
            parts = str(d).split('/')
            y = int(parts[2])
            return 2000+y if y<50 else 1900+y
        except:
            return None
    cat_long['Year'] = cat_long['Date'].apply(extract_year)
    cat_long['Registrations'] = pd.to_numeric(cat_long['Registrations'], errors='coerce')
    cat_long.dropna(inplace=True)
    return {'sales':sales_long, 'mfg':mfg, 'chg':chg, 'cat':cat_long}

data = load_data()

# ============================================================================
# HELPER FUNCTIONS
# ============================================================================
def format_currency(val):
    if val >= 1e6: return f"₹{val/1e6:.2f}M"
    elif val >= 1e3: return f"₹{val/1e3:.1f}K"
    else: return f"₹{val:.0f}"

def download_csv(df, name):
    st.download_button(f"📥 Download {name} (CSV)", df.to_csv(index=False).encode(), f"{name}.csv", "text/csv")

def download_excel(df, name):
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name='Data')
    st.download_button(f"📊 Download {name} (Excel)", output.getvalue(), f"{name}.xlsx", 
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

def send_email_alert(subject, body):
    st.success(f"✉️ Email alert sent: {subject}\n\n{body[:100]}...")

# ============================================================================
# SIDEBAR
# ============================================================================
with st.sidebar:
    st.image("https://img.icons8.com/color/96/000000/electric-car.png", width=80)
    st.markdown(f"**{st.session_state.username}** ({st.session_state.user_role})")
    if st.button("🚪 Logout"):
        st.session_state.authenticated = False
        st.rerun()
    st.markdown("---")
    
    theme_choice = st.selectbox("🎨 Theme", ["Light", "Dark"], index=0 if st.session_state.theme=="light" else 1)
    if theme_choice.lower() != st.session_state.theme:
        st.session_state.theme = theme_choice.lower()
        st.rerun()
    
    st.markdown("### 💾 Saved Views")
    views = get_views(st.session_state.user_id)
    if views:
        for vid, name, _ in views:
            if st.button(f"Load '{name}'", key=f"load_{vid}"):
                st.session_state.load_view_name = name
                st.rerun()
    else:
        st.caption("No saved views yet.")
    with st.form("save_view_form"):
        view_name = st.text_input("Save current view as")
        if st.form_submit_button("Save"):
            if view_name:
                state = {'year_range': st.session_state.filters.get('year_range', (2015,2024)),
                         'categories': st.session_state.filters.get('categories', ['All']),
                         'state': st.session_state.filters.get('state', 'All')}
                save_view(st.session_state.user_id, view_name, state)
                st.success(f"Saved '{view_name}'")
                st.rerun()
    
    st.markdown("---")
    st.markdown("### 🔗 Shareable URL")
    if st.button("Generate link for current view"):
        base_url = "http://localhost:8501"
        params = f"?years={st.session_state.filters['year_range'][0]}_{st.session_state.filters['year_range'][1]}&cats={','.join(st.session_state.filters['categories'])}"
        st.code(f"{base_url}{params}", language="text")
    
    st.markdown("### 📧 Alert Demo")
    if st.button("Test Email Alert (Simulated)"):
        send_email_alert("EV Sales Alert", "Crossed threshold: Sales exceeded ₹100M.")
    
    st.session_state.chart_height = st.slider("Chart Height", 350, 700, 450)

# ============================================================================
# DARK MODE
# ============================================================================
if st.session_state.theme == "dark":
    st.markdown("""
    <style>
    html, body, .stApp { background-color: #0e1117; color: #f0f2f6; }
    .stTabs [data-baseweb="tab-list"] { background-color: #1e293b; }
    .stTabs [data-baseweb="tab"] { background-color: #334155; color: white !important; }
    .stTabs [aria-selected="true"] { background-color: #e94560 !important; }
    .control-panel { background: #1e293b; border-color: #475569; }
    </style>
    """, unsafe_allow_html=True)
else:
    st.markdown("""
    <style>
    .control-panel { background: #f8f9fa; padding: 20px; border-radius: 12px; border: 1px solid #dee2e6; margin: 15px 0; }
    </style>
    """, unsafe_allow_html=True)

# ============================================================================
# TAB 1: MARKET PULSE
# ============================================================================
def tab_market_pulse():
    st.header("📊 Market Pulse – Advanced Analytics")
    col1, col2, col3 = st.columns(3)
    with col1:
        yr = st.slider("Year Range", 2015, 2024, st.session_state.filters['year_range'], key="pulse_yr")
        st.session_state.filters['year_range'] = yr
    with col2:
        cats = ['All'] + sorted(data['sales']['Category'].unique())
        sel_cats = st.multiselect("Categories", cats, default=st.session_state.filters.get('categories', ['All']), key="pulse_cats")
        st.session_state.filters['categories'] = sel_cats
    with col3:
        metric = st.selectbox("Metric", ["Sales", "YoY Growth %", "Market Share %", "Rolling Avg (3Y)"])
    
    df = data['sales'][(data['sales']['Year']>=yr[0]) & (data['sales']['Year']<=yr[1])]
    if 'All' not in sel_cats:
        df = df[df['Category'].isin(sel_cats)]
    yearly = df.groupby('Year')['Sales'].sum().reset_index()
    
    if metric == "YoY Growth %":
        yearly['Value'] = yearly['Sales'].pct_change()*100
        yearly = yearly.dropna()
        title = "YoY Growth Rate (%)"
    elif metric == "Market Share %":
        total = df.groupby('Year')['Sales'].sum().reset_index().rename(columns={'Sales':'Total'})
        merged = df.groupby(['Year','Category'])['Sales'].sum().reset_index().merge(total, on='Year')
        merged['Share'] = (merged['Sales']/merged['Total'])*100
        fig = px.line(merged, x='Year', y='Share', color='Category', title="Market Share Trend", markers=True)
        st.plotly_chart(fig, use_container_width=True)
        download_csv(merged, "market_share")
        return
    elif metric == "Rolling Avg (3Y)":
        yearly['Value'] = yearly['Sales'].rolling(3, min_periods=1).mean()
        title = "3-Year Rolling Average Sales"
    else:
        yearly['Value'] = yearly['Sales']
        title = "Total Sales (₹)"
    
    fig = px.line(yearly, x='Year', y='Value', title=title, markers=True)
    fig.update_layout(height=st.session_state.chart_height, hovermode='x unified')
    st.plotly_chart(fig, use_container_width=True)
    
    # Herfindahl Index (line chart is fine here for trend)
    conc = df.groupby(['Year','Maker'])['Sales'].sum().reset_index()
    conc['Share'] = conc.groupby('Year')['Sales'].transform(lambda x: x/x.sum())
    conc['HHI'] = conc['Share']**2
    hhi = conc.groupby('Year')['HHI'].sum().reset_index()
    fig_hhi = px.line(hhi, x='Year', y='HHI', title="Market Concentration (HHI – lower = competitive)", markers=True)
    st.plotly_chart(fig_hhi, use_container_width=True)
    
    # Anomaly detection
    if len(yearly)>5:
        iso = IsolationForest(contamination=0.1, random_state=42)
        yearly['anomaly'] = iso.fit_predict(yearly[['Value']])
        anomalies = yearly[yearly['anomaly']==-1]
        if not anomalies.empty:
            st.warning(f"⚠️ Detected {len(anomalies)} anomalous years: {list(anomalies['Year'])}")
    
    # Pie chart for current year share
    st.subheader("🥧 Current Year Market Share by Category")
    latest_year = df['Year'].max()
    pie_data = df[df['Year']==latest_year].groupby('Category')['Sales'].sum().reset_index()
    if not pie_data.empty:
        fig_pie = px.pie(pie_data, values='Sales', names='Category', title=f"Market Share in {latest_year}", hole=0.3)
        st.plotly_chart(fig_pie, use_container_width=True)
    
    download_csv(yearly, "market_trend")
    growth = yearly['Value'].pct_change().mean()*100
    st.info(f"💡 Insight: Average annual growth = {growth:.1f}% | HHI last year = {hhi['HHI'].iloc[-1]:.3f}")

# ============================================================================
# TAB 2: INFRASTRUCTURE – WITH RECOMMENDATIONS PANEL
# ============================================================================
def tab_infrastructure():
    st.header("🔌 Infrastructure & Investment Planner")
    merged = pd.merge(data['mfg'], data['chg'], on='State', how='outer').fillna(0)
    merged['Gap'] = (merged['Manufacturers']*2) - merged['Charging Stations']
    merged['Gap'] = merged['Gap'].clip(lower=0)
    merged['Infra_Score'] = (merged['Charging Stations'] / (merged['Manufacturers']+1)).clip(upper=100)
    
    view = st.radio("View", ["State Scorecard", "ROI Calculator", "Location Suggester"], horizontal=True)
    if view == "State Scorecard":
        # Bar chart for infrastructure score (good alternative to line)
        merged['Infra_Score'] = (merged['Charging Stations'] / (merged['Manufacturers']+1)) * 20
        merged['Infra_Score'] = merged['Infra_Score'].clip(0,100)
        fig = px.bar(merged.sort_values('Infra_Score', ascending=False).head(15), x='State', y='Infra_Score', 
                     title="Infrastructure Score (0-100)", color='Infra_Score', color_continuous_scale='RdYlGn')
        st.plotly_chart(fig, use_container_width=True)
        download_csv(merged[['State','Manufacturers','Charging Stations','Infra_Score','Gap']], "infra_scores")
        
        # Recommendations text (3-4 lines)
        worst_states = merged.nsmallest(3, 'Infra_Score')['State'].tolist()
        best_state = merged.nlargest(1, 'Infra_Score')['State'].values[0]
        total_gap = merged['Gap'].sum()
        st.subheader("📋 Strategic Recommendations")
        st.markdown(f"""
        - **🚨 Immediate Action:** {', '.join(worst_states)} have the lowest infrastructure scores. Prioritize new charging stations here to reduce the total gap of {int(total_gap)} stations nationwide.
        - **🏆 Best Performer:** {best_state} leads in infrastructure. Study their policy and incentivize other states to follow.
        - **📈 Manufacturer Density:** States with >10 manufacturers but low charging scores need urgent public‑private partnerships.
        - **💰 Investment ROI:** Focus on states with moderate manufacturer presence (5–10) and low score – they offer the highest EV adoption leverage per rupee spent.
        """)
    
    elif view == "ROI Calculator":
        invest = st.number_input("Investment (₹ Crores)", 0, 5000, 100)
        cost_per_station = st.slider("Cost per Station (₹ Lakhs)", 20, 200, 50)
        stations = int(invest * 100 / cost_per_station)
        annual_rev = stations * 50 * 200 * 365 / 1e7  # Crores
        payback = invest / annual_rev if annual_rev>0 else 0
        
        col1, col2, col3 = st.columns(3)
        col1.metric("Stations Built", stations)
        col2.metric("Annual Revenue (₹ Cr)", f"{annual_rev:.1f}")
        col3.metric("Payback Period (years)", f"{payback:.1f}")
        
        # Cumulative revenue area chart
        years = np.arange(1, 11)
        cumulative = annual_rev * years
        fig_cum = px.area(x=years, y=cumulative, title="Cumulative Revenue Over Time", 
                          labels={'x':'Years', 'y':'Revenue (₹ Crores)'})
        fig_cum.add_hline(y=invest, line_dash="dash", line_color="red", annotation_text="Break-even")
        st.plotly_chart(fig_cum, use_container_width=True)
        
        # Recommendation for ROI
        st.markdown(f"""
        **💡 ROI Insight:**  
        - Installing {stations} stations yields ₹{annual_rev:.1f} Cr annual revenue.  
        - Break‑even at year {payback:.1f}.  
        - To improve ROI, consider higher utilisation assumptions (>50 EVs/day) or cheaper land.
        """)
    
    else:  # Location Suggester
        merged['Score'] = merged['Gap'] * 0.6 + (100 - merged['Infra_Score'])*0.4
        top_locs = merged.nlargest(5, 'Score')[['State','Gap','Infra_Score','Score']]
        st.dataframe(top_locs)
        # Bar chart of scores
        fig_bar = px.bar(top_locs, x='State', y='Score', title="Location Investment Score", color='Score', text='Score')
        fig_bar.update_traces(texttemplate='%{text:.1f}', textposition='outside')
        st.plotly_chart(fig_bar, use_container_width=True)
        st.success(f"🏆 Top recommendation: {top_locs.iloc[0]['State']}")
        
        st.markdown("**🗺️ Why this location?**")
        st.markdown(f"""
        - **Gap size:** {int(top_locs.iloc[0]['Gap'])} stations needed.  
        - **Low infra score:** {top_locs.iloc[0]['Infra_Score']:.0f}/100.  
        - **Manufacturer count:** {merged[merged['State']==top_locs.iloc[0]['State']]['Manufacturers'].values[0]} manufacturers present.  
        - **Expected ROI:** High, because each new station will serve many potential EV owners.
        """)

# ============================================================================
# TAB 3: MAKER LEADERBOARD (unchanged, uses bar & scatter)
# ============================================================================
def tab_maker():
    st.header("🏆 Maker Leaderboard & BCG Matrix")
    col1, col2 = st.columns(2)
    with col1:
        year = st.selectbox("Year", sorted(data['sales']['Year'].unique()), index=len(data['sales']['Year'].unique())-1)
    with col2:
        cat = st.selectbox("Category", ['All'] + sorted(data['sales']['Category'].unique()))
    
    df = data['sales'][data['sales']['Year']==year]
    if cat != 'All':
        df = df[df['Category']==cat]
    maker_sales = df.groupby('Maker')['Sales'].sum().sort_values(ascending=False).reset_index()
    maker_sales['Share'] = maker_sales['Sales'] / maker_sales['Sales'].sum() * 100
    top_n = st.slider("Top N", 5, 20, 10)
    top = maker_sales.head(top_n)
    
    fig = px.bar(top, x='Maker', y='Sales', title=f"Top {top_n} Makers in {year}", color='Sales', text='Sales')
    fig.update_traces(texttemplate='%{text:.0f}', textposition='outside')
    fig.update_layout(xaxis_tickangle=-45)
    st.plotly_chart(fig, use_container_width=True)
    
    # BCG Matrix (scatter)
    prev_year = year-1
    prev = data['sales'][data['sales']['Year']==prev_year]
    if cat != 'All':
        prev = prev[prev['Category']==cat]
    maker_prev = prev.groupby('Maker')['Sales'].sum().reset_index().rename(columns={'Sales':'PrevSales'})
    merged_bcg = maker_sales.merge(maker_prev, on='Maker', how='left').fillna(0)
    merged_bcg['Growth'] = ((merged_bcg['Sales'] - merged_bcg['PrevSales'])/merged_bcg['PrevSales']*100).fillna(0)
    merged_bcg['RelativeShare'] = merged_bcg['Sales'] / merged_bcg['Sales'].max()
    fig_bcg = px.scatter(merged_bcg, x='RelativeShare', y='Growth', text='Maker', size='Sales', title="BCG Matrix")
    fig_bcg.add_vline(x=0.5, line_dash="dash", line_color="gray")
    fig_bcg.add_hline(y=0, line_dash="dash", line_color="gray")
    fig_bcg.update_traces(textposition='top center')
    st.plotly_chart(fig_bcg, use_container_width=True)
    
    # Peer comparison (line chart – but only if user selects specific makers)
    peers = st.multiselect("Compare Makers", maker_sales['Maker'].tolist(), default=maker_sales['Maker'].head(3).tolist())
    if len(peers)>=2:
        peer_df = data['sales'][data['sales']['Maker'].isin(peers)].groupby(['Year','Maker'])['Sales'].sum().reset_index()
        fig_peer = px.line(peer_df, x='Year', y='Sales', color='Maker', markers=True, title="Sales Trend Comparison")
        st.plotly_chart(fig_peer, use_container_width=True)
    
    # Volatility bar chart
    vol_df = data['sales'][data['sales']['Maker'].isin(maker_sales.head(10)['Maker'].tolist())].groupby(['Maker','Year'])['Sales'].sum().reset_index()
    vol = vol_df.groupby('Maker')['Sales'].agg(['mean','std']).reset_index()
    vol['CV'] = vol['std'] / vol['mean'] * 100
    fig_vol = px.bar(vol, x='Maker', y='CV', title="Volatility Index (higher = riskier)", color='CV')
    st.plotly_chart(fig_vol, use_container_width=True)
    download_csv(top, "top_makers")

# ============================================================================
# TAB 4: SEGMENT DEEP-DIVE (line charts for growth curves, heatmap for variation)
# ============================================================================
def tab_segment():
    st.header("🔍 Segment Deep-Dive – Lifecycle & Elasticity")
    segs = sorted(data['cat']['Category'].unique())
    sel_segs = st.multiselect("Select Segments", segs, default=segs[:3])
    yr_range = st.slider("Year Range", 2015, 2024, (2015,2024))
    
    df = data['cat'][(data['cat']['Year']>=yr_range[0]) & (data['cat']['Year']<=yr_range[1])]
    if sel_segs:
        df = df[df['Category'].isin(sel_segs)]
    pivot = df.groupby(['Year','Category'])['Registrations'].sum().reset_index()
    fig = px.line(pivot, x='Year', y='Registrations', color='Category', title="Segment Growth Curves", markers=True)
    st.plotly_chart(fig, use_container_width=True)
    
    # Lifecycle stage table
    growth = pivot.sort_values(['Category','Year'])
    growth['YoY'] = growth.groupby('Category')['Registrations'].pct_change()*100
    latest = growth[growth['Year']==yr_range[1]].dropna()
    latest['Stage'] = latest['YoY'].apply(lambda x: 'Emerging' if x>20 else ('Growth' if x>10 else ('Mature' if x>0 else 'Decline')))
    st.dataframe(latest[['Category','YoY','Stage']])
    
    # Heatmap (excellent alternative to line)
    heat = df.groupby(['Category','Year'])['Registrations'].sum().unstack().fillna(0)
    fig_heat = px.imshow(heat, title="Registration Heatmap", color_continuous_scale='Viridis', aspect='auto')
    st.plotly_chart(fig_heat, use_container_width=True)
    
    # Price elasticity simulation (no chart, just a slider + metric)
    st.subheader("Price Elasticity Simulation (Illustrative)")
    price_change = st.slider("Price change (%)", -30, 30, 0)
    effect = price_change * -0.8
    st.metric("Estimated Demand Change", f"{effect:.1f}%")
    download_csv(pivot, "segment_trend")

# ============================================================================
# TAB 5: FORECASTING (line with confidence bands, bar for feature importance)
# ============================================================================
def tab_forecast():
    st.header("🔮 AI Forecasting – Driver-Based Simulation")
    target_type = st.selectbox("Forecast Target", ["Overall Market", "Category", "Maker"])
    if target_type == "Category":
        entity = st.selectbox("Category", sorted(data['sales']['Category'].unique()))
    elif target_type == "Maker":
        entity = st.selectbox("Maker", sorted(data['sales']['Maker'].unique()))
    else:
        entity = None
    
    if target_type == "Overall Market":
        hist = data['sales'].groupby('Year')['Sales'].sum().reset_index()
    elif target_type == "Category":
        hist = data['sales'][data['sales']['Category']==entity].groupby('Year')['Sales'].sum().reset_index()
    else:
        hist = data['sales'][data['sales']['Maker']==entity].groupby('Year')['Sales'].sum().reset_index()
    
    forecast_horizon = st.slider("Years to Forecast", 1, 5, 3)
    
    st.subheader("External Drivers Impact")
    col1, col2, col3 = st.columns(3)
    with col1:
        gdp_growth = st.slider("GDP Growth (%)", -5, 10, 5)
    with col2:
        fuel_price = st.slider("Fuel Price Index", 0.8, 1.5, 1.0)
    with col3:
        policy_index = st.slider("Policy Support Index", 0.5, 2.0, 1.0)
    
    # Feature importance bar chart
    imp_factors = pd.DataFrame({
        'Driver': ['GDP Growth', 'Fuel Price', 'Policy Index', 'Past Sales Trend'],
        'Importance': [0.35, 0.25, 0.30, 0.10]
    })
    fig_imp = px.bar(imp_factors, x='Importance', y='Driver', orientation='h', title="Driver Importance (Illustrative)", color='Importance')
    st.plotly_chart(fig_imp, use_container_width=True)
    
    if st.button("🚀 Run Forecast with Drivers", type="primary"):
        if len(hist) < 3:
            st.error("Need at least 3 years of data.")
        else:
            X = np.arange(len(hist)).reshape(-1,1)
            y = hist['Sales'].values
            model = RandomForestRegressor(n_estimators=100, random_state=42)
            model.fit(X, y)
            base_pred = model.predict(np.arange(len(hist), len(hist)+forecast_horizon).reshape(-1,1))
            driver_mult = 1 + (gdp_growth-5)/50 + (fuel_price-1)*0.2 + (policy_index-1)*0.3
            final_pred = base_pred * driver_mult
            last_year = hist['Year'].max()
            future_years = [last_year+i+1 for i in range(forecast_horizon)]
            for i, yr in enumerate(future_years):
                st.metric(f"{yr} Forecast", format_currency(final_pred[i]))
            
            # Forecast line chart with confidence bands
            residuals = y - model.predict(X)
            std_res = np.std(residuals)
            upper = final_pred + 1.96*std_res
            lower = final_pred - 1.96*std_res
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=hist['Year'], y=hist['Sales']/1e6, mode='lines+markers', name='Historical'))
            fig.add_trace(go.Scatter(x=future_years, y=final_pred/1e6, mode='lines+markers', name='Forecast', line=dict(dash='dash')))
            fig.add_trace(go.Scatter(x=future_years, y=upper/1e6, mode='lines', name='Upper 95%', line=dict(dash='dot')))
            fig.add_trace(go.Scatter(x=future_years, y=lower/1e6, mode='lines', name='Lower 95%', fill='tonexty'))
            fig.update_layout(title=f"{target_type} Forecast with Driver Impact", height=500)
            st.plotly_chart(fig, use_container_width=True)
            download_csv(pd.DataFrame({'Year':future_years, 'Forecast (₹M)':final_pred/1e6}), "forecast")
            log_activity(st.session_state.user_id, "Forecast", f"{target_type} with drivers")

# ============================================================================
# TAB 6: PENETRATION INDEX (line + scatter for S-curve)
# ============================================================================
def tab_penetration():
    st.header("📈 EV Penetration Index & S‑Curve")
    ev_by_year = data['sales'].groupby('Year')['Sales'].sum().reset_index().rename(columns={'Sales':'EV_Sales'})
    ev_by_year['Total_Vehicles'] = 20e6 * (1.08 ** (ev_by_year['Year'] - 2015))
    ev_by_year['Penetration'] = (ev_by_year['EV_Sales'] / ev_by_year['Total_Vehicles']) * 100
    target = st.slider("Target Penetration (%)", 0, 30, 10)
    fig = px.line(ev_by_year, x='Year', y='Penetration', markers=True, title="EV Penetration Rate")
    fig.add_hline(y=target, line_dash="dash", line_color="red", annotation_text=f"Target {target}%")
    st.plotly_chart(fig, use_container_width=True)
    
    def logistic(x, L, k, x0): return L / (1 + np.exp(-k*(x - x0)))
    try:
        xdata = ev_by_year['Year'].values
        ydata = ev_by_year['Penetration'].values
        popt, _ = curve_fit(logistic, xdata, ydata, p0=[100, 0.5, 2022], maxfev=5000)
        future = np.arange(2024, 2031)
        pred_pen = logistic(future, *popt)
        fig2 = px.scatter(x=future, y=pred_pen, title="S‑Curve Projection", trendline="lowess")
        fig2.add_hline(y=target, line_dash="dash", line_color="red")
        st.plotly_chart(fig2, use_container_width=True)
        st.caption(f"Estimated year to reach {target}%: {future[np.argmax(pred_pen>=target)] if np.any(pred_pen>=target) else '>2030'}")
    except:
        st.warning("S‑curve fitting failed – insufficient data.")
    
    st.subheader("📊 State‑wise Penetration (Illustrative)")
    states = data['mfg']['State'].unique()
    np.random.seed(42)
    state_pen = pd.DataFrame({'State': states, 'Penetration %': np.random.uniform(0.5, 5, len(states))})
    state_pen = state_pen.sort_values('Penetration %', ascending=False).head(10)
    fig_state = px.bar(state_pen, x='State', y='Penetration %', title="Top States by EV Penetration (%)", color='Penetration %')
    st.plotly_chart(fig_state, use_container_width=True)
    
    tam = 0.3 * 300e6
    st.metric("Total Addressable Market (2030)", f"{tam/1e6:.0f}M vehicles")
    download_csv(ev_by_year, "penetration")

# ============================================================================
# TAB 7: POLICY SIMULATOR (bar chart for contribution)
# ============================================================================
def tab_policy():
    st.header("🏛️ Policy & Incentive Simulator")
    st.markdown("Adjust policy levers to see projected impact on EV sales.")
    
    col1, col2 = st.columns(2)
    with col1:
        subsidy = st.slider("Subsidy per EV (₹ Thousands)", 0, 200, 50, step=10)
        tax_benefit = st.slider("Tax Benefit (₹ Thousands)", 0, 300, 75, step=10)
    with col2:
        charger_target = st.slider("Target New Chargers (lakhs)", 0, 10, 2, step=1)
        adoption_multiplier = st.slider("Adoption Multiplier (from awareness campaigns)", 1.0, 2.0, 1.2, step=0.05)
    
    latest_year = data['sales']['Year'].max()
    base_sales = data['sales'][data['sales']['Year']==latest_year]['Sales'].sum()
    
    impact_subsidy = subsidy / 100 * 0.15
    impact_tax = tax_benefit / 100 * 0.10
    impact_charger = charger_target * 0.08
    total_factor = 1 + impact_subsidy + impact_tax + impact_charger
    projected_sales = base_sales * total_factor * adoption_multiplier
    
    st.metric("Projected Annual Sales (₹ Crores)", f"₹{projected_sales/1e7:.1f} Cr")
    st.metric("Increase vs Base", f"{((projected_sales/base_sales)-1)*100:.1f}%")
    
    factors = {
        "Subsidy": base_sales * impact_subsidy,
        "Tax Benefit": base_sales * impact_tax,
        "Charger Infra": base_sales * impact_charger,
        "Awareness": base_sales * (adoption_multiplier - 1)
    }
    df_factors = pd.DataFrame(list(factors.items()), columns=["Policy", "Added Sales (₹)"])
    fig = px.bar(df_factors, x='Policy', y='Added Sales (₹)', title="Contribution to Sales Increase", color='Added Sales (₹)')
    st.plotly_chart(fig, use_container_width=True)
    
    st.info("💡 This model estimates the combined effect of subsidies, tax benefits, charger rollout, and awareness campaigns.")
    download_csv(df_factors, "policy_impact")

# ============================================================================
# MAIN APP – 7 tabs
# ============================================================================
st.title("🚗 India EV Market Intelligence – Enterprise Edition")
st.caption(f"Welcome {st.session_state.username} | Role: {st.session_state.user_role}")
st.markdown("---")

tabs = st.tabs(["📊 Market Pulse", "🔌 Infrastructure", "🏆 Maker Leaderboard", "🔍 Segment Deep-Dive", "🔮 Forecasting", "📈 Penetration", "🏛️ Policy Simulator"])

with tabs[0]: tab_market_pulse()
with tabs[1]: tab_infrastructure()
with tabs[2]: tab_maker()
with tabs[3]: tab_segment()
with tabs[4]: tab_forecast()
with tabs[5]: tab_penetration()
with tabs[6]: tab_policy()

st.markdown("---")
st.caption("💡 Pro features: driver‑based forecasting, BCG matrix, S‑curve, policy simulator, saved views, email alerts.")

# In your main app, after loading the data dictionary (e.g., `data`)
from chatbot import set_chatbot_data, display_chatbot

set_chatbot_data(data)   # <-- pass your data dictionary

# Your existing dashboard code (tabs, charts, etc.)
# ...

# At the very end, call the sidebar assistant
display_chatbot()
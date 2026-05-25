"""
Authentication module - Modern Login/Register UI
"""

import streamlit as st
import database as db
from datetime import datetime

# ============================================================================
# SHARED STYLES (used by both login and register)
# ============================================================================
def _inject_common_css():
    st.markdown("""
    <style>
    /* Global page background */
    .stApp {
        background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);
    }
    
    /* Card container */
    .auth-card {
        background: rgba(255, 255, 255, 0.98);
        backdrop-filter: blur(10px);
        border-radius: 28px;
        padding: 2rem 2rem 2.5rem;
        box-shadow: 0 25px 50px -12px rgba(0, 0, 0, 0.5);
        transition: transform 0.3s ease, box-shadow 0.3s ease;
        border: 1px solid rgba(255,255,255,0.2);
    }
    .auth-card:hover {
        transform: translateY(-5px);
        box-shadow: 0 30px 60px -12px rgba(0, 0, 0, 0.6);
    }
    
    /* Header */
    .auth-header {
        text-align: center;
        margin-bottom: 2rem;
    }
    .auth-header h1 {
        font-size: 2.2rem;
        font-weight: 700;
        background: linear-gradient(135deg, #1e3a5f, #2c5282);
        -webkit-background-clip: text;
        background-clip: text;
        color: transparent;
        margin-bottom: 0.5rem;
    }
    .auth-header p {
        color: #4a5568;
        font-size: 0.9rem;
    }
    
    /* Input fields */
    .stTextInput > div > div > input {
        border-radius: 12px !important;
        border: 1px solid #e2e8f0 !important;
        padding: 0.75rem 1rem !important;
        font-size: 0.9rem !important;
        transition: all 0.2s ease;
    }
    .stTextInput > div > div > input:focus {
        border-color: #2c5282 !important;
        box-shadow: 0 0 0 2px rgba(44,82,130,0.2) !important;
    }
    
    /* Buttons */
    .stButton > button {
        border-radius: 40px !important;
        font-weight: 600 !important;
        padding: 0.6rem 1.2rem !important;
        transition: all 0.2s ease !important;
        border: none !important;
    }
    .stButton > button:first-child {
        background: linear-gradient(135deg, #1e3a5f, #2c5282) !important;
        color: white !important;
    }
    .stButton > button:first-child:hover {
        transform: translateY(-2px);
        box-shadow: 0 10px 20px -5px rgba(30,58,95,0.4);
        background: linear-gradient(135deg, #2c5282, #1e3a5f) !important;
    }
    .stButton > button:last-child {
        background: transparent !important;
        color: #2c5282 !important;
        border: 1px solid #2c5282 !important;
    }
    .stButton > button:last-child:hover {
        background: rgba(44,82,130,0.05) !important;
        transform: translateY(-2px);
    }
    
    /* Demo credentials box */
    .demo-box {
        background: #f1f5f9;
        border-radius: 16px;
        padding: 1rem;
        margin-top: 1.5rem;
        text-align: center;
        border: 1px solid #e2e8f0;
    }
    .demo-box p {
        margin: 0;
        font-size: 0.8rem;
        color: #334155;
    }
    .demo-box code {
        background: #e2e8f0;
        padding: 0.2rem 0.4rem;
        border-radius: 8px;
        font-size: 0.8rem;
    }
    
    /* Footer */
    .auth-footer {
        text-align: center;
        font-size: 0.7rem;
        color: #94a3b8;
        margin-top: 2rem;
    }
    
    /* Responsive */
    @media (max-width: 640px) {
        .auth-card {
            padding: 1.5rem;
            margin: 1rem;
        }
        .auth-header h1 {
            font-size: 1.8rem;
        }
    }
    </style>
    """, unsafe_allow_html=True)


def show_login_page():
    """Modern login page with gradient background and floating card"""
    _inject_common_css()
    
    # Use a three‑column layout for centering
    col1, col2, col3 = st.columns([1, 2, 1])
    
    with col2:
        st.markdown('<div class="auth-card">', unsafe_allow_html=True)
        
        # Header with icon
        st.markdown("""
        <div class="auth-header">
            <h1>🚗 EV Dashboard</h1>
            <p>India Electric Vehicle Market Intelligence</p>
        </div>
        """, unsafe_allow_html=True)
        
        # Login form
        with st.form("login_form"):
            username = st.text_input("👤 Username", placeholder="Enter your username", label_visibility="collapsed")
            password = st.text_input("🔒 Password", type="password", placeholder="Enter your password", label_visibility="collapsed")
            
            col_btn1, col_btn2 = st.columns(2)
            with col_btn1:
                submitted = st.form_submit_button("🔐 Login", use_container_width=True)
            with col_btn2:
                register = st.form_submit_button("📝 Register", use_container_width=True)
        
        if submitted:
            if username and password:
                user_id, role = db.verify_user(username, password)
                if user_id:
                    st.session_state.authenticated = True
                    st.session_state.user_id = user_id
                    st.session_state.username = username
                    st.session_state.user_role = role
                    db.log_activity(user_id, "Login", "Successful login")
                    st.rerun()
                else:
                    st.error("❌ Invalid username or password")
            else:
                st.warning("Please enter both username and password")
        
        if register:
            st.session_state.show_register = True
            st.rerun()
        
        # Demo credentials (stripped‑down version)
        st.markdown("""
        <div class="demo-box">
            <p><strong>Demo Access</strong><br>
            Admin: <code>admin</code> / <code>admin123</code><br>
            Demo: <code>demo</code> / <code>demo123</code></p>
        </div>
        """, unsafe_allow_html=True)
        
        st.markdown('<div class="auth-footer">© 2025 India EV Intelligence • Secure Platform</div>', unsafe_allow_html=True)
        
        st.markdown('</div>', unsafe_allow_html=True)  # close auth-card


def show_register_page():
    """Modern registration page with consistent styling"""
    _inject_common_css()
    
    col1, col2, col3 = st.columns([1, 2, 1])
    
    with col2:
        st.markdown('<div class="auth-card">', unsafe_allow_html=True)
        
        st.markdown("""
        <div class="auth-header">
            <h1>📝 Create Account</h1>
            <p>Join the EV intelligence platform</p>
        </div>
        """, unsafe_allow_html=True)
        
        with st.form("register_form"):
            username = st.text_input("👤 Username", placeholder="Choose a username", label_visibility="collapsed")
            email = st.text_input("📧 Email", placeholder="your@email.com", label_visibility="collapsed")
            password = st.text_input("🔒 Password", type="password", placeholder="Choose a password", label_visibility="collapsed")
            confirm_password = st.text_input("🔒 Confirm Password", type="password", placeholder="Confirm your password", label_visibility="collapsed")
            
            col_btn1, col_btn2 = st.columns(2)
            with col_btn1:
                submitted = st.form_submit_button("✅ Register", use_container_width=True)
            with col_btn2:
                back = st.form_submit_button("⬅️ Back to Login", use_container_width=True)
        
        if submitted:
            if not username or not password:
                st.error("Username and password are required")
            elif password != confirm_password:
                st.error("Passwords do not match")
            elif len(password) < 6:
                st.error("Password must be at least 6 characters")
            else:
                success = db.create_user(username, password, email)
                if success:
                    st.success("✅ Account created successfully! Please login.")
                    st.session_state.show_register = False
                    st.rerun()
                else:
                    st.error("Username already exists. Please choose another.")
        
        if back:
            st.session_state.show_register = False
            st.rerun()
        
        st.markdown('<div class="auth-footer">Already have an account? Use the “Back to Login” button.</div>', unsafe_allow_html=True)
        
        st.markdown('</div>', unsafe_allow_html=True)  # close auth-card


def check_auth():
    """Check if user is authenticated, otherwise show login/register."""
    if 'authenticated' not in st.session_state:
        st.session_state.authenticated = False
        st.session_state.show_register = False
    
    if not st.session_state.authenticated:
        if st.session_state.get('show_register', False):
            show_register_page()
        else:
            show_login_page()
        return False
    
    return True
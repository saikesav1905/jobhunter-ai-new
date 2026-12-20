import os

def secret(name, default=None):
    """Read from Streamlit secrets first, then environment variables."""
    try:
        import streamlit as st
        if name in st.secrets:
            return st.secrets[name]
    except Exception:
        pass
    return os.getenv(name, default)

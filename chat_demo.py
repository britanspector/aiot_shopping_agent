import streamlit as st
import requests

API_BASE = "http://127.0.0.1:8000"
CUSTOMER_ID = "customer_001"

# 初始化聊天历史
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []

st.set_page_config(page_title="Smart Cart Demo", layout="wide")
st.title("🛒 Smart Shopping Cart Demo")

col1, col2 = st.columns([3, 2])

# -------------------------------
# 左侧聊天窗口
# -------------------------------
with col1:
    st.subheader("💬 Chat with Smart Cart Agent")

    # 聊天输入表单
    with st.form("chat_form", clear_on_submit=True):
        user_input = st.text_input("Your message:")
        submit_btn = st.form_submit_button("Send")

        if submit_btn and user_input.strip():
            # append 用户消息
            st.session_state.chat_history.append(("You", user_input))

            # 调用后端
            try:
                resp = requests.post(f"{API_BASE}/agent_chat",
                                     json={"customer_id": CUSTOMER_ID, "message": user_input})
                data = resp.json()
                reply = data.get("reply", "No reply.")
            except Exception as e:
                reply = f"Error: {e}"

            # append 系统回复
            st.session_state.chat_history.append(("Agent", reply))

    # 渲染聊天历史 **必须放在表单之后**
    for sender, msg in st.session_state.chat_history:
        if sender == "You":
            st.markdown(f"**You:** {msg}")
        else:
            st.markdown(f"**Agent:** {msg}")

# -------------------------------
# 右侧状态面板
# -------------------------------
with col2:
    st.subheader("📦 Current Cart")
    try:
        resp = requests.get(f"{API_BASE}/cart/current", params={"customer_id": CUSTOMER_ID})
        cart = resp.json()
        items = cart.get("items", [])
        if items:
            for item in items:
                st.text(f"{item['quantity']} x {item['item_name']} (${item['line_total']})")
            st.text(f"Total: ${cart.get('total_price')}")
        else:
            st.text("Cart is empty.")
    except:
        st.text("Cart not loaded.")
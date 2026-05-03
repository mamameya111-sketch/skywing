import streamlit as st
import sqlite3
from datetime import datetime, timedelta
from openai import OpenAI
from dotenv import load_dotenv
import os
import re
import tempfile

# =====================
# 基礎設定
# =====================
load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

st.set_page_config(page_title="Skywing David v2.0", layout="wide")

DB_NAME = "tasks.db"

# =====================
# DB 初始化
# =====================
conn = sqlite3.connect(DB_NAME, check_same_thread=False)
c = conn.cursor()

c.execute("""
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task TEXT NOT NULL,
    owner TEXT NOT NULL,
    due TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT '進行中',
    created_at TEXT NOT NULL
)
""")
conn.commit()

# =====================
# 工具函數
# =====================
def today_str():
    return datetime.today().strftime("%Y-%m-%d")

def date_after_days(days):
    return (datetime.today() + timedelta(days=days)).strftime("%Y-%m-%d")

def get_status_label(due, status):
    today = today_str()

    if status == "完成":
        return "✅ 完成"
    if due < today:
        return "🔴 已逾期"
    if due == today:
        return "🟡 今日到期"
    return "🟢 進行中"

def fetch_tasks():
    return c.execute(
        "SELECT id, task, owner, due, status, created_at FROM tasks ORDER BY due ASC, id ASC"
    ).fetchall()

def add_task(task, owner, due):
    c.execute(
        "INSERT INTO tasks(task, owner, due, status, created_at) VALUES (?, ?, ?, ?, ?)",
        (task, owner, due, "進行中", today_str())
    )
    conn.commit()

def mark_done(task_id):
    c.execute("UPDATE tasks SET status='完成' WHERE id=?", (task_id,))
    conn.commit()

def postpone_one_day(task_id):
    row = c.execute("SELECT due FROM tasks WHERE id=?", (task_id,)).fetchone()
    if row:
        new_due = (datetime.strptime(row[0], "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d")
        c.execute("UPDATE tasks SET due=? WHERE id=?", (new_due, task_id))
        conn.commit()

def simulate_overdue():
    overdue_date = (datetime.today() - timedelta(days=1)).strftime("%Y-%m-%d")
    row = c.execute("SELECT id FROM tasks ORDER BY id ASC LIMIT 1").fetchone()
    if row:
        c.execute("UPDATE tasks SET due=? WHERE id=?", (overdue_date, row[0]))
        conn.commit()
        return True
    return False

def parse_task_from_message(msg):
    """
    MVP 規則解析：
    支援：
    - 三天後 / 3天後
    - 明天
    - 今天
    - 追小王交 ERP 報告
    - 叫小王完成 ERP 報告
    """

    due = None

    if "三天後" in msg or "3天後" in msg:
        due = date_after_days(3)
    elif "明天" in msg:
        due = date_after_days(1)
    elif "今天" in msg or "今日" in msg:
        due = today_str()

    if due is None:
        return None

    owner = "未指定"

    owner_match = re.search(r"(?:追|請|叫|讓)([\u4e00-\u9fa5A-Za-z0-9]{2,10})(?:交|完成|提供|回報|整理)", msg)
    if owner_match:
        owner = owner_match.group(1)

    task_text = msg

    task_match = re.search(r"(?:交|完成|提供|回報|整理)\s*(.+)", msg)
    if task_match:
        task_text = task_match.group(1).strip()

    return {
        "task": task_text,
        "owner": owner,
        "due": due
    }

def speak_text_browser(text):
    try:
        speech_file = tempfile.NamedTemporaryFile(delete=False, suffix=".mp3")
        speech_path = speech_file.name
        speech_file.close()

        with client.audio.speech.with_streaming_response.create(
            model="gpt-4o-mini-tts",
            voice="echo",
            input=text[:1000]
        ) as response:
            response.stream_to_file(speech_path)

        return speech_path

    except Exception as e:
        st.error(f"語音錯誤: {e}")
        return None



# =====================
# UI Header
# =====================
st.title("👤 David Lin")
st.subheader("Head of IT｜Skywing AI Employee v2.0｜主動追進度主管版")

# =====================
# 取得任務
# =====================
tasks = fetch_tasks()

# =====================
# 主動提醒區
# =====================
alerts = []

for task_id, task, owner, due, status, created_at in tasks:
    if status != "完成" and due <= today_str():
        label = get_status_label(due, status)
        alerts.append(f"{label}｜{owner}｜{task}｜到期日：{due}")

if alerts:
    st.warning("📌 David 今日追蹤事項")
    for a in alerts:
        st.write("• " + a)
else:
    st.success("✅ 今日沒有到期或逾期任務")

# =====================
# 測試按鈕
# =====================
col_a, col_b = st.columns(2)

with col_a:
    if st.button("🔴 模擬第一筆任務逾期"):
        ok = simulate_overdue()
        if ok:
            st.success("已將第一筆任務改成昨天到期，請按 F5 重新整理")
        else:
            st.warning("目前沒有任務可模擬")

with col_b:
    if st.button("➕ 建立範例任務"):
        add_task("ERP 每日下午三點變慢分析報告", "小王", date_after_days(3))
        st.success("已建立範例任務，請按 F5 重新整理")

# =====================
# Sidebar 任務看板
# =====================
st.sidebar.title("📋 任務看板")

tasks = fetch_tasks()

if not tasks:
    st.sidebar.info("目前沒有任務")
else:
    for task_id, task, owner, due, status, created_at in tasks:
        show_status = get_status_label(due, status)

        st.sidebar.write(f"### #{task_id} {show_status}")
        st.sidebar.write(f"**任務：** {task}")
        st.sidebar.write(f"**負責人：** {owner}")
        st.sidebar.write(f"**到期：** {due}")

        btn_col1, btn_col2 = st.sidebar.columns(2)

        with btn_col1:
            if st.button("完成", key=f"done_{task_id}"):
                mark_done(task_id)
                st.rerun()

        with btn_col2:
            if st.button("+1天", key=f"postpone_{task_id}"):
                postpone_one_day(task_id)
                st.rerun()

        st.sidebar.write("---")

# =====================
# Chat 區
# =====================
if "messages" not in st.session_state:
    st.session_state.messages = []

for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        st.write(m["content"])

msg = st.chat_input("請交辦工作或提出問題，例如：David，請三天後追小王交 ERP 分析報告")

if msg:
    st.session_state.messages.append({"role": "user", "content": msg})

    with st.chat_message("user"):
        st.write(msg)

    parsed = parse_task_from_message(msg)

    if parsed:
        add_task(parsed["task"], parsed["owner"], parsed["due"])

        reply = f"""
已建立追蹤任務。

負責人：{parsed["owner"]}  
任務：{parsed["task"]}  
到期日：{parsed["due"]}  
狀態：進行中

我會把這件事列入追蹤清單，到期時主動提醒。
"""

    else:
        task_summary = "\n".join(
            [
                f"- #{task_id}｜{get_status_label(due, status)}｜{owner}｜{task}｜到期：{due}"
                for task_id, task, owner, due, status, created_at in fetch_tasks()
            ]
        )

        system_prompt = f"""
你是 David Lin，成熟的 Head of IT，25年製造業資訊主管經驗。

你的定位不是聊天機器人，而是 AI 主管。
你要展現：
- 穩重成熟
- 有責任感
- 先止血，再追根因
- 對老闆講結論
- 對部門講細節
- 會追蹤任務
- 會提醒風險
- 回答要像企業主管，不像客服

目前任務清單：
{task_summary if task_summary else "目前沒有任務。"}
"""

        response = client.chat.completions.create(
            model="gpt-4.1-mini",
            messages=[
                {"role": "system", "content": system_prompt},
                *st.session_state.messages
            ]
        )

        reply = response.choices[0].message.content

    st.session_state.messages.append({"role": "assistant", "content": reply})

    with st.chat_message("assistant"):
        st.write(reply)

	audio_path = speak_text_browser(reply)

	if audio_path:
		with open(audio_path, "rb") as f:
        		audio_bytes = f.read()
       			st.audio(audio_bytes, format="audio/mp3")


import random
from datetime import date, timedelta
import requests
import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(page_title="매일 영단어 퀴즈", page_icon="📚", layout="centered")

SCRIPT_URL = st.secrets["APPS_SCRIPT_URL"]
INTERVALS = {1: 1, 2: 3, 3: 7, 4: 14, 5: 30}


def speak_text(text: str, lang: str = "en-US", rate: float = 0.95):
    safe_text = (
        str(text)
        .replace("\\", "\\\\")
        .replace("'", "\\'")
        .replace("\n", " ")
        .replace("\r", " ")
    )
    html = f"""
    <script>
    (function() {{
        if (!('speechSynthesis' in window)) return;
        window.speechSynthesis.cancel();
        const utter = new SpeechSynthesisUtterance('{safe_text}');
        utter.lang = '{lang}';
        utter.rate = {rate};
        const voices = window.speechSynthesis.getVoices();
        const enVoice = voices.find(v => v.lang && v.lang.toLowerCase().startsWith('en'));
        if (enVoice) utter.voice = enVoice;
        window.speechSynthesis.speak(utter);
    }})();
    </script>
    """
    components.html(html, height=0, width=0)


def load_words():
    res = requests.get(SCRIPT_URL, timeout=15)
    res.raise_for_status()
    rows = res.json()
    if len(rows) < 2:
        return []
    headers = [str(h).strip() for h in rows[0]]
    col_idx = {h: idx + 1 for idx, h in enumerate(headers)}
    records = []
    for r_offset, row in enumerate(rows[1:]):
        item = {headers[i]: (row[i] if i < len(row) else "") for i in range(len(headers))}
        if not str(item.get("word", "")).strip():
            continue
        item["row_num"] = r_offset + 2
        item["col_level"] = col_idx.get("level", 4)
        item["col_next_review"] = col_idx.get("next_review", 5)
        item["col_wrong_count"] = col_idx.get("wrong_count", 6)
        item["level"] = int(item["level"]) if str(item.get("level", "")).strip().isdigit() else 0
        item["wrong_count"] = int(item["wrong_count"]) if str(item.get("wrong_count", "")).strip().isdigit() else 0
        item["next_review"] = str(item.get("next_review", "")).strip()
        records.append(item)
    return records


def update_cell(row, col, value):
    requests.post(
        SCRIPT_URL,
        json={"row": row, "col": col, "value": value},
        timeout=15,
    ).raise_for_status()


if "queue" not in st.session_state:
    all_words = load_words()
    today_str = date.today().isoformat()
    review_words = [w for w in all_words if w["next_review"] != "" and w["next_review"] <= today_str]
    new_words = [w for w in all_words if w["level"] == 0 and w["next_review"] == ""][:5]
    today_queue = review_words + new_words
    random.shuffle(today_queue)

    st.session_state.all_words = all_words
    st.session_state.queue = today_queue
    st.session_state.total = len(today_queue)
    st.session_state.done = 0
    st.session_state.answered = False
    st.session_state.is_correct = False
    st.session_state.options = []
    st.session_state.audio_trigger = 0

st.title("📚 매일 중학 영단어")

if not st.session_state.queue:
    st.success("🎉 오늘의 영단어 학습을 모두 완료했습니다!")
    if st.button("새로고침 / 추가 학습하기", use_container_width=True):
        st.session_state.clear()
        st.rerun()
    st.stop()

st.progress(st.session_state.done / max(st.session_state.total, 1))
st.caption(f"남은 문제: {len(st.session_state.queue)}개")

current = st.session_state.queue[0]

if not st.session_state.options:
    other_meanings = list({w["meaning"] for w in st.session_state.all_words if w["meaning"] != current["meaning"] and w["meaning"]})
    distractors = random.sample(other_meanings, min(3, len(other_meanings)))
    opts = distractors + [current["meaning"]]
    random.shuffle(opts)
    st.session_state.options = opts

st.markdown(f"## **{current['word']}**")

col_btn1, col_btn2 = st.columns(2)
with col_btn1:
    if st.button("🔊 단어 듣기", use_container_width=True):
        st.session_state.audio_trigger += 1
        speak_text(current["word"], lang="en-US", rate=0.9)
with col_btn2:
    if current.get("example") and st.button("🎧 예문 듣기", use_container_width=True):
        st.session_state.audio_trigger += 1
        speak_text(current["example"], lang="en-US", rate=0.95)

if current.get("example"):
    st.info(f"예문: {current['example']}")

if not st.session_state.answered:
    for opt in st.session_state.options:
        if st.button(opt, use_container_width=True):
            st.session_state.answered = True
            today = date.today()
            if opt == current["meaning"]:
                st.session_state.is_correct = True
                new_level = min(current["level"] + 1, 5)
                next_date = (today + timedelta(days=INTERVALS[new_level])).isoformat()
                update_cell(current["row_num"], current["col_level"], new_level)
                update_cell(current["row_num"], current["col_next_review"], next_date)
                st.session_state.done += 1
            else:
                st.session_state.is_correct = False
                tomorrow = (today + timedelta(days=1)).isoformat()
                new_wrong = current["wrong_count"] + 1
                update_cell(current["row_num"], current["col_level"], 0)
                update_cell(current["row_num"], current["col_next_review"], tomorrow)
                update_cell(current["row_num"], current["col_wrong_count"], new_wrong)
                st.session_state.queue.append(current)
            st.rerun()
else:
    if st.session_state.is_correct:
        st.success(f"⭕ 정답입니다! ({current['meaning']})")
    else:
        st.error(f"❌ 오답입니다. 정답은 **{current['meaning']}** 입니다. (잠시 후 다시 나와요!)")

    if st.button("다음 문제 ➡️", type="primary", use_container_width=True):
        st.session_state.queue.pop(0)
        st.session_state.answered = False
        st.session_state.options = []
        st.rerun()

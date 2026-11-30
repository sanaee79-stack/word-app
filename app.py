import streamlit as st
import gspread
from google.oauth2.service_account import Credentials
import random
from datetime import date, timedelta

st.set_page_config(page_title="매일 영단어 퀴즈", page_icon="📚", layout="centered")

# 1. 구글 시트 연결
@st.cache_resource
def get_sheet():
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive"
    ]
    creds = Credentials.from_service_account_info(st.secrets["gcp_service_account"], scopes=scopes)
    client = gspread.authorize(creds)
    return client.open("Word").sheet1

sheet = get_sheet()

# 2. 데이터 불러오기
def load_words():
    records = sheet.get_all_records()
    for i, r in enumerate(records):
        r["row_num"] = i + 2  # 시트 실제 행 번호
        r["level"] = int(r["level"]) if str(r.get("level", "")).strip().isdigit() else 0
        r["wrong_count"] = int(r["wrong_count"]) if str(r.get("wrong_count", "")).strip().isdigit() else 0
        r["next_review"] = str(r.get("next_review", "")).strip()
    return records

# 복습 주기 (일 단위)
INTERVALS = {1: 1, 2: 3, 3: 7, 4: 14, 5: 30}

# 3. 오늘의 문제 생성 (오늘 복습할 오답 + 새 단어 5개)
if "queue" not in st.session_state:
    all_words = load_words()
    today_str = date.today().isoformat()

    review_words = [
        w for w in all_words
        if w["next_review"] != "" and w["next_review"] <= today_str
    ]
    new_words = [
        w for w in all_words
        if w["level"] == 0 and w["next_review"] == ""
    ][:5]

    today_queue = review_words + new_words
    random.shuffle(today_queue)

    st.session_state.all_words = all_words
    st.session_state.queue = today_queue
    st.session_state.total = len(today_queue)
    st.session_state.done = 0
    st.session_state.answered = False
    st.session_state.is_correct = False
    st.session_state.options = []

st.title("📚 매일 중학 영단어")

# 학습 완료 화면
if not st.session_state.queue:
    st.success("🎉 오늘의 영단어 학습을 모두 완료했습니다!")
    if st.button("새로고침 / 추가 학습하기", use_container_width=True):
        st.session_state.clear()
        st.rerun()
    st.stop()

# 진행률 표시
st.progress(st.session_state.done / max(st.session_state.total, 1))
st.caption(f"남은 문제: {len(st.session_state.queue)}개")

current = st.session_state.queue[0]

# 보기 4개 생성
if not st.session_state.options:
    other_meanings = list({
        w["meaning"] for w in st.session_state.all_words
        if w["meaning"] != current["meaning"] and w["meaning"]
    })
    distractors = random.sample(other_meanings, min(3, len(other_meanings)))
    opts = distractors + [current["meaning"]]
    random.shuffle(opts)
    st.session_state.options = opts

# 문제 카드
st.markdown(f"## **{current['word']}**")
if current.get("example"):
    st.info(f"예문: {current['example']}")

# 선택지 버튼
if not st.session_state.answered:
    for opt in st.session_state.options:
        if st.button(opt, use_container_width=True):
            st.session_state.answered = True
            today = date.today()
            if opt == current["meaning"]:
                st.session_state.is_correct = True
                new_level = min(current["level"] + 1, 5)
                next_date = (today + timedelta(days=INTERVALS[new_level])).isoformat()
                sheet.update_cell(current["row_num"], 4, new_level)
                sheet.update_cell(current["row_num"], 5, next_date)
                st.session_state.done += 1
            else:
                st.session_state.is_correct = False
                tomorrow = (today + timedelta(days=1)).isoformat()
                new_wrong = current["wrong_count"] + 1
                sheet.update_cell(current["row_num"], 4, 0)
                sheet.update_cell(current["row_num"], 5, tomorrow)
                sheet.update_cell(current["row_num"], 6, new_wrong)
                # 틀린 문제는 오늘 세션 맨 뒤로 다시 추가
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

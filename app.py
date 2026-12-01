import io
import random
from datetime import date, datetime, timedelta
from gtts import gTTS
import requests
import streamlit as st

st.set_page_config(page_title="S & M 영단어 퀴즈", page_icon="📚", layout="centered")

SCRIPT_URL = st.secrets["APPS_SCRIPT_URL"]
INTERVALS = {1: 1, 2: 3, 3: 7, 4: 14, 5: 30}
SHEET_OPTIONS = {
    "S (시트1)": "시트1",
    "M (시트2)": "시트2",
}


@st.cache_data(show_spinner=False)
def text_to_mp3(text: str, lang: str = "en") -> bytes:
    clean = str(text).strip()
    buf = io.BytesIO()
    gTTS(text=clean, lang=lang).write_to_fp(buf)
    buf.seek(0)
    return buf.read()


def load_words(sheet_name: str) -> list[dict]:
    res = requests.get(SCRIPT_URL, params={"sheet": sheet_name}, timeout=15)
    res.raise_for_status()
    rows = res.json()
    if not rows:
        return []

    # Apps Script가 객체 리스트로 반환하는 경우
    if isinstance(rows[0], dict):
        records = []
        for idx, item in enumerate(rows, start=2):
            word = str(item.get("word", "")).strip()
            meaning = str(item.get("meaning", "")).strip()
            example = str(item.get("example") or item.get("sentence") or "").strip()
            if not word or not meaning:
                continue
            records.append({
                "row_index": int(item.get("row_index") or idx),
                "word": word,
                "meaning": meaning,
                "example": example,
                "level": int(item.get("level") or 0),
                "next_review": str(item.get("next_review") or "").strip()[:10],
                "wrong_count": int(item.get("wrong_count") or 0),
            })
        return records

    # Apps Script가 2차원 배열로 반환하는 경우
    if len(rows) < 2:
        return []

    headers = [str(h).strip() for h in rows[0]]
    col_idx = {h: i + 1 for i, h in enumerate(headers)}
    ex_col = "example" if "example" in headers else ("sentence" if "sentence" in headers else None)

    records = []
    for row_num, r in enumerate(rows[1:], start=2):
        word = str(r[headers.index("word")] if "word" in headers and len(r) > headers.index("word") else "").strip()
        meaning = str(r[headers.index("meaning")] if "meaning" in headers and len(r) > headers.index("meaning") else "").strip()
        example = str(r[headers.index(ex_col)] if ex_col and len(r) > headers.index(ex_col) else "").strip()
        if not word or not meaning:
            continue

        lvl_raw = r[headers.index("level")] if "level" in headers and len(r) > headers.index("level") else 0
        nr_raw = r[headers.index("next_review")] if "next_review" in headers and len(r) > headers.index("next_review") else ""
        wc_raw = r[headers.index("wrong_count")] if "wrong_count" in headers and len(r) > headers.index("wrong_count") else 0

        try:
            level = int(float(lvl_raw)) if str(lvl_raw).strip() != "" else 0
        except ValueError:
            level = 0

        try:
            wrong_count = int(float(wc_raw)) if str(wc_raw).strip() != "" else 0
        except ValueError:
            wrong_count = 0

        records.append({
            "row_index": row_num,
            "col_level": col_idx.get("level", 4),
            "col_next_review": col_idx.get("next_review", 5),
            "col_wrong_count": col_idx.get("wrong_count", 6),
            "word": word,
            "meaning": meaning,
            "example": example,
            "level": level,
            "next_review": str(nr_raw).strip()[:10],
            "wrong_count": wrong_count,
        })
    return records


def save_progress(sheet_name: str, record: dict) -> None:
    payload = {
        "sheet": sheet_name,
        "row_index": record["row_index"],
        "col_level": record.get("col_level", 4),
        "col_next_review": record.get("col_next_review", 5),
        "col_wrong_count": record.get("col_wrong_count", 6),
        "level": record["level"],
        "next_review": record["next_review"],
        "wrong_count": record["wrong_count"],
    }
    res = requests.post(SCRIPT_URL, json=payload, timeout=15)
    res.raise_for_status()


def calc_next_review(new_level: int) -> str:
    days = INTERVALS.get(new_level, 30 if new_level > 5 else 1)
    return (date.today() + timedelta(days=days)).strftime("%Y-%m-%d")


st.title("📚 S & M 영어 단어 퀴즈")

selected_label = st.radio("단어장 선택", list(SHEET_OPTIONS.keys()), horizontal=True)
selected_sheet = SHEET_OPTIONS[selected_label]

if st.session_state.get("current_sheet") != selected_sheet:
    st.session_state.current_sheet = selected_sheet
    st.session_state.all_words = None
    st.session_state.queue = []
    st.session_state.q_idx = 0
    st.session_state.submitted = False
    st.session_state.feedback = None
    st.session_state.options = []
    st.session_state.option_key = None

if st.session_state.all_words is None:
    with st.spinner(f"{selected_label} 단어를 불러오는 중..."):
        try:
            words = load_words(selected_sheet)
        except Exception as e:
            st.error(f"단어장을 불러오지 못했습니다: {e}")
            st.stop()

        today_str = datetime.now().strftime("%Y-%m-%d")
        due_words = [w for w in words if not w["next_review"] or w["next_review"] <= today_str]
        pool = due_words if due_words else words
        random.shuffle(pool)

        st.session_state.all_words = words
        st.session_state.queue = pool[:20]
        st.session_state.q_idx = 0
        st.session_state.submitted = False
        st.session_state.feedback = None

queue = st.session_state.queue
q_idx = st.session_state.q_idx

if not queue:
    st.info(f"`{selected_sheet}` 시트에 등록된 단어가 없습니다. 시트에 단어를 입력해 주세요.")
    st.stop()

if q_idx >= len(queue):
    st.success(f"🎉 {selected_label} 오늘 퀴즈({len(queue)}문제)를 모두 마쳤습니다!")
    if st.button("새 랜덤 퀴즈 시작"):
        st.session_state.all_words = None
        st.rerun()
    st.stop()

current = queue[q_idx]
st.progress(q_idx / len(queue), text=f"{selected_label} 진행률: {q_idx + 1} / {len(queue)}")

st.markdown(f"### **{current['word']}**")

audio_col1, audio_col2 = st.columns([1, 1])
with audio_col1:
    if st.button("🔊 단어 발음", key=f"tts_word_{selected_sheet}_{q_idx}_{current['word']}"):
        st.audio(text_to_mp3(current["word"], lang="en"), format="audio/mp3")

if current.get("example"):
    st.info(f"💬 {current['example']}")
    with audio_col2:
        if st.button("🔊 문장 듣기", key=f"tts_ex_{selected_sheet}_{q_idx}_{current['word']}"):
            st.audio(text_to_mp3(current["example"], lang="en"), format="audio/mp3")

option_key = f"{selected_sheet}_{q_idx}_{current['word']}"
if st.session_state.get("option_key") != option_key:
    other_meanings = list({
        w["meaning"] for w in st.session_state.all_words
        if w["meaning"] != current["meaning"]
    })
    distractors = random.sample(other_meanings, min(3, len(other_meanings)))
    opts = distractors + [current["meaning"]]
    random.shuffle(opts)
    st.session_state.options = opts
    st.session_state.option_key = option_key

choice = st.radio(
    "알맞은 뜻을 고르세요",
    st.session_state.options,
    index=None,
    key=f"radio_{option_key}",
)

col1, col2 = st.columns(2)
with col1:
    check_clicked = st.button(
        "정답 확인",
        type="primary",
        disabled=st.session_state.submitted or choice is None,
        key=f"check_{option_key}",
    )

if check_clicked and choice is not None:
    st.session_state.submitted = True
    if choice == current["meaning"]:
        new_level = current["level"] + 1
        new_wrong = current["wrong_count"]
        next_rev = calc_next_review(new_level)
        st.session_state.feedback = ("success", f"정답입니다! (다음 복습: {next_rev})")
    else:
        new_level = 1
        new_wrong = current["wrong_count"] + 1
        next_rev = (date.today() + timedelta(days=1)).strftime("%Y-%m-%d")
        st.session_state.feedback = ("error", f"오답입니다. 정답은 **{current['meaning']}** 입니다. (내일 다시 복습)")

    current["level"] = new_level
    current["wrong_count"] = new_wrong
    current["next_review"] = next_rev

    try:
        save_progress(selected_sheet, current)
    except Exception as e:
        st.warning(f"결과는 화면에 반영되었지만 시트 저장 중 오류가 발생했습니다: {e}")

if st.session_state.feedback:
    fb_type, fb_msg = st.session_state.feedback
    if fb_type == "success":
        st.success(fb_msg)
    else:
        st.error(fb_msg)

with col2:
    if st.button("다음 문제 ➡️", disabled=not st.session_state.submitted, key=f"next_{option_key}"):
        st.session_state.q_idx += 1
        st.session_state.submitted = False
        st.session_state.feedback = None
        st.rerun()

import json
import os
import re
from datetime import date, datetime, timedelta
import streamlit as st

VOCAB_FILE = os.path.join(os.path.dirname(__file__), "..", "vocab.json")
BOX_INTERVALS = {1: 1, 2: 2, 3: 4, 4: 8, 5: 15}
WORD_PATTERN = re.compile(r"^[A-Za-z\-']+$")


def load_vocab():
    if not os.path.exists(VOCAB_FILE):
        return []

    try:
        with open(VOCAB_FILE, "r", encoding="utf-8") as handle:
            data = json.load(handle)
            if not isinstance(data, list):
                return []
            return data
    except (ValueError, OSError):
        return []


def save_vocab(words):
    with open(VOCAB_FILE, "w", encoding="utf-8") as handle:
        json.dump(words, handle, ensure_ascii=False, indent=2)


def parse_date(value):
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def format_date(value):
    if not value:
        return "-"
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def next_review_date(box, base_date=None):
    base = base_date or date.today()
    interval = BOX_INTERVALS.get(box, 1)
    return base + timedelta(days=interval)


def get_due_words(words):
    today = date.today()
    due = []
    for item in words:
        next_review = parse_date(item.get("next_review"))
        if not next_review or next_review <= today:
            due.append(item)
    return due


def next_id(words):
    if not words:
        return 1
    return max(int(item["id"]) for item in words) + 1


def print_table(words):
    if not words:
        st.info("표시할 단어가 없습니다.")
        return
    
    data = []
    for item in words:
        data.append({
            "ID": str(item.get("id", "-")),
            "Word": item.get("word", "-"),
            "Meaning": item.get("meaning", "-"),
            "Example": item.get("example", "-"),
            "Box": str(item.get("box", "-")),
            "Created": format_date(item.get("created_at")),
            "Last": format_date(item.get("last_review")),
            "Next": format_date(item.get("next_review")),
            "Correct": str(item.get("correct_streak", 0)),
            "Wrong": str(item.get("wrong_streak", 0)),
        })
    
    st.dataframe(data, use_container_width=True)


def validate_word(word):
    if not word:
        return False
    if not WORD_PATTERN.match(word):
        return False
    return True


def add_word(words):
    st.subheader("📝 단어 추가")
    
    col1, col2 = st.columns(2)
    with col1:
        word = st.text_input("영어 단어", placeholder="예: apple").strip()
    with col2:
        meaning = st.text_input("한국어 뜻", placeholder="예: 사과").strip()
    
    example = st.text_area("예시 문장 (선택)", placeholder="예: An apple a day keeps the doctor away.", height=80).strip()
    
    if st.button("단어 추가", type="primary"):
        if not validate_word(word):
            st.error("단어는 영어 알파벳, 대시(-), 작은따옴표(')만 허용합니다.")
            return
        
        if not meaning:
            st.error("한국어 뜻을 입력해야 합니다.")
            return
        
        item = {
            "id": next_id(words),
            "word": word,
            "meaning": meaning,
            "example": example if example else "-",
            "box": 1,
            "created_at": date.today().isoformat(),
            "last_review": None,
            "next_review": next_review_date(1).isoformat(),
            "correct_streak": 0,
            "wrong_streak": 0,
        }
        words.append(item)
        save_vocab(words)
        st.success(f"✅ 단어가 추가되었습니다. (ID={item['id']}, 복습일: {item['next_review']})")
        st.rerun()


def list_words(words, due_only=False):
    if due_only:
        display = get_due_words(words)
        title = "📅 오늘 복습 대상"
    else:
        display = words
        title = "📚 전체 단어 목록"

    st.subheader(f"{title} ({len(display)}개)")
    
    if not display:
        st.info("표시할 단어가 없습니다.")
        return
    
    print_table(display)


def delete_word(words):
    st.subheader("🗑️  단어 삭제")
    
    if not words:
        st.warning("저장된 단어가 없습니다.")
        return

    word_options = [f"ID {item['id']}: {item['word']}" for item in words]
    selected = st.selectbox("삭제할 단어 선택", word_options)
    
    if selected:
        selected_id = int(selected.split(":")[0].replace("ID", "").strip())
        
        if st.button("단어 삭제", type="secondary"):
            for item in words:
                if item["id"] == selected_id:
                    words.remove(item)
                    save_vocab(words)
                    st.success(f"✅ ID={selected_id} 단어가 삭제되었습니다.")
                    st.rerun()
                    return
            
            st.error(f"❌ ID={selected_id}를 찾을 수 없습니다.")


def evaluate_answer(item, answer):
    correct = item["meaning"].strip().lower()
    user_answer = answer.strip().lower()
    if user_answer == correct or correct in user_answer or user_answer in correct:
        return True
    return False


def update_review(item, was_correct):
    today = date.today()
    if was_correct:
        item["box"] = min(item.get("box", 1) + 1, 5)
        item["correct_streak"] = item.get("correct_streak", 0) + 1
        item["wrong_streak"] = 0
    else:
        item["box"] = 1
        item["wrong_streak"] = item.get("wrong_streak", 0) + 1
        item["correct_streak"] = 0

    item["last_review"] = today.isoformat()
    item["next_review"] = next_review_date(item["box"], today).isoformat()


def quiz(words):
    st.subheader("❓ 퀴즈")
    
    if not words:
        st.warning("저장된 단어가 없습니다. 먼저 단어를 추가해주세요.")
        return

    # 세션 상태 초기화
    if "quiz_started" not in st.session_state:
        st.session_state.quiz_started = False
        st.session_state.quiz_index = 0
        st.session_state.quiz_words = []
        st.session_state.quiz_correct_count = 0
        st.session_state.quiz_total_count = 0
    
    # 퀴즈 시작
    if not st.session_state.quiz_started:
        due = get_due_words(words)
        ordered = due + [item for item in words if item not in due]
        
        if st.button("퀴즈 시작", type="primary", use_container_width=True):
            st.session_state.quiz_started = True
            st.session_state.quiz_words = ordered
            st.session_state.quiz_index = 0
            st.session_state.quiz_correct_count = 0
            st.session_state.quiz_total_count = len(ordered)
            
            if due:
                st.info(f"📌 오늘 복습 대상 {len(due)}개를 우선 출제합니다. 총 {len(words)}개 단어 중 출제됩니다.")
            else:
                st.info(f"📌 오늘 복습 대상이 없습니다. 전체 {len(words)}개 단어를 순차 출제합니다.")
            
            st.rerun()
    
    # 퀴즈 진행
    if st.session_state.quiz_started:
        quiz_words = st.session_state.quiz_words
        idx = st.session_state.quiz_index
        
        if idx < len(quiz_words):
            item = quiz_words[idx]
            progress = idx + 1
            total = len(quiz_words)
            
            # 진행도 표시
            st.progress(progress / total)
            st.caption(f"진행도: {progress}/{total}")
            
            # 문제 표시
            col1, col2 = st.columns(2)
            with col1:
                st.metric("단어", item['word'])
            with col2:
                st.metric("박스", item['box'])
            
            # 예시 문장 표시
            if item['example'] != "-":
                st.info(f"💡 예시: {item['example']}")
            
            # 답변 입력
            user_answer = st.text_input("뜻을 입력하세요", placeholder=f"예: {item['meaning']}", key=f"answer_{idx}")
            
            col1, col2, col3 = st.columns(3)
            
            with col1:
                if st.button("정답 확인", type="primary", use_container_width=True):
                    if evaluate_answer(item, user_answer):
                        st.success("✅ 정답입니다!")
                        st.session_state.quiz_correct_count += 1
                        update_review(item, True)
                    else:
                        st.error(f"❌ 오답입니다. 정답: {item['meaning']}")
                        update_review(item, False)
                    
                    st.session_state.quiz_index += 1
                    st.rerun()
            
            with col2:
                if st.button("건너뛰기", use_container_width=True):
                    st.session_state.quiz_index += 1
                    st.rerun()
            
            with col3:
                if st.button("종료", use_container_width=True):
                    save_vocab(words)
                    st.session_state.quiz_started = False
                    st.session_state.quiz_index = 0
                    st.session_state.quiz_words = []
                    st.rerun()
        
        else:
            # 퀴즈 종료
            st.balloons()
            st.success("✅ 퀴즈가 완료되었습니다!")
            
            col1, col2 = st.columns(2)
            with col1:
                st.metric("정답", st.session_state.quiz_correct_count)
            with col2:
                st.metric("총 문제", st.session_state.quiz_total_count)
            
            accuracy = (st.session_state.quiz_correct_count / st.session_state.quiz_total_count * 100) if st.session_state.quiz_total_count > 0 else 0
            st.info(f"정답률: {accuracy:.1f}%")
            
            save_vocab(words)
            
            if st.button("새로운 퀴즈 시작", type="primary", use_container_width=True):
                st.session_state.quiz_started = False
                st.session_state.quiz_index = 0
                st.session_state.quiz_words = []
                st.rerun()


def main():
    # 페이지 설정
    st.set_page_config(
        page_title="영어 단어 암기 앱",
        page_icon="📚",
        layout="wide",
        initial_sidebar_state="expanded"
    )
    
    # 제목
    st.title("📚 영어 단어 암기 앱")
    
    # 데이터 로드
    words = load_vocab()
    
    # 사이드바 네비게이션
    with st.sidebar:
        st.header("메뉴")
        page = st.radio(
            "기능을 선택하세요:",
            [
                "📝 단어 추가",
                "📚 전체 목록",
                "📅 오늘 복습",
                "❓ 퀴즈",
                "🗑️  단어 삭제",
                "ℹ️  정보"
            ],
            index=0
        )
    
    # 통계 정보
    if words:
        with st.sidebar:
            st.divider()
            st.subheader("📊 통계")
            col1, col2 = st.columns(2)
            with col1:
                st.metric("전체 단어", len(words))
            with col2:
                st.metric("복습 대기", len(get_due_words(words)))
            
            # 박스별 단어 수
            box_counts = {}
            for item in words:
                box = item.get("box", 1)
                box_counts[box] = box_counts.get(box, 0) + 1
            
            if box_counts:
                st.caption("박스별 단어 수")
                for box in sorted(box_counts.keys()):
                    st.caption(f"  Box {box}: {box_counts[box]}개")
    
    # 페이지별 콘텐츠
    if page == "📝 단어 추가":
        add_word(words)
    
    elif page == "📚 전체 목록":
        list_words(words, due_only=False)
    
    elif page == "📅 오늘 복습":
        list_words(words, due_only=True)
    
    elif page == "❓ 퀴즈":
        quiz(words)
    
    elif page == "🗑️  단어 삭제":
        delete_word(words)
    
    elif page == "ℹ️  정보":
        st.subheader("ℹ️  앱 정보")
        st.markdown("""
        ### 영어 단어 암기 앱 사용법
        
        **🎯 핵심 기능:**
        
        1. **📝 단어 추가**: 학습할 영어 단어와 뜻을 추가합니다.
        2. **📚 전체 목록**: 저장된 모든 단어를 확인합니다.
        3. **📅 오늘 복습**: 오늘 복습 대상인 단어들만 표시합니다.
        4. **❓ 퀴즈**: 간간이 반복 학습(Spaced Repetition) 방식으로 단어를 학습합니다.
        5. **🗑️  단어 삭제**: 더 이상 학습하지 않을 단어를 삭제합니다.
        
        **📚 박스 시스템:**
        
        - **Box 1**: 새 단어 (복습 간격: 1일)
        - **Box 2**: 정답 1회 (복습 간격: 2일)
        - **Box 3**: 정답 2회 (복습 간격: 4일)
        - **Box 4**: 정답 3회 (복습 간격: 8일)
        - **Box 5**: 정답 4회 (복습 간격: 15일)
        
        정답하면 박스가 올라가고, 오답하면 Box 1로 돌아갑니다.
        
        **💾 데이터 저장:**
        
        모든 단어와 복습 진행 상황은 `vocab.json` 파일에 자동으로 저장됩니다.
        """)
        
        st.divider()
        st.caption("데이터 파일 위치: vocab.json")


if __name__ == "__main__":
    main()


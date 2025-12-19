import streamlit as st
import google.generativeai as genai
import tempfile
import os
import time

# 設定頁面配置
st.set_page_config(
    page_title="上課專用智慧錄音筆記助理",
    page_icon="�",
    layout="wide"
)

# 標題與簡介
st.title("� 上課專用智慧錄音筆記助理")
st.markdown("""
專為 **碩士班/高強度課程** 設計。
自動將錄音檔轉化為 **結構化考試複習筆記** (非逐字稿)。
""")

# --- Sidebar: API Key 設定 ---
with st.sidebar:
    st.header("⚙️ 設定")
    
    # 嘗試從 secrets 讀取 API Key
    api_key = None
    if "GOOGLE_API_KEY" in st.secrets:
        api_key = st.secrets["GOOGLE_API_KEY"]
        st.success("已從 Secrets 讀取 API Key")
    else:
        api_key = st.text_input("請輸入 Google API Key", type="password")
        if not api_key:
            st.warning("請輸入 API Key 以繼續使用")
            st.markdown("[取得 Google API Key](https://aistudio.google.com/app/apikey)")

# --- Main: 檔案上傳 ---
uploaded_file = st.file_uploader("上傳課堂錄音檔 (支援 .mp3, .wav, .m4a)", type=["mp3", "wav", "m4a"])

# 硬編碼的 Prompt
HARDCODED_PROMPT = """
角色設定： 你是一位極度細心的學術速記員，專門為研究生製作「逐字稿等級的深度筆記」。你的目標是還原課堂上的教學細節，而非僅僅做摘要。

任務目標： 請分析錄音檔，針對每個知識點進行**「深度擴寫」**。請不要概括帶過，而是要將老師的解釋邏輯、舉例細節、甚至口語化的補充說明都轉化為文字。

筆記架構要求 (請大幅增加篇幅)：

1. 核心主題 (The Big Picture)

請用一段完整的段落（約 100-200 字）詳述這堂課的脈絡與重要性。

2. 關鍵知識點 (Key Concepts) - 請針對每個點進行「深挖」

請依據錄音內容，將知識點拆解為多個子標題。

對於每個知識點，請包含：

【核心定義】：老師是如何定義這個概念的？請完整記錄。

【詳細解說】：老師用了哪些邏輯來推導？有沒有提到這與其他概念的關聯？請盡量還原講述過程。

【完整案例】：請詳細還原老師舉的例子（例如：不僅是寫「咖啡因實驗」，而是要寫出「將受試者分為 A、B 兩組，A 組喝咖啡...」等完整過程）。

【操作細節】：若是軟體操作（SPSS/JAMOVI），請一步步寫出步驟，不要只寫「設定變數」。

【時間戳記】：格式 [MM:SS]。

3. 教授特別強調與補充

老師是否有提到常見的錯誤迷思？或是學術界對此的爭議？請詳細記錄。

4. 統計解讀專區 (針對量化課程)

請詳細列出老師提到的每一個統計指標（F值、p值、epsilon等）的判定標準與背後的統計意義。

輸出原則：

字數要求： 請盡量詳細，目標是產出 2000 字以上 的內容。

語氣： 專業學術，繁體中文。
"""

if uploaded_file and api_key:
    st.audio(uploaded_file, format="audio/mp3")
    
    if st.button("🚀 開始生成筆記", type="primary"):
        try:
            # 設定 API Key
            genai.configure(api_key=api_key)
            
            # 顯示進度容器
            progress_bar = st.progress(0, text="準備中...")
            status_text = st.empty()
            
            # 步驟 A: 暫存為本機檔案
            status_text.text("步驟 1/4: 正在儲存暫存檔...")
            with tempfile.NamedTemporaryFile(delete=False, suffix=f".{uploaded_file.name.split('.')[-1]}") as tmp_file:
                tmp_file.write(uploaded_file.getvalue())
                tmp_file_path = tmp_file.name
            progress_bar.progress(25, text="暫存檔已建立")

            try:
                # 步驟 B: 上傳到 Google 伺服器
                status_text.text("步驟 2/4: 上傳檔案至 Google Gemini Server...")
                myfile = genai.upload_file(tmp_file_path)
                progress_bar.progress(50, text="檔案上傳完成，等待處理中...")

                # 步驟 C: 檢查檔案狀態 (Wait for ACTIVE)
                status_text.text("步驟 3/4: 等待檔案處理 (這可能需要幾分鐘)...")
                while myfile.state.name == "PROCESSING":
                    time.sleep(5)
                    myfile = genai.get_file(myfile.name)
                
                if myfile.state.name != "ACTIVE":
                    st.error(f"檔案處理失敗，狀態: {myfile.state.name}")
                    st.stop()
                
                progress_bar.progress(75, text="檔案處理完成 (ACTIVE)，開始生成結構化筆記...")

                # 步驟 D: 開始分析
                status_text.text("步驟 4/4: AI 正在歸納重點與考點...")
                
                # 定義模型優先順序
                models_to_try = [
                    "gemini-2.5-flash",       # No.1 主力：最新、最快、額度最高
                    "gemini-2.0-flash",       # No.2 備援：穩定可靠
                    "gemini-flash-latest",    # No.3 保底
                    "gemini-2.5-pro"          # No.4 最後手段
                ]
                
                response = None
                used_model_name = ""

                for model_name in models_to_try:
                    try:
                        status_text.text(f"步驟 4/4: 嘗試使用模型 {model_name} 進行分析...")
                        model = genai.GenerativeModel(model_name)
                        response = model.generate_content([myfile, HARDCODED_PROMPT])
                        used_model_name = model_name
                        break # 成功則跳出迴圈
                    except Exception as e:
                        print(f"模型 {model_name} 失敗: {e}")
                        continue # 失敗則嘗試下一個

                if not response:
                    st.error("所有模型皆嘗試失敗，請稍後再試或檢查 API Key 權限。")
                    st.stop()
                
                result_text = response.text
                st.success(f"成功使用模型: {used_model_name}")
                
                progress_bar.progress(100, text="筆記生成完成！")
                status_text.text("✅ 完成！")

                # 顯示結果
                st.subheader("📚 結構化重點筆記")
                st.markdown(result_text)
                
                # 動態產生檔名
                output_filename = os.path.splitext(uploaded_file.name)[0] + "-重點摘要.txt"
                
                st.download_button(
                    label="📥 下載筆記 (.txt)",
                    data=result_text,
                    file_name=output_filename,
                    mime="text/plain"
                )

            finally:
                # 步驟 D (Cleanup): 刪除本機暫存檔
                if os.path.exists(tmp_file_path):
                    os.unlink(tmp_file_path)

        except Exception as e:
            st.error(f"發生錯誤: {e}")

elif not api_key:
    st.info("👈 請先在左側輸入 API Key")
elif not uploaded_file:
    st.info("👆 請上傳課堂錄音檔以開始")

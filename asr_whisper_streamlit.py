# asr_whisper_streamlit.py
import os
import re
import tempfile
import subprocess
import shutil
from typing import Tuple, List

import streamlit as st

# -----------------------------
# 基本設定
# -----------------------------
WHISPER_CMD = os.getenv("WHISPER_CMD", "whisper")
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "breeze-asr-25")
WHISPER_DEVICE = "cuda"

st.set_page_config(page_title="APMIC-ASR Demo", layout="wide")

# -----------------------------
# 頂部標題 & 簡介
# -----------------------------
st.markdown(
    """
<div style="padding: 1rem 0 0.5rem 0;">
  <h1 style="margin-bottom: 0.2rem;">🎙️ APMIC 語音轉文字 Demo</h1>
</div>
<hr style="margin-top: 0.3rem; margin-bottom: 1rem;" />
""",
    unsafe_allow_html=True,
)

# -----------------------------
# 初始化 session_state
# -----------------------------
if "transcription_text" not in st.session_state:
    st.session_state["transcription_text"] = ""
if "status_msg" not in st.session_state:
    st.session_state["status_msg"] = ""
if "latest_srt" not in st.session_state:
    st.session_state["latest_srt"] = ""

# -----------------------------
# 工具函式：把 whisper 的 SRT 輸出做「標準化」
# -----------------------------
def normalize_srt(srt_text: str) -> str:
    """
    將 Whisper 輸出的 SRT 做標準化：
    - cue 重新編號（1,2,3...）
    - 確保 cue 之間有空白行
    - 保留時間格式 HH:MM:SS,mmm --> HH:MM:SS,mmm
    """
    lines = [ln.rstrip() for ln in srt_text.splitlines()]
    blocks: List[Tuple[str, List[str]]] = []

    i = 0
    while i < len(lines):
        ln = lines[i].strip()

        # 跳過空行
        if not ln:
            i += 1
            continue

        # 跳過原本的 cue number（若有）
        if ln.isdigit():
            i += 1
            if i >= len(lines):
                break
            ln = lines[i].strip()

        # 找時間行
        if "-->" in ln:
            time_line = ln
            i += 1
            text_lines = []
            while i < len(lines) and lines[i].strip() != "":
                text_lines.append(lines[i].strip())
                i += 1
            if text_lines:
                blocks.append((time_line, text_lines))
        else:
            # 若遇到非預期格式，就略過（避免卡死）
            i += 1

    # 重建標準 SRT
    out_lines = []
    for idx, (time_line, text_lines) in enumerate(blocks, start=1):
        out_lines.append(str(idx))
        out_lines.append(time_line)
        out_lines.extend(text_lines)
        out_lines.append("")  # cue 間空白行

    return "\n".join(out_lines).strip() + "\n"

# -----------------------------
# 工具函式：呼叫 whisper CLI（輸出 SRT）
# -----------------------------
def run_whisper_on_file(audio_path: str) -> Tuple[str, str]:
    """
    對指定音檔轉錄。

    回傳：
    - srt_output: 標準 SRT 字幕格式
    - plain_text: 純文字（無時間戳/行號）
    """
    tmpdir = tempfile.mkdtemp()

    try:
        cmd = [
            WHISPER_CMD,
            audio_path,
            "--model",
            WHISPER_MODEL,
            "--output_dir",
            tmpdir,
            "--output_format",
            "srt",
            "--verbose",
            "False",
            "--device",
            WHISPER_DEVICE,
        ]

        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        if result.returncode != 0:
            raise RuntimeError(
                f"whisper 指令執行失敗（exit code={result.returncode}）\n"
                f"stderr:\n{result.stderr}"
            )

        # 找 SRT 檔
        base = os.path.splitext(os.path.basename(audio_path))[0]
        srt_path = os.path.join(tmpdir, base + ".srt")
        if not os.path.exists(srt_path):
            candidates = [
                os.path.join(tmpdir, f)
                for f in os.listdir(tmpdir)
                if f.endswith(".srt")
            ]
            if not candidates:
                raise RuntimeError("找不到 whisper 輸出的 .srt 檔案")
            srt_path = candidates[0]

        with open(srt_path, "r", encoding="utf-8") as f:
            raw_srt = f.read()

        # 標準化 SRT（重新編號/補空行）
        srt_output = normalize_srt(raw_srt)

        # 純文字版本（只取字幕內容）
        plain_lines = []
        for line in raw_srt.splitlines():
            line_strip = line.strip()
            if not line_strip:
                continue
            if line_strip.isdigit():
                continue
            if "-->" in line_strip:
                continue
            plain_lines.append(line_strip)
        plain_text = "\n".join(plain_lines).strip()

        return srt_output, plain_text

    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)

# -----------------------------
# 上傳區 + 控制列
# -----------------------------
st.subheader("① 上傳音訊檔")

uploaded_file = st.file_uploader(
    "請上傳音訊檔（建議 .wav，亦支援 mp3/m4a/ogg）",
    type=["wav", "mp3", "m4a", "ogg"],
)

if uploaded_file is not None:
    st.audio(uploaded_file, format="audio/wav")

col1, col2 = st.columns([1, 1])
with col1:
    auto_run = st.checkbox("上傳後自動轉錄", value=True)
with col2:
    show_srt = st.checkbox("顯示 SRT 格式輸出", value=True)

col3, col4 = st.columns([1, 1])
with col3:
    run_button = st.button("🚀 開始轉錄", use_container_width=True)
with col4:
    clear_button = st.button("🧹 清除輸出", use_container_width=True)

if clear_button:
    st.session_state["transcription_text"] = ""
    st.session_state["status_msg"] = ""
    st.session_state["latest_srt"] = ""

# -----------------------------
# 主流程：轉錄
# -----------------------------
if uploaded_file is not None:
    if clear_button:
        pass
    elif auto_run or run_button:
        with st.spinner("語音辨識中，請稍候……"):
            try:
                suffix = os.path.splitext(uploaded_file.name)[-1] or ".wav"
                audio_bytes = uploaded_file.getvalue()

                with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                    tmp.write(audio_bytes)
                    tmp_path = tmp.name

                srt_out, plain_text = run_whisper_on_file(tmp_path)

                # 移除暫存檔
                try:
                    os.remove(tmp_path)
                except Exception:
                    pass

                st.session_state["status_msg"] = "轉錄完成 ✅"
                st.session_state["latest_srt"] = srt_out

                if show_srt:
                    st.session_state["transcription_text"] = srt_out
                else:
                    st.session_state["transcription_text"] = plain_text

            except Exception as e:
                st.session_state["status_msg"] = ""
                st.session_state["transcription_text"] = ""
                st.session_state["latest_srt"] = ""
                st.error(f"轉錄過程發生錯誤：\n{e}")
else:
    st.info("請先上傳一個音訊檔。")

# -----------------------------
# 狀態 + 結果區
# -----------------------------
if st.session_state.get("status_msg"):
    st.success(st.session_state["status_msg"])

st.subheader("② 轉錄結果")

# 下載 SRT 按鈕（只有在有結果時顯示）
if st.session_state.get("latest_srt"):
    st.download_button(
        label="⬇️ 下載 .srt 字幕檔",
        data=st.session_state["latest_srt"].encode("utf-8"),
        file_name="transcription.srt",
        mime="text/plain",
        use_container_width=True,
    )

if st.session_state.get("transcription_text", ""):
    st.text_area(
        "Transcription",
        st.session_state["transcription_text"],
        height=400,
        key="transcription_text",
    )
else:
    st.markdown(
        "<p style='color:#888;font-size:0.9rem;'>目前尚未產生轉錄結果。</p>",
        unsafe_allow_html=True,
    )




# # asr_whisper_streamlit.py
# import os
# import tempfile
# import subprocess
# import shutil
# from typing import Tuple

# import streamlit as st

# # -----------------------------
# # 基本設定
# # -----------------------------
# WHISPER_CMD = os.getenv("WHISPER_CMD", "whisper")
# WHISPER_MODEL = os.getenv("WHISPER_MODEL", "breeze-asr-25")

# # 直接用 GPU
# WHISPER_DEVICE = "cuda"

# st.set_page_config(page_title="APMIC-ASR Demo", layout="wide")

# # -----------------------------
# # 頂部標題 & 簡介
# # -----------------------------
# st.markdown(
#     """
# <div style="padding: 1rem 0 0.5rem 0;">
#   <h1 style="margin-bottom: 0.2rem;">🎙️ APMIC 語音轉文字 Demo</h1>
# </div>
# <hr style="margin-top: 0.3rem; margin-bottom: 1rem;" />
# """,
#     unsafe_allow_html=True,
# )

# # -----------------------------
# # 初始化 session_state
# # -----------------------------
# if "transcription_text" not in st.session_state:
#     st.session_state["transcription_text"] = ""
# if "status_msg" not in st.session_state:
#     st.session_state["status_msg"] = ""


# # -----------------------------
# # 工具函式：SRT -> [mm:ss.mmm] 格式
# # -----------------------------
# def parse_srt_to_bracket(srt_text: str) -> str:
#     """
#     將 SRT 內容轉成：
#     [00:00.000 --> 00:04.400] 文字
#     """

#     def format_time(t: str) -> str:
#         # "HH:MM:SS,mmm" -> "MM:SS.mmm"
#         hms, ms = t.split(",")
#         h, m, s = hms.split(":")
#         total_ms = ((int(h) * 3600 + int(m) * 60 + int(s)) * 1000) + int(ms)
#         minutes = total_ms // 60000
#         seconds = (total_ms % 60000) // 1000
#         millis = total_ms % 1000
#         return f"{minutes:02d}:{seconds:02d}.{millis:03d}"

#     segments = []
#     current_time = None
#     current_text = []

#     for line in srt_text.splitlines():
#         line_strip = line.strip()
#         if not line_strip:
#             if current_time and current_text:
#                 segments.append((current_time, " ".join(current_text)))
#             current_time = None
#             current_text = []
#             continue

#         if line_strip.isdigit():
#             continue

#         if "-->" in line_strip:
#             current_time = line_strip
#         else:
#             current_text.append(line_strip)

#     if current_time and current_text:
#         segments.append((current_time, " ".join(current_text)))

#     out_lines = []
#     for time_range, text in segments:
#         start_str, end_str = [x.strip() for x in time_range.split("-->")]
#         start_fmt = format_time(start_str)
#         end_fmt = format_time(end_str)
#         out_lines.append(f"[{start_fmt} --> {end_fmt}] {text}")

#     return "\n".join(out_lines)


# # -----------------------------
# # 工具函式：呼叫 whisper CLI（輸出 SRT）
# # -----------------------------
# def run_whisper_on_file(audio_path: str) -> Tuple[str, str]:
#     """
#     對指定音檔轉錄。

#     回傳：
#     - bracket_output: 含時間戳的 [mm:ss.mmm --> mm:ss.mmm] 文字
#     - plain_text: 純文字（無時間戳/行號）
#     """
#     tmpdir = tempfile.mkdtemp()

#     try:
#         cmd = [
#             WHISPER_CMD,
#             audio_path,
#             "--model",
#             WHISPER_MODEL,
#             "--output_dir",
#             tmpdir,
#             "--output_format",
#             "srt",
#             "--verbose",
#             "False",
#             "--device",
#             WHISPER_DEVICE,
#         ]

#         result = subprocess.run(
#             cmd,
#             stdout=subprocess.PIPE,
#             stderr=subprocess.PIPE,
#             text=True,
#         )

#         if result.returncode != 0:
#             raise RuntimeError(
#                 f"whisper 指令執行失敗（exit code={result.returncode}）\n"
#                 f"stderr:\n{result.stderr}"
#             )

#         # 找 SRT 檔
#         base = os.path.splitext(os.path.basename(audio_path))[0]
#         srt_path = os.path.join(tmpdir, base + ".srt")
#         if not os.path.exists(srt_path):
#             candidates = [
#                 os.path.join(tmpdir, f)
#                 for f in os.listdir(tmpdir)
#                 if f.endswith(".srt")
#             ]
#             if not candidates:
#                 raise RuntimeError("找不到 whisper 輸出的 .srt 檔案")
#             srt_path = candidates[0]

#         with open(srt_path, "r", encoding="utf-8") as f:
#             srt_text = f.read()

#         # 含時間戳版本
#         bracket_text = parse_srt_to_bracket(srt_text)

#         # 純文字版本（去掉行號與時間戳）
#         plain_lines = []
#         for line in srt_text.splitlines():
#             line_strip = line.strip()
#             if not line_strip:
#                 continue
#             if line_strip.isdigit():
#                 continue
#             if "-->" in line_strip:
#                 continue
#             plain_lines.append(line_strip)
#         plain_text = "\n".join(plain_lines).strip()

#         return bracket_text.strip(), plain_text

#     finally:
#         shutil.rmtree(tmpdir, ignore_errors=True)


# # -----------------------------
# # 上傳區 + 控制列
# # -----------------------------
# st.subheader("① 上傳音訊檔")

# uploaded_file = st.file_uploader(
#     "請上傳音訊檔（建議 .wav，亦支援 mp3/m4a/ogg）",
#     type=["wav", "mp3", "m4a", "ogg"],
# )

# if uploaded_file is not None:
#     st.audio(uploaded_file, format="audio/wav")

# col1, col2 = st.columns([1, 1])
# with col1:
#     auto_run = st.checkbox("上傳後自動轉錄", value=True)
# with col2:
#     show_raw = st.checkbox("顯示含時間戳的原始輸出", value=True)

# col3, col4 = st.columns([1, 1])
# with col3:
#     run_button = st.button("🚀 開始轉錄", use_container_width=True)
# with col4:
#     clear_button = st.button("🧹 清除輸出", use_container_width=True)

# # 清除輸出：只清掉結果 & 狀態（檔案讓你自己按右邊的 X）
# if clear_button:
#     st.session_state["transcription_text"] = ""
#     st.session_state["status_msg"] = ""

# # -----------------------------
# # 主流程：轉錄
# # -----------------------------
# if uploaded_file is not None:
#     # 如果這次是按下「清除輸出」，就不要重新轉錄
#     if clear_button:
#         pass
#     elif auto_run or run_button:
#         with st.spinner("語音辨識中，請稍候……"):
#             try:
#                 suffix = os.path.splitext(uploaded_file.name)[-1] or ".wav"
#                 with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
#                     tmp.write(uploaded_file.read())
#                     tmp_path = tmp.name

#                 bracket_out, plain_text = run_whisper_on_file(tmp_path)

#                 st.session_state["status_msg"] = "轉錄完成 ✅"
#                 if show_raw:
#                     st.session_state["transcription_text"] = bracket_out
#                 else:
#                     st.session_state["transcription_text"] = plain_text

#             except Exception as e:
#                 st.session_state["status_msg"] = ""
#                 st.session_state["transcription_text"] = ""
#                 st.error(f"轉錄過程發生錯誤：\n{e}")
# else:
#     st.info("請先上傳一個音訊檔。")

# # -----------------------------
# # 狀態 + 結果區
# # -----------------------------
# if st.session_state.get("status_msg"):
#     st.success(st.session_state["status_msg"])

# st.subheader("② 轉錄結果")
# if st.session_state.get("transcription_text", ""):
#     st.text_area(
#         "Transcription",
#         st.session_state["transcription_text"],
#         height=400,
#         key="transcription_text",
#     )
# else:
#     st.markdown(
#         "<p style='color:#888;font-size:0.9rem;'>目前尚未產生轉錄結果。</p>",
#         unsafe_allow_html=True,
#     )








# # asr_whisper_streamlit.py
# import os
# import tempfile
# import subprocess
# import shutil
# from typing import Tuple

# import streamlit as st

# # -----------------------------
# # 基本設定
# # -----------------------------
# WHISPER_CMD = os.getenv("WHISPER_CMD", "whisper")
# WHISPER_MODEL = os.getenv("WHISPER_MODEL", "breeze-asr-25")

# # 直接用 GPU
# WHISPER_DEVICE = "cuda"

# st.set_page_config(page_title="Breeze-ASR-25 Demo", layout="wide")

# # -----------------------------
# # 頂部標題 & 簡介
# # -----------------------------
# st.markdown(
#     """
# <div style="padding: 1rem 0 0.5rem 0;">
#   <h1 style="margin-bottom: 0.2rem;">🎙️ APMIC 語音轉文字 Demo</h1>
#   <p style="color: #555; font-size: 0.95rem;">
#     上傳一段 <code>.wav</code> 或常見音訊檔，系統會透過
#     <code>whisper --model breeze-asr-25</code> 進行轉錄，並在下方顯示結果。
#   </p>
# </div>
# <hr style="margin-top: 0.3rem; margin-bottom: 1rem;" />
# """,
#     unsafe_allow_html=True,
# )

# # -----------------------------
# # 初始化 session_state
# # -----------------------------
# if "transcription_text" not in st.session_state:
#     st.session_state["transcription_text"] = ""
# if "status_msg" not in st.session_state:
#     st.session_state["status_msg"] = ""


# # -----------------------------
# # 工具函式：SRT -> [mm:ss.mmm] 格式
# # -----------------------------
# def parse_srt_to_bracket(srt_text: str) -> str:
#     """
#     將 SRT 內容轉成：
#     [00:00.000 --> 00:04.400] 文字
#     """

#     def format_time(t: str) -> str:
#         # "HH:MM:SS,mmm" -> "MM:SS.mmm"
#         hms, ms = t.split(",")
#         h, m, s = hms.split(":")
#         total_ms = ((int(h) * 3600 + int(m) * 60 + int(s)) * 1000) + int(ms)
#         minutes = total_ms // 60000
#         seconds = (total_ms % 60000) // 1000
#         millis = total_ms % 1000
#         return f"{minutes:02d}:{seconds:02d}.{millis:03d}"

#     segments = []
#     current_time = None
#     current_text = []

#     for line in srt_text.splitlines():
#         line_strip = line.strip()
#         if not line_strip:
#             if current_time and current_text:
#                 segments.append((current_time, " ".join(current_text)))
#             current_time = None
#             current_text = []
#             continue

#         if line_strip.isdigit():
#             continue

#         if "-->" in line_strip:
#             current_time = line_strip
#         else:
#             current_text.append(line_strip)

#     if current_time and current_text:
#         segments.append((current_time, " ".join(current_text)))

#     out_lines = []
#     for time_range, text in segments:
#         start_str, end_str = [x.strip() for x in time_range.split("-->")]
#         start_fmt = format_time(start_str)
#         end_fmt = format_time(end_str)
#         out_lines.append(f"[{start_fmt} --> {end_fmt}] {text}")

#     return "\n".join(out_lines)


# # -----------------------------
# # 工具函式：呼叫 whisper CLI（輸出 SRT）
# # -----------------------------
# def run_whisper_on_file(audio_path: str) -> Tuple[str, str]:
#     """
#     對指定音檔轉錄。

#     回傳：
#     - bracket_output: 含時間戳的 [mm:ss.mmm --> mm:ss.mmm] 文字
#     - plain_text: 純文字（無時間戳/行號）
#     """
#     tmpdir = tempfile.mkdtemp()

#     try:
#         cmd = [
#             WHISPER_CMD,
#             audio_path,
#             "--model",
#             WHISPER_MODEL,
#             "--output_dir",
#             tmpdir,
#             "--output_format",
#             "srt",
#             "--verbose",
#             "False",
#             "--device",
#             WHISPER_DEVICE,
#         ]

#         result = subprocess.run(
#             cmd,
#             stdout=subprocess.PIPE,
#             stderr=subprocess.PIPE,
#             text=True,
#         )

#         if result.returncode != 0:
#             raise RuntimeError(
#                 f"whisper 指令執行失敗（exit code={result.returncode}）\n"
#                 f"stderr:\n{result.stderr}"
#             )

#         # 找 SRT 檔
#         base = os.path.splitext(os.path.basename(audio_path))[0]
#         srt_path = os.path.join(tmpdir, base + ".srt")
#         if not os.path.exists(srt_path):
#             candidates = [
#                 os.path.join(tmpdir, f)
#                 for f in os.listdir(tmpdir)
#                 if f.endswith(".srt")
#             ]
#             if not candidates:
#                 raise RuntimeError("找不到 whisper 輸出的 .srt 檔案")
#             srt_path = candidates[0]

#         with open(srt_path, "r", encoding="utf-8") as f:
#             srt_text = f.read()

#         # 含時間戳版本
#         bracket_text = parse_srt_to_bracket(srt_text)

#         # 純文字版本（去掉行號與時間戳）
#         plain_lines = []
#         for line in srt_text.splitlines():
#             line_strip = line.strip()
#             if not line_strip:
#                 continue
#             if line_strip.isdigit():
#                 continue
#             if "-->" in line_strip:
#                 continue
#             plain_lines.append(line_strip)
#         plain_text = "\n".join(plain_lines).strip()

#         return bracket_text.strip(), plain_text

#     finally:
#         shutil.rmtree(tmpdir, ignore_errors=True)


# # -----------------------------
# # 上傳區 + 控制列
# # -----------------------------
# st.subheader("① 上傳音訊檔")

# uploaded_file = st.file_uploader(
#     "請上傳音訊檔（建議 .wav，亦支援 mp3/m4a/ogg）",
#     type=["wav", "mp3", "m4a", "ogg"],
# )

# if uploaded_file is not None:
#     st.audio(uploaded_file, format="audio/wav")

# col1, col2 = st.columns([1, 1])
# with col1:
#     auto_run = st.checkbox("上傳後自動轉錄", value=True)
# with col2:
#     show_raw = st.checkbox("顯示含時間戳的原始輸出", value=True)

# col3, col4 = st.columns([1, 1])
# with col3:
#     run_button = st.button("🚀 開始轉錄", use_container_width=True)
# with col4:
#     clear_button = st.button("🧹 清除輸出", use_container_width=True)

# # 清除輸出：只清掉結果 & 狀態（檔案讓你自己按右邊的 X）
# if clear_button:
#     st.session_state["transcription_text"] = ""
#     st.session_state["status_msg"] = ""

# # -----------------------------
# # 主流程：轉錄
# # -----------------------------
# if uploaded_file is not None:
#     if auto_run or run_button:
#         with st.spinner("語音辨識中，請稍候……"):
#             try:
#                 suffix = os.path.splitext(uploaded_file.name)[-1] or ".wav"
#                 with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
#                     tmp.write(uploaded_file.read())
#                     tmp_path = tmp.name

#                 bracket_out, plain_text = run_whisper_on_file(tmp_path)

#                 st.session_state["status_msg"] = "轉錄完成 ✅"
#                 if show_raw:
#                     st.session_state["transcription_text"] = bracket_out
#                 else:
#                     st.session_state["transcription_text"] = plain_text

#             except Exception as e:
#                 st.session_state["status_msg"] = ""
#                 st.session_state["transcription_text"] = ""
#                 st.error(f"轉錄過程發生錯誤：\n{e}")#                 st.error(f"轉錄過程發生錯誤：\n{e}")
# else:
#     st.info("請先上傳一個音訊檔。")

# # -----------------------------
# # 狀態 + 結果區
# # -----------------------------
# if st.session_state.get("status_msg"):
#     st.success(st.session_state["status_msg"])

# st.subheader("② 轉錄結果")
# if st.session_state.get("transcription_text", ""):
#     st.text_area(
#         "Transcription",
#         st.session_state["transcription_text"],
#         height=400,
#         key="transcription_text",
#     )
# else:
#     st.markdown(
#         "<p style='color:#888;font-size:0.9rem;'>目前尚未產生轉錄結果。</p>",
#         unsafe_allow_html=True,
#     )

# apmic-asr-toolkit

架設於 **B200** 上的語音轉文字（ASR）工具，提供簡單的 **Streamlit Web UI**，可將音檔轉錄成文字並 **匯出 `.srt` 字幕檔**。

---

## 功能特色

- ✅ Web UI 上傳音檔、一鍵轉錄
- ✅ 支援輸出 **SRT 字幕檔**（可下載）
- ✅ 可切換顯示 **SRT 格式**或**純文字**
- ✅ 內建 SRT 標準化（重新編號、補空白行，避免播放器不相容）

---

## 支援檔案類型## 支援檔案類型

UI 上傳支援以下音訊格式：

- `.wav`
- `.mp3`
- `.m4a`
- `.ogg`

> 建議優先使用 `.wav`，通常相容性最佳、問題最少。

---

## 在 B200 上啟動（已安裝好環境）

此工具環境已部署在 B200 伺服器上，可直接用以下指令啟動：

```bash
cd /data/breezy_asr_github/Breeze-ASR-25
source /data/breezy_asr_github/bin/activate
streamlit run asr_whisper_streamlit.py

---
## 使用方式
1.開啟 Web UI
2.上傳音訊檔（wav/mp3/m4a/ogg）
3.（可選）勾選「上傳後自動轉錄」
4.點「🚀 開始轉錄」或等自動轉錄

5.轉錄完成後：
可在頁面看到結果可在頁面看到結果
可按「⬇️ 下載 .srt 字幕檔」

import base64
import io
import time

import requests
import streamlit as st
from pypdf import PdfReader, PdfWriter

MODEL = "gemini-3.5-flash-lite"
URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
PROMPT = """Is PDF ko bolchaal wali Hinglish (Roman script) mein likho, jaise Hyderabad ka
ek ladka apne dost ko aaram se samjhata hai.
- Shuddh ya kitaabi Hindi bilkul nahi (jaise siddhant, parivartan, algav mat likho).
- Aam aur technical English words English mein hi rakho (focus, training, sleep, protein).
- Poora content do, kuch chhodo mat aur apni taraf se kuch jodo mat.
- Numbers aur units bilkul waise hi rakho.
- Headings aur paragraphs saaf rakho.
Example: "Andhere mein chupchaap mehnat karo, result spring mein dikhega."
"""


def part_pdf(reader, first, last):
    writer = PdfWriter()
    for i in range(first - 1, last):
        writer.add_page(reader.pages[i])
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def convert(pdf_bytes, key):
    body = {"contents": [{"parts": [
        {"inline_data": {"mime_type": "application/pdf",
                         "data": base64.b64encode(pdf_bytes).decode()}},
        {"text": PROMPT},
    ]}]}
    error = ""
    for attempt in range(4):
        try:
            r = requests.post(URL, headers={"x-goog-api-key": key}, json=body, timeout=180)
            if r.status_code == 200:
                candidate = r.json()["candidates"][0]
                text = "".join(p.get("text", "") for p in candidate["content"]["parts"])
                if candidate.get("finishReason") == "MAX_TOKENS":
                    text += "\n\n[Yeh hissa adhoora reh gaya]"
                return text, None
            error = f"{r.status_code}: {r.text[:300]}"
            if r.status_code not in (429, 500, 503):
                break
        except Exception as e:
            error = f"{type(e).__name__}: {str(e)[:200]}"
        if attempt < 3:
            time.sleep(20 * (attempt + 1))
    return None, error


st.set_page_config(page_title="Soloman Hinglish", page_icon="📄")
st.title("📄 Soloman Hinglish")
key = st.secrets.get("GEMINI_API_KEY", "")
if not key:
    st.error("GEMINI_API_KEY nahi mili. App ke Settings > Secrets mein daalo.")
    st.stop()

file = st.file_uploader("English PDF upload karo", type=["pdf"])

if file:
    reader = PdfReader(io.BytesIO(file.getvalue()))
    total = len(reader.pages)
    st.write(f"Total pages: {total}")
    start = int(st.number_input("Kis page se", 1, total, 1))
    count = int(st.number_input("Kitne page", 1, 40, min(10, total)))
    end = min(start + count - 1, total)

    if st.button(f"Convert page {start} se {end}", type="primary"):
        ranges = [(a, min(a + 1, end)) for a in range(start, end + 1, 2)]
        bar, out = st.progress(0.0, "Convert ho raha hai..."), []
        for done, (a, b) in enumerate(ranges, 1):
            text, error = convert(part_pdf(reader, a, b), key)
            if error:
                st.error(f"Page {a}-{b} fail: {error}")
                break
            out.append(f"--- Page {a}-{b} ---\n\n{text}")
            st.session_state["result"] = (file.name, f"hinglish_{start}-{b}.txt", "\n\n".join(out))
            bar.progress(done / len(ranges), f"Page {b} tak ho gaya")
            if done < len(ranges):
                time.sleep(4)

    saved = st.session_state.get("result")
    if saved and saved[0] == file.name:
        st.download_button("Download", saved[2], saved[1])
        st.text_area("Result", saved[2], height=500)

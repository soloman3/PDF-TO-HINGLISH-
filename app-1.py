import re
import time

import pdfplumber
import requests
import streamlit as st
from deep_translator import GoogleTranslator

# ---------- Hindi (Devanagari) -> Roman Hinglish ----------
CONS = dict(zip("कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह",
    "k kh g gh n ch chh j jh n t th d dh n t th d dh n p ph b bh m y r l v sh sh s h".split()))
NUKTA = {"क": "q", "ख": "kh", "ग": "g", "ज": "z", "ड": "r", "ढ": "rh", "फ": "f"}
VOWELS = dict(zip("अआइईउऊऋएऐओऔऑऍ", "a aa i ee u oo ri e ai o au o e".split()))
MATRAS = dict(zip("ािीुूृेैोौॉॅ", "a i i u u ri e ai o au o e".split()))
COMMON = {"में": "mein", "मैं": "main", "है": "hai", "हैं": "hain", "नहीं": "nahi",
          "यह": "yeh", "वह": "woh", "ये": "ye", "वे": "ve", "हूँ": "hoon", "हूं": "hoon",
          "और": "aur", "क्या": "kya", "तो": "toh", "भी": "bhi", "था": "tha", "थी": "thi"}


def roman_word(word):
    if word in COMMON:
        return COMMON[word]
    units = []  # [consonant, vowel, inherent_a, nasal]
    i = 0
    while i < len(word):
        ch = word[i]
        nxt = word[i + 1] if i + 1 < len(word) else ""
        if ch in CONS:
            c, v, inherent = CONS[ch], "a", True
            if nxt == "\u093c":
                c = NUKTA.get(ch, c)
                i += 1
                nxt = word[i + 1] if i + 1 < len(word) else ""
            if nxt in MATRAS:
                v, inherent = MATRAS[nxt], False
                i += 1
            elif nxt == "\u094d":
                v, inherent = "", False
                i += 1
            units.append([c, v, inherent, ""])
        elif ch in VOWELS:
            units.append(["", VOWELS[ch], False, ""])
        elif ch in "ंँ" and units:
            units[-1][3] = "n"
        elif ch == "ः" and units:
            units[-1][3] = "h"
        i += 1
    if len(units) > 1 and units[-1][2] and not units[-1][3]:
        units[-1][1] = ""
    for k in range(len(units) - 2, 0, -1):
        u, prev, after = units[k], units[k - 1], units[k + 1]
        if u[2] and not u[3] and prev[1] and after[0] and after[1]:
            u[1] = ""
    return "".join(c + v + n for c, v, _, n in units)


def to_hinglish(text):
    text = text.translate(str.maketrans("०१२३४५६७८९।", "0123456789."))
    return re.sub(r"[\u0900-\u097F]+", lambda m: roman_word(m.group()), text)


# ---------- PDF ----------
def read_page(page):
    paras, current, last = [], [], None
    for line in page.extract_text_lines():
        height = line["bottom"] - line["top"]
        if last is not None and line["top"] - last > height * 0.8:
            paras.append(" ".join(current))
            current = []
        current.append(line["text"])
        last = line["bottom"]
    if current:
        paras.append(" ".join(current))
    return paras


def chunks(paras, limit=1800):
    block = ""
    for para in paras:
        while len(para) > limit:
            cut = para.rfind(" ", 0, limit)
            cut = cut if cut > 0 else limit
            if block:
                yield block
                block = ""
            yield para[:cut]
            para = para[cut:].strip()
        if block and len(block) + len(para) + 2 > limit:
            yield block
            block = ""
        block = f"{block}\n\n{para}" if block else para
    if block:
        yield block


def google_post(text):
    r = requests.post(
        "https://translate.googleapis.com/translate_a/single",
        params={"client": "gtx", "sl": "en", "tl": "hi", "dt": "t"},
        data={"q": text},
        timeout=20,
    )
    r.raise_for_status()
    return "".join(part[0] for part in r.json()[0] if part[0])


def google_backup(text):
    return GoogleTranslator(source="en", target="hi").translate(text)


def convert(block):
    if not re.search(r"[A-Za-z]{3}", block):
        return block, None
    error = ""
    for attempt in range(3):
        for method in (google_post, google_backup):
            try:
                hindi = method(block)
                if hindi and re.search(r"[\u0900-\u097F]", hindi):
                    return to_hinglish(hindi), None
                error = "Hindi nahi aayi"
            except Exception as e:
                error = f"{type(e).__name__} {str(e)[:150]}"
        time.sleep(3 * (attempt + 1))
    return None, error


# ---------- UI ----------
st.set_page_config(page_title="Soloman Hinglish", page_icon="📄")
st.title("📄 Soloman Hinglish")
file = st.file_uploader("English PDF upload karo", type=["pdf"])

if file:
    with pdfplumber.open(file) as pdf:
        total_pages = len(pdf.pages)
    st.write(f"Total pages: {total_pages}")
    start = int(st.number_input("Kis page se", 1, total_pages, 1))
    count = int(st.number_input("Kitne page", 1, 50, min(20, total_pages)))
    end = min(start + count - 1, total_pages)
    name = f"hinglish_{start}-{end}.txt"

    if st.button(f"Convert page {start} se {end}", type="primary"):
        file.seek(0)
        bar, out = st.progress(0.0, "Shuru ho raha hai..."), []
        with pdfplumber.open(file, pages=list(range(start, end + 1))) as pdf:
            for done, page in enumerate(pdf.pages, 1):
                out.append(f"--- Page {page.page_number} ---")
                failed = None
                for block in chunks(read_page(page)):
                    text, failed = convert(block)
                    if failed:
                        break
                    out.append(text)
                page.close()
                if failed:
                    st.error(f"Page {page.page_number} pe ruka: {failed}")
                    break
                st.session_state["result"] = (file.name, name, "\n\n".join(out))
                bar.progress(done / (end - start + 1), f"Page {page.page_number} ho gaya")
        if not any(not line.startswith("--- Page") for line in out):
            st.warning("Text nahi mila. Yeh pages shayad scanned (photo) hain.")

    saved = st.session_state.get("result")
    if saved and saved[0] == file.name:
        st.download_button("Download", saved[2], saved[1])
        st.text_area("Result", saved[2], height=500)

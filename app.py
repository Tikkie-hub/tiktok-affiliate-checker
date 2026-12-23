import base64
import os
import ssl
import subprocess
import tempfile
import time
import traceback
import httpx2
import streamlit as st
from google import genai
from google.genai import types

st.set_page_config(
    page_title="TikTok Affiliate AI Checker",
    page_icon="🛡️",
    layout="centered",
    initial_sidebar_state="collapsed",
)

# --- Custom Warm Editorial CSS ---
st.markdown(
    """
    <style>
    .stApp {
        background-color: #FAF6EE;
        color: #4A3728;
    }
    .block-container {
        padding-top: 3.2rem;
        padding-bottom: 3rem;
        max-width: 680px;
    }
    h1, h2, h3, p, label, .stMarkdown {
        color: #4A3728 !important;
    }
    .top-pill-bar {
        background-color: #F7A8D8;
        color: #4A3728;
        border-radius: 999px;
        padding: 0.45rem 1rem;
        font-size: 0.85rem;
        font-weight: 600;
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 1rem;
    }
    .hero-box {
        background-color: #FFFDF9;
        border: 1px solid #E8DFD1;
        border-radius: 18px;
        padding: 1.35rem 1.35rem;
        margin-bottom: 1.25rem;
        box-shadow: 0 4px 14px rgba(74, 55, 40, 0.05);
    }
    .hero-title {
        font-size: 1.6rem;
        font-weight: 800;
        margin: 0 0 0.35rem 0;
        color: #4A3728;
        letter-spacing: -0.02em;
    }
    .hero-sub {
        font-size: 0.92rem;
        color: #7A6251;
        margin: 0;
        line-height: 1.45;
    }
    .step-badge {
        display: inline-block;
        background-color: #F7A8D8;
        color: #4A3728;
        border-radius: 999px;
        padding: 0.2rem 0.75rem;
        font-size: 0.78rem;
        font-weight: 700;
        margin-bottom: 0.35rem;
    }
    div.stButton > button[kind="primary"] {
        height: 3.2rem;
        border-radius: 999px;
        font-size: 1.05rem;
        font-weight: 700;
        background-color: #4A3728;
        border: none;
        color: #FAF6EE !important;
        box-shadow: 0 4px 12px rgba(74, 55, 40, 0.18);
    }
    div.stButton > button[kind="primary"]:hover {
        background-color: #5C4332;
        color: #FAF6EE !important;
    }
    .result-card {
        background-color: #FFFDF9;
        border: 1px solid #E8DFD1;
        border-radius: 16px;
        padding: 1.1rem 1.2rem;
        margin-top: 0.75rem;
        box-shadow: 0 4px 14px rgba(74, 55, 40, 0.05);
    }
    video {
        max-height: 220px !important;
        border-radius: 12px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# --- Header (Top of Page) ---
st.markdown(
    """
    <div class="top-pill-bar">
        <span>🥐 Creator Studio</span>
        <span>TikTok Shop Pre-Check</span>
    </div>
    <div class="hero-box">
        <div class="hero-title" style="margin:0;">เว็บของTikkieคนหล่อเอง</div>
    </div>
    """,
    unsafe_allow_html=True,
)

# --- Hidden Settings in Sidebar ---
def get_all_api_keys(manual_key: str) -> list[str]:
    keys = []
    if manual_key and manual_key.strip():
        keys.append(manual_key.strip())
    try:
        secret_keys = st.secrets.get("GEMINI_API_KEYS", [])
        if isinstance(secret_keys, list):
            for k in secret_keys:
                if k and str(k).strip() not in keys:
                    keys.append(str(k).strip())
        single_key = st.secrets.get("GEMINI_API_KEY", "")
        if single_key and str(single_key).strip() not in keys:
            keys.append(str(single_key).strip())
    except Exception:
        pass
    return keys


def call_with_key_rotation(keys: list[str], fn):
    last_err = None
    for k in keys:
        try:
            http_client = httpx2.Client(verify=ssl.create_default_context(), timeout=120.0)
            client = genai.Client(
                api_key=k,
                http_options=types.HttpOptions(httpx_client=http_client),
            )
            return fn(client)
        except Exception as e:
            err_str = str(e).lower()
            if any(x in err_str for x in ("429", "resource_exhausted", "quota", "403", "permission_denied", "timeout", "timed out", "connection")):
                last_err = e
                continue
            raise
    if last_err:
        raise last_err
    raise RuntimeError("ไม่พบ API Key ที่ใช้งานได้")


if "api_key" not in st.session_state:
    init_keys = get_all_api_keys("")
    st.session_state.api_key = init_keys[0] if init_keys else ""

with st.sidebar:
    st.header("⚙️ ตั้งค่า")
    api_key = st.text_input(
        "Gemini API Key",
        value=st.session_state.api_key,
        type="password",
        placeholder="วาง API Key ที่นี่...",
        help="ขอ API Key ฟรีได้ที่ Google AI Studio (aistudio.google.com/apikey)",
    )
    st.session_state.api_key = api_key
    st.caption("🔗 [ขอ API Key ฟรีที่ Google AI Studio](https://aistudio.google.com/apikey)")
    model_name = st.selectbox(
        "โมเดลประมวลผล",
        options=["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.5-pro"],
        index=0,
    )

# --- Category Selection on Main Page (Searchable) ---
category = st.selectbox(
    "หมวดหมู่สินค้า (พิมพ์ค้นหาได้ เช่น สร้อย, หูฟัง, เสื้อ)",
    options=[
        "แฟชั่น - ขายเฉพาะเสื้อ (ไม่สนกางเกง/กระโปรง)",
        "แฟชั่น - ขายเฉพาะกางเกง/กระโปรง (ไม่สนเสื้อ)",
        "แฟชั่น - ขายทั้งชุด / เดรส (Fashion Set)",
        "เครื่องประดับ - สร้อย / แหวน / กำไล / ต่างหู",
        "กระเป๋า / แว่นตา / หมวก / เข็มขัด",
        "รองเท้า (ผ้าใบ / ส้นสูง / รองเท้าแตะ)",
        "สกินแคร์ / ครีมบำรุงผิว (Skincare)",
        "เครื่องสำอาง / เมคอัพ / ลิปสติก (Makeup)",
        "น้ำหอม / ดูแลผิวกาย (Perfume & Body Care)",
        "อาหารเสริม / วิตามิน / สุขภาพ (Supplements)",
        "หูฟัง / ลำโพง / พาวเวอร์แบงค์ / แกดเจ็ต",
        "เคสมือถือ / อุปกรณ์เสริมมือถือ",
        "ของใช้ในบ้าน / ห้องครัว / ของตกแต่ง",
        "อุปกรณ์สัตว์เลี้ยง (Pet Supplies)",
        "แม่และเด็ก / ของเล่น (Mom & Kids)",
        "อาหารและเครื่องดื่ม (Food & Drink)",
        "สินค้าทั่วไป (General)",
    ],
)

def parse_captions(raw_text: str):
    if "===CAPTIONS_START===" in raw_text and "===CAPTIONS_END===" in raw_text:
        main_part, rest = raw_text.split("===CAPTIONS_START===", 1)
        cap_block, _ = rest.split("===CAPTIONS_END===", 1)
        options = []
        for line in cap_block.strip().splitlines():
            line = line.strip()
            if not line:
                continue
            for prefix in ("1)", "2)", "3)", "1.", "2.", "3."):
                if line.startswith(prefix):
                    line = line[len(prefix):].strip()
                    break
            if line:
                options.append(line)
        return main_part.strip(), options[:3]
    return raw_text, []


mode = st.radio(
    "เลือกโหมดใช้งาน",
    options=["🛡️ ตรวจคลิป & สินค้า", "✍️ คิดแคปชันจากรูป", "🎬 เขียน Prompt Meta AI", "✂️ ตัดต่อ & รวมคลิป"],
    horizontal=True,
    label_visibility="collapsed",
)

if mode == "✂️ ตัดต่อ & รวมคลิป":
    st.subheader("✂️ ตัดช็อตที่ไม่ต้องการ & รวมคลิป (คมชัดสูง)")
    edit_videos = st.file_uploader(
        "อัปโหลดคลิปจาก Meta AI (เลือกได้หลายคลิป)",
        type=["mp4", "mov", "webm"],
        accept_multiple_files=True,
        key="edit_videos_upload",
    )

    video_sources = []
    if edit_videos:
        video_sources = [{"name": vf.name, "bytes": vf.getvalue()} for vf in edit_videos]
    elif st.session_state.get("checked_videos"):
        st.info(f"📥 ดึงคลิปจากหน้าตรวจสอบมาให้อัตโนมัติ ({len(st.session_state.checked_videos)} คลิป)")
        video_sources = st.session_state.checked_videos

    trims = []
    if video_sources:
        for idx, vf in enumerate(video_sources, start=1):
            with st.expander(f"🎬 คลิปที่ {idx}: {vf['name']}", expanded=True):
                b64_vid = base64.b64encode(vf["bytes"]).decode("utf-8")
                st.markdown(
                    f'<video controls playsinline webkit-playsinline preload="metadata" style="width:100%; max-height:220px; border-radius:12px;"><source src="data:video/mp4;base64,{b64_vid}" type="video/mp4"></video>',
                    unsafe_allow_html=True,
                )
                start_t, end_t = st.slider(
                    "เลื่อนเลือกช่วงเวลาที่ต้องการเก็บ (วินาที)",
                    min_value=0.0,
                    max_value=15.0,
                    value=(0.0, 10.0),
                    step=0.5,
                    key=f"slider_{idx}",
                )
                trims.append((vf, start_t, end_t))

        sharpen = st.checkbox("✨ เพิ่มความคมชัด (Sharpen) ให้ภาพคมขึ้น", value=True)

        if st.button("🎬 ตัดต่อ & รวมคลิป", type="primary", use_container_width=True, key="btn_merge_vid"):
            tmp_files = []
            seg_files = []
            out_path = None
            try:
                with st.spinner("⏳ กำลังตัดต่อและรวมคลิปคุณภาพสูง... (10-30 วินาที)"):
                    for idx, (vf, s_t, e_t) in enumerate(trims, start=1):
                        if e_t <= s_t:
                            raise ValueError(f"คลิปที่ {idx}: เวลาจบต้องมากกว่าเวลาเริ่ม")
                        suffix = os.path.splitext(vf["name"])[1] or ".mp4"
                        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tf:
                            tf.write(vf["bytes"])
                            in_p = tf.name
                            tmp_files.append(in_p)

                        seg_p = in_p + f"_seg{idx}.mp4"
                        seg_files.append(seg_p)

                        vf_filter = "unsharp=5:5:0.8:3:3:0.4" if sharpen else "null"
                        cmd = [
                            "ffmpeg", "-y",
                            "-ss", str(s_t),
                            "-to", str(e_t),
                            "-i", in_p,
                            "-vf", vf_filter,
                            "-c:v", "libx264", "-crf", "17", "-preset", "fast",
                            "-an",
                            seg_p,
                        ]
                        res = subprocess.run(cmd, capture_output=True, text=True)
                        if res.returncode != 0:
                            raise RuntimeError(f"ตัดคลิปที่ {idx} ไม่สำเร็จ: {res.stderr[-300:]}")

                    list_path = tmp_files[0] + "_list.txt"
                    tmp_files.append(list_path)
                    with open(list_path, "w", encoding="utf-8") as lf:
                        for sp in seg_files:
                            lf.write(f"file '{sp}'\n")

                    out_path = tmp_files[0] + "_merged.mp4"
                    concat_cmd = [
                        "ffmpeg", "-y",
                        "-f", "concat", "-safe", "0",
                        "-i", list_path,
                        "-c", "copy",
                        out_path,
                    ]
                    res_c = subprocess.run(concat_cmd, capture_output=True, text=True)
                    if res_c.returncode != 0:
                        raise RuntimeError(f"รวมคลิปไม่สำเร็จ: {res_c.stderr[-300:]}")

                    with open(out_path, "rb") as f:
                        st.session_state.merged_video_bytes = f.read()
                st.success("✅ ตัดต่อและรวมคลิปเสร็จเรียบร้อย!")
            except Exception as e:
                st.error(f"เกิดข้อผิดพลาด: {e}")
            finally:
                for p in tmp_files + seg_files + ([out_path] if out_path else []):
                    if p and os.path.exists(p):
                        try:
                            os.remove(p)
                        except Exception:
                            pass

    if st.session_state.get("merged_video_bytes"):
        st.video(st.session_state.merged_video_bytes)
        st.download_button(
            "⬇️ ดาวน์โหลดคลิปที่รวมแล้ว (.mp4)",
            data=st.session_state.merged_video_bytes,
            file_name="tiktok_merged_hd.mp4",
            mime="video/mp4",
            use_container_width=True,
        )
    st.stop()

if mode == "🎬 เขียน Prompt Meta AI":
    st.subheader("📸 แนบรูปสินค้าเพื่อเขียน Prompt")
    prompt_img_file = st.file_uploader(
        "เลือกรูปสินค้า",
        type=["jpg", "jpeg", "png", "webp"],
        key="prompt_only_img",
        label_visibility="collapsed",
    )
    if prompt_img_file:
        st.image(prompt_img_file, caption="รูปสินค้า", width=130)

    shot_style = st.selectbox(
        "สไตล์ช็อตวิดีโอที่ต้องการ",
        options=[
            "แนวโกดังไม่เห็นหน้า โชว์สินค้าใหญ่ (Faceless Warehouse)",
            "ถ่ายหน้ากระจก (Mirror Selfie)",
            "ใช้งานจริงในชีวิตประจำวัน (Lifestyle)",
            "ซูมใกล้โชว์เนื้อ/รายละเอียดสินค้า (Close-up)",
            "หมุนโชว์รอบตัว/เปลี่ยนมุมกล้อง (Dynamic Showcase)",
        ],
        key="prompt_shot_style",
    )

    voice_gender = st.radio(
        "สไตล์เสียงพากย์ภาษาไทย",
        options=["👩 ผู้หญิง (ค่ะ/นะคะ)", "👨 ผู้ชาย (ครับ/นะครับ)"],
        horizontal=True,
        key="prompt_voice_gender",
    )

    prompt_note = st.text_input(
        "เพิ่มเติมฉาก/ชุดที่อยากเปลี่ยน (ไม่บังคับ)",
        placeholder="เช่น ฉากคาเฟ่, เปลี่ยนกางเกงเป็นยีนส์สีดำ...",
        key="prompt_only_note",
    )

    if st.button("✨ สร้าง Prompt สำหรับ Meta AI", type="primary", use_container_width=True, key="btn_prompt_only"):
        keys = get_all_api_keys(api_key)
        if not keys:
            st.error("กรุณาใส่ Gemini API Key ใน ⚙️ ตั้งค่า ด้านซ้ายบนก่อนนะครับ")
        elif not prompt_img_file:
            st.warning("กรุณาอัปโหลด **รูปสินค้า** ก่อนกดสร้าง Prompt ครับ")
        else:
            try:
                with st.spinner("⏳ กำลังวิเคราะห์รูปและเขียน Prompt ภาษาอังกฤษ..."):
                    img_bytes = prompt_img_file.getvalue()
                    img_mime = prompt_img_file.type or "image/jpeg"
                    image_part = types.Part.from_bytes(data=img_bytes, mime_type=img_mime)
                    extra_txt = prompt_note.strip()
                    change_rule = (
                        f"3. ผู้ใช้ต้องการเปลี่ยนเฉพาะจุดนี้: '{extra_txt}' ให้ระบุว่า Keep the exact same main product from the image, change only {extra_txt}"
                        if extra_txt
                        else "3. ไม่ต้องเปลี่ยนฉากหรือชุด ให้ใช้ภาพต้นฉบับ 100%"
                    )
                    meta_prompt = f"""คุณคือผู้เชี่ยวชาญการเขียน Prompt สำหรับ Meta AI Video (โหมดที่ผู้ใช้แนบเฉพาะ "รูปสินค้า" เข้าไป แล้วให้ Meta AI สร้างคน/นางแบบมาใส่หรือถือสินค้านั้น)
หมวดหมู่สินค้า: {category}
สไตล์ช็อตที่ต้องการ: {shot_style}

เขียน Prompt ภาษาอังกฤษสั้นๆ 1-2 ประโยค มาให้ **3 ช็อตเรียงต่อเนื่องกัน (Shot 1 -> Shot 2 -> Shot 3)** เพื่อเอาไปเจนใน Meta AI แล้วนำมาตัดต่อรวมกันเป็นคลิปเดียว โดยยึดกฎนี้เด็ดขาด:
- **ช็อตที่ 1 (เปิดคลิป):** ถือหรือวางสินค้าเด่นๆ ในฉากที่เลือก
- **ช็อตที่ 2 (ตอนใช้งาน):** ดูจากรูปว่าเป็นสินค้าอะไร แล้วสั่ง **วิธีใช้งานจริงที่ถูกต้องตามหลักความจริง 100%** เท่านั้น (เช่น สเปรย์ -> กดฉีดละออง, ครีมกันแดด -> บีบเนื้อครีมเล็กน้อยลงหลังมือ, พัดลม -> กดปุ่มเปิด, เสื้อผ้า -> จับจัดทรงเสื้อ) ห้ามสั่งท่าทางใช้งานที่ผิดประเภทเด็ดขาด (ในฉากเดิม)
- **ช็อตที่ 3 (โชว์ตัวสินค้าชัดๆ):** ใช้ `Medium shot` เห็นมือและตัวสินค้าทั้งหมดพอดีๆ (ห้ามใช้ `Extreme close-up focusing on the label` เพราะตัวหนังสือภาษาไทยบนฉลากจะเพี้ยน) ในฉากเดิม
1. **ล็อกเฉพาะตัวสินค้า:** ให้ขึ้นต้นทุกช็อตด้วยคำสั่งล็อกสินค้าจากภาพ เช่น `Keep the exact same product from the attached image without altering its color, pattern, or shape.` (ห้ามบรรยายรายละเอียดสินค้าซ้ำจนเพี้ยน)
2. **สไตล์ถ่ายมือถือจริง (ถ้าเลือกแนวไม่เห็นหน้า ห้ามใช้คำว่า faceless person เพราะ AI จะเบลอหน้าคน ให้ใช้คำว่า `POV close-up, only a clean manicured hand with natural nude nails holding the product, no head or face in frame` แทน):** ใช้ `casual handheld iPhone video, natural daylight, clean minimalist aesthetic room or cafe table` (ฉากสะอาดเรียบร้อย ไม่รก และไม่แต่งฉากแฟนตาซี)
{change_rule}
4. ห้ามใช้คำสายสตูดิโอ (cinematic, 8k, bokeh, studio lighting) และให้ลงท้ายทุก Prompt ด้วย `silent video, no speech, no voiceover` เพื่อไม่ให้มีเสียงพูดภาษาอังกฤษ

ตอบเฉพาะรูปแบบนี้เท่านั้น (3 ช็อต + สคริปต์เสียงพากย์ภาษาไทย 10-15 วิ ใช้คำลงท้ายแบบ {voice_gender} และปลอดภัยจากกฎ AD-01..10):
===VOICE_START===
<สคริปต์เสียงพากย์ภาษาไทยสั้นๆ 10-15 วิ เกี่ยวกับสินค้าในรูป ใช้คำลงท้ายแบบ {voice_gender} ชวนกดตะกร้าซ้ายมือ>
===VOICE_END===
1) <English Prompt Shot 1>
2) <English Prompt Shot 2>
3) <English Prompt Shot 3>"""
                    resp = call_with_key_rotation(
                        keys,
                        lambda c: c.models.generate_content(
                            model=model_name,
                            contents=[image_part, meta_prompt],
                            config=types.GenerateContentConfig(temperature=0.6),
                        ),
                    )
                    raw_p = resp.text
                    voice_script = ""
                    if "===VOICE_START===" in raw_p and "===VOICE_END===" in raw_p:
                        _, v_rest = raw_p.split("===VOICE_START===", 1)
                        voice_script, raw_p = v_rest.split("===VOICE_END===", 1)
                        voice_script = voice_script.strip()
                    _, p_opts = parse_captions(
                        f"===CAPTIONS_START===\n{raw_p}\n===CAPTIONS_END==="
                    )
                    st.session_state.prompt_voice_script = voice_script
                    st.session_state.prompt_only_options = p_opts
            except Exception as e:
                st.error(f"เกิดข้อผิดพลาด: {e}")

    if st.session_state.get("prompt_only_options"):
        st.write("")
        if st.session_state.get("prompt_voice_script"):
            st.subheader("🎙️ สคริปต์เสียงพากย์ภาษาไทย (กด Copy ไปใส่ใน TikTok/CapCut)")
            st.code(st.session_state.prompt_voice_script, language=None)
        st.subheader("🎬 Prompt เรียง 3 ช็อตต่อเนื่อง (ก๊อปปี้ไปใส่ Meta AI)")
        shot_labels = ["ช็อตที่ 1 (เปิดคลิป)", "ช็อตที่ 2 (ตอนใช้งาน)", "ช็อตที่ 3 (ซูมโชว์ดีเทล)"]
        for idx, opt in enumerate(st.session_state.prompt_only_options, start=1):
            label = shot_labels[idx - 1] if idx <= len(shot_labels) else f"ช็อตที่ {idx}"
            st.caption(label)
            st.code(opt, language=None)
    st.stop()

if mode == "✍️ คิดแคปชันจากรูป":
    st.subheader("📸 แนบรูปสินค้าเพื่อคิดแคปชัน")
    cap_img_file = st.file_uploader(
        "เลือกรูปสินค้า",
        type=["jpg", "jpeg", "png", "webp"],
        key="cap_only_img",
        label_visibility="collapsed",
    )
    if cap_img_file:
        st.image(cap_img_file, caption="รูปสินค้า", width=130)

    cap_platform = st.radio(
        "แพลตฟอร์มที่ต้องการโพสต์",
        options=["🎵 TikTok", "📘 เพจ Facebook"],
        horizontal=True,
        key="cap_platform_radio",
    )

    cap_note = st.text_input(
        "จุดเด่น / ชื่อแบรนด์เพิ่มเติม (ไม่บังคับ)",
        placeholder="เช่น เสื้อครอปผ้าร่อง หรือ ชื่อแบรนด์...",
        key="cap_only_note",
    )

    if st.button("✨ คิดแคปชัน 3 แบบ", type="primary", use_container_width=True, key="btn_cap_only"):
        if not api_key:
            st.error("กรุณาใส่ Gemini API Key ใน ⚙️ ตั้งค่า ด้านซ้ายบนก่อนนะครับ")
        elif not cap_img_file:
            st.warning("กรุณาอัปโหลด **รูปสินค้า** ก่อนกดคิดแคปชันครับ")
        else:
            try:
                with st.spinner("⏳ กำลังวิเคราะห์รูปและแต่งแคปชัน..."):
                    http_client = httpx2.Client(verify=ssl.create_default_context(), timeout=60.0)
                    client = genai.Client(
                        api_key=api_key,
                        http_options=types.HttpOptions(httpx_client=http_client),
                    )
                    img_bytes = cap_img_file.getvalue()
                    img_mime = cap_img_file.type or "image/jpeg"
                    image_part = types.Part.from_bytes(data=img_bytes, mime_type=img_mime)
                    note_txt = cap_note.strip() if cap_note.strip() else "(ดูจากรูปสินค้า)"
                    platform_rule = (
                        "สไตล์โพสต์เพจ Facebook (อ่านง่าย เป็นกันเอง ป้ายยาชวนคุย ลงท้ายด้วย 'พิกัดอยู่ในคอมเมนต์นะคะ 👇' และแฮชแท็ก 3-4 แท็ก)"
                        if "Facebook" in cap_platform
                        else "สไตล์ TikTok สั้นกระชับ ปลอดภัยจากกฎ TikTok Shop และแฮชแท็กเฉพาะสินค้านี้ไม่เกิน 5 แท็ก"
                    )
                    cap_prompt = f"""คุณคือผู้เชี่ยวชาญการเขียนแคปชันขายสินค้าออนไลน์
หมวดหมู่สินค้า: {category}
แพลตฟอร์ม: {cap_platform}
ข้อมูลเพิ่มเติม: {note_txt}

ดูจาก "รูปสินค้า" ที่แนบมาโดยตรง (อ่านชื่อแบรนด์บนฉลาก สี ลาย จุดเด่น) แล้วคิดแคปชัน 3 แบบที่ไม่ซ้ำซาก ตาม{platform_rule} พร้อมใส่อีโมจิ/สติ๊กเกอร์ฮิตๆ 1-2 ตัวที่เข้ากับโทนสีของสินค้า ตอบเฉพาะรูปแบบนี้เท่านั้น:
1) <แคปชันสั้นๆ แบบที่ 1> #แท็ก1 #แท็ก2 #แท็ก3
2) <แคปชันสั้นๆ แบบที่ 2> #แท็ก1 #แท็ก2 #แท็ก3
3) <แคปชันสั้นๆ แบบที่ 3> #แท็ก1 #แท็ก2 #แท็ก3"""
                    cap_resp = client.models.generate_content(
                        model=model_name,
                        contents=[image_part, cap_prompt],
                        config=types.GenerateContentConfig(temperature=0.6),
                    )
                    _, only_opts = parse_captions(
                        f"===CAPTIONS_START===\n{cap_resp.text}\n===CAPTIONS_END==="
                    )
                    st.session_state.cap_only_options = only_opts
            except Exception as e:
                st.error(f"เกิดข้อผิดพลาด: {e}")

    if st.session_state.get("cap_only_options"):
        st.write("")
        st.subheader("✍️ แคปชัน & แฮชแท็กพร้อมโพสต์")
        for idx, opt in enumerate(st.session_state.cap_only_options, start=1):
            st.caption(f"ตัวเลือกที่ {idx}")
            st.code(opt, language=None)
    st.stop()

# --- Step 1: Product Image (Main + Optional 2nd Product) ---
st.markdown('<span class="step-badge">ขั้นตอนที่ 1</span>', unsafe_allow_html=True)
st.subheader("📸 รูปสินค้าจริง (จากตะกร้า)")
product_img_file = st.file_uploader(
    "เลือกรูปสินค้าชิ้นที่ 1 (หลัก)",
    type=["jpg", "jpeg", "png", "webp"],
    key="product_img",
)
if product_img_file:
    st.image(product_img_file, caption="สินค้าชิ้นที่ 1", width=130)

product_img_file_2 = st.file_uploader(
    "เลือกรูปสินค้าชิ้นที่ 2 (ไม่บังคับ - เผื่อขายคู่ เช่น กางเกง/กระเป๋า)",
    type=["jpg", "jpeg", "png", "webp"],
    key="product_img_2",
)
if product_img_file_2:
    st.image(product_img_file_2, caption="สินค้าชิ้นที่ 2", width=130)

# --- Step 2: AI Video (Multiple Clips Supported) ---
st.markdown('<span class="step-badge">ขั้นตอนที่ 2</span>', unsafe_allow_html=True)
st.subheader("🎬 วิดีโอที่เจนจาก AI (เลือกได้หลายคลิปพร้อมกัน)")
video_files = st.file_uploader(
    "เลือกไฟล์วิดีโอ (เลือกหลายคลิปได้ ไม่ต้องรวมใน CapCut ก่อน)",
    type=["mp4", "mov", "webm"],
    accept_multiple_files=True,
    key="ai_video",
    label_visibility="collapsed",
)
if video_files:
    st.caption(f"เลือกแล้ว {len(video_files)} คลิป: " + ", ".join(v.name for v in video_files))
    st.video(video_files[0])

# --- Step 3: Caption / Script ---
st.markdown('<span class="step-badge">ขั้นตอนที่ 3 (ไม่บังคับ)</span>', unsafe_allow_html=True)
st.subheader("✍️ แคปชัน / สคริปต์เสียงพากย์")
caption_text = st.text_area(
    "แคปชันหรือสคริปต์",
    placeholder="วางแคปชัน แฮชแท็ก หรือสคริปต์ที่พูดในคลิปที่นี่...",
    height=95,
    label_visibility="collapsed",
)

# --- Analysis Prompt ---
def build_prompt(category_name: str, caption: str) -> str:
    caption_section = caption.strip() if caption.strip() else "(ไม่ได้ระบุแคปชัน/สคริปต์เพิ่มเติม)"
    focus_rule = ""
    if "ขายเฉพาะเสื้อ" in category_name:
        focus_rule = "**กฎเหล็กการโฟกัส:** ตรวจความตรงปก **เฉพาะตัวเสื้อ (ท่อนบน)** เท่านั้น! ห้ามนำกางเกง กระโปรง หมวก แว่นตา กระเป๋า หรือรองเท้า มาเปรียบเทียบหรือหักคะแนนเด็ดขาด (ถือเป็นพร็อพแมตช์ลุค)"
    elif "ขายเฉพาะกางเกง" in category_name:
        focus_rule = "**กฎเหล็กการโฟกัส:** ตรวจความตรงปก **เฉพาะกางเกง/กระโปรง (ท่อนล่าง)** เท่านั้น! ห้ามนำเสื้อ หมวก แว่นตา กระเป๋า หรือรองเท้า มาเปรียบเทียบหรือหักคะแนนเด็ดขาด"
    else:
        focus_rule = f"**กฎเหล็กการโฟกัส:** ตรวจความตรงปก **เฉพาะสินค้าในหมวด '{category_name}'** ที่แนบในรูปสินค้าจริงเท่านั้น ห้ามหักคะแนนจากเสื้อผ้าของนางแบบหรือพร็อพประกอบฉากอื่นที่ไม่ได้ขาย"

    return f"""คุณคือผู้เชี่ยวชาญด้านนโยบาย TikTok Shop Affiliate และระบบ Computer Vision ที่คอยตรวจสอบคลิปนายหน้าก่อนโพสต์

ข้อมูลสินค้า:
- หมวดหมู่สินค้า: {category_name}
- {focus_rule}
- แคปชัน/สคริปต์เพิ่มเติม: {caption_section}

ภารกิจของคุณคือเปรียบเทียบ "รูปสินค้าจริง" (ภาพแรก) กับ "วิดีโอที่เจนจาก AI" (ไฟล์วิดีโอที่แนบมา) และวิเคราะห์ตามเกณฑ์ของ TikTok Shop อย่างละเอียด โดยตอบเป็นภาษาไทยในรูปแบบ Markdown ดังนี้:

### 1. สรุปผลการประเมิน: [เลือก 1 อย่าง: 🟢 ผ่าน (PASS - Low Risk) / 🟡 เสี่ยง (WARNING - Medium/High Risk) / 🔴 ไม่ผ่าน (FAIL - Critical)]
- ระบุระดับความเสี่ยง (Low / Medium / High / Critical) และสรุปสั้นๆ 2-3 บรรทัด

### 2. ความตรงปกของสินค้า (Product Match Score: X/10) [IM-01..10, PC-01..07]
- เปรียบเทียบสินค้าในวิดีโอกับรูปสินค้าจริง: สี, รูปทรง, แพ็กเกจ, โลโก้, จำนวนชิ้น และขนาดตลอดทุกฉาก (IM-09)
- ระบุจุดที่ AI เจนเพี้ยนหรือมโนเพิ่มขึ้นมา (ถ้ามี)

### 3. การตรวจการละเมิดกฎ TikTok Shop (แยกผลทีละหมวด: 🟢 ผ่าน / 🟡 เสี่ยง / 🔴 ไม่ผ่าน)
(หมายเหตุสำคัญ: 1. การถ่ายคลิปหน้ากระจกโดยใช้มือถือบังใบหน้า, นางแบบ AI สวมเสื้อผ้าจริง, มือ AI ถือสินค้าจริง ถือว่า **อนุญาตและปลอดภัย** 2. โทรศัพท์ iPhone, เคสมือถือ หรือของใช้ส่วนตัวที่ถือประกอบฉากโดยไม่ได้นำมาขาย **ไม่ถือว่าละเมิดลิขสิทธิ์ IP-01**)
- **ข้อมูลสินค้า & ภาพสินค้า (PD-01..10, IM-01..10, PC-01..07):** ตรงกับรายการขาย ไม่บิดเบือนสี/ทรง/วัสดุ/จำนวน -> [🟢 ผ่าน / 🟡 เสี่ยง / 🔴 ไม่ผ่าน พร้อมรหัส]
- **ตัวละคร AI & ความโปร่งใส (CH-01..10, TR-01..07, AI-01..07):** ไม่แอบอ้างบุคคลจริง/ดารา/ผู้เชี่ยวชาญ ไม่อ้างประสบการณ์ใช้จริงปลอม -> [🟢 ผ่าน / 🟡 เสี่ยง / 🔴 ไม่ผ่าน พร้อมรหัส]
- **คำโฆษณา & การกล่าวอ้าง (AD-01..10):** ไม่มีอวดอ้างเกินจริง การันตี 100% รีวิวปลอม หรือโปรโมชัน/เร่งซื้อปลอม -> [🟢 ผ่าน / 🟡 เสี่ยง / 🔴 ไม่ผ่าน พร้อมรหัส]
- **ลิขสิทธิ์ & สินค้าต้องห้าม (IP-01..08, RP-01..06):** ไม่มีโลโก้แบรนด์อื่นบนตัวสินค้าที่ขาย (ไม่นับพร็อพส่วนตัว) และไม่ใช่สินค้าต้องห้าม -> [🟢 ผ่าน / 🟡 เสี่ยง / 🔴 ไม่ผ่าน พร้อมรหัส]
- **คุณภาพวิดีโอ & กฎชุมชน (VD-01..10, CM-01..10, PR-01..05):** ไม่ใช่ภาพนิ่งซ้ำๆ (VD-04) ไม่มีลายน้ำแอปอื่น (VD-03) ไม่ล่อแหลม/รุนแรง/ละเมิดข้อมูลส่วนตัว -> [🟢 ผ่าน / 🟡 เสี่ยง / 🔴 ไม่ผ่าน พร้อมรหัส]
- **ป้าย AI-generated (AI-02, TR-01):** แนะนำว่าคลิปนี้ควรกดเปิดป้าย "เนื้อหาที่สร้างโดย AI" ตอนโพสต์หรือไม่

### 4. คำแนะนำในการแก้ไข (ถ้ามี)
- บอกสิ่งที่ต้องแก้ให้ตรงจุด (ถ้าไม่ผ่านหรือมีจุดเสี่ยง)

จากนั้นให้สรุป 2 ส่วนที่ท้ายสุดของคำตอบตามรูปแบบนี้เป๊ะๆ:
1. **ข้อความเปิดคลิปสั้นๆ 3 แบบ** (3-6 คำ สำหรับแปะหน้าจอคลิป: แบบที่ 1-2 เป็นภาษาไทยสไตล์โกดัง/ป้ายยา แบบที่ 3 เป็นภาษาอังกฤษสั้นๆ)
2. **แคปชันสั้นๆ 3 ตัวเลือก + อีโมจิ/สติ๊กเกอร์ฮิตๆ 1-2 ตัวตามโทนสีสินค้า + แฮชแท็กไม่เกิน 5 แท็ก** ที่ตรงกับสินค้าและแบรนด์ในรูปจริงที่สุด (ห้ามซ้ำซาก)

===HOOKS_START===
1) <ข้อความเปิดคลิปภาษาไทย แบบที่ 1>
2) <ข้อความเปิดคลิปภาษาไทย แบบที่ 2>
3) <Short English Hook>
===HOOKS_END===
===CAPTIONS_START===
1) <แคปชันสั้นๆ แบบที่ 1> #แท็ก1 #แท็ก2 #แท็ก3
2) <แคปชันสั้นๆ แบบที่ 2> #แท็ก1 #แท็ก2 #แท็ก3
3) <แคปชันสั้นๆ แบบที่ 3> #แท็ก1 #แท็ก2 #แท็ก3
===CAPTIONS_END===
"""

@st.dialog("📋 ผลการตรวจสอบคลิป", width="large")
def show_result_popup(result_text: str):
    if "🟢" in result_text or "PASS" in result_text:
        st.success("🟢 ผ่าน (PASS) — คลิปนี้ปลอดภัย พร้อมโพสต์ลง TikTok Shop!")
    elif "🟡" in result_text or "WARNING" in result_text:
        st.warning("🟡 เสี่ยง (WARNING) — ควรแก้ไขจุดเสี่ยงตามคำแนะนำด้านล่างก่อนโพสต์")
    else:
        st.error("🔴 ไม่ผ่าน (FAIL) — พบความเสี่ยงละเมิดกฎ ไม่แนะนำให้โพสต์")

    st.markdown(result_text)


st.write("")

# --- Run Check ---
if st.button("🔍 ตรวจสอบคลิปและสินค้า", type="primary", use_container_width=True):
    keys = get_all_api_keys(api_key)
    if not keys:
        st.error("กรุณาใส่ Gemini API Key ใน ⚙️ ตั้งค่า ด้านซ้ายบนก่อนนะครับ")
    elif not product_img_file or not video_files:
        st.warning("กรุณาอัปโหลดทั้ง **รูปสินค้าจริง** และ **วิดีโอที่เจนจาก AI** อย่างน้อย 1 คลิปก่อนกดตรวจสอบครับ")
    else:
        def _run_check(client):
            tmp_video_paths = []
            uploaded_videos = []
            try:
                for idx, vf in enumerate(video_files, start=1):
                    suffix = os.path.splitext(vf.name)[1] or ".mp4"
                    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                        tmp.write(vf.getvalue())
                        tmp_path = tmp.name
                        tmp_video_paths.append(tmp_path)

                    up_vid = client.files.upload(file=tmp_path)
                    while up_vid.state.name == "PROCESSING":
                        time.sleep(1)
                        up_vid = client.files.get(name=up_vid.name)

                    if up_vid.state.name == "FAILED":
                        raise RuntimeError(f"การประมวลผลไฟล์วิดีโอคลิปที่ {idx} ({vf.name}) ล้มเหลว")
                    uploaded_videos.append(up_vid)

                prompt = build_prompt(category, caption_text)
                if len(video_files) > 1:
                    clip_names = ", ".join(f"คลิปที่ {i}: {v.name}" for i, v in enumerate(video_files, start=1))
                    prompt += f"\n\nหมายเหตุ: มีการแนบวิดีโอทั้งหมด {len(video_files)} คลิป ({clip_names}) กรุณาระบุแยกให้ชัดเจนว่าคลิปไหนผ่านหรือคลิปไหนเพี้ยน/ควรตัดทิ้ง"

                image_parts = [
                    types.Part.from_bytes(
                        data=product_img_file.getvalue(),
                        mime_type=product_img_file.type or "image/jpeg",
                    )
                ]
                if product_img_file_2:
                    image_parts.append(
                        types.Part.from_bytes(
                            data=product_img_file_2.getvalue(),
                            mime_type=product_img_file_2.type or "image/jpeg",
                        )
                    )
                video_parts = [
                    types.Part.from_uri(
                        file_uri=uv.uri,
                        mime_type=uv.mime_type or "video/mp4",
                    )
                    for uv in uploaded_videos
                ]

                return client.models.generate_content(
                    model=model_name,
                    contents=[*image_parts, *video_parts, prompt],
                    config=types.GenerateContentConfig(
                        temperature=0.4,
                    ),
                )
            finally:
                for uv in uploaded_videos:
                    try:
                        client.files.delete(name=uv.name)
                    except Exception:
                        pass
                for tp in tmp_video_paths:
                    if os.path.exists(tp):
                        try:
                            os.remove(tp)
                        except Exception:
                            pass

        try:
            with st.spinner(f"⏳ กำลังอัปโหลด {len(video_files)} คลิป และวิเคราะห์ด้วย Gemini AI..."):
                response = call_with_key_rotation(keys, _run_check)

            raw_resp = response.text
            hook_options = []
            if "===HOOKS_START===" in raw_resp and "===HOOKS_END===" in raw_resp:
                _, h_rest = raw_resp.split("===HOOKS_START===", 1)
                h_block, _ = h_rest.split("===HOOKS_END===", 1)
                _, hook_options = parse_captions(
                    f"===CAPTIONS_START===\n{h_block}\n===CAPTIONS_END==="
                )
            main_report, cap_options = parse_captions(raw_resp)
            if "===HOOKS_START===" in main_report:
                main_report = main_report.split("===HOOKS_START===", 1)[0].strip()
            if not hook_options:
                h_resp = call_with_key_rotation(
                    keys,
                    lambda c: c.models.generate_content(
                        model=model_name,
                        contents=[f"จากสินค้านี้:\n{main_report[:600]}\n\nคิดข้อความเปิดคลิปสั้นๆ 3-6 คำ 3 แบบ (แบบ 1-2 ภาษาไทยสไตล์โกดัง/ป้ายยา, แบบ 3 ภาษาอังกฤษ) ตอบเฉพาะ:\n1) <Hook 1>\n2) <Hook 2>\n3) <Hook 3>"],
                        config=types.GenerateContentConfig(temperature=0.6),
                    ),
                )
                _, hook_options = parse_captions(
                    f"===CAPTIONS_START===\n{h_resp.text}\n===CAPTIONS_END==="
                )
            st.session_state.last_report = main_report
            st.session_state.last_hooks = hook_options
            st.session_state.caption_options = cap_options
            st.session_state.last_category = category
            st.session_state.checked_videos = [
                {"name": vf.name, "bytes": vf.getvalue()} for vf in video_files
            ]

            st.success("✅ วิเคราะห์เสร็จเรียบร้อย!")
            show_result_popup(main_report)

        except Exception as e:
            st.error(f"เกิดข้อผิดพลาด: {e}")
            with st.expander("ดูรายละเอียด Error (Traceback)"):
                st.code(traceback.format_exc())

# --- Persistent Result & Caption Picker ---
if st.session_state.get("last_report"):
    st.markdown('<div class="result-card">', unsafe_allow_html=True)
    st.markdown(st.session_state.last_report)
    st.markdown("</div>", unsafe_allow_html=True)

if st.session_state.get("last_hooks"):
    st.write("")
    st.subheader("📌 ข้อความเปิดคลิป (ไทย + อังกฤษ กด Copy)")
    for idx, h_opt in enumerate(st.session_state.last_hooks, start=1):
        st.caption(f"แบบที่ {idx}")
        st.code(h_opt, language=None)

if st.session_state.get("caption_options"):
    st.write("")
    st.subheader("✍️ แคปชัน & แฮชแท็กพร้อมโพสต์ (เลือกกด Copy)")
    for idx, opt in enumerate(st.session_state.caption_options, start=1):
        st.caption(f"ตัวเลือกที่ {idx}")
        st.code(opt, language=None)

    if st.button("🎲 สุ่มแคปชันใหม่ 3 แบบ", use_container_width=True):
        if not api_key:
            st.error("กรุณาใส่ Gemini API Key ใน ⚙️ ตั้งค่า ก่อนสุ่มใหม่ครับ")
        else:
            try:
                with st.spinner("กำลังสุ่มแคปชันใหม่..."):
                    http_client = httpx2.Client(verify=ssl.create_default_context(), timeout=60.0)
                    client = genai.Client(
                        api_key=api_key,
                        http_options=types.HttpOptions(httpx_client=http_client),
                    )
                    regen_prompt = f"""จากข้อมูลสินค้าและผลวิเคราะห์นี้:
{st.session_state.last_report}

หมวดหมู่: {st.session_state.get('last_category', category)}

ช่วยคิดแคปชันสั้นๆ ใหม่ทั้งหมด 3 แบบที่แตกต่างจากเดิม สดใหม่ ปลอดภัยจากกฎ TikTok Shop พร้อมใส่อีโมจิ/สติ๊กเกอร์ฮิตๆ 1-2 ตัวที่เข้ากับโทนสีสินค้า และแฮชแท็กเฉพาะสินค้านี้ไม่เกิน 5 แท็กต่อแคปชัน ตอบเฉพาะรูปแบบนี้เท่านั้น:
1) <แคปชันสั้นๆ แบบที่ 1> #แท็ก1 #แท็ก2 #แท็ก3
2) <แคปชันสั้นๆ แบบที่ 2> #แท็ก1 #แท็ก2 #แท็ก3
3) <แคปชันสั้นๆ แบบที่ 3> #แท็ก1 #แท็ก2 #แท็ก3"""
                    regen_resp = client.models.generate_content(
                        model=model_name,
                        contents=[regen_prompt],
                        config=types.GenerateContentConfig(temperature=0.8),
                    )
                    _, new_opts = parse_captions(
                        f"===CAPTIONS_START===\n{regen_resp.text}\n===CAPTIONS_END==="
                    )
                    if new_opts:
                        st.session_state.caption_options = new_opts
                        st.rerun()
            except Exception as e:
                st.error(f"สุ่มแคปชันไม่สำเร็จ: {e}")

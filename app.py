"""
Running Coach Dashboard — Streamlit app
Integrasi Intervals.icu + Gemini AI untuk analisa lari pribadi.
"""

import streamlit as st
from datetime import date, timedelta, datetime
import requests
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import google.generativeai as genai

# ============================================================
# PAGE CONFIG
# ============================================================
st.set_page_config(
    page_title="Running Coach",
    page_icon="🏃",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ============================================================
# SECRETS & SETUP
# ============================================================
def _get_secret(key, default=""):
    try:
        return st.secrets.get(key, default)
    except (FileNotFoundError, Exception):
        return default

INTERVALS_KEY = _get_secret("INTERVALS_API_KEY")
ATHLETE_ID = _get_secret("INTERVALS_ATHLETE_ID")
GEMINI_KEY = _get_secret("GEMINI_API_KEY")
GEMINI_MODEL = _get_secret("GEMINI_MODEL", "gemini-2.0-flash")
DASHBOARD_PASSWORD = _get_secret("DASHBOARD_PASSWORD", "")

_missing = [k for k, v in {
    "INTERVALS_API_KEY": INTERVALS_KEY,
    "INTERVALS_ATHLETE_ID": ATHLETE_ID,
    "GEMINI_API_KEY": GEMINI_KEY,
}.items() if not v]
if _missing:
    st.error(f"❌ Secrets belum lengkap: {', '.join(_missing)}")
    st.info("Tambahkan di Streamlit Cloud: menu app → Settings → Secrets.")
    st.stop()

if GEMINI_KEY:
    genai.configure(api_key=GEMINI_KEY)

# ============================================================
# KONSTANTA
# ============================================================
TYPE_EMOJI = {
    "Run": "🏃", "TrailRun": "⛰️", "VirtualRun": "🏃",
    "Ride": "🚴", "VirtualRide": "🚴", "MountainBikeRide": "🚵",
    "Swim": "🏊", "Walk": "🚶", "Hike": "🥾",
    "WeightTraining": "💪", "StrengthTraining": "💪",
    "Workout": "🏋️", "Yoga": "🧘", "Crossfit": "🤸",
    "Rowing": "🚣", "Elliptical": "🏋️",
}
ZONE_LABELS = ["Z1 (recovery)", "Z2 (easy)", "Z3 (tempo)", "Z4 (threshold)", "Z5 (VO2max)"]
ZONE_COLORS = ["#c7e9c0", "#a1d99b", "#fec44f", "#fe9929", "#d95f0e"]


# ============================================================
# API (dengan cache supaya cepat)
# ============================================================

@st.cache_data(ttl=300, show_spinner=False)
def fetch_activities(oldest: str, newest: str = None):
    url = f"https://intervals.icu/api/v1/athlete/{ATHLETE_ID}/activities"
    params = {"oldest": oldest}
    if newest:
        params["newest"] = newest
    r = requests.get(url, params=params, auth=("API_KEY", INTERVALS_KEY), timeout=30)
    r.raise_for_status()
    data = r.json()
    data.sort(key=lambda a: a.get("start_date_local", ""))
    return data


@st.cache_data(ttl=300, show_spinner=False)
def fetch_wellness_range(oldest: str, newest: str):
    url = f"https://intervals.icu/api/v1/athlete/{ATHLETE_ID}/wellness"
    params = {"oldest": oldest, "newest": newest}
    try:
        r = requests.get(url, params=params, auth=("API_KEY", INTERVALS_KEY), timeout=30)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return []


# ============================================================
# HELPERS
# ============================================================

def fmt_pace(time_sec, dist_m):
    if not dist_m or not time_sec or dist_m < 100:
        return "—"
    pace = time_sec / (dist_m / 1000)
    return f"{int(pace // 60)}:{int(pace % 60):02d}/km"


def fmt_duration(sec):
    if not sec:
        return "—"
    sec = int(sec)
    h, rem = divmod(sec, 3600)
    m = rem // 60
    if h:
        return f"{h}h {m}m"
    return f"{m}m"


def form_label(form_value):
    if form_value > 5:
        return "Fresh ✨"
    elif form_value > -10:
        return "Neutral"
    elif form_value > -20:
        return "Fatigued ⚠️"
    return "Overreached ⛔"


def format_activity_text(act):
    """Satu aktivitas jadi teks untuk prompt AI."""
    dt = datetime.fromisoformat(act["start_date_local"].replace("Z", ""))
    t = act.get("type", "?")
    dist_m = act.get("distance") or 0
    dur = act.get("moving_time") or 0
    txt = f"[{dt.strftime('%Y-%m-%d %H:%M')} · {t}]\n"
    txt += f"  Name: {act.get('name', '-')}\n"
    if dist_m > 100:
        txt += f"  Jarak: {dist_m/1000:.2f} km\n"
        txt += f"  Pace: {fmt_pace(dur, dist_m)}\n"
    txt += f"  Durasi: {fmt_duration(dur)}\n"
    if act.get("average_heartrate"):
        txt += f"  Avg HR: {act['average_heartrate']:.0f} | Max HR: {(act.get('max_heartrate') or 0):.0f}\n"
    if act.get("icu_training_load") is not None:
        txt += f"  Training Load: {act['icu_training_load']:.0f}\n"
    if act.get("icu_intensity") is not None:
        txt += f"  Intensity: {act['icu_intensity']:.0f}%\n"
    zones = act.get("icu_hr_zone_times") or act.get("icu_hr_zones") or []
    if zones and any(z for z in zones if z) and dur:
        z_strs = []
        for i, s in enumerate(zones[:5]):
            if s:
                z_strs.append(f"{ZONE_LABELS[i]}:{(s/dur)*100:.0f}%")
        if z_strs:
            txt += f"  HR Zones: {', '.join(z_strs)}\n"
    return txt


def format_wellness_text(w):
    if not w:
        return ""
    ctl = w.get("ctl") or 0
    atl = w.get("atl") or 0
    form = ctl - atl
    return f"Fitness(CTL):{ctl:.1f}, Fatigue(ATL):{atl:.1f}, Form(TSB):{form:+.1f} [{form_label(form)}]"


def ai_analyze(data: str, focus: str):
    try:
        model = genai.GenerativeModel(GEMINI_MODEL)
        prompt = f"""Kamu pelatih olahraga profesional untuk atlet amatir (running + strength + cross-training).

Aturan output:
- Bahasa Indonesia, istilah olahraga English campuran OK (pace, easy run, tempo, threshold, Z2, deload, dll).
- Ringkas dan actionable. Struktur natural, bukan bullet list.
- Sebutkan angka spesifik kalau relevan.
- Kalau ada beberapa sesi di hari sama, pertimbangkan interaksi antar sesi.

Fokus: {focus}

Data:
{data}
"""
        resp = model.generate_content(prompt)
        return resp.text.strip()
    except Exception as e:
        return f"⚠️ AI error: {e}\n\nCek model Gemini tersedia atau ganti GEMINI_MODEL di Secrets."


# ============================================================
# AUTH
# ============================================================

def check_auth():
    if not DASHBOARD_PASSWORD:
        return True
    if st.session_state.get("authed"):
        return True
    st.title("🔒 Running Coach Dashboard")
    pw = st.text_input("Password", type="password")
    if st.button("Masuk"):
        if pw == DASHBOARD_PASSWORD:
            st.session_state.authed = True
            st.rerun()
        else:
            st.error("Password salah")
    return False


# ============================================================
# RENDER HELPERS
# ============================================================

def render_activity_card(act):
    dt = datetime.fromisoformat(act["start_date_local"].replace("Z", ""))
    t = act.get("type", "?")
    emoji = TYPE_EMOJI.get(t, "·")
    st.markdown(f"#### {emoji} {act.get('name', t)} · *{dt.strftime('%H:%M')}*")

    dist_m = act.get("distance") or 0
    dur = act.get("moving_time") or 0
    is_dist = dist_m > 100

    cols = st.columns(4)
    if is_dist:
        cols[0].metric("Jarak", f"{dist_m/1000:.2f} km")
        cols[1].metric("Pace", fmt_pace(dur, dist_m))
    else:
        cols[0].metric("Durasi", fmt_duration(dur))
        cols[1].metric("Tipe", t)
    cols[2].metric("Avg HR", f"{(act.get('average_heartrate') or 0):.0f} bpm")
    cols[3].metric("Load", f"{(act.get('icu_training_load') or 0):.0f}")

    zones = act.get("icu_hr_zone_times") or act.get("icu_hr_zones") or []
    if zones and any(z for z in zones if z):
        labels = ZONE_LABELS[:len(zones)]
        fig = go.Figure(data=[go.Pie(
            labels=labels,
            values=[z or 0 for z in zones[:5]],
            marker_colors=ZONE_COLORS[:len(zones)],
            hole=0.45,
            textinfo="label+percent",
        )])
        fig.update_layout(
            title="Distribusi HR Zones",
            height=350,
            showlegend=False,
            margin=dict(t=50, b=10, l=10, r=10),
        )
        st.plotly_chart(fig, use_container_width=True)


def render_compact_activity(act):
    dt = datetime.fromisoformat(act["start_date_local"].replace("Z", ""))
    t = act.get("type", "?")
    emoji = TYPE_EMOJI.get(t, "·")
    dist_m = act.get("distance") or 0
    dur = act.get("moving_time") or 0
    hr = act.get("average_heartrate") or 0
    load = act.get("icu_training_load") or 0
    lines = [f"**{emoji} {t}** · {dt.strftime('%H:%M')}"]
    if dist_m > 100:
        lines.append(f"📏 {dist_m/1000:.2f} km @ {fmt_pace(dur, dist_m)}")
    lines.append(f"⏱️ {fmt_duration(dur)} · ❤️ {hr:.0f} bpm · 💪 Load {load:.0f}")
    st.markdown("  \n".join(lines))


# ============================================================
# PAGE 1: HARI INI
# ============================================================

def page_home():
    st.title("🏃 Hari Ini")
    st.caption("Aktivitas hari ini (atau kemarin kalau belum ada)")

    today = date.today()
    acts = fetch_activities(today.isoformat(), today.isoformat())
    used_date = today

    if not acts:
        yesterday = today - timedelta(days=1)
        acts = fetch_activities(yesterday.isoformat(), yesterday.isoformat())
        used_date = yesterday
        if acts:
            st.info(f"ℹ️ Belum ada aktivitas hari ini, menampilkan data {used_date.isoformat()}")

    if not acts:
        st.warning("🤷 Tidak ada aktivitas hari ini atau kemarin.")
        st.caption("Kalau baru selesai lari, tunggu 5-15 menit untuk sinkronisasi Garmin → Strava → Intervals.")
        return

    # Wellness
    w_list = fetch_wellness_range(used_date.isoformat(), used_date.isoformat())
    wellness = w_list[-1] if w_list else {}

    # Top metrics
    total_dist = sum((a.get("distance") or 0) for a in acts) / 1000
    total_dur = sum((a.get("moving_time") or 0) for a in acts)
    total_load = sum((a.get("icu_training_load") or 0) for a in acts)
    ctl = wellness.get("ctl") or 0
    atl = wellness.get("atl") or 0
    form = ctl - atl

    st.subheader(f"📊 Ringkasan {used_date.strftime('%A, %d %b %Y')}")
    c = st.columns(4)
    c[0].metric("Total Jarak", f"{total_dist:.2f} km")
    c[1].metric("Total Durasi", fmt_duration(total_dur))
    c[2].metric("Total Load", f"{total_load:.0f}")
    c[3].metric("Form (TSB)", f"{form:+.1f}", help=form_label(form))

    # Activities
    st.markdown("---")
    if len(acts) > 1:
        types = [a.get("type", "?") for a in acts]
        st.subheader(f"📋 {len(acts)} aktivitas: {' + '.join(types)}")
        tabs = st.tabs([f"{TYPE_EMOJI.get(a.get('type','?'), '·')} Sesi {i+1}: {a.get('type','?')}"
                        for i, a in enumerate(acts)])
        for tab, act in zip(tabs, acts):
            with tab:
                render_activity_card(act)
    else:
        st.subheader("📋 Detail Aktivitas")
        render_activity_card(acts[0])

    # Wellness detail
    if wellness:
        st.markdown("---")
        st.subheader("📊 Status Wellness")
        cc = st.columns(3)
        cc[0].metric("Fitness (CTL)", f"{ctl:.1f}")
        cc[1].metric("Fatigue (ATL)", f"{atl:.1f}")
        cc[2].metric("Form (TSB)", f"{form:+.1f}", help=form_label(form))

    # AI
    st.markdown("---")
    st.subheader("🧠 Analisa AI")
    if st.button("Minta analisa coach", type="primary", key="home_ai"):
        with st.spinner("Coach sedang menganalisa..."):
            data = "\n".join(format_activity_text(a) for a in acts)
            if wellness:
                data += f"\n\nWellness hari ini: {format_wellness_text(wellness)}"
            if len(acts) > 1:
                focus = (f"Ada {len(acts)} sesi di hari yang sama. Evaluasi kualitas tiap sesi + "
                         "interaksi antar sesi (urutan optimal? apakah strength mempengaruhi "
                         "kualitas run?). Rekomendasi sesi besok berbasis kondisi Form.")
            else:
                focus = "Evaluasi sesi ini dengan angka spesifik. Rekomendasi sesi besok berbasis Form."
            st.session_state.home_ai = ai_analyze(data, focus)

    if "home_ai" in st.session_state:
        st.info(st.session_state.home_ai)


# ============================================================
# PAGE 2: FITNESS & FORM
# ============================================================

def page_fitness():
    st.title("📊 Fitness, Fatigue & Form")
    st.caption("Tren CTL (fitness), ATL (fatigue), dan TSB (form) dari waktu ke waktu")

    days = st.slider("Periode (hari)", 14, 365, 90, step=7)
    end = date.today()
    start = end - timedelta(days=days)

    with st.spinner("Memuat data wellness..."):
        data = fetch_wellness_range(start.isoformat(), end.isoformat())

    if not data:
        st.warning("Data wellness tidak tersedia.")
        return

    df = pd.DataFrame(data)
    df["id"] = pd.to_datetime(df["id"])
    df = df.sort_values("id")
    df["ctl"] = df.get("ctl", 0).fillna(0)
    df["atl"] = df.get("atl", 0).fillna(0)
    df["form"] = df["ctl"] - df["atl"]

    # Chart
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=df["id"], y=df["ctl"],
        name="Fitness (CTL)", line=dict(color="#2e7d32", width=3),
        fill="tozeroy", fillcolor="rgba(46,125,50,0.1)",
    ))
    fig.add_trace(go.Scatter(
        x=df["id"], y=df["atl"],
        name="Fatigue (ATL)", line=dict(color="#c62828", width=2),
    ))
    fig.add_trace(go.Scatter(
        x=df["id"], y=df["form"],
        name="Form (TSB)", line=dict(color="#1565c0", width=2, dash="dot"),
        yaxis="y2",
    ))
    fig.update_layout(
        hovermode="x unified",
        yaxis=dict(title="CTL / ATL"),
        yaxis2=dict(title="TSB (Form)", overlaying="y", side="right", zeroline=True, zerolinecolor="gray"),
        height=500,
        legend=dict(orientation="h", y=-0.15),
        margin=dict(t=20),
    )
    st.plotly_chart(fig, use_container_width=True)

    # Current stats with deltas
    latest = df.iloc[-1]
    initial = df.iloc[0]
    c = st.columns(3)
    c[0].metric(
        "Fitness saat ini", f"{latest['ctl']:.1f}",
        delta=f"{latest['ctl'] - initial['ctl']:+.1f} vs {days} hari lalu",
    )
    c[1].metric("Fatigue saat ini", f"{latest['atl']:.1f}")
    c[2].metric(
        "Form saat ini", f"{latest['form']:+.1f}",
        help=form_label(latest['form']),
    )

    # AI
    st.markdown("---")
    if st.button("🧠 Analisa tren", key="fit_ai"):
        with st.spinner("..."):
            summary_df = df[["id", "ctl", "atl", "form"]].tail(30)
            summary_df["id"] = summary_df["id"].dt.strftime("%Y-%m-%d")
            data_str = summary_df.to_string(index=False)
            analysis = ai_analyze(
                data_str,
                f"Analisa tren CTL/ATL/TSB dalam {days} hari terakhir (data 30 hari terbaru ditampilkan). "
                "Apakah fitness naik/stagnan/turun? Ada tanda overtraining (ATL jauh > CTL lama) atau "
                "undertraining (CTL turun)? Rekomendasi adjustment volume/intensitas.",
            )
            st.info(analysis)


# ============================================================
# PAGE 3: PERBANDINGAN
# ============================================================

def page_compare():
    st.title("🔄 Perbandingan 2 Tanggal")
    st.caption("Pilih dua tanggal untuk melihat perbandingan side-by-side")

    c1, c2 = st.columns(2)
    with c1:
        d1 = st.date_input("📅 Tanggal A (lebih baru)", value=date.today())
    with c2:
        d2 = st.date_input("📅 Tanggal B (pembanding)", value=date.today() - timedelta(days=7))

    if not st.button("Bandingkan", type="primary"):
        return

    a1 = fetch_activities(d1.isoformat(), d1.isoformat())
    a2 = fetch_activities(d2.isoformat(), d2.isoformat())
    w1_list = fetch_wellness_range(d1.isoformat(), d1.isoformat())
    w2_list = fetch_wellness_range(d2.isoformat(), d2.isoformat())
    w1 = w1_list[-1] if w1_list else {}
    w2 = w2_list[-1] if w2_list else {}

    if not a1:
        st.warning(f"⚠️ Tidak ada aktivitas di {d1}")
        return
    if not a2:
        st.warning(f"⚠️ Tidak ada aktivitas di {d2}")
        return

    def totals(acts):
        return {
            "n": len(acts),
            "dist": sum((a.get("distance") or 0) for a in acts) / 1000,
            "dur": sum((a.get("moving_time") or 0) for a in acts),
            "load": sum((a.get("icu_training_load") or 0) for a in acts),
            "avg_hr": (sum(a.get("average_heartrate") or 0 for a in acts) /
                       max(1, sum(1 for a in acts if a.get("average_heartrate")))),
        }
    t1, t2 = totals(a1), totals(a2)

    # Delta metrics
    st.subheader("📊 Ringkasan Total")
    cc = st.columns(4)
    cc[0].metric("Jarak", f"{t1['dist']:.2f} km", delta=f"{t1['dist'] - t2['dist']:+.2f} km")
    cc[1].metric("Durasi", fmt_duration(t1['dur']),
                 delta=f"{(t1['dur'] - t2['dur'])/60:+.0f} min")
    cc[2].metric("Total Load", f"{t1['load']:.0f}",
                 delta=f"{t1['load'] - t2['load']:+.0f}")
    cc[3].metric("Jumlah sesi", t1['n'], delta=t1['n'] - t2['n'])

    # Side by side
    st.markdown("---")
    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown(f"### 📅 {d1} ({len(a1)} aktivitas)")
        for act in a1:
            render_compact_activity(act)
            st.markdown("")
        if w1:
            st.caption(f"📊 {format_wellness_text(w1)}")
    with col_b:
        st.markdown(f"### 📅 {d2} ({len(a2)} aktivitas)")
        for act in a2:
            render_compact_activity(act)
            st.markdown("")
        if w2:
            st.caption(f"📊 {format_wellness_text(w2)}")

    # AI
    st.markdown("---")
    st.subheader("🧠 Analisa Perbandingan")
    with st.spinner("..."):
        data = (f"=== HARI A = {d1} ({len(a1)} sesi) ===\n"
                + "\n".join(format_activity_text(a) for a in a1)
                + f"\nWellness: {format_wellness_text(w1)}\n\n"
                + f"=== HARI B = {d2} ({len(a2)} sesi) ===\n"
                + "\n".join(format_activity_text(a) for a in a2)
                + f"\nWellness: {format_wellness_text(w2)}")
        analysis = ai_analyze(
            data,
            "Bandingkan HARI A vs HARI B. Kalau multi-sesi, bandingkan total + sesi setara tipenya. "
            "Fokus: delta pace, HR pada intensitas setara, training load, kondisi Form. "
            "Akhiri dengan 1-2 insight actionable.",
        )
        st.info(analysis)


# ============================================================
# PAGE 4: REKAP MINGGUAN
# ============================================================

def page_weekly():
    st.title("📅 Rekap Mingguan")

    days = st.slider("Periode (hari)", 7, 28, 7, step=7)
    end = date.today()
    start = end - timedelta(days=days - 1)

    acts = fetch_activities(start.isoformat(), end.isoformat())
    if not acts:
        st.warning(f"Tidak ada aktivitas dalam {days} hari terakhir.")
        return

    rows = []
    for a in acts:
        dt = datetime.fromisoformat(a["start_date_local"].replace("Z", ""))
        rows.append({
            "tanggal": dt.date(),
            "waktu": dt.strftime("%H:%M"),
            "jenis": f"{TYPE_EMOJI.get(a.get('type','?'), '·')} {a.get('type','?')}",
            "jenis_raw": a.get("type", "?"),
            "jarak_km": round((a.get("distance") or 0) / 1000, 2),
            "durasi_min": round((a.get("moving_time") or 0) / 60, 1),
            "pace": fmt_pace(a.get("moving_time"), a.get("distance")),
            "avg_hr": a.get("average_heartrate") or 0,
            "load": a.get("icu_training_load") or 0,
        })
    df = pd.DataFrame(rows)

    # Top metrics
    c = st.columns(4)
    c[0].metric("Jumlah sesi", len(df))
    c[1].metric("Total jarak", f"{df['jarak_km'].sum():.1f} km")
    c[2].metric("Total durasi", f"{df['durasi_min'].sum():.0f} min")
    c[3].metric("Total Load", f"{df['load'].sum():.0f}")

    # Bar chart: load per day
    st.markdown("---")
    st.subheader("💪 Training Load per Hari")
    daily = df.groupby("tanggal")["load"].sum().reset_index()
    all_days = pd.DataFrame({"tanggal": pd.date_range(start, end).date})
    daily_full = all_days.merge(daily, on="tanggal", how="left").fillna(0)
    fig = px.bar(
        daily_full, x="tanggal", y="load",
        color="load", color_continuous_scale="Blues",
        labels={"load": "Training Load", "tanggal": ""},
    )
    fig.update_layout(showlegend=False, height=300, coloraxis_showscale=False)
    st.plotly_chart(fig, use_container_width=True)

    # Two column charts
    cc1, cc2 = st.columns(2)
    with cc1:
        st.subheader("🎯 Distribusi Jenis")
        type_count = df["jenis_raw"].value_counts()
        fig = px.pie(values=type_count.values, names=type_count.index, hole=0.4)
        fig.update_layout(height=300, showlegend=True, margin=dict(t=10, b=10))
        st.plotly_chart(fig, use_container_width=True)
    with cc2:
        st.subheader("📏 Jarak per Hari")
        daily_dist = df.groupby("tanggal")["jarak_km"].sum().reset_index()
        daily_dist_full = all_days.merge(daily_dist, on="tanggal", how="left").fillna(0)
        fig = px.line(
            daily_dist_full, x="tanggal", y="jarak_km",
            markers=True, labels={"jarak_km": "km", "tanggal": ""},
        )
        fig.update_traces(line=dict(color="#2e7d32", width=3), marker=dict(size=8))
        fig.update_layout(height=300)
        st.plotly_chart(fig, use_container_width=True)

    # Table
    st.subheader("📋 Detail Sesi")
    st.dataframe(
        df[["tanggal", "waktu", "jenis", "jarak_km", "durasi_min", "pace", "avg_hr", "load"]],
        use_container_width=True, hide_index=True,
    )

    # AI
    st.markdown("---")
    if st.button("🧠 Analisa minggu & rencana minggu depan", type="primary", key="week_ai"):
        with st.spinner("..."):
            wellness_latest = fetch_wellness_range(end.isoformat(), end.isoformat())
            w_str = format_wellness_text(wellness_latest[-1]) if wellness_latest else ""
            data = df.to_string(index=False)
            if w_str:
                data += f"\n\nWellness saat ini: {w_str}"
            analysis = ai_analyze(
                data,
                f"Evaluasi {days} hari terakhir secara holistik: distribusi volume vs intensitas, "
                "balance kardio dan strength (kalau ada), konsistensi per hari, tren load. "
                "Evaluasi kondisi Fitness/Fatigue/Form saat ini. "
                "Rekomendasi minggu depan: berapa sesi, jenis apa, volume target, "
                "apakah perlu deload week. Kasih contoh plan per hari kalau memungkinkan.",
            )
            st.info(analysis)


# ============================================================
# PAGE 5: AI COACH (rekomendasi berbasis histori)
# ============================================================

def page_coach():
    st.title("🧠 AI Coach")
    st.caption("Rekomendasi training plan personal berbasis histori latihan Anda")

    c1, c2 = st.columns(2)
    with c1:
        weeks = st.selectbox(
            "Analisa histori berapa minggu ke belakang?",
            [2, 4, 8, 12], index=1,
        )
    with c2:
        horizon = st.selectbox(
            "Rencanakan untuk berapa minggu ke depan?",
            [1, 2, 4], index=1,
        )

    goal = st.text_input(
        "🎯 Target / goal (opsional)",
        placeholder="Contoh: half marathon sub 2:00, race 15 Juli",
    )
    constraint = st.text_area(
        "⚙️ Batasan / preferensi (opsional)",
        placeholder="Contoh: bisa latihan Sen-Jum malam, Sabtu pagi long run, Minggu libur. "
                    "Tidak bisa ke gym, strength di rumah saja.",
        height=100,
    )

    if not st.button("Generate Training Plan", type="primary"):
        return

    with st.spinner(f"Menganalisa {weeks} minggu histori..."):
        end = date.today()
        start = end - timedelta(weeks=weeks)
        acts = fetch_activities(start.isoformat(), end.isoformat())
        wellness = fetch_wellness_range(start.isoformat(), end.isoformat())

        if not acts:
            st.warning(f"Tidak ada data latihan dalam {weeks} minggu terakhir.")
            return

        # Build summary
        rows = []
        for a in acts:
            dt = datetime.fromisoformat(a["start_date_local"].replace("Z", ""))
            rows.append({
                "date": dt.date().isoformat(),
                "type": a.get("type", "?"),
                "dist_km": round((a.get("distance") or 0) / 1000, 2),
                "dur_min": round((a.get("moving_time") or 0) / 60, 1),
                "pace": fmt_pace(a.get("moving_time"), a.get("distance")),
                "avg_hr": a.get("average_heartrate"),
                "load": a.get("icu_training_load"),
            })
        df = pd.DataFrame(rows)

        df_w = pd.DataFrame(wellness) if wellness else pd.DataFrame()
        if not df_w.empty:
            df_w = df_w[["id", "ctl", "atl"]].copy()
            df_w["form"] = df_w["ctl"].fillna(0) - df_w["atl"].fillna(0)

        total_weeks = max(1, weeks)
        summary = f"""=== HISTORI {weeks} MINGGU TERAKHIR ===

RINGKASAN VOLUME:
- Total sesi: {len(acts)} ({len(acts)/total_weeks:.1f} sesi/minggu rata-rata)
- Total jarak: {df['dist_km'].sum():.1f} km ({df['dist_km'].sum()/total_weeks:.1f} km/minggu)
- Total durasi: {df['dur_min'].sum():.0f} menit ({df['dur_min'].sum()/total_weeks:.0f} min/minggu)
- Total Load: {df['load'].fillna(0).sum():.0f} ({df['load'].fillna(0).sum()/total_weeks:.0f}/minggu)

BREAKDOWN JENIS AKTIVITAS:
{df['type'].value_counts().to_string()}

20 SESI TERBARU:
{df.sort_values('date', ascending=False).head(20).to_string(index=False)}

TREND FITNESS (30 hari terakhir):
{df_w.tail(30).to_string(index=False) if not df_w.empty else '(data tidak tersedia)'}
"""

        focus = f"""Buat training plan detail untuk {horizon} minggu ke depan berbasis histori di atas.

INPUT USER:
- Target/goal: {goal or '(general fitness / maintain current level)'}
- Batasan: {constraint or '(fleksibel)'}

FORMAT OUTPUT (wajib lengkap):

**1. Kondisi Sekarang**
2-3 kalimat evaluasi: seberapa fit? Pola latihan? Fatigue? Kelemahan?

**2. Strategi {horizon} Minggu**
2-3 kalimat: fase apa? (base, build, peak, deload). Fokus utama.

**3. Plan Konkret per Hari**
Untuk tiap minggu (Minggu 1, Minggu 2, dst), tulis plan hari-per-hari:
Format contoh:
  Senin: Easy run 45min di Z2 (pace ~6:00/km)
  Selasa: Strength 45min (lower body fokus)
  Rabu: Interval 6x400m @ pace 5K, RI 90s
  Kamis: Rest atau cross-training
  Jumat: Easy run 30min
  Sabtu: Long run 90min Z2
  Minggu: Rest

Sebutkan volume spesifik, pace target (kalau memungkinkan berbasis histori), dan jenis sesi.

**4. Tips & Kewaspadaan**
3-4 poin: apa yang harus diperhatikan (recovery, tanda overtraining, nutrisi, dll)

Pakai bahasa Indonesia + istilah lari English campuran. Tulis seperti coach berpengalaman yang sudah mengenal athlete-nya dari data.
"""

        plan = ai_analyze(summary, focus)

    st.markdown("---")
    st.markdown(plan)

    # Also show quick stats
    with st.expander("📊 Data histori yang dipakai AI"):
        st.markdown(f"**{len(acts)} aktivitas** dari {start} s/d {end}")
        type_count = df["type"].value_counts()
        st.bar_chart(type_count)
        st.dataframe(df.sort_values("date", ascending=False), use_container_width=True)


# ============================================================
# MAIN
# ============================================================

def main():
    if not check_auth():
        return

    st.sidebar.title("🏃 Running Coach")
    st.sidebar.caption("Data: Intervals.icu · AI: Gemini")

    page = st.sidebar.radio(
        "Navigasi",
        [
            "🏠 Hari Ini",
            "📊 Fitness & Form",
            "🔄 Perbandingan",
            "📅 Rekap Mingguan",
            "🧠 AI Coach",
        ],
    )

    st.sidebar.markdown("---")
    if st.sidebar.button("🔄 Refresh data"):
        st.cache_data.clear()
        st.rerun()
    st.sidebar.caption("Cache data 5 menit. Klik refresh kalau baru selesai lari.")

    if "Hari Ini" in page:
        page_home()
    elif "Fitness" in page:
        page_fitness()
    elif "Perbandingan" in page:
        page_compare()
    elif "Rekap" in page:
        page_weekly()
    elif "Coach" in page:
        page_coach()


if __name__ == "__main__":
    main()

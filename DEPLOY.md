# Cara Deploy Dashboard ke Streamlit Community Cloud

Tutorial lengkap dari nol sampai dashboard Anda online di URL pribadi. Total waktu: ~30 menit.

---

## Pra-syarat

Anda sudah punya (dari setup bot sebelumnya):
- ✅ Intervals.icu API Key
- ✅ Intervals.icu Athlete ID
- ✅ Gemini API Key

Yang perlu dibuat:
- GitHub account (saya pandu di bawah)
- Streamlit Cloud account (gratis, login via GitHub)

File yang Anda butuhkan (sudah saya siapkan):
- `app.py` — kode dashboard
- `requirements.txt` — library yang dipakai
- `secrets.toml.example` — template kredensial
- `.gitignore` — supaya kredensial tidak bocor

---

## Langkah 1: Buat akun GitHub

1. Buka https://github.com/signup
2. Masukkan email Anda, password, pilih username (contoh: `bstreg`)
3. Klik "Create account"
4. Cek email untuk kode verifikasi, masukkan
5. Skip pertanyaan awal (pilih Free plan, skip customization)

Selesai. Anda sekarang punya akun GitHub.

---

## Langkah 2: Buat Repository baru

Repository = folder project di GitHub.

1. Di halaman utama GitHub setelah login, klik tombol hijau **"New"** atau ikon **"+"** di kanan atas → **"New repository"**
2. Isi:
   - **Repository name**: `running-coach` (atau nama lain, bebas)
   - **Description**: (opsional) "Personal running dashboard"
   - Pilih **Public** (Streamlit Community Cloud free hanya untuk public repo — aman karena kredensial tidak diupload)
   - Centang **"Add a README file"**
   - **"Add .gitignore"**: pilih template `Python`
3. Klik **"Create repository"**

Anda sekarang di halaman repo kosong.

---

## Langkah 3: Upload file dashboard

1. Di halaman repo yang baru dibuat, klik link **"uploading an existing file"** (ada di tengah halaman) atau tombol **"Add file" → "Upload files"**
2. Drag & drop 4 file dari folder dashboard saya:
   - `app.py`
   - `requirements.txt`
   - `secrets.toml.example`
   - `.gitignore`
3. Di bagian "Commit changes" di bawah, biarkan default
4. Klik **"Commit changes"**

> ⚠️ **PENTING**: jangan upload file `secrets.toml` (tanpa `.example`). Kalau Anda punya file itu dengan kredensial terisi, JANGAN upload. File `.gitignore` yang saya sertakan akan otomatis mencegah ini, tapi tetap hati-hati.

Tunggu beberapa detik. File-file akan muncul di halaman repo.

---

## Langkah 4: Deploy ke Streamlit Community Cloud

1. Buka https://streamlit.io/cloud
2. Klik **"Sign up"** → pilih **"Continue with GitHub"**
3. Authorize Streamlit untuk akses GitHub Anda
4. Setelah masuk, klik tombol **"Create app"** atau **"New app"**
5. Di form:
   - **Repository**: pilih `username/running-coach` (repo yang baru Anda buat)
   - **Branch**: `main`
   - **Main file path**: `app.py`
   - **App URL**: bagian custom — ketik nama yang **sulit ditebak** sesuai pilihan "URL rahasia", misalnya `runcoach-bstreg-x7k9`. URL final akan jadi `https://runcoach-bstreg-x7k9.streamlit.app`
6. Klik **"Advanced settings"** di kanan bawah
7. Di **Secrets**, paste isi berikut (GANTI dengan nilai asli Anda):

```toml
INTERVALS_API_KEY = "paste_intervals_api_key_anda"
INTERVALS_ATHLETE_ID = "i12345"
GEMINI_API_KEY = "AIza_gemini_key_anda"
GEMINI_MODEL = "gemini-2.0-flash"
DASHBOARD_PASSWORD = ""
```

> Kalau mau ekstra protection, isi `DASHBOARD_PASSWORD = "passwordanda"` — dashboard akan minta password sebelum bisa diakses.

8. Klik **"Save"** di secrets
9. Klik **"Deploy"**

Streamlit akan install dependencies dan start aplikasi. Tunggu 2-5 menit. Kalau sukses, Anda masuk ke dashboard Anda.

---

## Langkah 5: Bookmark di HP

1. Buka URL dashboard di browser HP (Safari/Chrome)
2. Bookmark atau "Add to Home Screen" — iOS: share button → Add to Home Screen, Android: menu titik tiga → Add to Home screen
3. Sekarang icon dashboard ada di homescreen seperti app

Selesai. Dashboard hidup 24/7, bisa diakses dari mana saja.

---

## Troubleshooting

### "ModuleNotFoundError" saat deploy
`requirements.txt` belum ter-upload atau isinya salah. Cek ada di repo, dan isinya sesuai.

### "Secrets belum lengkap"
Anda lupa isi secrets di Streamlit Cloud. Di dashboard app → Settings (titik tiga kanan atas) → Secrets → paste ulang.

### "AI error: model not found"
Model Gemini yang di-default (`gemini-2.0-flash`) tidak tersedia di region Anda atau sudah diganti. Ganti `GEMINI_MODEL` di secrets ke `gemini-2.5-flash` atau model lain. Update secrets di Streamlit Cloud, app akan auto-restart.

### Dashboard terlalu lambat
Streamlit Community Cloud free tier kadang lambat loading pertama. Setelah "bangun", responsif. Normal.

### Mau update kode
Edit file langsung di GitHub (klik file → pensil ikon), commit. Streamlit auto-redeploy dalam 1-2 menit.

---

## Bonus: Akses cepat dari HP

Setelah "Add to Home Screen", icon dashboard akan ada seperti app native. Buka dari homescreen:
- Loading pertama ~10 detik (Streamlit "bangun" dari sleep)
- Setelah itu responsif
- Tinggal klik halaman yang mau dilihat

Cache otomatis refresh tiap 5 menit. Kalau baru selesai lari dan mau lihat data terbaru, klik tombol **"🔄 Refresh data"** di sidebar.

---

## Catatan Privasi

- Repo public artinya **kode** Anda bisa dilihat siapapun — tapi TIDAK berisi kredensial Anda (karena kita pakai Streamlit Secrets terpisah)
- URL dashboard Anda bisa diakses siapapun yang tahu URL-nya — makanya saya sarankan URL yang sulit ditebak, atau pakai `DASHBOARD_PASSWORD`
- API keys Anda **tidak pernah** tersimpan di GitHub — hanya di Streamlit Cloud Secrets (terenkripsi)

Kalau nanti mau lebih private: upgrade ke Streamlit for Teams ($20/bln) untuk private repo support, atau pindah ke Vercel/Render yang support private repo di free tier.

# AirDrum (Python) — latihan drum udara dengan dua stik, MQTT, dan loop adaptif

Dua perangkat (stik kiri dan kanan) membaca accelerometer dan gyroscope, mendeteksi pukulan, mengenali drum
(snare / hi-hat / tom), lalu mengirim **hasil olahan** lewat MQTT (HiveMQ publik, TLS port 8883) ke dashboard.
Dashboard menilai ketepatan terhadap metronom, mengirim `feedback`, dan menaikkan/menurunkan BPM lewat `control`.
Semua kode Python, tanpa JavaScript/HTML.

```
edge.py                  satu stik (jalankan satu proses per stik)
dashboard.py             dashboard Tkinter di laptop (kontrol + status + grafik)
shared/processing.py     deteksi pukulan, klasifikasi (aturan + k-NN), timing, penilaian, loop adaptif
shared/edge_core.py      sampel sensor -> payload pukulan (tanpa jaringan, bisa diuji)
shared/sources.py        sumber sensor: Termux (Android), Pythonista (iPhone), Simulator
shared/trainer.py        logika dashboard: skor, akurasi per bar, adaptasi BPM
shared/audio.py          suara drum + metronom (disintesis jadi WAV) dan pemutar lintas platform
shared/config.py         .env dan klien MQTT
tests/                   unit test, uji integrasi, uji audio (24 test)
```

## 0. Susunan folder
Semua file harus berada langsung di dalam satu folder proyek (misalnya `Revisi Airdrum`), bukan di folder bersarang:
```
Revisi Airdrum/
├── edge.py
├── dashboard.py
├── README.md
├── requirements.txt
├── .env.example        (salin jadi .env, lihat bagian 1)
├── .gitignore
├── shared/
│   ├── __init__.py  audio.py  config.py  edge_core.py  processing.py  sources.py  trainer.py
└── tests/
    ├── __init__.py  test_audio.py  test_pipeline.py  test_processing.py
```
Semua perintah dijalankan dari dalam folder itu: `cd "Revisi Airdrum"` . Cek dengan `dir` (Windows) atau `ls -a`:
`edge.py`, `dashboard.py`, `shared`, dan `tests` harus terlihat sejajar. Kalau yang terlihat hanya satu folder lagi (mis. `airdrum_py`), pindahkan isinya satu tingkat ke atas.

## Suara
- **Drum** disintesis sendiri (snare, hi-hat, tom, tiga tingkat kekuatan sesuai velocity) dan **metronom** (ketukan 1 lebih tinggi). File WAV dibuat otomatis di folder sementara, tidak perlu mengunduh apa pun.
- Edge membunyikan drum langsung saat pukulan terdeteksi (tanpa menunggu jaringan). Bawaan: hidup di HP (Termux/Pythonista), mati di simulator. Paksa dengan `--sound on` atau `--sound off`.
- Dashboard membunyikan drum dari setiap pukulan yang masuk lewat speaker laptop (kotak centang "Suara drum di laptop").
- Pemutar: Windows (winsound), macOS (afplay), Linux (paplay/aplay), Termux (`play-audio`, cadangan `termux-media-player`), iPhone (Pythonista `sound`). Hanya Windows/macOS/Linux yang cocok dengan rancangan; Termux dan Pythonista belum kuuji.
- Kalau demo simulator dan dashboard di laptop yang sama, jangan nyalakan `--sound on` di kedua edge sekaligus dengan dashboard, supaya suara tidak dobel.

## 1. Persiapan (laptop)
Butuh Python 3.10+.
```
pip install -r requirements.txt
cp .env.example .env        # Windows: copy .env.example .env
```
Buka `.env`, ganti `PROJECT_ID` dengan nama unik kelompokmu (huruf, angka, `-`, `_`). Semua perangkat harus memakai PROJECT_ID yang sama.
Tkinter sudah ikut Python di Windows dan macOS. Linux: `sudo apt install python3-tk`.

## 2. Uji otomatis (tanpa HP, tanpa internet)
```
python -m unittest -v
```
Harus muncul `Ran 24 tests ... OK`. Ini menguji 14 fungsi pemrosesan, 5 skenario terpadu (simulator -> edge -> dashboard,
termasuk BPM naik saat akurasi bagus dan turun saat buruk), dan 5 uji audio (file WAV valid, level velocity, pemutar tiruan).

## 3. Demo penuh tanpa HP (3 terminal di laptop, perlu internet)
```
# terminal 1
python dashboard.py
# terminal 2
python edge.py --role left --source simulator
# terminal 3
python edge.py --role right --source simulator
```
Di dashboard: klik **Sambung**. Tunggu status kedua stik `online`. Pilih Mode **train**, BPM 90, klik **Terapkan** lalu **Mulai**.
Yang harus terlihat: terminal edge mencetak `CONTROL: train 90 BPM`, ketukan `tak 1..4`, pukulan bergantian kiri/kanan dengan Δ kecil,
dan baris `FEEDBACK`. Setelah beberapa bar akurasi ≥ 80%, dashboard menaikkan BPM sendiri (`Bar: 100% ... → 95`).

## 4. Demo dengan HP
**Android (Termux)** — jalur yang sama dengan contoh dosen:
1. Pasang F-Droid → Termux → Termux:API (di kedua HP). Buka Termux.
2. `pkg update ; pkg install python git termux-api ; pip install paho-mqtt`
3. `git clone https://github.com/rizqiakbar-rizbar26/AIRDRUM-IOT ; cd AIRDRUM-IOT ; cp .env.example .env ; nano .env`
4. Cek sensor: `termux-sensor -s accelerometer,gyroscope -n 1` (harus keluar angka; kalau kosong, izinkan Termux:API di pengaturan Android).
5. HP kiri: `python edge.py --role left`  ·  HP kanan: `python edge.py --role right`  (sumber `termux` terpilih otomatis).

**iPhone (Pythonista)** — belum kuuji. Modul `motion` Pythonista tidak punya rotationRate mentah, jadi kecepatan sudut
diturunkan dari selisih attitude (perkiraan). Pasang `paho-mqtt` lewat StaSh (`pip install paho-mqtt`), salin folder proyek,
jalankan `edge.py --role left`. Kalau gagal, pakai `--source simulator` untuk salah satu stik atau tanyakan dosen soal perangkat Android.
Bisa juga campur: satu stik HP asli, satu stik simulator.

## 5. Kalibrasi dan tuning
- **Ambang pukulan:** lihat nilai saat diam (~0) dan saat memukul pelan/keras, lalu atur `HIT_ACC` di `.env` atau `--hit-acc 10`.
  Catat di tabel pengujian.
- **k-NN (opsional):** `python edge.py --role left --calibrate` (ayun 5x per drum) → `python edge.py --role left --clf knn`.
- Satuan: percepatan linear m/s² (accelerometer dikurangi gravitasi), rotasi derajat/detik.

## 6. Memeriksa pesan MQTT
MQTTX Web atau `mosquitto_sub -h broker.hivemq.com -p 8883 --capath /etc/ssl/certs -t "airdrum/airdrum_iot/#" -v` (ganti PROJECT_ID).

| Topic (awalan `airdrum/<PROJECT_ID>/`) | Arah | QoS | Isi |
|---|---|---|---|
| `edge/<left|right>/hit` | edge → cloud | 0 | drum, velocity, peak_acc, delta_ms, beat_index, bpm_est |
| `edge/<left|right>/status` | edge → cloud | 1, retained, LWT | online/offline |
| `control` | dashboard → edge | 1, retained | mode, running, bpm, pattern, tolerance_ms, seq |
| `feedback/<left|right>` | dashboard → edge | 1 | result, delta_ms, score, tip |
| `rtt/ping`, `rtt/pong/<peran>` | dua arah | 0 | pengukuran RTT tiap 5 detik |



## 7. Masalah umum
- `ModuleNotFoundError: paho` → `pip install -r requirements.txt`.
- `ModuleNotFoundError: tkinter` → lihat bagian 1. Dashboard hanya untuk laptop.
- Tidak ada pesan masuk → PROJECT_ID berbeda antar perangkat, atau port 8883 diblokir jaringan (coba hotspot).
- Banyak pukulan palsu → naikkan `HIT_ACC`. Pukulan tidak terdeteksi → turunkan.
- Status stik `belum ada` di dashboard → klik Sambung dulu, baru jalankan edge, atau jalankan ulang edge (status retained).

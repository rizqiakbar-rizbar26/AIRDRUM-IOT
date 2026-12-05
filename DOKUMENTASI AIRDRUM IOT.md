# Dokumentasi AirDrum (Versi Python)

## 1. Judul dan Identitas Proyek

**AirDrum** adalah sistem latihan drum udara berbasis IoT. Dua perangkat edge berperan sebagai stik kiri dan stik kanan. Masing-masing membaca accelerometer dan gyroscope, mendeteksi pukulan, mengenali jenis drum (snare, hi-hat, tom), lalu mengirim hasil olahan melalui MQTT ke dashboard. Dashboard menilai ketepatan pukulan terhadap metronom, mengirim umpan balik ke stik, dan menaikkan atau menurunkan tempo (BPM) secara otomatis sesuai kemampuan pemain. Seluruh sistem ditulis dengan Python.

| Keterangan | Isi |
|---|---|
| Mata kuliah | Internet of Things |
| Tugas | Praktek Multicommunication 2 Arah dan Multisensor |
| Kelompok | 12 |
| Anggota | Aryo Bimo Bagaskoro (24060125140191), Mohammad Rizqi Akbar (24060125140201), Muhammad Robith Hammada (24060125140142) |
| Repository | https://github.com/rizqiakbar-rizbar26/AIRDRUM-IOT |
| Bahasa | Python 3.10 atau lebih baru |

**Masalah.** Drum akustik mahal, memakan ruang, dan berisik, sehingga pemula sulit berlatih ritme dan koordinasi dua tangan. Latihan sendirian juga tidak memberi umpan balik apakah ketukan sudah tepat.

**Ide.** Perangkat bergerak dijadikan stik drum pintar. Setiap ayunan dideteksi, dikenali jenis drumnya, dinilai terhadap metronom, dan tempo latihan menyesuaikan kemampuan pemain.

**Pemenuhan ketentuan tugas.**

| Ketentuan | Implementasi AirDrum |
|---|---|
| Minimal 2 edge device | Dua proses `edge.py`: stik kiri (`--role left`) dan stik kanan (`--role right`) |
| Minimal 2 sensor | Accelerometer dan gyroscope pada setiap edge |
| Minimal 2 jenis data processing | Deteksi pukulan, klasifikasi drum, dan perhitungan timing ketukan (ditambah penilaian dan loop adaptif di dashboard) |
| Algoritma AI atau algoritma lain | Peak detection, klasifikasi rule-based per sumbu rotasi, k-NN (k=3), dan loop adaptif BPM |
| Minimal 1 protokol ke cloud | MQTT over TLS ke broker publik HiveMQ (`broker.hivemq.com`, port 8883) |
| Dashboard (opsional) | `dashboard.py` (Tkinter) di laptop |

---

## 2. Arsitektur Sistem dan Komponen Python

### 2.1 Alur data

```
 edge.py (stik kiri)  ──┐                                   ┌──  dashboard.py (Tkinter, laptop)
 edge.py (stik kanan) ──┼── publish: hit, status ──▶ MQTT ──┤    menilai pukulan, skor,
                        │                          broker   │    akurasi per bar, adaptasi BPM
                        ◀── subscribe: control, feedback ───┘    suara drum, grafik delta
                        ◀──────── rtt/ping  /  rtt/pong ───────▶  pengukuran RTT
```

Komunikasi berjalan dua arah. Edge mengirim `hit` dan `status`, dan menerima `control` (mode, BPM, pola tangan, toleransi) serta `feedback`. Penerimaan `control` benar-benar mengubah perilaku edge: ketukan ke-0 metronom diatur ulang dan delta ketukan dihitung terhadap BPM yang baru. Suara drum dibunyikan langsung di edge agar tidak menunggu jaringan, sedangkan penilaian dilakukan di dashboard.

### 2.2 Struktur file

| File atau folder | Fungsi |
|---|---|
| `edge.py` | Program stik (satu proses per stik): membaca sensor, mendeteksi dan mengklasifikasi pukulan, mengirim dan menerima pesan MQTT, metronom, kalibrasi k-NN |
| `dashboard.py` | Dashboard Tkinter: koneksi, kontrol latihan, status dua stik, skor, grafik delta, suara drum, pengukuran RTT |
| `shared/processing.py` | Deteksi puncak, fitur rotasi, klasifikasi rule-based dan k-NN, delta ketukan, estimasi BPM, penilaian, akurasi bar, adaptasi BPM |
| `shared/edge_core.py` | Logika edge tanpa jaringan: sampel sensor menjadi payload pukulan, penerapan `control` |
| `shared/sources.py` | Sumber sensor: `TermuxSource` (Android), `PythonistaSource` (iPhone), `Simulator` |
| `shared/trainer.py` | Logika dashboard: skor, akurasi per bar, loop adaptif BPM |
| `shared/audio.py` | Sintesis suara drum dan metronom (file WAV) serta pemutar lintas platform |
| `shared/config.py` | Pembacaan `.env` dan pembuatan klien MQTT |
| `tests/` | 24 pengujian otomatis (`unittest`): `test_processing.py`, `test_pipeline.py`, `test_audio.py` |
| `.env.example` | Contoh konfigurasi; disalin menjadi `.env` (tidak diunggah ke GitHub) |
| `requirements.txt` | Dependensi: `paho-mqtt` |
| `README.md`, `DOKUMENTASI.md` | Panduan penggunaan dan dokumentasi pengujian |

### 2.3 Topik MQTT

Awalan semua topik: `airdrum/<PROJECT_ID>/`. `PROJECT_ID` adalah nama unik kelompok sehingga topik tidak bercampur dengan pengguna broker publik lain.

| Topik | Arah | QoS | Isi |
|---|---|---|---|
| `edge/<left\|right>/hit` | edge → cloud | 0 | `drum`, `velocity`, `peak_acc`, `delta_ms`, `beat_index`, `bpm_est`, `sequence`, `sent_at_ms` |
| `edge/<left\|right>/status` | edge → cloud | 1, retained, Last Will | `online` atau `offline` |
| `control` | dashboard → edge | 1, retained | `mode`, `running`, `bpm`, `pattern`, `tolerance_ms`, `seq` |
| `feedback/<left\|right>` | dashboard → edge | 1 | `result`, `delta_ms`, `score`, `tip` |
| `rtt/ping` | dashboard → edge | 0 | `id`, `t` (dikirim tiap 5 detik) |
| `rtt/pong/<left\|right>` | edge → dashboard | 0 | `ping_id`, `t_ping`, `device_id` |

Pesan `hit` memakai QoS 0 agar tidak menumpuk saat jaringan lambat, sedangkan pesan yang tidak boleh hilang (`control`, `status`, `feedback`) memakai QoS 1. Hanya hasil olahan yang dikirim, bukan data mentah sensor.

### 2.4 Pemrosesan data dan algoritma

**A. Deteksi pukulan.** Percepatan linear dihitung dari accelerometer (besar vektor dikurangi gravitasi 9,81 m/s²). Pukulan terdeteksi pada puncak lokal dengan nilai di atas atau sama dengan ambang `HIT_ACC` (m/s²), dengan jeda minimal (cooldown) 150 ms agar satu ayunan tidak terhitung dua kali. Kekuatan pukulan dipetakan secara linear dari rentang `HIT_ACC`–40 m/s² menjadi velocity 1–127, lalu dikelompokkan menjadi tiga tingkat suara (lemah, sedang, keras).

**B. Klasifikasi drum.** Fitur diambil dari jendela 200 ms data rotasi sebelum puncak: `[peak_acc, rata-rata |alpha|, rata-rata |beta|, rata-rata |gamma|]`.
- *Rule-based:* sumbu beta dominan menghasilkan snare, gamma dominan menghasilkan hi-hat, alpha dominan menghasilkan tom.
- *k-NN (k=3):* jarak Euclid dengan fitur distandarkan. Data latih dikumpulkan lewat kalibrasi 5 ayunan per kelas (`python edge.py --role left --calibrate`), lalu dipakai dengan `--clf knn`.

**C. Timing ketukan.** `delta_ms` adalah selisih waktu pukulan terhadap ketukan metronom terdekat (negatif berarti terlalu cepat, positif berarti terlambat). `bpm_est` adalah estimasi tempo dari median jarak antar 4 pukulan terakhir satu stik.

**Penilaian (dashboard).** Hasil pukulan: `TEPAT`, `TERLALU CEPAT`, `TERLAMBAT`, atau `TANGAN SALAH` (dibandingkan dengan pola tangan, misalnya `RLRL`). Skor pukulan tepat = 100 × (1 − |Δ| / toleransi).

**Loop adaptif BPM.** Akurasi bar adalah proporsi pukulan dengan tangan benar dan |Δ| di dalam toleransi. Akurasi ≥ 80% selama 4 bar berturut-turut menaikkan BPM sebesar 5. Akurasi < 50% menurunkan BPM sebesar 5. BPM dibatasi 60–140. Perubahan dikirim ke edge lewat topik `control`.

### 2.5 Sumber sensor dan cakupan pengujian

| Sumber | Platform | Status dalam dokumen ini |
|---|---|---|
| `simulator` | Laptop | Dipakai pada seluruh pengujian di bagian 4. Pemain virtual memukul mengikuti pola tangan dan ketukan |
| `termux` | Android (Termux + Termux:API) | Tersedia sebagai jalur sensor asli, tetapi tidak termasuk dalam tabel pengujian di bagian 4 |
| `pythonista` | iPhone (aplikasi Pythonista) | Belum terbukti. Modul `motion` Pythonista tidak menyediakan rotationRate mentah, sehingga kecepatan sudut diperkirakan dari selisih attitude |

Akibatnya, hasil kalibrasi `HIT_ACC` pada bagian 4.2 berasal dari data simulator dan belum mewakili derau sensor ponsel yang sebenarnya.

---

## 3. Langkah Menjalankan Sistem

### 3.1 Prasyarat

- Python 3.10 atau lebih baru, dan koneksi internet (broker HiveMQ publik tanpa akun).
- Tkinter untuk dashboard. Tkinter sudah termasuk pada Python untuk Windows dan macOS; di Linux dipasang dengan `sudo apt install python3-tk`.
- Semua file proyek berada langsung di satu folder (`edge.py`, `dashboard.py`, folder `shared` dan `tests` sejajar).

### 3.2 Instalasi dan konfigurasi

Jalankan dari dalam folder proyek:

```
pip install -r requirements.txt
copy .env.example .env          (Windows)
cp .env.example .env            (macOS / Linux / Termux)
```

Buka `.env`, lalu ganti `PROJECT_ID` dengan nama unik kelompok (huruf, angka, `-`, dan `_`). Semua perangkat dalam satu percobaan harus memakai `PROJECT_ID` yang sama. File `.env` tidak diunggah ke GitHub karena tercantum di `.gitignore`.

### 3.3 Menjalankan pengujian otomatis

```
python -m unittest -v
```

Keluaran yang benar diakhiri dengan `Ran 24 tests` dan `OK`. Pengujian ini tidak memerlukan perangkat maupun internet.

### 3.4 Demo dengan simulator (tiga terminal)

```
# terminal 1
python dashboard.py

# terminal 2
python edge.py --role left --source simulator

# terminal 3
python edge.py --role right --source simulator
```

1. Pada dashboard, klik **Sambung**. Status stik kiri dan kanan berubah menjadi `online`.
2. Pilih **Mode** `train`, atur BPM, pola tangan (misalnya `RLRL`), dan toleransi (misalnya 80 ms).
3. Klik **Terapkan**, lalu **Mulai**.
4. Pastikan kotak **Loop adaptif** tercentang agar BPM menyesuaikan akurasi. Kotak **Suara drum di laptop** mengaktifkan suara dari dashboard.

Hasil yang terlihat: terminal edge mencetak ketukan `tak 1` sampai `tak 4` serta baris `FEEDBACK`, dan dashboard memperbarui jumlah pukulan, skor, grafik delta, dan BPM aktif.

### 3.5 Opsi tambahan

| Kebutuhan | Perintah |
|---|---|
| Mengubah ambang pukulan | `python edge.py --role left --source simulator --hit-acc 15` |
| Menyalakan atau mematikan suara di edge | `--sound on` atau `--sound off` (bawaan: hidup di HP, mati di simulator) |
| Kalibrasi k-NN | `python edge.py --role left --calibrate`, lalu `python edge.py --role left --clf knn` |
| Sensor asli di Android | Pasang Termux dan Termux:API, jalankan `pkg install python git termux-api` dan `pip install paho-mqtt`, salin proyek, lalu `python edge.py --role left` (sumber `termux` dipilih otomatis) |
| Memeriksa pesan MQTT | Berlangganan topik `airdrum/<PROJECT_ID>/#` pada `broker.hivemq.com` port 8883 dengan MQTTX atau `mosquitto_sub` |

---

## 4. Hasil Pengujian

Seluruh pengujian di bagian ini dilakukan di laptop Windows dengan `--source simulator`. Angka berasal langsung dari tangkapan layar yang tercantum pada bagian 5.

### 4.1 Uji unit dan integrasi

Perintah: `python -m unittest -v`.

| Kelompok | Berkas uji | Jumlah | Hasil |
|---|---|---|---|
| Pemrosesan | `test_processing.py` | 14 | semua `ok` |
| Integrasi pipeline | `test_pipeline.py` | 5 | semua `ok` |
| Audio | `test_audio.py` | 5 | semua `ok` |
| **Total** | | **24** | **`Ran 24 tests in 0.160s`, `OK`** |

Rincian pengujian yang tampil pada keluaran:

| Kelompok | Pengujian |
|---|---|
| Pemrosesan (14) | pukulan terdeteksi di puncak, diam tidak memicu, cooldown 150 ms, ambang bisa diubah, velocity, percepatan linear, klasifikasi aturan, jendela dan fitur, k-NN, delta ke ketukan, estimasi BPM, penilaian, akurasi bar, loop adaptif |
| Pipeline (5) | edge mendeteksi dan mengklasifikasi, control mengubah perilaku edge, mode bebas tanpa delta, loop adaptif menaikkan BPM, bar buruk menurunkan BPM |
| Audio (5) | sintesis ketiga drum, file WAV valid dan level, level velocity, speaker memilih file yang tepat, speaker mati tidak error |

Uji `test_edge_mendeteksi_dan_mengklasifikasi` mensyaratkan akurasi klasifikasi minimal 90% pada simulator dan dinyatakan lulus. Uji `test_loop_adaptif_menaikkan_bpm` dan `test_bar_buruk_menurunkan_bpm` memverifikasi arah perubahan BPM pada kondisi akurasi baik dan buruk.

### 4.2 Kalibrasi ambang deteksi pukulan (`HIT_ACC`)

Tiga ambang dijalankan pada stik kiri dengan `--source simulator`. Pada ketiganya dashboard mengirim `CONTROL: free 110 BPM jalan`, yaitu mode bebas, sehingga kolom Δ bernilai `None`.

| Ambang `HIT_ACC` | Perintah | Rentang `acc` pukulan yang tampil | Rentang `vel` yang tampil | Baris pukulan yang tampil |
|---|---|---|---|---|
| 8.0 m/s² (rendah) | `--hit-acc 8` | 17.3 – 31.6 | 38 – 94 | 23 |
| 15.0 m/s² (sedang) | `--hit-acc 15` | 15.8 – 30.0 | 5 – 76 | 23 |
| 25.0 m/s² (tinggi) | `--hit-acc 25` | 25.2 – 31.1 | 2 – 52 | 22 |

Perbandingan:

- **Ambang 8 dan 15** sama-sama meloloskan pukulan dengan `acc` di bawah 25. Pada ambang 15 tampak pukulan lemah seperti `acc=15.8` (`vel=5`), `acc=17.3` (`vel=13`), dan `acc=17.7` (`vel=14`).
- **Ambang 25** hanya meloloskan pukulan dengan `acc` ≥ 25.2. Pukulan dengan `acc` antara 15 dan 25, yang muncul pada ambang 15, tidak terdeteksi lagi. Ayunan yang tergolong lemah hilang.
- **Velocity** dipetakan dari rentang `HIT_ACC` sampai 40 m/s². Pada ambang 25 rentang itu sempit, sehingga banyak pukulan memiliki velocity sangat kecil (2, 4, 4, 5, 9, 10) walaupun `acc`-nya sekitar 25–27.
- **Ambang 8** tidak memunculkan pukulan dengan `acc` di sekitar ambang; pukulan terlemah yang tampil memiliki `acc` 17.3. Pada data simulator, ambang rendah tidak menghasilkan pukulan palsu yang terlihat.
- Jumlah baris pada tiap tangkapan layar hanya menunjukkan baris yang tampil, bukan laju deteksi, karena simulator memukul pada waktu acak di mode bebas. Perbandingan di atas bersifat kualitatif.

Pedoman untuk perangkat nyata: pilih ambang di atas nilai sensor saat diam dan di bawah pukulan terlemah yang ingin dikenali. Ambang yang terlalu tinggi menghilangkan pukulan lemah dan menekan velocity, sedangkan ambang yang terlalu rendah berisiko memicu pukulan palsu dari getaran meja atau derau sensor.

### 4.3 Klasifikasi, skor, dan adaptasi BPM (mode `train`)

Dua sesi mode `train` direkam pada dashboard dengan pola tangan `RLRL`, toleransi 80 ms, dan Loop adaptif aktif (≥80% selama 4 bar: +5 BPM, <50%: −5 BPM).

| Parameter | Sesi A | Sesi B |
|---|---|---|
| BPM aktif pada dashboard | 125 | 140 |
| Pukulan stik kiri | 317 | 806 |
| Pukulan stik kanan | 309 | 797 |
| Total pukulan | 626 | 1603 |
| Distribusi Snare / Hi-hat / Tom | 201 / 220 / 205 (32.1% / 35.1% / 32.7%) | 542 / 567 / 494 (33.8% / 35.4% / 30.8%) |
| Rata-rata skor | 66.2 | 65.5 |
| Hasil pukulan terakhir | TEPAT | TEPAT |
| Streak bar ≥ 80% | 0/4 | 0/4 |
| Bar terakhir | 100% (4 pukulan), tercatat pada 120 BPM; teks sisanya terpotong di layar [cek gambar / isi manual] | 75% (4 pukulan), tercatat pada 140 BPM; teks sisanya terpotong di layar [cek gambar / isi manual] |
| Stik kiri (terakhir) | `snare`, vel 54, peak acc 23.8, BPM est 59 | `hihat`, vel 50, peak acc 22.9, BPM est 71 |
| Stik kanan (terakhir) | `hihat`, vel 39, peak acc 20.4, BPM est 61 | `hihat`, vel 45, peak acc 21.9, BPM est 73 |

Pengamatan:

- **Klasifikasi.** Ketiga kelas (snare, hi-hat, tom) terdeteksi pada kedua sesi dengan sebaran hampir merata, masing-masing 30.8%–35.4%. Kedua stik berkontribusi hampir seimbang (kiri 50.6% dan kanan 49.4% pada sesi A; kiri 50.3% dan kanan 49.7% pada sesi B), sesuai pola gantian `RLRL`. Tangkapan layar tidak memuat label sebenarnya, sehingga akurasi klasifikasi (benar/total) tidak dihitung dari gambar. Akurasi diverifikasi oleh uji otomatis pada bagian 4.1.
- **Skor.** Rata-rata skor 66.2 dan 65.5 dari skala 0–100. Contoh penilaian pukulan dari log edge (toleransi 80 ms):

| Δ (ms) | Hasil | Skor | Perhitungan 100 × (1 − abs(Δ)/80) |
|---|---|---|---|
| 4 | TEPAT | 95 | 95.0 |
| 13 | TEPAT | 84 | 83.8 |
| 20 | TEPAT | 75 | 75.0 |
| −32 | TEPAT | 60 | 60.0 |
| 45 | TEPAT | 44 | 43.8 |
| 61 | TEPAT | 24 | 23.8 |
| 78 | TEPAT | 3 | 2.5 |
| 85 | TERLAMBAT | 0 | di luar toleransi, tip "Ayun lebih awal" |

- **Adaptasi BPM.** Pada sesi A, bar terakhir yang tercatat memiliki akurasi 100% pada 120 BPM, sedangkan BPM aktif 125; hal ini konsisten dengan satu kali kenaikan +5 BPM, dan streak kembali 0/4 setelah perubahan. Pada sesi B, BPM aktif berada di 140, yaitu batas atas 60–140, dan bar terakhir 75% (di bawah 80%) sehingga streak 0/4.
- **BPM estimasi stik.** Nilai `BPM est` tiap stik (59–61 pada sesi A, 71–73 pada sesi B) sekitar separuh BPM aktif, karena pada pola `RLRL` setiap stik hanya memukul pada ketukan gilirannya sehingga jarak antar pukulan satu stik sekitar dua ketukan.

### 4.4 Latensi (RTT) dan bukti komunikasi MQTT

| Item | Hasil |
|---|---|
| Broker | `broker.hivemq.com` |
| Port | 8883 (MQTT over TLS) |
| Topik | `airdrum/<PROJECT_ID>/#` |
| Status koneksi dashboard | `Tersambung · topic airdrum/<PROJECT_ID>/#` |
| Status stik kiri dan kanan | `online` |
| RTT stik `left` | 482 ms (tangkapan layar sesi B), 494 ms (tangkapan layar sesi A) |
| RTT stik `right` | 482 ms (tangkapan layar sesi B), 494 ms (tangkapan layar sesi A) |
| Rentang RTT | 482 – 494 ms |

RTT diukur oleh dashboard tiap 5 detik melalui `rtt/ping` dan `rtt/pong`. Nilai kedua stik sama pada setiap tangkapan layar. Latensi sekitar setengah detik ini mencakup perjalanan melalui broker publik, sehingga `feedback` dan `control` tiba dengan jeda sebesar itu. Suara drum di edge dibunyikan lokal sehingga tidak terpengaruh jeda jaringan.

Bukti pesan dua arah pada log edge:

| Arah | Contoh baris log |
|---|---|
| Koneksi | `[left] MQTT tersambung (broker.hivemq.com:8883) · topic airdrum/<PROJECT_ID>/#` |
| cloud → edge (`control`) | `[left] CONTROL: free 110 BPM jalan` |
| cloud → edge (`feedback`) | `[left] FEEDBACK: TEPAT (-32 ms) skor 60 · Bagus!` |
| cloud → edge (`feedback`) | `[right] FEEDBACK: TERLAMBAT (85 ms) skor 0 · Ayun lebih awal` |
| edge → cloud (`hit`) | `[left] snare vel= 77 acc=28.9 Δ=61` (dikirim lalu dinilai dashboard; hasilnya kembali sebagai baris `FEEDBACK` dengan Δ yang sama) |

Baris `CONTROL` terlihat pada tangkapan layar kalibrasi ambang (bagian 4.2); baris `FEEDBACK` dan `hit` terlihat pada tangkapan layar mode `train`.

### 4.5 Keterbatasan

- Semua hasil di bagian ini berasal dari simulator. Sumber Termux (Android) tidak termasuk dalam tabel pengujian, dan jalur iPhone dengan Pythonista belum terbukti.
- Kalibrasi `HIT_ACC` bersifat kualitatif dan belum memuat derau sensor ponsel yang sebenarnya.
- Broker publik dipakai bersama pengguna lain, sehingga RTT dapat berubah menurut beban jaringan.
- Pada dua tangkapan layar mode `train`, teks riwayat bar terpotong di tepi jendela dashboard, sehingga bagian akhir baris tersebut tidak terbaca.

---

## 5. Daftar Referensi Screenshot

| No | Nama file | Bagian | Yang dibuktikan |
|---|---|---|---|
| 1 | `UJI_UNIT_N_INTEGRASI.png` | 4.1 | Keluaran `python -m unittest -v`: 24 pengujian (pemrosesan, pipeline, audio), `Ran 24 tests in 0.160s`, `OK` |
| 2 | `HIT_ACC_AMBANGRENDAH.png` | 4.2 | `edge.py --hit-acc 8`: ambang 8.0 m/s², log pukulan, `CONTROL: free 110 BPM jalan` |
| 3 | `HIT_ACC_AMBANG_SEDANG.png` | 4.2 | `edge.py --hit-acc 15`: ambang 15.0 m/s², log pukulan termasuk pukulan lemah (`acc=15.8`, `vel=5`) |
| 4 | `HIT_ACC_AMBANG_TINGGI.png` | 4.2 | `edge.py --hit-acc 25`: ambang 25.0 m/s², hanya pukulan dengan `acc` ≥ 25.2 yang lolos |
| 5 | `Klasifikasi__Skor___Adaptasi_BPM.png` | 4.3 | Dashboard mode `train`, BPM aktif 125: total 626 pukulan, distribusi 201/220/205, rata-rata skor 66.2, log `FEEDBACK` stik kiri dan kanan, empat jendela (unittest, dashboard, edge kiri, edge kanan) |
| 6 | `Bagian_D___Latensi__RTT____Bukti_MQTT.png` | 4.3 dan 4.4 | Dashboard mode `train`, BPM aktif 140: total 1603 pukulan, distribusi 542/567/494, rata-rata skor 65.5, RTT 482 ms, status `online`, topik dan broker `broker.hivemq.com` port 8883, log `FEEDBACK` |

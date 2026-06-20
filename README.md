# 🚀 AmmoTube

AmmoTube is a premium, high-performance web application designed to convert and download YouTube videos to ultra-high-quality **MP3 audio** or **MP4 video** formats. It features a modern, sleek single-page user interface with a glassmorphism theme and rich dynamic animations, coupled with a robust Flask-based backend.

---

## ✨ Features

### 🎨 Frontend (Modern UI/UX)
- **Glassmorphism Aesthetic:** A stunning dark mode visual style using HSL-tailored colors, smooth gradients, and glass backdrop filters.
- **Dynamic Animations & Feedback:** Micro-animations on hover, transitions between wizard steps, and real-time toast notification alerts for errors.
- **Step-by-Step Wizard Layout:**
  1. **Analyze:** Simple link input and video parser.
  2. **Configure:** Thumbnail display, duration, uploader channel, and resolution/quality selectors.
  3. **Process:** Real-time progress bar featuring download speed, percentage, and estimated time of arrival (ETA).
  4. **Download:** One-click save to device option with post-download clean-up redirection.

### ⚙️ Backend (Robust & Clean Architecture)
- **Asynchronous Downloading:** Background threads handle the heavy lifting (downloading, audio extraction, merging video and audio tracks) without blocking the Flask server.
- **Automated FFMPEG Management:** Integrates [static-ffmpeg](https://pypi.org/project/static-ffmpeg/) to download and register FFMPEG paths automatically, ensuring zero-configuration deployments.
- **Resilient State Persistence:** Writes sidecar metadata JSON files for downloads so that file retrievals succeed even if the Flask server restarts mid-session or clears memory.
- **Disk Clean-up Engine:** A background daemon sweeps the download directory every 5 minutes, automatically removing files older than 30 minutes to manage server disk space.

---

## 🛠️ Tech Stack

- **Backend:** Python, Flask, `yt-dlp`, `static-ffmpeg`
- **Frontend:** HTML5, CSS3 (Vanilla CSS with custom properties), Javascript (Vanilla JS)
- **Typography:** Outfit (Google Fonts)

---

## 🚀 Getting Started

### 📋 Prerequisites

Make sure you have **Python 3.8+** installed on your system.

### 🔧 Installation

1. **Clone the repository:**
   ```bash
   git clone https://github.com/your-username/ammotube.git
   cd ammotube
   ```

2. **Set up a Virtual Environment (Recommended):**
   ```bash
   # On Windows (PowerShell)
   python -m venv venv
   .\venv\Scripts\Activate.ps1

   # On macOS/Linux
   python3 -m venv venv
   source venv/bin/activate
   ```

3. **Install Dependencies:**
   ```bash
   pip install flask yt-dlp static-ffmpeg
   ```

4. **Verify ffmpeg Installation:**
   `static-ffmpeg` will download it automatically on the first start, but you can also pre-fetch it:
   ```bash
   static_ffmpeg
   ```

### ⚡ Running the Application

To launch the local development server:

```bash
python app.py
```

The application will be available at `http://127.0.0.1:5000/`.

---

## 📁 Project Structure

```text
ammotube/
├── app.py                 # Flask Server Entrypoint & API endpoints
├── downloads/             # Downloaded files & sidecar metadata cache
├── static/                # Frontend assets
│   ├── css/
│   │   └── style.css      # Core styles, variables, & glassmorphism system
│   └── js/
│       └── main.js        # Step workflow, quality templates, API polling
└── templates/
    └── index.html         # Single-page interface layout
```

---

## ⚙️ How it Works under the Hood

1. **Information Extraction:** When you paste a URL and click **Analyze**, `app.py` triggers `yt-dlp` in `skip_download` mode to scrape the video's title, duration, creator, and thumbnail.
2. **Download Initialization:** Choosing a format & quality and clicking **Download File** posts to `/api/download`. The server assigns a unique UUID (Job ID), initializes a thread, and starts downloading the media inside the background task.
3. **Format Processing:**
   - **Audio (MP3):** Downloads the best audio stream and utilizes FFMPEG's `FFmpegExtractAudio` postprocessor to convert the media to MP3 at the selected bitrate (128kbps - 320kbps).
   - **Video (MP4):** Downloads the best video stream matching the quality criteria (e.g. 1080p, 720p) along with the best audio stream, then merges them together into an MP4 container.
4. **State Polling:** The frontend regularly polls `/api/progress/<job_id>` to update the progress bar, download speed, and ETA.
5. **Caching & Retrieval:** Once completed, a `.json` sidecar metadata file is written to the disk. Even if Flask restarts, the endpoint `/api/files/<job_id>` reads the sidecar file to serve the media file securely as an attachment.
6. **Self-Cleaning Daemon:** To prevent storage overflow, a background cleanup thread runs every 5 minutes in a separate daemon thread, automatically deleting downloads and jobs older than 30 minutes.

---

## ⚠️ Disclaimer

This application is created for **educational and personal use only**. Downloading copyrighted content from YouTube without permission violates YouTube's Terms of Service and may infringe copyright laws in your jurisdiction. The author assumes no responsibility for misuse of this software.

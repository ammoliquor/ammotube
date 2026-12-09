import os
import re
import uuid
import threading
import time
from flask import Flask, render_template, request, jsonify, send_from_directory, abort
import yt_dlp
import static_ffmpeg

# Ensure ffmpeg is downloaded and its path is added
static_ffmpeg.add_paths()

app = Flask(__name__)

# Directory configurations
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DOWNLOAD_DIR = os.path.join(BASE_DIR, 'downloads')
if not os.path.exists(DOWNLOAD_DIR):
    os.makedirs(DOWNLOAD_DIR)

# Dictionary to hold task states
jobs = {}

def sanitize_filename(name):
    """Sanitizes filename for Windows and Linux operating systems."""
    clean = re.sub(r'[\\/*?:"<>|]', "", name)
    clean = re.sub(r'\s+', " ", clean).strip()
    return clean if clean else "download"

def format_duration(seconds):
    """Formats duration in seconds to standard H:MM:SS or MM:SS."""
    if not seconds:
        return "N/A"
    seconds = int(seconds)
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"

MP3_QUALITIES = [320, 256, 192, 128]
MP4_QUALITIES = [1080, 720, 480, 360]

def _format_size(fmt, duration):
    """Best-effort byte size for a single yt-dlp format entry."""
    size = fmt.get('filesize') or fmt.get('filesize_approx')
    if not size and fmt.get('tbr') and duration:
        size = fmt['tbr'] * 1000 / 8 * duration  # tbr is in kbit/s
    return size or 0

def estimate_sizes(info):
    """Estimate output file sizes (bytes) for each quality option."""
    duration = info.get('duration') or 0
    formats = info.get('formats') or []
    sizes = {'mp3': {}, 'mp4': {}}

    # MP3 is re-encoded at a constant bitrate, so size = bitrate * duration
    for kbps in MP3_QUALITIES:
        sizes['mp3'][str(kbps)] = int(kbps * 1000 / 8 * duration) if duration else None

    # MP4: mirror the 'bestvideo[height<=q]+bestaudio' selection.
    # yt-dlp lists formats from worst to best, so the last match is the one picked.
    video_only = [f for f in formats if f.get('vcodec') not in (None, 'none')
                  and f.get('acodec') == 'none' and f.get('height')]
    audio_only = [f for f in formats if f.get('acodec') not in (None, 'none')
                  and f.get('vcodec') == 'none']
    combined = [f for f in formats if f.get('vcodec') not in (None, 'none')
                and f.get('acodec') not in (None, 'none') and f.get('height')]
    audio_size = _format_size(audio_only[-1], duration) if audio_only else 0

    for height in MP4_QUALITIES:
        size = 0
        vids = [f for f in video_only if f['height'] <= height]
        if vids and audio_size:
            vsize = _format_size(vids[-1], duration)
            size = vsize + audio_size if vsize else 0
        if not size:
            combos = [f for f in combined if f['height'] <= height]
            if combos:
                size = _format_size(combos[-1], duration)
        sizes['mp4'][str(height)] = int(size) if size else None

    return sizes

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/info', methods=['POST'])
def get_info():
    data = request.get_json() or {}
    url = data.get('url')
    if not url:
        return jsonify({'error': 'Please provide a valid YouTube URL.'}), 400
    
    try:
        # Get metadata from YouTube
        ydl_opts = {
            'skip_download': True,
            'quiet': True,
            'no_warnings': True,
            'extract_flat': False,
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            
            title = info.get('title', 'Unknown Title')
            thumbnail = info.get('thumbnail') or (info.get('thumbnails')[-1]['url'] if info.get('thumbnails') else None)
            duration = info.get('duration')
            uploader = info.get('uploader') or info.get('channel', 'Unknown Creator')
            
            return jsonify({
                'title': title,
                'thumbnail': thumbnail,
                'duration': format_duration(duration),
                'uploader': uploader,
                'url': url,
                'sizes': estimate_sizes(info)
            })
    except Exception as e:
        # Simplify common yt-dlp errors to be user friendly
        err_msg = str(e)
        if "Unsupported URL" in err_msg or "not a valid URL" in err_msg:
            return jsonify({'error': 'Invalid URL. Please enter a valid YouTube video link.'}), 400
        return jsonify({'error': f"Failed to retrieve video details: {err_msg[:100]}"}), 500

def download_task(job_id, url, format_type, quality):
    try:
        jobs[job_id]['status'] = 'downloading'
        jobs[job_id]['progress'] = 0.0
        
        # Out template path (using job_id to avoid name collisions)
        outtmpl_path = os.path.join(DOWNLOAD_DIR, f'{job_id}.%(ext)s')
        
        # Bytes from streams already finished (MP4 downloads video then audio separately)
        done_bytes = {'value': 0}

        def fmt_mb(n):
            mb = n / (1024 * 1024)
            if mb >= 1024:
                return f"{mb/1024:.2f} GB"
            return f"{mb:.1f} MB"

        def hook(d):
            if d['status'] == 'downloading':
                total = d.get('total_bytes') or d.get('total_bytes_estimate') or 0
                downloaded = d.get('downloaded_bytes', 0)
                if total > 0:
                    overall_total = done_bytes['value'] + total
                    overall_left = max(total - downloaded, 0)
                    jobs[job_id]['size'] = fmt_mb(overall_total)
                    jobs[job_id]['remaining'] = fmt_mb(overall_left)
                if total > 0:
                    percent = (downloaded / total) * 100
                else:
                    # Fallback parsing from percent string
                    percent_str = d.get('_percent_str', '0%').replace('%', '').strip()
                    try:
                        percent = float(percent_str)
                    except ValueError:
                        percent = 0.0
                
                speed = d.get('speed')
                if speed:
                    speed_kb = speed / 1024
                    if speed_kb > 1024:
                        speed_str = f"{speed_kb/1024:.1f} MB/s"
                    else:
                        speed_str = f"{speed_kb:.1f} KB/s"
                else:
                    speed_str = d.get('_speed_str', 'N/A')
                    
                eta = d.get('eta')
                if eta:
                    eta_str = f"{eta}s"
                else:
                    eta_str = d.get('_eta_str', 'N/A')
                
                jobs[job_id]['progress'] = round(percent, 1)
                jobs[job_id]['speed'] = speed_str
                jobs[job_id]['eta'] = eta_str
                jobs[job_id]['status'] = 'downloading'
                
            elif d['status'] == 'finished':
                done_bytes['value'] += d.get('total_bytes') or d.get('downloaded_bytes') or 0
                jobs[job_id]['remaining'] = fmt_mb(0)
                jobs[job_id]['progress'] = 100.0
                jobs[job_id]['status'] = 'converting'
        
        if format_type == 'mp3':
            # Audio Extraction Options
            ydl_opts = {
                'format': 'bestaudio/best',
                'outtmpl': outtmpl_path,
                'progress_hooks': [hook],
                'postprocessors': [{
                    'key': 'FFmpegExtractAudio',
                    'preferredcodec': 'mp3',
                    'preferredquality': quality, # e.g. 128, 192, 256, 320
                }],
                'quiet': True,
                'no_warnings': True,
            }
        else:
            # Video Downloader Options
            # Select resolution up to preferred selection, merge with bestaudio, save as mp4
            ydl_opts = {
                'format': f'bestvideo[height<={quality}]+bestaudio/best[height<={quality}]',
                'outtmpl': outtmpl_path,
                'merge_output_format': 'mp4',
                'progress_hooks': [hook],
                'quiet': True,
                'no_warnings': True,
            }
            
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            title = info.get('title', 'Downloaded_Video')
            sanitized_title = sanitize_filename(title)
            jobs[job_id]['title'] = sanitized_title
            
        ext = 'mp3' if format_type == 'mp3' else 'mp4'
        final_file = os.path.join(DOWNLOAD_DIR, f'{job_id}.{ext}')
        
        # Verify that output file exists on disk
        if os.path.exists(final_file):
            jobs[job_id]['status'] = 'completed'
            jobs[job_id]['filename'] = f"{sanitized_title}.{ext}"
            jobs[job_id]['file_path'] = final_file
        else:
            # Check for alternative naming/extension matches in directory
            found_file = None
            for f in os.listdir(DOWNLOAD_DIR):
                if f.startswith(job_id) and f.endswith(f'.{ext}'):
                    found_file = os.path.join(DOWNLOAD_DIR, f)
                    break
            
            if found_file:
                jobs[job_id]['status'] = 'completed'
                jobs[job_id]['filename'] = f"{sanitized_title}.{ext}"
                jobs[job_id]['file_path'] = found_file
            else:
                for f in os.listdir(DOWNLOAD_DIR):
                    if f.startswith(job_id):
                        actual_ext = f.split('.')[-1]
                        jobs[job_id]['status'] = 'completed'
                        jobs[job_id]['filename'] = f"{sanitized_title}.{actual_ext}"
                        jobs[job_id]['file_path'] = os.path.join(DOWNLOAD_DIR, f)
                        break
                else:
                    raise Exception("Output file could not be found after conversion.")
        
        # Save sidecar metadata JSON file for resilience on server reload
        try:
            import json
            meta_path = os.path.join(DOWNLOAD_DIR, f'{job_id}.json')
            with open(meta_path, 'w', encoding='utf-8') as f:
                json.dump({
                    'status': 'completed',
                    'title': jobs[job_id]['title'],
                    'filename': jobs[job_id]['filename'],
                    'file_path': jobs[job_id]['file_path'],
                    'timestamp': time.time()
                }, f)
        except Exception as json_err:
            print("Failed to save JSON sidecar:", json_err)
                    
    except Exception as e:
        jobs[job_id]['status'] = 'failed'
        jobs[job_id]['error'] = str(e)

@app.route('/api/download', methods=['POST'])
def start_download():
    data = request.get_json() or {}
    url = data.get('url')
    format_type = data.get('format', 'mp3')
    quality = data.get('quality', '192' if format_type == 'mp3' else '720')
    
    if not url:
        return jsonify({'error': 'No URL provided'}), 400
        
    job_id = str(uuid.uuid4())
    jobs[job_id] = {
        'status': 'pending',
        'progress': 0.0,
        'speed': 'N/A',
        'eta': 'N/A',
        'size': 'N/A',
        'remaining': 'N/A',
        'title': 'Retrieving video data...',
        'error': None,
        'timestamp': time.time()
    }
    
    # Spawn background thread for downloading/processing
    thread = threading.Thread(target=download_task, args=(job_id, url, format_type, quality))
    thread.daemon = True
    thread.start()
    
    return jsonify({'job_id': job_id})

@app.route('/api/progress/<job_id>', methods=['GET'])
def get_progress(job_id):
    job = jobs.get(job_id)
    if not job:
        return jsonify({'error': 'Job not found'}), 404
        
    return jsonify({
        'status': job['status'],
        'progress': job['progress'],
        'speed': job['speed'],
        'eta': job['eta'],
        'size': job.get('size', 'N/A'),
        'remaining': job.get('remaining', 'N/A'),
        'title': job.get('title'),
        'error': job.get('error')
    })

@app.route('/api/files/<job_id>', methods=['GET'])
@app.route('/api/files/<job_id>/<filename>', methods=['GET'])
def get_file(job_id, filename=None):
    job = jobs.get(job_id)
    
    # If not in cache (e.g. server reloaded/restarted), try reading from sidecar JSON
    if not job:
        meta_path = os.path.join(DOWNLOAD_DIR, f'{job_id}.json')
        if os.path.exists(meta_path):
            try:
                import json
                with open(meta_path, 'r', encoding='utf-8') as f:
                    job = json.load(f)
            except Exception as json_err:
                print("Failed to read JSON sidecar:", json_err)
                
    if not job or job.get('status') != 'completed':
        abort(404, description="File not ready or job not found")
        
    file_path = job.get('file_path')
    if file_path and not os.path.isabs(file_path):
        file_path = os.path.join(DOWNLOAD_DIR, os.path.basename(file_path))
        
    if not file_path or not os.path.exists(file_path):
        abort(404, description="File not found on disk")
        
    directory = os.path.dirname(file_path)
    actual_filename = os.path.basename(file_path)
    
    download_name = job.get('filename', actual_filename)
    
    # Use Flask send_from_directory to return the file as download attachment
    return send_from_directory(
        directory,
        actual_filename,
        as_attachment=True,
        download_name=download_name
    )

def cleanup_old_files():
    """Background task running every 5 mins to clean up older files to free disk space."""
    while True:
        try:
            now = time.time()
            if os.path.exists(DOWNLOAD_DIR):
                for f in os.listdir(DOWNLOAD_DIR):
                    path = os.path.join(DOWNLOAD_DIR, f)
                    if os.path.isfile(path):
                        mtime = os.path.getmtime(path)
                        # Clean up if older than 30 minutes
                        if now - mtime > 1800:
                            os.remove(path)
            
            # Clean up job status records in memory
            expired_jobs = [jid for jid, job in jobs.items() if now - job.get('timestamp', 0) > 1800]
            for jid in expired_jobs:
                jobs.pop(jid, None)
        except Exception as e:
            print("Error in cleanup thread:", e)
        time.sleep(300)

# Start clean-up thread
cleanup_thread = threading.Thread(target=cleanup_old_files, daemon=True)
cleanup_thread.start()

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000, debug=True)

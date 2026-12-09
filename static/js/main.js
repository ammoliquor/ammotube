document.addEventListener('DOMContentLoaded', () => {
    // --- DOM Elements ---
    const stepInput = document.getElementById('step-input');
    const stepMeta = document.getElementById('step-meta');
    const stepProgress = document.getElementById('step-progress');
    const stepSuccess = document.getElementById('step-success');

    const urlForm = document.getElementById('url-form');
    const ytUrlInput = document.getElementById('yt-url');
    const btnAnalyze = document.getElementById('btn-analyze');
    const btnSpinner = btnAnalyze.querySelector('.btn-spinner');
    const btnAnalyzeText = btnAnalyze.querySelector('span');

    // Metadata step elements
    const metaThumb = document.getElementById('meta-thumb');
    const metaDuration = document.getElementById('meta-duration');
    const metaTitle = document.getElementById('meta-title');
    const metaUploader = document.getElementById('meta-uploader');
    const formatTabs = document.querySelectorAll('.tab-btn');
    const qualitySelect = document.getElementById('quality-select');
    const btnBack = document.getElementById('btn-back');
    const btnDownloadStart = document.getElementById('btn-download-start');

    // Progress step elements
    const progressStatus = document.getElementById('progress-status');
    const progressVideoTitle = document.getElementById('progress-video-title');
    const progressBarFill = document.getElementById('progress-bar-fill');
    const progressPercent = document.getElementById('progress-percent');
    const progressSpeed = document.getElementById('progress-speed');
    const progressEta = document.getElementById('progress-eta');
    const progressSize = document.getElementById('progress-size');
    const progressRemaining = document.getElementById('progress-remaining');

    // Success step elements
    const successFormatBadge = document.getElementById('success-format-badge');
    const successFilename = document.getElementById('success-filename');
    const successMetaDetails = document.getElementById('success-meta-details');
    const btnDownloadFile = document.getElementById('btn-download-file');
    const btnReset = document.getElementById('btn-reset');

    // Toast elements
    const toast = document.getElementById('toast');
    const toastMessage = document.getElementById('toast-message');

    // --- State variables ---
    let currentFormat = 'mp3';
    let currentVideoData = null;
    let pollInterval = null;

    // Quality templates
    const qualities = {
        mp3: [
            { value: '320', label: '320kbps (Ultra Quality)' },
            { value: '256', label: '256kbps (High Quality)' },
            { value: '192', label: '192kbps (Medium Quality)' },
            { value: '128', label: '128kbps (Standard)' }
        ],
        mp4: [
            { value: '1080', label: '1080p (Full HD)' },
            { value: '720', label: '720p (HD Quality)' },
            { value: '480', label: '480p (Standard)' },
            { value: '360', label: '360p (Low Quality)' }
        ]
    };

    // --- Core Functions ---

    // Populate Quality Dropdown
    function formatBytes(bytes) {
        if (!bytes) return null;
        const mb = bytes / (1024 * 1024);
        if (mb >= 1024) return `${(mb / 1024).toFixed(2)} GB`;
        if (mb >= 10) return `${Math.round(mb)} MB`;
        return `${mb.toFixed(1)} MB`;
    }

    function populateQualities(format) {
        qualitySelect.innerHTML = '';
        const sizes = (currentVideoData && currentVideoData.sizes && currentVideoData.sizes[format]) || {};
        qualities[format].forEach(q => {
            const option = document.createElement('option');
            option.value = q.value;
            const size = formatBytes(sizes[q.value]);
            option.textContent = size ? `${q.label} — ~${size}` : q.label;
            qualitySelect.appendChild(option);
        });
    }

    // Switch View Steps
    function showStep(stepElement) {
        // Hide all steps
        [stepInput, stepMeta, stepProgress, stepSuccess].forEach(step => {
            step.classList.remove('active');
        });
        // Show specified step
        stepElement.classList.add('active');
    }

    // Show Toast Error Notification
    function showToast(message) {
        toastMessage.textContent = message;
        toast.classList.add('show');
        
        // Remove toast after 4 seconds
        setTimeout(() => {
            toast.classList.remove('show');
        }, 4000);
    }

    // --- Event Listeners ---

    // Submit URL for details extraction
    urlForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const url = ytUrlInput.value.trim();
        if (!url) return;

        // UI Loading State
        btnAnalyze.disabled = true;
        btnSpinner.classList.remove('hidden');
        btnAnalyzeText.textContent = 'Analyzing...';

        try {
            const response = await fetch('/api/info', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ url })
            });

            const data = await response.json();

            if (!response.ok) {
                throw new Error(data.error || 'Failed to fetch video details.');
            }

            // Populate Metadata
            currentVideoData = data;
            metaThumb.src = data.thumbnail || '';
            metaDuration.textContent = data.duration || '0:00';
            metaTitle.textContent = data.title || 'YouTube Video';
            metaUploader.textContent = data.uploader || 'Creator';

            // Reset options & tabs
            currentFormat = 'mp3';
            formatTabs.forEach(t => t.classList.remove('active'));
            document.querySelector('[data-format="mp3"]').classList.add('active');
            populateQualities('mp3');

            // Move to Step 2
            showStep(stepMeta);

        } catch (err) {
            showToast(err.message);
        } finally {
            // Restore button state
            btnAnalyze.disabled = false;
            btnSpinner.classList.add('hidden');
            btnAnalyzeText.textContent = 'Analyze Video';
        }
    });

    // Back button from Meta step
    btnBack.addEventListener('click', () => {
        showStep(stepInput);
    });

    // Format Tab selector click
    formatTabs.forEach(tab => {
        tab.addEventListener('click', () => {
            formatTabs.forEach(t => t.classList.remove('active'));
            tab.classList.add('active');
            
            currentFormat = tab.getAttribute('data-format');
            populateQualities(currentFormat);
        });
    });

    // Start Download Button Click
    btnDownloadStart.addEventListener('click', async () => {
        if (!currentVideoData) return;

        const quality = qualitySelect.value;
        progressVideoTitle.textContent = currentVideoData.title;
        progressBarFill.style.width = '0%';
        progressPercent.textContent = '0%';
        progressSpeed.textContent = '0 KB/s';
        progressEta.textContent = 'Connecting...';
        progressStatus.textContent = 'Initializing connection...';

        showStep(stepProgress);

        try {
            const response = await fetch('/api/download', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    url: currentVideoData.url,
                    format: currentFormat,
                    quality: quality
                })
            });

            const data = await response.json();

            if (!response.ok) {
                throw new Error(data.error || 'Failed to start download job.');
            }

            // Start polling progress
            startPollingProgress(data.job_id, quality);

        } catch (err) {
            showToast(err.message);
            showStep(stepMeta);
        }
    });

    // Poll Download Progress
    function startPollingProgress(jobId, selectedQuality) {
        if (pollInterval) clearInterval(pollInterval);

        pollInterval = setInterval(async () => {
            try {
                const response = await fetch(`/api/progress/${jobId}`);
                if (!response.ok) {
                    throw new Error('Could not fetch progress update.');
                }

                const data = await response.json();

                if (data.status === 'downloading') {
                    progressStatus.textContent = 'Downloading video streams...';
                    progressBarFill.style.width = `${data.progress}%`;
                    progressPercent.textContent = `${data.progress}%`;
                    progressSpeed.textContent = data.speed;
                    progressEta.textContent = data.eta;
                    progressSize.textContent = data.size;
                    progressRemaining.textContent = data.remaining;
                }
                else if (data.status === 'converting') {
                    progressStatus.textContent = 'Converting and packaging file...';
                    progressBarFill.style.width = '100%';
                    progressPercent.textContent = '99%';
                    progressSpeed.textContent = 'N/A';
                    progressEta.textContent = 'Processing...';
                    progressRemaining.textContent = '0 MB';
                }
                else if (data.status === 'completed') {
                    clearInterval(pollInterval);
                    setupSuccessState(jobId, data.title, selectedQuality);
                } 
                else if (data.status === 'failed') {
                    clearInterval(pollInterval);
                    throw new Error(data.error || 'An error occurred during conversion.');
                }

            } catch (err) {
                clearInterval(pollInterval);
                showToast(err.message);
                showStep(stepMeta);
            }
        }, 1000);
    }

    // Configure success screen parameters
    function setupSuccessState(jobId, title, quality) {
        successFilename.textContent = `${title}.${currentFormat}`;
        
        // Setup Badge
        successFormatBadge.className = `format-badge ${currentFormat}`;
        successFormatBadge.textContent = currentFormat;

        // Setup Meta Details String
        if (currentFormat === 'mp3') {
            successMetaDetails.textContent = `Quality: ${quality}kbps • Audio Only`;
        } else {
            successMetaDetails.textContent = `Quality: Max ${quality}p • Video & Audio`;
        }

        // Configure direct download url with filename in URL path for browser recognition
        const downloadFilename = `${title}.${currentFormat}`;
        btnDownloadFile.href = `/api/files/${jobId}/${encodeURIComponent(downloadFilename)}`;
        btnDownloadFile.setAttribute('download', downloadFilename);

        showStep(stepSuccess);
    }

    // Reset application state
    btnReset.addEventListener('click', () => {
        ytUrlInput.value = '';
        currentVideoData = null;
        showStep(stepInput);
    });

    // Initialize with MP3
    populateQualities('mp3');
});

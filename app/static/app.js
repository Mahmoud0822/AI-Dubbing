// AI Dubbing Platform - Frontend JavaScript
class DubbingApp {
    constructor() {
        this.voices = [];
        this.selectedVoice = null;
        this.currentFile = null;
        this.premiereFile = null;
        this.processing = false;
        // Determine API base URL for cross-domain deployments
        // Priority: window.__API_BASE__ > URL ?api= param > localStorage('apiBaseUrl') > window.location.origin
        try {
            const urlApi = (typeof window !== 'undefined') ? (new URLSearchParams(window.location.search).get('api')) : null;
            const localApi = (typeof window !== 'undefined') ? window.localStorage.getItem('apiBaseUrl') : null;
            const globalApi = (typeof window !== 'undefined') ? (window.__API_BASE__ || null) : null;
            this.baseUrl = (globalApi || urlApi || localApi || window.location.origin).replace(/\/$/, '');
            if (urlApi && window.localStorage) {
                // Persist if provided via query param
                window.localStorage.setItem('apiBaseUrl', this.baseUrl);
            }
        } catch (_) {
            this.baseUrl = window.location.origin;
        }
        // UI state
        this.filterText = '';
        this.filterLang = '';
        this.filterGender = '';
        this.previewText = 'Hello, this is a preview of my voice.';
        this.ttsSpeed = 1.0;
        this.ttsPitch = 0.0;
        this.init();
    }

    async init() {
        await this.loadVoices();
        this.setupEventListeners();
        this.setupDragAndDrop();
        this.setupToolbarListeners();
        this.setupTheme();
        this.setupSupportFab();
        this.setupSmoothNav();
    }

    async loadVoices() {
        // Fixed voice list: only Norman (male) and Amy (female)
        this.voices = [
            { id: 'en_US-norman', name: 'Norman', description: 'Piper male voice', language: 'en', gender: 'male' },
            { id: 'en_US-amy', name: 'Amy', description: 'Piper female voice', language: 'en', gender: 'female' }
        ];
        this.renderVoices();
        this.populateVoiceSelect();
    }

    renderVoices() {
        const voicesGrid = document.getElementById('voicesGrid');
        const filterText = (this.filterText || '').toLowerCase();
        const filterLang = (this.filterLang || '').toLowerCase();
        const filterGender = (this.filterGender || '').toLowerCase();

        const list = this.voices.filter(v => {
            const matchesText = !filterText || `${v.name} ${v.description || ''} ${v.language || ''}`.toLowerCase().includes(filterText);
            const matchesLang = !filterLang || (v.language || '').toLowerCase() === filterLang;
            const matchesGender = !filterGender || (v.gender || '').toLowerCase() === filterGender;
            return matchesText && matchesLang && matchesGender;
        });

        if (this.voices.length === 0) {
            voicesGrid.innerHTML = `
                <div class="voice-card">
                    <div class="voice-info">
                        <h4>No voices available</h4>
                        <p>Please install TTS dependencies</p>
                    </div>
                </div>
            `;
            return;
        }

        voicesGrid.innerHTML = list.map(voice => `
            <div class="voice-card" data-voice-id="${voice.id}" onclick="app.selectVoice('${voice.id}')">
                <div class="voice-info">
                    <h4>${voice.name}</h4>
                    <p>${voice.description}</p>
                </div>
                <div class="voice-meta">
                    <span class="voice-tag">${voice.language}</span>
                    <span class="voice-tag">${voice.gender}</span>
                </div>
                <button class="play-btn" onclick="app.playVoicePreview('${voice.id}', event)">
                    <i class="fas fa-play"></i> Preview
                </button>
            </div>
        `).join('');
    }

    populateVoiceSelect() {
        const select = document.getElementById('selectedVoice');
        if (select) {
            select.innerHTML = '<option value="">Select a voice...</option>' +
                this.voices.map(voice => 
                    `<option value="${voice.id}">${voice.name} (${voice.language})</option>`
                ).join('');
        }

        // Also populate Premiere voice selector if present
        const premSelect = document.getElementById('premiereVoice');
        if (premSelect) {
            premSelect.innerHTML = '<option value="">Select a voice...</option>' +
                this.voices.map(voice => 
                    `<option value="${voice.id}">${voice.name} (${voice.language})</option>`
                ).join('');
        }
    }

    selectVoice(voiceId) {
        // Remove previous selection
        document.querySelectorAll('.voice-card').forEach(card => {
            card.classList.remove('selected');
        });
        
        // Add selection to clicked card
        const card = document.querySelector(`[data-voice-id="${voiceId}"]`);
        if (card) card.classList.add('selected');
        
        // Update select dropdown (guard if element not present on this page)
        const selectEl = document.getElementById('selectedVoice');
        if (selectEl) selectEl.value = voiceId;
        this.selectedVoice = voiceId;
        // Store mapped Piper voice for downstream actions (Norman for male, Amy for female)
        this.selectedVoiceMapped = this.mapToPiperVoiceId(voiceId);
    }

    // Map any UI voice to Piper voices by gender: male -> en_US-norman, female -> en_US-amy
    mapToPiperVoiceId(voiceId) {
        if (!voiceId) return '';
        const v = this.voices.find(x => x.id === voiceId);
        const gender = (v && v.gender) ? String(v.gender).toLowerCase() : '';
        if (gender === 'male') return 'en_US-norman';
        if (gender === 'female') return 'en_US-amy';
        return voiceId; // fallback to original id if gender unknown
    }

    async playVoicePreview(voiceId, event) {
        event.stopPropagation();
        
        try {
            const effectiveVoiceId = this.mapToPiperVoiceId(voiceId);
            const response = await fetch(`${this.baseUrl}/tts`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    segments: [{ start: 0, end: 3.0, text: (document.getElementById('previewText')?.value || this.previewText) }],
                    voice_id: effectiveVoiceId,
                    language: 'en',
                    speed: Number(document.getElementById('ttsSpeed')?.value || this.ttsSpeed) || 1.0,
                    pitch: Number(document.getElementById('ttsPitch')?.value || this.ttsPitch) || 0.0
                })
            });

            if (response.ok) {
                const { outfile } = await response.json();
                const name = String(outfile || '').split('/').pop();
                const url = `${this.baseUrl}/api/download?name=${encodeURIComponent(name)}&t=${Date.now()}`;
                const audio = new Audio(url);
                audio.addEventListener('error', () => {
                    const mediaError = audio.error;
                    let code = mediaError ? mediaError.code : 'unknown';
                    this.showError(`Audio preview failed (code=${code}). Check that ${url} is accessible and returns audio/wav.`);
                });
                await audio.play();
            } else {
                const text = await response.text().catch(() => '');
                this.showError(`Failed to generate voice preview (${response.status}). ${text || ''}`);
            }
        } catch (error) {
            console.error('Voice preview failed:', error);
            this.showError('Voice preview failed');
        }
    }

    setupEventListeners() {
        const videoInput = document.getElementById('videoInput');
        const startDubbing = document.getElementById('startDubbing');
        const mediaInput = document.getElementById('mediaFile');
        const mediaUploadArea = document.getElementById('mediaUploadArea');

        if (videoInput) {
            videoInput.addEventListener('change', (e) => {
                if (e.target.files.length > 0) {
                    this.handleFileSelect(e.target.files[0]);
                }
            });
        }

        if (startDubbing) {
            startDubbing.addEventListener('click', () => {
                this.startDubbingProcess();
            });
        }

        // Media file upload handler (MP3/MP4)
        if (mediaInput) {
            mediaInput.addEventListener('change', (e) => {
                if (e.target.files.length > 0) {
                    this.handleMediaUpload(e.target.files[0]);
                }
            });
            
            // Add drag and drop support
            if (mediaUploadArea) {
                // Prevent default drag behaviors
                ['dragenter', 'dragover', 'dragleave', 'drop'].forEach(eventName => {
                    mediaUploadArea.addEventListener(eventName, this.preventDefaults, false);
                });

                // Highlight drop area when item is dragged over it
                ['dragenter', 'dragover'].forEach(eventName => {
                    mediaUploadArea.addEventListener(eventName, () => {
                        mediaUploadArea.classList.add('drag-over');
                    }, false);
                });

                // Remove highlight when drag leaves
                ['dragleave', 'drop'].forEach(eventName => {
                    mediaUploadArea.addEventListener(eventName, () => {
                        mediaUploadArea.classList.remove('drag-over');
                    }, false);
                });

                // Handle dropped files
                mediaUploadArea.addEventListener('drop', (e) => {
                    const dt = e.dataTransfer;
                    const files = dt.files;
                    if (files.length > 0) {
                        this.handleMediaUpload(files[0]);
                    }
                }, false);
            }
        }
    }

    // Helper to prevent default drag behaviors
    preventDefaults(e) {
        e.preventDefault();
        e.stopPropagation();
    }

    async handleMediaUpload(file) {
        if (!file) return;
        
        // Get file extension and validate
        const fileName = file.name.toLowerCase();
        const isMP3 = fileName.endsWith('.mp3');
        const isMP4 = fileName.endsWith('.mp4');
        
        if (!isMP3 && !isMP4) {
            this.showError('Please select a valid .MP3 or .MP4 file');
            return;
        }

        // Check file size based on type
        const maxSize = isMP3 ? 100 * 1024 * 1024 : 500 * 1024 * 1024; // 100MB for MP3, 500MB for MP4
        if (file.size > maxSize) {
            const maxSizeMB = maxSize / (1024 * 1024);
            this.showError(`File too large. Maximum size is ${maxSizeMB}MB for ${isMP3 ? 'MP3' : 'MP4'} files`);
            return;
        }

        // Update UI
        this.showFileInfo(file, isMP3 ? 'mp3' : 'mp4');
        this.currentFile = file;
        
        // Auto-start processing if a voice is selected
        if (this.selectedVoice) {
            await this.startDubbingProcess();
        } else {
            this.showToast('info', 'Please select a voice before proceeding');
        }
    }

    showFileInfo(file, type) {
        const container = document.getElementById('fileInfo');
        if (!container) return;
        
        container.style.display = 'flex';
        container.innerHTML = `
            <i class="fas fa-${type === 'mp3' ? 'file-audio' : 'film'}"></i>
            <div class="file-details">
                <h5>${file.name}</h5>
                <p>Size: ${this.formatFileSize(file.size)} • Type: ${type.toUpperCase()}</p>
            </div>
        `;
    }

    formatFileSize(bytes) {
        if (bytes === 0) return '0 Bytes';
        const k = 1024;
        const sizes = ['Bytes', 'KB', 'MB', 'GB'];
        const i = Math.floor(Math.log(bytes) / Math.log(k));
        return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
    }

    setupSupportFab() {
        const fab = document.getElementById('supportFab');
        if (!fab) return;
        fab.addEventListener('click', () => {
            window.open('/docs', '_blank');
        });
    };

    setupSmoothNav() {
        document.querySelectorAll('.nav a[href^="#"]').forEach(a => {
            a.addEventListener('click', (e) => {
                const href = a.getAttribute('href');
                const target = document.querySelector(href);
                if (target) {
                    e.preventDefault();
                    target.scrollIntoView({ behavior: 'smooth', block: 'start' });
                }
            });
        });
    }

    setupToolbarListeners() {
        const search = document.getElementById('voiceSearch');
        const lang = document.getElementById('voiceLangFilter');
        const gender = document.getElementById('voiceGenderFilter');
        const speed = document.getElementById('ttsSpeed');
        const pitch = document.getElementById('ttsPitch');
        const preview = document.getElementById('previewText');
        const speedVal = document.getElementById('ttsSpeedVal');
        const pitchVal = document.getElementById('ttsPitchVal');
        const duck = document.getElementById('premiereDuckDb');
        const duckVal = document.getElementById('premiereDuckDbVal');

        if (search) search.addEventListener('input', (e) => { this.filterText = e.target.value; this.renderVoices(); });
        if (lang) lang.addEventListener('change', (e) => { this.filterLang = e.target.value; this.renderVoices(); });
        if (gender) gender.addEventListener('change', (e) => { this.filterGender = e.target.value; this.renderVoices(); });
        if (preview) preview.addEventListener('input', (e) => { this.previewText = e.target.value; });
        if (speed) speed.addEventListener('input', (e) => { this.ttsSpeed = Number(e.target.value); if (speedVal) speedVal.textContent = `${this.ttsSpeed.toFixed(2)}x`; });
        if (pitch) pitch.addEventListener('input', (e) => { this.ttsPitch = Number(e.target.value); if (pitchVal) pitchVal.textContent = `${this.ttsPitch}`; });
        if (duck) duck.addEventListener('input', (e) => { if (duckVal) duckVal.textContent = `${Number(e.target.value)}`; });
    }

    setupTheme() {
        const toggle = document.getElementById('themeToggle');
        const saved = localStorage.getItem('theme') || 'light';
        if (saved === 'dark') document.body.classList.add('dark');
        if (toggle) {
            toggle.addEventListener('click', () => {
                document.body.classList.toggle('dark');
                const mode = document.body.classList.contains('dark') ? 'dark' : 'light';
                localStorage.setItem('theme', mode);
                // optional icon swap
                const i = toggle.querySelector('i');
                if (i) { i.className = `fas ${mode==='dark'?'fa-sun':'fa-moon'}`; }
            });
        }
    }

    setupDragAndDrop() {
        const uploadArea = document.getElementById('uploadArea');
        if (!uploadArea) return; // Section may be removed

        uploadArea.addEventListener('dragover', (e) => {
            e.preventDefault();
            uploadArea.classList.add('dragover');
        });

        uploadArea.addEventListener('dragleave', () => {
            uploadArea.classList.remove('dragover');
        });

        uploadArea.addEventListener('drop', (e) => {
            e.preventDefault();
            uploadArea.classList.remove('dragover');
            
            const files = e.dataTransfer.files;
            if (files.length > 0) {
                this.handleFileSelect(files[0]);
            }
        });
    }

    handleFileSelect(file) {
        this.currentFile = file;
        
        // Show file info
        const uploadArea = document.getElementById('uploadArea');
        if (uploadArea) {
            uploadArea.innerHTML = `
                <div class="file-info">
                    <i class="fas fa-video"></i>
                    <div class="file-details">
                        <h5>${file.name}</h5>
                        <p>Size: ${this.formatFileSize(file.size)} | Type: ${file.type}</p>
                    </div>
                </div>
            `;
        }

        // Show dubbing controls
        const dc = document.getElementById('dubbingControls');
        if (dc) dc.style.display = 'grid';
    }

    async startDubbingProcess() {
        if (!this.currentFile) {
            this.showError('Please select a media file first');
            return;
        }

        const sourceLanguage = document.getElementById('sourceLanguage').value;
        const targetLanguage = document.getElementById('targetLanguage').value;
        const selectedVoice = document.getElementById('selectedVoice').value;
        const effectiveVoice = this.mapToPiperVoiceId(selectedVoice);

        if (!effectiveVoice) {
            this.showError('Please select a voice');
            return;
        }

        // Show progress
        document.getElementById('progressSection').style.display = 'block';
        document.getElementById('resultsSection').style.display = 'none';

        // Disable buttons and show spinner
        const startBtn = document.getElementById('startDubbing');
        const exportBtn = document.getElementById('exportPremiereBtn');
        this.setButtonLoading(startBtn, true, 'Processing');
        if (exportBtn) exportBtn.disabled = true;

        // Setup clear multi-steps (mirror backend steps)
        this.renderProgressSteps([
            'Uploading video',
            'Extracting audio',
            'Transcribing',
            'Translating',
            'Aligning',
            'Generating TTS',
            'Generating subtitles',
            'Preparing video',
            'Muxing video',
            'Finalizing'
        ]);

        const formData = new FormData();
        formData.append('video_file', this.currentFile);
        formData.append('src_lang', sourceLanguage);
        formData.append('tgt_lang', targetLanguage);
        formData.append('voice_id', effectiveVoice);
        // Wire Precision Timing toggle to backend preserve_timing
        const precision = document.getElementById('precisionToggle') ? !!document.getElementById('precisionToggle').checked : true;
        formData.append('preserve_timing', String(precision));

        try {
            this.updateProgress(5, 'Uploading video');

            let startResp;
            try {
                startResp = await fetch(`${this.baseUrl}/dub/video/async`, {
                    method: 'POST',
                    body: formData
                });
            } catch (netErr) {
                // Network-level failure (e.g., server not exposing async endpoint). Try synchronous as fallback.
                const syncResp = await fetch(`${this.baseUrl}/dub/video`, { method: 'POST', body: formData });
                if (!syncResp.ok) {
                    const err = await syncResp.json().catch(async () => ({ detail: await syncResp.text().catch(() => '') }));
                    throw new Error(err.detail || 'Dubbing failed');
                }
                const result = await syncResp.json();
                this.showResults(result);
                this.showToast('success', 'Dubbing completed');
                this.setButtonLoading(startBtn, false, 'Start Dubbing');
                if (exportBtn) exportBtn.disabled = false;
                return;
            }

            if (!startResp.ok) {
                // If async endpoint is missing/not allowed, fall back to sync endpoint
                if (startResp.status === 404 || startResp.status === 405) {
                    // Call synchronous endpoint and show results directly
                    const syncResp = await fetch(`${this.baseUrl}/dub/video`, { method: 'POST', body: formData });
                    if (!syncResp.ok) {
                        const err = await syncResp.json().catch(async () => ({ detail: await syncResp.text().catch(() => '') }));
                        throw new Error(err.detail || 'Dubbing failed');
                    }
                    const result = await syncResp.json();
                    this.showResults(result);
                    this.showToast('success', 'Dubbing completed');
                    this.setButtonLoading(startBtn, false, 'Start Dubbing');
                    if (exportBtn) exportBtn.disabled = false;
                    return;
                } else {
                    const err = await startResp.json().catch(async () => ({ detail: await startResp.text().catch(() => '') }));
                    throw new Error(err.detail || 'Failed to start dubbing');
                }
            }

            const { job_id } = await startResp.json();
            if (!job_id) throw new Error('No job id returned');
            this.pollJob(job_id);
        } catch (error) {
            console.error('Dubbing start failed:', error);
            const message = (error && error.message) ? error.message : 'Dubbing process failed to start';
            this.showError(message);
            this.showToast('error', message);
            this.setButtonLoading(document.getElementById('startDubbing'), false, 'Start Dubbing');
        }
    }

    updateProgress(percentage, step) {
        const progressFill = document.getElementById('progressFill');
        if (progressFill) {
            progressFill.style.width = `${percentage}%`;
        }
        const stepsEl = document.getElementById('progressSteps');
        if (!stepsEl) return;
        
        const items = Array.from(stepsEl.querySelectorAll('.step'));
        // Mark completed up to current step
        items.forEach((el) => {
            if (el.textContent === step) {
                el.classList.add('active');
            }
        });
        // Also show current message at top if not present
        stepsEl.setAttribute('data-current', step);
    }

    renderProgressSteps(steps) {
        const stepsEl = document.getElementById('progressSteps');
        stepsEl.innerHTML = steps.map((s, idx) => `<div class="step${idx===0?' active':''}">${s}...</div>`).join('');
    }

    async pollJob(jobId) {
        const startBtn = document.getElementById('startDubbing');
        const exportBtn = document.getElementById('exportPremiereBtn');
        const stepsOrder = [
            'Uploading video',
            'Extracting audio',
            'Transcribing',
            'Translating',
            'Aligning',
            'Generating TTS',
            'Generating subtitles',
            'Preparing video',
            'Muxing video',
            'Finalizing'
        ];

        const tick = async () => {
            try {
                const resp = await fetch(`${this.baseUrl}/progress/${jobId}`);
                if (!resp.ok) throw new Error('Progress fetch failed');
                const data = await resp.json();
                const step = data.step || 'Processing';
                const percent = Number(data.percent || 0);
                this.updateProgress(percent, step);

                // Highlight steps up to current
                const stepsEl = document.getElementById('progressSteps');
                const items = Array.from(stepsEl.querySelectorAll('.step'));
                const idx = stepsOrder.findIndex(s => step.startsWith(s));
                items.forEach((el, i) => {
                    if (i <= idx) el.classList.add('active');
                });

                if (data.status === 'failed') {
                    throw new Error(data.error || 'Processing failed');
                }

                if (data.status === 'completed' || percent >= 100) {
                    // Fetch result
                    const r = await fetch(`${this.baseUrl}/result/${jobId}`);
                    const result = await r.json();
                    this.showResults(result);
                    this.showToast('success', 'Dubbing completed');
                    this.setButtonLoading(startBtn, false, 'Start Dubbing');
                    if (exportBtn) exportBtn.disabled = false;
                    return; // stop polling
                }

                // continue polling
                setTimeout(tick, 1500);
            } catch (e) {
                this.showError(e.message || 'Processing failed');
                this.showToast('error', e.message || 'Processing failed');
                this.setButtonLoading(startBtn, false, 'Start Dubbing');
                if (exportBtn) exportBtn.disabled = true;
            }
        };

        // Start polling
        setTimeout(tick, 1200);
    }

    showResults(result) {
        const progressSection = document.getElementById('progressSection');
        if (progressSection) progressSection.style.display = 'none';
        const resultsSection = document.getElementById('resultsSection');
        if (resultsSection) resultsSection.style.display = 'block';

        // Show original video
        const originalVideo = document.getElementById('originalVideo');
        if (originalVideo && this.currentFile) {
            originalVideo.src = URL.createObjectURL(this.currentFile);
        }

        // Show dubbed video
        const dubbedVideo = document.getElementById('dubbedVideo');
        if (dubbedVideo) {
            if (result.dubbed_video) {
                const fname = String(result.dubbed_video).split('/').pop();
                dubbedVideo.src = `${this.baseUrl}/api/download?name=${encodeURIComponent(fname)}`;
            } else if (this.currentFile) {
                dubbedVideo.src = URL.createObjectURL(this.currentFile);
            }
        }

        // Setup download
        const downloadBtn = document.getElementById('downloadBtn');
        if (downloadBtn) {
            downloadBtn.onclick = () => {
                if (result.dubbed_video) {
                    const fname = String(result.dubbed_video).split('/').pop();
                    window.open(`${this.baseUrl}/api/download?name=${encodeURIComponent(fname)}`,'_blank');
                }
            };
        }

        // Setup Export for Premiere (kept for compatibility, but functionality removed)
        const exportBtn = document.getElementById('exportPremiereBtn');
        if (exportBtn) {
            exportBtn.style.display = 'none'; // Hide the button since Premiere export is removed
        exportBtn.disabled = false;
        exportBtn.onclick = async () => {
            this.setButtonLoading(exportBtn, true, 'Exporting');
            if (!result.dubbed_audio) {
                this.showError('No dubbed audio found to export');
                this.showToast('error', 'No dubbed audio found to export');
                this.setButtonLoading(exportBtn, false, 'Export for Premiere');
                return;
            }
            try {
                const resp = await fetch(`${this.baseUrl}/export/premiere`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        dubbed_audio: result.dubbed_audio,
                        subtitles: result.subtitles || null,
                        original_language: result.original_language,
                        target_language: result.target_language,
                        project_name: `premiere_${Date.now()}`
                    })
                });

                if (!resp.ok) {
                    const err = await resp.json().catch(() => ({}));
                    throw new Error(err.detail || 'Export failed');
                }

                // Download the returned ZIP
                const blob = await resp.blob();
                const url = URL.createObjectURL(blob);
                const a = document.createElement('a');
                const cd = resp.headers.get('Content-Disposition') || '';
                const match = cd.match(/filename="?([^";]+)"?/i);
                a.download = match ? match[1] : 'premiere_export.zip';
                a.href = url;
                document.body.appendChild(a);
                a.click();
                a.remove();
                URL.revokeObjectURL(url);
                this.showToast('success', 'Exported ZIP downloaded');
            } catch (e) {
                this.showError(e.message || 'Export failed');
                this.showToast('error', e.message || 'Export failed');
            } finally {
                this.setButtonLoading(exportBtn, false, 'Export for Premiere');
            }
        };
        }

        // Render assets list
        const assets = [];
        if (result.dubbed_video) assets.push({ label: 'Dubbed Video', path: result.dubbed_video });
        if (result.dubbed_audio) assets.push({ label: 'Dubbed Audio (WAV)', path: result.dubbed_audio });
        if (result.original_audio) assets.push({ label: 'Original Extracted Audio', path: result.original_audio });
        if (result.subtitles) assets.push({ label: 'Subtitles (SRT)', path: result.subtitles });
        const list = document.getElementById('assetsList');
        if (list) list.innerHTML = assets.map(a => {
            const fname = String(a.path || '').split('/').pop();
            return `<li><a href="${this.baseUrl}/api/download?name=${encodeURIComponent(fname)}" target="_blank">${a.label}</a></li>`;
        }).join('');
    }

    showError(message) {
        const progressSection = document.getElementById('progressSection');
        if (progressSection) {
            progressSection.style.display = 'block';
            progressSection.innerHTML = `
                <div class="status-indicator status-error">
                    <i class="fas fa-exclamation-triangle"></i>
                    ${message}
                </div>
            `;
        } else {
            // Fallback: toast only
            this.showToast('error', message);
        }
    }

    formatFileSize(bytes) {
        if (bytes === 0) return '0 Bytes';
        const k = 1024;
        const sizes = ['Bytes', 'KB', 'MB', 'GB'];
        const i = Math.floor(Math.log(bytes) / Math.log(k));
        return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
    }

    setButtonLoading(btn, loading, baseLabel) {
        if (!btn) return;
        btn.disabled = !!loading;
        if (loading) {
            btn.classList.add('btn-loading');
            btn.innerHTML = `<span class="spinner"></span> ${baseLabel}`;
        } else {
            btn.classList.remove('btn-loading');
            // restore default labels based on id
            if (btn.id === 'startDubbing') btn.innerHTML = '<i class="fas fa-play"></i> Start Dubbing';
            else if (btn.id === 'exportPremiereBtn') btn.innerHTML = '<i class="fas fa-film"></i> Export for Premiere';
            else if (btn.id === 'premiereUploadBtn') btn.innerHTML = '<i class="fas fa-cloud-upload-alt"></i> Upload Premiere';
            else btn.textContent = baseLabel;
        }
    }


    showToast(type, message) {
        const container = document.getElementById('toastContainer');
        if (!container) return;
        const el = document.createElement('div');
        el.className = `toast toast-${type}`;
        el.innerHTML = `<i class="fas ${type==='success'?'fa-check-circle':type==='error'?'fa-exclamation-triangle':'fa-info-circle'}"></i> ${message}`;
        container.appendChild(el);
        setTimeout(() => {
            el.remove();
        }, 4000);
    }
}

// Initialize app when DOM is loaded
document.addEventListener('DOMContentLoaded', () => {
    window.app = new DubbingApp();
});

// Utility functions for API testing
async function testAPI() {
    try {
        const response = await fetch('/');
        const data = await response.json();
        console.log('API Status:', data);
    } catch (error) {
        console.error('API Test failed:', error);
    }
}

async function getLanguages() {
    try {
        const response = await fetch('/languages');
        const languages = await response.json();
        console.log('Available languages:', languages);
        return languages;
    } catch (error) {
        console.error('Failed to get languages:', error);
    }
}

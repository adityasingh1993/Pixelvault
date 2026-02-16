const API_BASE = '/api';
const WS_BASE = ((window.location.protocol === "https:") ? "wss://" : "ws://") + window.location.host + "/api";

const app = {
    state: {
        query: '',
        results: [],
        sources: [],
        filters: {
            source: 'all',
            date_after: null,
            date_before: null
        },
        indexing: {
            active: false,
            progress: 0,
            file: ''
        }
    },

    init() {
        this.setupEventListeners();
        this.fetchSources();
        this.connectWebSocket();

        // Initial search or empty state
        this.search('');

        this.checkAuthCallback();
    },

    checkAuthCallback() {
        // Check hash params (since we used RedirectResponse to /#settings?...)
        // Actually better to check search params if standard, but we used hash
        const hash = window.location.hash;
        if (hash.includes('google_auth=success')) {
            alert("Google Photos authenticated successfully!");
            this.openSettings();
            // Clear hash
            history.replaceState(null, null, ' ');
        } else if (hash.includes('error=')) {
            alert("Authentication failed: " + hash);
            this.openSettings();
            history.replaceState(null, null, ' ');
        }
    },

    setupEventListeners() {
        // Search Input
        const searchInput = document.getElementById('searchInput');
        let debounceTimer;
        searchInput.addEventListener('input', (e) => {
            clearTimeout(debounceTimer);
            debounceTimer = setTimeout(() => {
                this.search(e.target.value);
            }, 300);
        });

        // Filter Chips
        document.querySelectorAll('.filter-chip').forEach(chip => {
            chip.addEventListener('click', (e) => {
                // Update active state
                document.querySelectorAll('.filter-chip').forEach(c => c.classList.remove('active', 'bg-blue-600', 'text-white'));
                document.querySelectorAll('.filter-chip').forEach(c => c.classList.add('bg-gray-800', 'text-gray-300'));

                e.currentTarget.classList.remove('bg-gray-800', 'text-gray-300');
                e.currentTarget.classList.add('active', 'bg-blue-600', 'text-white');

                this.state.filters.source = e.currentTarget.dataset.source;
                this.search(this.state.query);
            });
        });

        // Settings Panel
        document.getElementById('settingsBtn').addEventListener('click', () => this.openSettings());
        document.getElementById('settingsOverlay').addEventListener('click', () => this.closeSettings());
    },

    async search(query) {
        this.state.query = query;
        const loadingState = document.getElementById('loadingState');
        const resultsGrid = document.getElementById('resultsGrid');
        const introState = document.getElementById('introState');
        const noResults = document.getElementById('noResults');
        const statusBarText = document.getElementById('statusBarText');

        // Show loading if query is not empty
        // if (query) loadingState.classList.remove('hidden');

        try {
            let url = `${API_BASE}/search?q=${encodeURIComponent(query)}&limit=50`;
            if (this.state.filters.source !== 'all') {
                url += `&source=${this.state.filters.source}`;
            }

            const response = await fetch(url);
            const data = await response.json();

            this.state.results = data.results || [];

            // UI Updates
            if (!query && this.state.results.length === 0) {
                introState.classList.remove('hidden');
                resultsGrid.innerHTML = '';
                noResults.classList.add('hidden');
            } else if (this.state.results.length === 0) {
                introState.classList.add('hidden');
                resultsGrid.innerHTML = '';
                noResults.classList.remove('hidden');
            } else {
                introState.classList.add('hidden');
                noResults.classList.add('hidden');
                this.renderResults(this.state.results);
            }

            statusBarText.textContent = `${data.total_results} results in ${Math.round(data.search_time_ms)}ms`;

        } catch (error) {
            console.error('Search failed:', error);
            statusBarText.textContent = 'Search failed';
        } finally {
            loadingState.classList.add('hidden');
        }
    },

    renderResults(results) {
        const grid = document.getElementById('resultsGrid');
        grid.innerHTML = results.map(photo => `
            <div class="photo-card break-inside-avoid mb-4 relative group rounded-xl overflow-hidden cursor-pointer" onclick="app.openModal('${photo.photo_id}')">
                <img src="${API_BASE}/thumbnails/${photo.photo_id}" 
                     alt="${photo.filename}" 
                     loading="lazy"
                     class="w-full h-auto object-cover transform transition-transform duration-300 group-hover:scale-105">
                <div class="absolute inset-0 bg-gradient-to-t from-black/60 to-transparent opacity-0 group-hover:opacity-100 transition-opacity flex flex-col justify-end p-4">
                    <p class="text-white text-sm font-medium truncate">${photo.filename}</p>
                    <div class="flex items-center gap-2 mt-1">
                        <span class="text-xs text-gray-300 bg-gray-700/50 px-2 py-0.5 rounded-full backdrop-blur-sm">
                            ${photo.source_type}
                        </span>
                        <span class="text-xs text-gray-300">
                             ${new Date(photo.date_taken).toLocaleDateString()}
                        </span>
                    </div>
                </div>
            </div>
        `).join('');
    },

    openModal(photoId) {
        const photo = this.state.results.find(p => p.photo_id === photoId);
        if (!photo) return;

        document.getElementById('modalImage').src = `${API_BASE}/thumbnails/${photoId}`;
        document.getElementById('modalFilename').textContent = photo.filename;
        document.getElementById('modalDate').textContent = new Date(photo.date_taken).toLocaleString();
        document.getElementById('modalSource').textContent = photo.source_type;
        document.getElementById('modalScore').textContent = photo.score.toFixed(4);

        const deepLinkBtn = document.getElementById('modalDeepLink');
        if (photo.deep_link) {
            deepLinkBtn.href = photo.deep_link;
            deepLinkBtn.target = '_blank';
            deepLinkBtn.textContent = photo.source_type === 'google_photos' ? 'View Photo' : 'Open File';
            deepLinkBtn.classList.remove('hidden');
        } else {
            deepLinkBtn.href = '#';
            deepLinkBtn.classList.add('hidden');
        }

        document.getElementById('photoModal').classList.remove('hidden');
    },

    closeModal() {
        document.getElementById('photoModal').classList.add('hidden');
    },

    openSettings() {
        document.getElementById('settingsPanel').classList.remove('translate-x-full');
        document.getElementById('settingsOverlay').classList.remove('hidden');
        this.fetchSources(); // Refresh sources
    },

    closeSettings() {
        document.getElementById('settingsPanel').classList.add('translate-x-full');
        document.getElementById('settingsOverlay').classList.add('hidden');
    },

    async fetchSources() {
        try {
            const response = await fetch(`${API_BASE}/sources`);
            const data = await response.json();
            this.state.sources = data.sources;

            const list = document.getElementById('sourcesList');
            list.innerHTML = this.state.sources.map(source => `
                <div class="flex items-center justify-between p-3 bg-gray-700 rounded-lg">
                    <div class="flex items-center gap-3">
                        <div class="p-2 bg-gray-600 rounded-lg">
                            <i data-lucide="${source.type === 'local' ? 'folder' : 'cloud'}" class="w-4 h-4 text-gray-300"></i>
                        </div>
                        <div>
                            <p class="text-sm font-medium text-white">${source.name}</p>
                            <p class="text-xs text-gray-400">${source.photo_count} photos</p>
                        </div>
                    </div>
                    <button onclick="app.deleteSource('${source.id}')" class="text-gray-400 hover:text-red-400 p-1">
                        <i data-lucide="trash-2" class="w-4 h-4"></i>
                    </button>
                </div>
            `).join('');
            lucide.createIcons();
        } catch (e) {
            console.error('Failed to fetch sources', e);
        }
    },

    async addLocalSource() {
        const path = prompt("Enter absolute path to local photos folder:");
        if (!path) return;

        try {
            const res = await fetch(`${API_BASE}/sources`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    type: 'local',
                    name: path.split(/[\/\\]/).pop() || 'Local Folder',
                    config: { path: path }
                })
            });

            if (res.ok) {
                this.fetchSources();
                // Trigger indexing automatically?
                if (confirm("Source added. Start indexing now?")) {
                    this.triggerReindex();
                }
            } else {
                alert("Failed to add source");
            }
        } catch (e) {
            alert("Error adding source: " + e);
        }
    },

    async addGooglePhotosSource() {
        if (!confirm("This will redirect you to Google to authenticate. Continue?")) return;

        try {
            // Check if a Google Photos source already exists
            await this.fetchSources();
            const existing = this.state.sources.find(s => s.type === 'google_photos');

            let sourceId;
            if (existing) {
                sourceId = existing.id;
            } else {
                const res = await fetch(`${API_BASE}/sources`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        type: 'google_photos',
                        name: 'Google Photos',
                        config: {}
                    })
                });

                if (!res.ok) {
                    alert("Failed to create Google Photos source.");
                    return;
                }
                const data = await res.json();
                sourceId = data.source.id;
            }

            // Redirect to OAuth
            window.location.href = `${API_BASE}/auth/google/start?source_id=${sourceId}`;
        } catch (e) {
            alert("Error: " + e);
        }
    },

    async pickGooglePhotos() {
        try {
            await this.fetchSources();
            const gpSource = this.state.sources.find(s => s.type === 'google_photos');
            if (!gpSource) {
                alert("Please connect Google Photos first.");
                return;
            }

            const sourceId = gpSource.id;

            // 1. Create a picker session
            const sessionRes = await fetch(`${API_BASE}/photos/session?source_id=${sourceId}`, {
                method: 'POST'
            });
            if (!sessionRes.ok) {
                const err = await sessionRes.json();
                alert("Failed to create picker session: " + (err.detail || "Unknown error"));
                return;
            }
            const sessionData = await sessionRes.json();
            const sessionId = sessionData.session_id;
            const pickerUri = sessionData.picker_uri;

            // 2. Open picker in new tab
            const pickerWindow = window.open(pickerUri, '_blank');

            // 3. Show polling status
            const statusEl = document.getElementById('pickerStatus');
            if (statusEl) {
                statusEl.classList.remove('hidden');
                statusEl.textContent = 'Waiting for you to select photos in Google Photos...';
            }

            // 4. Poll for completion
            const pollInterval = (sessionData.polling_config?.internalPollingInterval || 5) * 1000;
            let completed = false;
            let attempts = 0;
            const maxAttempts = 120; // ~10 minutes

            while (!completed && attempts < maxAttempts) {
                await new Promise(r => setTimeout(r, pollInterval));
                attempts++;

                try {
                    const pollRes = await fetch(
                        `${API_BASE}/photos/session/${sessionId}?source_id=${sourceId}`
                    );
                    if (!pollRes.ok) continue;
                    const pollData = await pollRes.json();

                    if (pollData.media_items_set) {
                        completed = true;
                    }
                } catch (e) {
                    console.warn("Poll error:", e);
                }
            }

            if (!completed) {
                if (statusEl) statusEl.classList.add('hidden');
                alert("Picker session timed out. Please try again.");
                return;
            }

            // 5. Import picked photos (fetches items + runs indexing in background)
            if (statusEl) statusEl.textContent = 'Importing selected photos...';

            const importRes = await fetch(
                `${API_BASE}/photos/import/${sessionId}?source_id=${sourceId}`,
                { method: 'POST' }
            );
            if (!importRes.ok) {
                const err = await importRes.json().catch(() => ({}));
                alert("Failed to import photos: " + (err.detail || "Unknown error"));
                if (statusEl) statusEl.classList.add('hidden');
                return;
            }
            const importData = await importRes.json();

            if (statusEl) {
                statusEl.textContent = `${importData.total_items} photos importing! Indexing will run in background.`;
                setTimeout(() => statusEl.classList.add('hidden'), 8000);
            }

            // 7. Clean up session
            fetch(`${API_BASE}/photos/session/${sessionId}?source_id=${sourceId}`, {
                method: 'DELETE'
            }).catch(() => { });

            // Refresh
            this.fetchSources();

        } catch (e) {
            alert("Error picking photos: " + e);
            const statusEl = document.getElementById('pickerStatus');
            if (statusEl) statusEl.classList.add('hidden');
        }
    },

    async deleteSource(id) {
        if (!confirm("Delete this source? Indexed data will be kept unless you re-index.")) return;

        await fetch(`${API_BASE}/sources/${id}?delete_data=true`, { method: 'DELETE' });
        this.fetchSources();
    },

    async triggerReindex() {
        try {
            await fetch(`${API_BASE}/index`, { method: 'POST' });
            alert("Indexing started in background.");
        } catch (e) {
            alert("Failed to start indexing: " + e);
        }
    },

    connectWebSocket() {
        const ws = new WebSocket(`${WS_BASE}/index/ws`);

        ws.onmessage = (event) => {
            const msg = JSON.parse(event.data);
            if (msg.type === 'progress') {
                this.updateIndexingStatus(msg.data);
            } else if (msg.type === 'completed') {
                this.finishIndexing();
                this.search(this.state.query); // Refresh results
            }
        };

        ws.onclose = () => {
            // Reconnect after 5s
            setTimeout(() => this.connectWebSocket(), 5000);
        };
    },

    updateIndexingStatus(data) {
        const statusDiv = document.getElementById('indexingStatus');
        const bar = document.getElementById('indexProgressBar');

        statusDiv.classList.remove('hidden');
        const percent = (data.indexed_count / (data.total_photos || 1)) * 100;
        bar.style.width = `${percent}%`;
    },

    finishIndexing() {
        const statusDiv = document.getElementById('indexingStatus');
        statusDiv.classList.add('hidden');
        alert("Indexing Completed!");
    }
};

// Initialize
window.app = app;
app.init();

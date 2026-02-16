<p align="center">
  <img src="https://img.shields.io/badge/python-3.10+-blue?style=for-the-badge&logo=python&logoColor=white" />
  <img src="https://img.shields.io/badge/FastAPI-0.109+-00C7B7?style=for-the-badge&logo=fastapi&logoColor=white" />
  <img src="https://img.shields.io/badge/PyTorch-2.1+-EE4C2C?style=for-the-badge&logo=pytorch&logoColor=white" />
  <img src="https://img.shields.io/badge/license-MIT-green?style=for-the-badge" />
</p>

# 🔐 PixelVault

**Your private, AI-powered photo search engine.**

PixelVault is a local-first photo search layer that lets you find photos using natural language — like searching *"sunset at the beach"* or *"cat on sofa"* — across local folders and Google Photos. Everything runs on your machine. No cloud. No subscriptions. Your photos never leave your device.

---

## ✨ Features

| Feature | Description |
|---------|-------------|
| 🔍 **Natural Language Search** | Search photos with plain English queries powered by SigLIP (CLIP) embeddings |
| 📁 **Local Folder Indexing** | Point at any folder and PixelVault indexes all images recursively |
| ☁️ **Google Photos Integration** | Select and index photos from Google Photos using the Picker API |
| 🧠 **AI-Powered** | SigLIP vision-language model encodes both images and text into a shared semantic space |
| 🔒 **100% Private** | All processing happens locally — no data sent to external servers |
| 🖼️ **Duplicate Detection** | Perceptual hashing (pHash) identifies near-duplicate images |
| ⚡ **Fast Vector Search** | LanceDB provides disk-backed, filtered vector similarity search |
| 🌐 **Web UI** | Clean, dark-themed browser interface with real-time indexing progress |
| 💻 **CLI** | Full command-line interface for power users |

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────┐
│                    Web UI / CLI                      │
├─────────────────────────────────────────────────────┤
│                  FastAPI Backend                     │
│         (Search, Index, Sources, Auth, Picker)       │
├──────────┬──────────┬───────────┬───────────────────┤
│  Search  │ Indexing │  Sources  │     Storage       │
│  Engine  │ Pipeline │           │                   │
│          │          │ • Local   │ • SQLite (meta)   │
│  • Query │ • Thumb  │ • Google  │ • LanceDB (vecs)  │
│  • CLIP  │ • CLIP   │   Photos  │ • Thumbnail Cache │
│  • Filter│ • pHash  │           │                   │
├──────────┴──────────┴───────────┴───────────────────┤
│              AI Layer (SigLIP / OpenCLIP)            │
└─────────────────────────────────────────────────────┘
```

---

## 🚀 Quick Start

### Prerequisites

- **Python 3.10+**
- **Git**

### Installation

```bash
# Clone
git clone https://github.com/your-username/PixelVault.git
cd PixelVault

# Create virtual environment
python -m venv .venv

# Activate (Windows)
.venv\Scripts\activate
# Activate (macOS/Linux)
source .venv/bin/activate

# Install
pip install -e ".[dev]"
```

### Run the Web UI

```bash
uvicorn pixelvault.api.app:app --reload
```

Open **http://localhost:8000** in your browser.

### Run the CLI

```bash
# Add a local folder
pixelvault add-source local "My Photos" --path "C:\Users\you\Pictures"

# Index all sources
pixelvault index

# Search
pixelvault search "sunset at the beach"
```

---

## ☁️ Google Photos Setup

PixelVault uses the **Google Photos Picker API** to let you select and index photos from your Google library.

### 1. Create Google Cloud Project

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project
3. Enable **Google Photos Picker API** (not the Library API)
4. Create **OAuth 2.0 credentials** (Desktop App or Web App)
5. Add `http://localhost:8000/api/auth/google/callback` as an authorized redirect URI
6. Add your email as a test user under the OAuth consent screen

### 2. Configure Credentials

Create `client_secrets.json` in the project root:

```json
{
  "web": {
    "client_id": "YOUR_CLIENT_ID",
    "client_secret": "YOUR_CLIENT_SECRET",
    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
    "token_uri": "https://oauth2.googleapis.com/token",
    "redirect_uris": ["http://localhost:8000/api/auth/google/callback"]
  }
}
```

### 3. Use

1. Open Settings → Click **"Connect Google Photos"** → Authenticate
2. Click **"Pick Photos from Google"** → Select photos in Google's Picker
3. Photos are imported and indexed automatically
4. Click any result → **"View Photo"** opens it in Google Photos

---

## ⚙️ Configuration

All settings can be overridden via environment variables (prefix `PIXELVAULT_`) or a `.env` file:

| Variable | Default | Description |
|----------|---------|-------------|
| `PIXELVAULT_DATA_DIR` | `~/.pixelvault` | Data storage directory |
| `PIXELVAULT_CLIP_MODEL` | `ViT-B-16-SigLIP-256` | CLIP model name |
| `PIXELVAULT_DEVICE` | `auto` | Compute device (`cpu`, `cuda`, `mps`) |
| `PIXELVAULT_BATCH_SIZE` | `64` | Indexing batch size |
| `PIXELVAULT_HOST` | `127.0.0.1` | Server host |
| `PIXELVAULT_PORT` | `8000` | Server port |
| `PIXELVAULT_THUMBNAIL_SIZE` | `256` | Thumbnail dimensions (px) |

---

## 📂 Project Structure

```
PixelVault/
├── src/pixelvault/
│   ├── ai/                  # AI models (CLIP encoder, EXIF, dedup)
│   ├── api/                 # FastAPI routes (search, index, auth, picker)
│   ├── indexer/             # Indexing pipeline
│   ├── search/              # Search engine + query filters
│   ├── sources/             # Source connectors (local, Google Photos)
│   ├── storage/             # SQLite, LanceDB, thumbnail cache
│   ├── ui/                  # Frontend (HTML + JS)
│   ├── config.py            # Pydantic settings
│   ├── models.py            # Data models
│   └── main.py              # CLI entrypoint
├── tests/                   # Test suite
├── client_secrets.json      # Google OAuth credentials (not committed)
├── pyproject.toml           # Package config
└── README.md
```

---

## 🧪 Testing

```bash
# Run all tests
pytest

# With coverage
pytest --cov=pixelvault
```

---

## 🛠️ Tech Stack

| Component | Technology |
|-----------|------------|
| **Vision Model** | SigLIP (via OpenCLIP) — 768-dim embeddings |
| **Vector Store** | LanceDB — embedded, disk-backed |
| **Metadata DB** | SQLite |
| **Backend** | FastAPI + Uvicorn |
| **Frontend** | Vanilla HTML/JS + Tailwind CSS |
| **Image Processing** | Pillow + pillow-heif (HEIC support) |
| **EXIF Extraction** | ExifRead |
| **Deduplication** | ImageHash (perceptual hashing) |
| **Google Photos** | Picker API + OAuth 2.0 |

---

## 📜 License

MIT License — see [LICENSE](LICENSE) for details.

---

<p align="center">
  <sub>Built with ❤️ for photo privacy enthusiasts</sub>
</p>

#!/usr/bin/env bash

# TRACE Resume Search App - Launch and Setup Script
# Works on Linux and macOS

set -e

# ANSI Color definitions
CYAN='\033[0;36m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
RED='\033[0;31m'
NC='\033[0;37m' # No Color

echo -e "${CYAN}==========================================================${NC}"
echo -e "${CYAN}      TRACE Resume Search Application - Launch Wizard      ${NC}"
echo -e "${CYAN}==========================================================${NC}"
echo ""

# Detect operating system
OS="$(uname -s)"

# Helper: wait for the Docker daemon to become responsive
wait_for_docker() {
    local retries=${1:-60}
    echo -e "${CYAN}Waiting for the Docker daemon to start...${NC}"
    while [ $retries -gt 0 ]; do
        if docker info &> /dev/null; then
            return 0
        fi
        retries=$((retries-1))
        sleep 2
    done
    return 1
}

# Helper: launch Docker Desktop on the current platform
start_docker_desktop() {
    case "$OS" in
        Darwin)
            if [ -d "/Applications/Docker.app" ]; then
                echo -e "${CYAN}[+] Starting Docker Desktop...${NC}"
                open -a Docker
                return 0
            fi
            ;;
        Linux)
            # Most Linux setups use the dockerd service rather than Docker Desktop
            if command -v systemctl &> /dev/null; then
                echo -e "${CYAN}[+] Starting the Docker service (may prompt for sudo)...${NC}"
                sudo systemctl start docker && return 0
            fi
            ;;
    esac
    return 1
}

# Helper: install Docker Desktop after the user approves
install_docker() {
    echo ""
    echo -e "${YELLOW}Docker is required to run TRACE but was not found on this system.${NC}"
    read -p "Would you like to install Docker Desktop now? [y/N]: " approve
    case "$approve" in
        [Yy]*) ;;
        *)
            echo -e "${RED}[-] Docker installation declined. Cannot continue.${NC}"
            echo -e "${YELLOW}Install Docker Desktop manually: https://www.docker.com/products/docker-desktop${NC}"
            exit 1
            ;;
    esac

    case "$OS" in
        Darwin)
            if command -v brew &> /dev/null; then
                echo -e "${CYAN}[+] Installing Docker Desktop via Homebrew...${NC}"
                brew install --cask docker
            else
                echo -e "${CYAN}[+] Homebrew not found. Downloading Docker Desktop installer...${NC}"
                # Pick the correct image for Apple Silicon vs Intel
                if [ "$(uname -m)" = "arm64" ]; then
                    DMG_URL="https://desktop.docker.com/mac/main/arm64/Docker.dmg"
                else
                    DMG_URL="https://desktop.docker.com/mac/main/amd64/Docker.dmg"
                fi
                TMP_DMG="$(mktemp -d)/Docker.dmg"
                curl -fsSL "$DMG_URL" -o "$TMP_DMG"
                echo -e "${CYAN}[+] Mounting and installing (may prompt for your password)...${NC}"
                sudo hdiutil attach "$TMP_DMG" -nobrowse -quiet
                sudo /Volumes/Docker/Docker.app/Contents/MacOS/install --accept-license
                sudo hdiutil detach /Volumes/Docker -quiet
                rm -f "$TMP_DMG"
            fi
            ;;
        Linux)
            echo -e "${CYAN}[+] Installing Docker Engine via the official convenience script (may prompt for sudo)...${NC}"
            curl -fsSL https://get.docker.com -o /tmp/get-docker.sh
            sudo sh /tmp/get-docker.sh
            rm -f /tmp/get-docker.sh
            ;;
        *)
            echo -e "${RED}[-] Automatic installation is not supported on '$OS'.${NC}"
            echo -e "${YELLOW}Install Docker manually: https://www.docker.com/products/docker-desktop${NC}"
            exit 1
            ;;
    esac

    if ! command -v docker &> /dev/null; then
        echo -e "${RED}[-] Docker installation did not complete successfully.${NC}"
        echo -e "${YELLOW}Please install Docker Desktop manually and re-run this script.${NC}"
        exit 1
    fi
    echo -e "${GREEN}[+] Docker installed successfully.${NC}"
}

# 1. Check if Docker is installed; offer to install it if not
if ! command -v docker &> /dev/null; then
    install_docker
fi

# 2. Check if the Docker Daemon is running; start it automatically if not
if ! docker info &> /dev/null; then
    echo -e "${YELLOW}[-] Docker Daemon is not running.${NC}"
    if start_docker_desktop && wait_for_docker 60; then
        echo -e "${GREEN}[+] Docker daemon is now running.${NC}"
    else
        echo -e "${RED}[-] Could not start the Docker daemon automatically.${NC}"
        echo -e "${YELLOW}Please start Docker Desktop manually and re-run this script.${NC}"
        exit 1
    fi
fi

echo -e "${GREEN}[+] Docker environment verified.${NC}"

# 3. Setup configuration files
ENV_PATH="backend/.env"
if [ ! -f "$ENV_PATH" ]; then
    echo "TRACE_INDEX_DIR=../trace_idx" > "$ENV_PATH"
fi

# Clean out any old/original API key to maintain security
if [ -f "$ENV_PATH" ]; then
    # Filter out GEMINI_API_KEY from env
    grep -v '^GEMINI_API_KEY=' "$ENV_PATH" > "${ENV_PATH}.tmp" || true
    mv "${ENV_PATH}.tmp" "$ENV_PATH"
fi

# 4. Prompt configuration from user
echo ""
echo -e "${YELLOW}Select your LLM Backend:${NC}"
echo "  [1] Google Gemini (Cloud API - requires API key)"
echo "  [2] Local vLLM (runs open-source models locally on CPU/GPU)"
read -p "Choose option [1 or 2, default 1]: " choice
choice=${choice:-1}

mkdir -p trace_idx

if [ "$choice" = "1" ]; then
    # Gemini Configuration
    echo ""
    read -p "Enter your Google Gemini API Key: " api_key
    echo "GEMINI_API_KEY=$api_key" >> "$ENV_PATH"
    
    # Save settings to settings.json
    cat <<EOF > trace_idx/settings.json
{
  "backend": "gemini",
  "vllm_url": "http://localhost:8001/v1",
  "vllm_model": "Qwen/Qwen2.5-3B-Instruct"
}
EOF
    echo -e "${GREEN}[+] Gemini API key saved to backend/.env${NC}"
else
    # Local vLLM Configuration
    echo ""
    echo -e "${YELLOW}Select local model preset:${NC}"
    echo "  [1] Qwen 2.5 3B (Highly recommended for CPUs/slower laptops)"
    echo "  [2] Qwen 3.5 9B (Best quality for GPUs/modern systems)"
    echo "  [3] Phi-4-mini (3.8B - Fast, excellent tool-calling)"
    read -p "Choose preset [1-3, default 1]: " model_choice
    model_choice=${model_choice:-1}
    
    model_name="Qwen/Qwen2.5-3B-Instruct"
    if [ "$model_choice" = "2" ]; then
        model_name="Qwen/Qwen3.5-9B-Instruct"
    elif [ "$model_choice" = "3" ]; then
        model_name="microsoft/Phi-4-mini-instruct"
    fi
    
    echo "GEMINI_API_KEY=" >> "$ENV_PATH"
    
    # Save vLLM settings
    cat <<EOF > trace_idx/settings.json
{
  "backend": "vllm",
  "vllm_url": "http://vllm:8000/v1",
  "vllm_model": "$model_name"
}
EOF
    echo -e "${GREEN}[+] Configured for local vLLM using $model_name${NC}"
    echo -e "${YELLOW}[!] Note: To launch the local vLLM container, uncomment the 'vllm' service in docker-compose.yml${NC}"
fi

# 5. Launch containers
echo ""
echo -e "${CYAN}[+] Starting TRACE Resume Search App container stack...${NC}"
docker-compose down &> /dev/null || true
docker-compose up --build -d

# 6. Wait for service to be online
echo ""
echo -e "${CYAN}Waiting for server to initialize...${NC}"
URL="http://localhost:8000"
ready=false
retries=30
while [ "$ready" = false ] && [ $retries -gt 0 ]; do
    if curl --output /dev/null --silent --head --fail "$URL/api/settings"; then
        ready=true
    else
        retries=$((retries-1))
        sleep 2
    fi
done

if [ "$ready" = true ]; then
    echo ""
    echo -e "${GREEN}==========================================================${NC}"
    echo -e "${GREEN}[+] SUCCESS: TRACE Resume Search is running and ready!${NC}"
    echo -e "${GREEN}[+] Opening the Search window at $URL${NC}"
    echo -e "${GREEN}==========================================================${NC}"
    
    # Attempt to open browser based on OS
    if command -v xdg-open &> /dev/null; then
        xdg-open "$URL"
    elif command -v open &> /dev/null; then
        open "$URL"
    elif command -v explorer.exe &> /dev/null; then
        explorer.exe "$URL"
    fi
else
    echo -e "${RED}[-] Timeout waiting for FastAPI server.${NC}"
    echo -e "${YELLOW}Check containers state with: docker-compose logs${NC}"
fi

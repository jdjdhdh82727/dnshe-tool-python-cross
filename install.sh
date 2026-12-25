#!/usr/bin/env bash
set -euo pipefail

VERSION="${DNSHE_VERSION:-v1.0.0}"
BASE_URL="https://github.com/jdjdhdh82727/dnshe-tool-python-cross/releases/download/${VERSION}"
CHECKSUMS_URL="${BASE_URL}/SHA256SUMS"

need_cmd() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "Error: required command '$1' not found." >&2
    exit 1
  fi
}

download_file() {
  local url="$1"
  local dest="$2"
  if command -v wget >/dev/null 2>&1; then
    wget -q --show-progress -O "$dest" "$url"
  elif command -v curl >/dev/null 2>&1; then
    curl -fL --progress-bar -o "$dest" "$url"
  else
    echo "Error: neither wget nor curl is installed." >&2
    exit 1
  fi
}

need_cmd tar
need_cmd uname

ARCH_RAW="$(uname -m)"
case "$ARCH_RAW" in
  x86_64|amd64)
    ARCH_TAG="x86_64"
    ;;
  aarch64|arm64)
    ARCH_TAG="aarch64"
    ;;
  *)
    echo "Error: unsupported architecture '$ARCH_RAW'. Supported: x86_64, aarch64." >&2
    exit 1
    ;;
esac

ARCHIVE="dnshe-tool-${VERSION}-linux-${ARCH_TAG}.tar.gz"
ARCHIVE_URL="${BASE_URL}/${ARCHIVE}"

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "${TMP_DIR}"' EXIT

echo "Downloading ${ARCHIVE}..."
download_file "${ARCHIVE_URL}" "${TMP_DIR}/${ARCHIVE}"

echo "Downloading SHA256SUMS..."
download_file "${CHECKSUMS_URL}" "${TMP_DIR}/SHA256SUMS"

if command -v sha256sum >/dev/null 2>&1; then
  (cd "${TMP_DIR}" && grep " ${ARCHIVE}\$" SHA256SUMS | sha256sum -c -)
elif command -v shasum >/dev/null 2>&1; then
  (cd "${TMP_DIR}" && grep " ${ARCHIVE}\$" SHA256SUMS | shasum -a 256 -c -)
fi

tar -xzf "${TMP_DIR}/${ARCHIVE}" -C "${TMP_DIR}"

BIN_PATH=""
for candidate in \
  "${TMP_DIR}/dnshe-tool" \
  "${TMP_DIR}/dnshe-tool-linux-amd64" \
  "${TMP_DIR}/dnshe-tool-linux-arm64"
do
  if [ -f "$candidate" ]; then
    BIN_PATH="$candidate"
    break
  fi
done

if [ -z "$BIN_PATH" ]; then
  echo "Error: could not find dnshe-tool binary inside ${ARCHIVE}." >&2
  exit 1
fi

chmod 0755 "$BIN_PATH"

is_termux() {
  [ -n "${TERMUX_VERSION:-}" ] || [ -d "/data/data/com.termux/files/usr" ]
}

install_binary() {
  if [ -n "${INSTALL_DIR:-}" ]; then
    TARGET_DIR="$INSTALL_DIR"
    mkdir -p "$TARGET_DIR"
    mv -f "$BIN_PATH" "${TARGET_DIR}/dnshe-tool"
    return 0
  fi

  if is_termux; then
    TARGET_DIR="${PREFIX:-/data/data/com.termux/files/usr}/bin"
    mkdir -p "$TARGET_DIR"
    if command -v sudo >/dev/null 2>&1 && [ ! -w "$TARGET_DIR" ]; then
      if sudo mv -f "$BIN_PATH" "${TARGET_DIR}/dnshe-tool" 2>/dev/null; then
        return 0
      fi
    fi
    mv -f "$BIN_PATH" "${TARGET_DIR}/dnshe-tool"
    return 0
  fi

  TARGET_DIR="/usr/local/bin"
  if [ -w "$TARGET_DIR" ] || [ "$(id -u)" -eq 0 ]; then
    mkdir -p "$TARGET_DIR"
    mv -f "$BIN_PATH" "${TARGET_DIR}/dnshe-tool"
    return 0
  fi

  if command -v sudo >/dev/null 2>&1; then
    sudo mkdir -p "$TARGET_DIR"
    if sudo mv -f "$BIN_PATH" "${TARGET_DIR}/dnshe-tool"; then
      return 0
    fi
  fi

  TARGET_DIR="${HOME}/.local/bin"
  mkdir -p "$TARGET_DIR"
  mv -f "$BIN_PATH" "${TARGET_DIR}/dnshe-tool"
}

install_binary
echo "Installed successfully: ${TARGET_DIR}/dnshe-tool"
